"""Potok fotogrametrii: zdjecia -> COLMAP -> OpenMVS (lub COLMAP dense) -> skala z maty -> STL.

Wynik: wynik.stl w milimetrach, przedmiot stoi na plaszczyznie Z=0 (gotowy do Fusion 360).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

import cv2
import numpy as np

import mata_uklad as M
import siatka as S

TU = os.path.dirname(os.path.abspath(__file__))
EXE = ".exe" if os.name == "nt" else ""


class BladPotoku(Exception):
    pass


# --------------------------------------------------------------------------- narzedzia
def _szukaj(nazwy, katalogi):
    # kolejnosc nazw ma pierwszenstwo (np. colmap.exe przed COLMAP.bat)
    for nazwa in nazwy:
        for kat in katalogi:
            if not kat or not os.path.isdir(kat):
                continue
            for root, _, pliki in os.walk(kat):
                niskie = {f.lower(): f for f in pliki}
                if nazwa.lower() in niskie:
                    return os.path.join(root, niskie[nazwa.lower()])
    for nazwa in nazwy:
        p = shutil.which(nazwa)
        if p:
            return p
    return None


def znajdz_narzedzia(konfig=None):
    konfig = konfig or {}
    tools = os.path.join(TU, "narzedzia")
    colmap = konfig.get("colmap") or _szukaj(["colmap" + EXE, "COLMAP.bat", "colmap"], [tools])
    mvs_dir = konfig.get("openmvs_katalog")
    densify = _szukaj(["DensifyPointCloud" + EXE], [mvs_dir] if mvs_dir else [tools])
    if not densify:
        # domyslne miejsca instalacji na Linuksie
        densify = _szukaj(["DensifyPointCloud"], ["/usr/local/bin/OpenMVS", "/usr/bin/OpenMVS"])
    mvs = os.path.dirname(densify) if densify else None
    cuda = False
    wersja = ""
    if colmap:
        try:
            out = subprocess.run([colmap, "-h"], capture_output=True, text=True, timeout=60)
            txt = out.stdout + out.stderr
            m = re.search(r"COLMAP[^\n]*", txt)
            wersja = m.group(0).strip() if m else ""
            cuda = "with CUDA" in txt
        except Exception:
            pass
    return {"colmap": colmap, "openmvs": mvs, "cuda": cuda, "colmap_wersja": wersja}


# --------------------------------------------------------------------------- uruchamianie
class Uruchamiacz:
    def __init__(self, log_path, anuluj=lambda: False):
        self.log_path = log_path
        self.anuluj = anuluj
        self._pomoc = {}

    def log(self, tekst):
        linia = time.strftime("[%H:%M:%S] ") + tekst
        print(linia, flush=True)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(linia + "\n")

    def __call__(self, cmd, cwd=None, dopuszczalny_blad=False):
        cmd = [str(c) for c in cmd]
        self.log("$ " + " ".join(cmd))
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", **kw)
        ostatnie = []
        with open(self.log_path, "a", encoding="utf-8") as f:
            for linia in p.stdout:
                f.write(linia)
                ostatnie = (ostatnie + [linia.rstrip()])[-25:]
                if self.anuluj():
                    p.kill()
                    raise BladPotoku("Anulowano")
        kod = p.wait()
        if kod != 0 and not dopuszczalny_blad:
            raise BladPotoku(f"{os.path.basename(cmd[0])} zakonczyl sie bledem {kod}:\n" + "\n".join(ostatnie[-8:]))
        return kod, "\n".join(ostatnie)

    def opcje_colmap(self, colmap, komenda):
        if komenda not in self._pomoc:
            try:
                out = subprocess.run([colmap, komenda, "-h"], capture_output=True, text=True, timeout=60)
                self._pomoc[komenda] = out.stdout + out.stderr
            except Exception:
                self._pomoc[komenda] = ""
        return self._pomoc[komenda]

    def opcja(self, colmap, komenda, kandydaci, wartosc):
        """Wybiera nazwe opcji obecna w tej wersji COLMAP (nazwy zmienialy sie miedzy wersjami)."""
        pomoc = self.opcje_colmap(colmap, komenda)
        for k in kandydaci:
            if k in pomoc:
                return ["--" + k, str(wartosc)]
        return []


# --------------------------------------------------------------------------- przygotowanie zdjec
def ostrosc(img_gray):
    h, w = img_gray.shape
    s = 800 / max(h, w)
    if s < 1:
        img_gray = cv2.resize(img_gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return cv2.Laplacian(img_gray, cv2.CV_64F).var()


def odrzuc_rozmazane(katalog, log, prog_wzgledny=0.35):
    pliki = sorted(f for f in os.listdir(katalog) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if len(pliki) < 8:
        return pliki, []
    oceny = []
    for f in pliki:
        im = cv2.imread(os.path.join(katalog, f), cv2.IMREAD_GRAYSCALE)
        oceny.append(ostrosc(im) if im is not None else 0)
    med = float(np.median(oceny))
    odrzucone = [f for f, o in zip(pliki, oceny) if o < prog_wzgledny * med]
    if len(odrzucone) > len(pliki) * 0.4:  # nie wyrzucaj za duzo
        odrzucone = [f for f, o in sorted(zip(pliki, oceny), key=lambda x: x[1])][: int(len(pliki) * 0.2)]
    kosz = os.path.join(os.path.dirname(katalog), "rozmazane")
    os.makedirs(kosz, exist_ok=True)
    for f in odrzucone:
        shutil.move(os.path.join(katalog, f), os.path.join(kosz, f))
    log(f"Ostrosc: mediana {med:.0f}, odrzucono rozmazanych: {len(odrzucone)} z {len(pliki)}")
    return [f for f in pliki if f not in odrzucone], odrzucone


def klatki_z_filmu(sciezka_filmu, katalog_wy, na_sekunde=3.0, log=print):
    """Wyciaga najostrzejsza klatke z kazdego okna czasowego filmu."""
    cap = cv2.VideoCapture(sciezka_filmu)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    okno = max(1, int(round(fps / na_sekunde)))
    baza = os.path.splitext(os.path.basename(sciezka_filmu))[0]
    i, zapisane = 0, 0
    najlepsza, ocena_n = None, -1
    while True:
        ok, kl = cap.read()
        if not ok:
            break
        o = ostrosc(cv2.cvtColor(kl, cv2.COLOR_BGR2GRAY))
        if o > ocena_n:
            najlepsza, ocena_n = kl, o
        i += 1
        if i % okno == 0 and najlepsza is not None:
            cv2.imwrite(os.path.join(katalog_wy, f"{baza}_{zapisane:04d}.jpg"), najlepsza,
                        [cv2.IMWRITE_JPEG_QUALITY, 95])
            zapisane += 1
            najlepsza, ocena_n = None, -1
    cap.release()
    log(f"Film {os.path.basename(sciezka_filmu)}: {i} klatek, zapisano {zapisane} zdjec")
    return zapisane


# --------------------------------------------------------------------------- model COLMAP (TXT)
def quat_do_R(qw, qx, qy, qz):
    return np.array([
        [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
        [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
        [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)],
    ])


def wczytaj_model_txt(katalog):
    kamery = {}
    with open(os.path.join(katalog, "cameras.txt")) as f:
        for l in f:
            if l.startswith("#") or not l.strip():
                continue
            p = l.split()
            cid, model, w, h = int(p[0]), p[1], int(p[2]), int(p[3])
            par = list(map(float, p[4:]))
            if model in ("PINHOLE",):
                fx, fy, cx, cy = par[:4]
            elif model in ("SIMPLE_PINHOLE",):
                fx = fy = par[0]; cx, cy = par[1:3]
            else:  # po undistorterze powinno byc PINHOLE; inne - przyblizenie bez dystorsji
                if model.startswith("SIMPLE") or model in ("RADIAL", "FOV"):
                    fx = fy = par[0]; cx, cy = par[1:3]
                else:
                    fx, fy, cx, cy = par[:4]
            kamery[cid] = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    obrazy = {}
    with open(os.path.join(katalog, "images.txt")) as f:
        linie = [l for l in f if not l.startswith("#")]
    i = 0
    while i < len(linie):
        p = linie[i].split()
        if len(p) >= 10:
            qw, qx, qy, qz, tx, ty, tz = map(float, p[1:8])
            cid = int(p[8])
            nazwa = " ".join(p[9:])
            R = quat_do_R(qw, qx, qy, qz)
            t = np.array([tx, ty, tz])
            K = kamery[cid]
            obrazy[nazwa] = {"P": K @ np.hstack([R, t[:, None]]), "C": -R.T @ t, "R": R, "t": t}
            i += 2
        else:
            i += 1
    return obrazy


# --------------------------------------------------------------------------- mata ArUco
def wykryj_markery(sciezka, znane=None):
    # IGNORE_ORIENTATION: COLMAP nie obraca zdjec wg EXIF, wiec my tez nie (inaczej piksele sie nie zgadzaja)
    img = cv2.imread(sciezka, cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
    if img is None:
        return {}
    slownik = cv2.aruco.getPredefinedDictionary(M.SLOWNIK)
    par = cv2.aruco.DetectorParameters()
    par.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    det = cv2.aruco.ArucoDetector(slownik, par)
    rogi, ids, _ = det.detectMarkers(img)
    wynik = {}
    if ids is None:
        return wynik
    lista = [int(i) for i in ids.ravel()]
    for r, i in zip(rogi, lista):
        if lista.count(i) > 1:
            continue  # ten sam marker 2x na zdjeciu (np. dwie takie same naklejki) - nie wiadomo ktory jest ktory
        if i in (znane if znane is not None else M.SRODKI):
            wynik[i] = r.reshape(4, 2).astype(np.float64)
    return wynik


def trianguluj(obserwacje):
    """obserwacje: lista (P 3x4, uv). Zwraca punkt 3D i blad reprojekcji (px)."""
    A = []
    for P, (u, v) in obserwacje:
        A.append(u * P[2] - P[0])
        A.append(v * P[2] - P[1])
    _, _, Vt = np.linalg.svd(np.array(A))
    X = Vt[-1]
    X = X[:3] / X[3]
    bledy = []
    for P, uv in obserwacje:
        x = P @ np.append(X, 1)
        if x[2] <= 0:
            bledy.append(1e9)
        else:
            bledy.append(np.linalg.norm(x[:2] / x[2] - uv))
    return X, np.array(bledy)


def umeyama(src, dst):
    """Podobienstwo dst ~ s*R*src + t (bez odbicia)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    xs, xd = src - mu_s, dst - mu_d
    cov = xd.T @ xs / len(src)
    U, D, Vt = np.linalg.svd(cov)
    Sg = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        Sg[2, 2] = -1
    R = U @ Sg @ Vt
    var_s = (xs ** 2).sum() / len(src)
    s = np.trace(np.diag(D) @ Sg) / var_s
    t = mu_d - s * R @ mu_s
    return s, R, t


def _trianguluj_obserwacje(obs):
    """obs: (id, rog) -> [(P, uv)]  ->  (id, rog) -> X (wsp. COLMAP)"""
    wyn = {}
    for klucz, lista in obs.items():
        if len(lista) < 2:
            continue
        X, bl = trianguluj(lista)
        if len(lista) >= 4 and bl.max() > 3.0:
            dobre = [o for o, b in zip(lista, bl) if b < max(3.0, 2.5 * np.median(bl))]
            if len(dobre) >= 2:
                X, bl = trianguluj(dobre)
        if np.median(bl) > 5.0:
            continue
        wyn[klucz] = X
    return wyn


def _dopasuj_odporne(src, dst, klucze):
    """umeyama z odrzucaniem odstajacych punktow."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    for _ in range(3):
        s, R, t = umeyama(src, dst)
        res = np.linalg.norm((s * (R @ src.T)).T + t - dst, axis=1)
        ok = res < max(1.0, 3 * np.median(res))
        if ok.all() or ok.sum() < 4:
            break
        src, dst = src[ok], dst[ok]
        klucze = [k for k, o in zip(klucze, ok) if o]
    s, R, t = umeyama(src, dst)
    res = np.linalg.norm((s * (R @ src.T)).T + t - dst, axis=1)
    return s, R, t, res, klucze


def rozwiaz_kostke(X, bok=None, marker=None):
    """X: (id, rog) -> punkt. Markery kostki moga byc na dowolnej scianie i w dowolnym obrocie.
    Zwraca (src, dst, klucze, przypisanie) albo None."""
    import itertools
    bok = bok or M.KOSTKA_BOK
    marker = marker or M.KOSTKA_MARKER
    sciany = M.narozniki_kostki(bok, marker)
    ids = sorted({k[0] for k in X if all((k[0], r) in X for r in range(4))})
    if not ids:
        return None
    rogi = {i: np.array([X[(i, r)] for r in range(4)]) for i in ids}
    # kilka kostek na zdjeciach? grupujemy markery lezace blisko siebie (jedna kostka) i bierzemy najlepsza grupe
    if len(ids) > 1:
        kraw = np.mean([np.linalg.norm(np.roll(rogi[i], -1, 0) - rogi[i], axis=1).mean() for i in ids])
        sr = {i: rogi[i].mean(0) for i in ids}
        grupy = []
        for i in ids:
            for g in grupy:
                if any(np.linalg.norm(sr[i] - sr[j]) < 2.0 * kraw * bok / marker / 1.5 for j in g):
                    g.append(i)
                    break
            else:
                grupy.append([i])
        if len(grupy) > 1:
            grupy.sort(key=len, reverse=True)
            wyniki = []
            for g in grupy:
                if len(g) < len(grupy[0]):
                    break
                r = rozwiaz_kostke({k: v for k, v in X.items() if k[0] in g}, bok, marker)
                if r is not None:
                    s_, R_, t_, res_, _ = _dopasuj_odporne(r[0], r[1], r[2])
                    wyniki.append((float(np.sqrt((res_ ** 2).mean())), r))
            if wyniki:
                wynik = min(wyniki, key=lambda w: w[0])[1]
                wynik[3]["_kostek"] = len(grupy)
                return wynik

    def opis(p4, rozmiar=None):
        c = p4.mean(0)
        n = np.cross(p4[1] - p4[0], p4[3] - p4[0])      # od TL: w prawo x w dol -> do patrzacego
        n = n / (np.linalg.norm(n) + 1e-12)
        e = rozmiar if rozmiar is not None else np.mean(np.linalg.norm(np.roll(p4, -1, 0) - p4, axis=1))
        return c, n, e
    # zwrot normalnej: dla scian kostki wzor liczymy tak samo, wiec znak jest spojny
    najl = None
    for perm in itertools.permutations(range(5), len(ids)):
        src, dst = [], []
        for i, f in zip(ids, perm):
            c, n, e = opis(rogi[i])
            cd, nd, ed = opis(sciany[f], marker)
            src += [c, c + n * e]
            dst += [cd, cd + nd * ed]
        if len(src) < 3:
            continue
        s, R, t = umeyama(np.array(src), np.array(dst))
        res = np.linalg.norm((s * (R @ np.array(src).T)).T + t - np.array(dst), axis=1)
        wynik = float(np.sqrt((res ** 2).mean()))
        if najl is None or wynik < najl[0]:
            najl = (wynik, perm, s, R, t)
    if najl is None and len(ids) == 1:
        # jeden marker: polozenie z jego 4 naroznikow (sciana nieznana - zakladamy gore kostki)
        i = ids[0]
        for f in range(5):
            for r in range(4):
                cel = np.roll(sciany[f], -r, 0)
                s, R, t = umeyama(rogi[i], cel)
                res = np.linalg.norm((s * (R @ rogi[i].T)).T + t - cel, axis=1)
                wynik = float(np.sqrt((res ** 2).mean()))
                if najl is None or wynik < najl[0] - 1e-6:
                    najl = (wynik, (f,), s, R, t)
    if najl is None:
        return None
    _, perm, s, R, t = najl
    src, dst, klucze, przyp = [], [], [], {}
    for i, f in zip(ids, perm):
        p = (s * (R @ rogi[i].T)).T + t
        best = min(range(4), key=lambda r: np.linalg.norm(p - np.roll(sciany[f], -r, 0), axis=1).sum())
        cel = np.roll(sciany[f], -best, 0)
        for k in range(4):
            src.append(rogi[i][k]); dst.append(cel[k]); klucze.append((i, k))
        przyp[i] = (f, best)
    return src, dst, klucze, przyp


def dopasuj_mate(model_dir, obrazy_dir, log, uklad="mata", bok_kostki=None):
    """Zwraca (s, R, t, raport) przeksztalcajace wspolrzedne COLMAP -> mm ukladu markerow, albo None."""
    nazwy = {"mata": "Mata", "naklejka": "Naklejka", "mala": "Mala naklejka", "kostka": "Kostka"}
    nazwa_ukl = nazwy.get(uklad, uklad)
    znane = M.ID_KOSTKI if uklad == "kostka" else set(M.UKLADY[uklad])
    obrazy = wczytaj_model_txt(model_dir)
    obs = {}
    ile_zdjec = 0
    for nazwa, dane in obrazy.items():
        mk = wykryj_markery(os.path.join(obrazy_dir, nazwa), znane)
        if mk:
            ile_zdjec += 1
        for mid, rogi in mk.items():
            for k in range(4):
                obs.setdefault((mid, k), []).append((dane["P"], rogi[k]))
    if ile_zdjec == 0:
        log(f"{nazwa_ukl}: nie widac na zdjeciach")
        return None
    log(f"{nazwa_ukl}: markery widoczne na {ile_zdjec} z {len(obrazy)} zdjec")
    X = _trianguluj_obserwacje(obs)
    if uklad == "kostka":
        r = rozwiaz_kostke(X, bok_kostki)
        if r is None:
            log("Kostka: nie udalo sie odtworzyc polozenia markerow")
            return None
        src, dst, klucze, przyp = r
        n_kostek = przyp.pop("_kostek", 1)
        if n_kostek > 1:
            log(f"Uwaga: na zdjeciach jest {n_kostek} kostek - uzywam tej, ktora najlepiej widac. Wystarczy jedna.")
        sc = ["gora", "+X", "-X", "+Y", "-Y"]
        log("Kostka: " + ", ".join(f"id {i} -> sciana {sc[f]} (obrot {90 * o} st.)" for i, (f, o) in przyp.items()))
    else:
        klucze = [k for k in X]
        src = [X[k] for k in klucze]
        dst = [M.narozniki(uklad, k[0])[k[1]] for k in klucze]
    markery = sorted({k[0] for k in klucze})
    if len(src) < 4:
        log(f"{nazwa_ukl}: za malo markerow - model bez skali (jednostki umowne)")
        return None
    s, R, t, res, klucze = _dopasuj_odporne(src, dst, klucze)
    markery = sorted({k[0] for k in klucze})
    raport = {"uklad": uklad, "markery": markery, "punkty": int(len(res)),
              "blad_sredni_mm": float(np.sqrt((res ** 2).mean())), "skala": float(s)}
    # srodki WSZYSTKICH widocznych markerow (takze innych kostek/naklejek) w mm - do wyciecia z wyniku
    inne = {}
    for (mid, k), Xp in X.items():
        inne.setdefault(mid, []).append(Xp)
    raport["_srodki_markerow"] = [((s * (R @ np.mean(v, 0))) + t).tolist() for v in inne.values() if len(v) >= 2]
    log(f"{nazwa_ukl}: markery {markery}, {len(res)} naroznikow, blad dopasowania {raport['blad_sredni_mm']:.2f} mm")
    if len(markery) < 2:
        log("Uwaga: widoczny tylko 1 marker - skala moze byc mniej dokladna")
    C = np.array([d["C"] for d in obrazy.values()])
    zc = (s * (R @ C.T)).T[:, 2] + t[2]
    if np.median(zc) < 0:
        log("Uwaga: kamery wyszly pod plaszczyzna markerow - sprawdz wydruk")
    return s, R, t, raport


# --------------------------------------------------------------------------- czyszczenie
def punkt_celu(C, osie):
    """Punkt najblizszy wszystkim osiom aparatu (na co patrzyl telefon)."""
    A = np.zeros((3, 3)); b = np.zeros(3)
    for c, d in zip(C, osie):
        d = d / np.linalg.norm(d)
        Pm = np.eye(3) - np.outer(d, d)
        A += Pm; b += Pm @ c
    return np.linalg.lstsq(A, b, rcond=None)[0]


def plaszczyzna_ransac(P, iteracje=400, prog=None, rng=None):
    rng = rng or np.random.default_rng(0)
    if prog is None:
        prog = 0.004 * np.linalg.norm(P.max(0) - P.min(0))
    probka = P if len(P) < 60000 else P[rng.choice(len(P), 60000, replace=False)]
    najl, n_najl, d_najl = -1, None, None
    for _ in range(iteracje):
        a, b, c = probka[rng.choice(len(probka), 3, replace=False)]
        n = np.cross(b - a, c - a)
        dl = np.linalg.norm(n)
        if dl < 1e-12:
            continue
        n /= dl
        d = -n @ a
        ile = int((np.abs(probka @ n + d) < prog).sum())
        if ile > najl:
            najl, n_najl, d_najl = ile, n, d
    if n_najl is not None:  # dopasowanie najmniejszych kwadratow do punktow plaszczyzny
        for _ in range(2):
            inl = probka[np.abs(probka @ n_najl + d_najl) < prog]
            if len(inl) < 3:
                break
            c = inl.mean(0)
            n_nowy = np.linalg.svd(inl - c, full_matrices=False)[2][-1]
            if n_nowy @ n_najl < 0:
                n_nowy = -n_nowy
            n_najl, d_najl = n_nowy, -n_nowy @ c
            prog *= 0.6
    return n_najl, d_najl, najl / len(probka)


# --------------------------------------------------------------------------- caly potok
ETAPY = [
    ("przygotowanie", 3), ("cechy", 10), ("dopasowanie", 15), ("rekonstrukcja", 15),
    ("korekcja", 4), ("chmura", 30), ("siatka", 15), ("skala", 4), ("czyszczenie", 4),
]


def uruchom(zadanie_dir, ustawienia, postep, anuluj=lambda: False, konfig=None):
    """postep(etap, procent, komunikat). Zwraca slownik z raportem."""
    narz = znajdz_narzedzia(konfig)
    run = Uruchamiacz(os.path.join(zadanie_dir, "log.txt"), anuluj)
    log = run.log
    if not narz["colmap"]:
        raise BladPotoku("Nie znaleziono COLMAP. Rozpakuj go do folderu pc/narzedzia (instrukcja w README).")
    colmap = narz["colmap"]
    gpu = 1 if narz["cuda"] else 0
    log(f"COLMAP: {colmap} ({narz['colmap_wersja']}), CUDA: {narz['cuda']}, OpenMVS: {narz['openmvs']}")

    suma = sum(w for _, w in ETAPY)
    zrobione = {"v": 0}

    def etap(nazwa, kom=""):
        przed = 0
        for n, w in ETAPY:
            if n == nazwa:
                break
            przed += w
        postep(nazwa, int(100 * przed / suma), kom)

    jakosc = ustawienia.get("jakosc", "srednia")
    img = os.path.join(zadanie_dir, "zdjecia")
    db = os.path.join(zadanie_dir, "baza.db")
    sparse = os.path.join(zadanie_dir, "sparse")
    dense = os.path.join(zadanie_dir, "dense")
    for p in (db,):
        if os.path.exists(p):
            os.remove(p)
    for p in (sparse, dense):
        shutil.rmtree(p, ignore_errors=True)
    os.makedirs(sparse)

    # 1. przygotowanie
    etap("przygotowanie", "Sprawdzam ostrosc zdjec")
    for f in list(os.listdir(img)):
        if f.lower().endswith((".mp4", ".mov", ".avi", ".mkv", ".webm")):
            klatki_z_filmu(os.path.join(img, f), img, ustawienia.get("klatki_na_s", 3.0), log)
            shutil.move(os.path.join(img, f), os.path.join(zadanie_dir, f))
    pliki, odrz = odrzuc_rozmazane(img, log)
    if len(pliki) < 10:
        raise BladPotoku(f"Za malo zdjec ({len(pliki)}). Zrob co najmniej 25-30 zdjec dookola przedmiotu.")
    max_px = {"szybka": 1600, "srednia": 2400, "wysoka": 3200}.get(jakosc, 2400)

    # 2. cechy
    etap("cechy", f"Szukam punktow charakterystycznych na {len(pliki)} zdjeciach")
    cmd = [colmap, "feature_extractor", "--database_path", db, "--image_path", img,
           "--ImageReader.single_camera", "1", "--ImageReader.camera_model", "OPENCV"]
    cmd += run.opcja(colmap, "feature_extractor", ["SiftExtraction.use_gpu", "FeatureExtraction.use_gpu"], gpu)
    cmd += run.opcja(colmap, "feature_extractor", ["SiftExtraction.max_image_size", "FeatureExtraction.max_image_size"], max_px)
    for nazwa_opcji in ("FeatureExtraction.max_num_features", "SiftExtraction.max_num_features"):
        cmd += run.opcja(colmap, "feature_extractor", [nazwa_opcji], 8192)
    run(cmd)

    # 3. dopasowanie
    etap("dopasowanie", "Lacze zdjecia w pary")
    if len(pliki) <= 160:
        cmd = [colmap, "exhaustive_matcher", "--database_path", db]
        kom = "exhaustive_matcher"
    else:
        cmd = [colmap, "sequential_matcher", "--database_path", db]
        cmd += run.opcja(colmap, "sequential_matcher", ["SequentialMatching.overlap"], 25)
        kom = "sequential_matcher"
    cmd += run.opcja(colmap, kom, ["SiftMatching.use_gpu", "FeatureMatching.use_gpu"], gpu)
    if gpu:
        cmd += run.opcja(colmap, kom, ["SiftMatching.guided_matching", "FeatureMatching.guided_matching"], 1)
    kod, _ = run(cmd, dopuszczalny_blad=True)
    if kod != 0:
        # COLMAP na procesorze potrafi sie wysypac przy wielu watkach - druga proba ostrozniej
        log("Dopasowanie nie powiodlo sie - probuje jeszcze raz z mniejsza liczba watkow")
        cmd2 = cmd + run.opcja(colmap, kom, ["FeatureMatching.num_threads", "SiftMatching.num_threads"], 4)
        cmd2 += run.opcja(colmap, kom, ["FeatureMatching.max_num_matches", "SiftMatching.max_num_matches"], 16384)
        run(cmd2)

    # 4. rekonstrukcja (pozycje aparatu)
    etap("rekonstrukcja", "Odtwarzam polozenie telefonu przy kazdym zdjeciu")
    kod = 1
    if "global_mapper" in run.opcje_colmap(colmap, "global_mapper") and "Unknown command" not in run.opcje_colmap(colmap, "global_mapper"):
        kod, _ = run([colmap, "global_mapper", "--database_path", db, "--image_path", img, "--output_path", sparse],
                     dopuszczalny_blad=True)
    modele = [d for d in glob.glob(os.path.join(sparse, "*")) if os.path.isdir(d)]
    if kod != 0 or not modele:
        if kod == 0:
            log("global_mapper nic nie zwrocil - uzywam zwyklego mappera")
        shutil.rmtree(sparse, ignore_errors=True)
        os.makedirs(sparse)
        run([colmap, "mapper", "--database_path", db, "--image_path", img, "--output_path", sparse])
    modele = [d for d in glob.glob(os.path.join(sparse, "*")) if os.path.isdir(d)]
    if not modele:
        raise BladPotoku("Nie udalo sie polaczyc zdjec. Rob wiecej zdjec z mniejszym obrotem miedzy nimi, "
                         "przy dobrym swietle; gladkie/blyszczace przedmioty pokryj sprayem matujacym lub talkiem.")

    def ile_obrazow(d):
        p = os.path.join(d, "images.bin")
        return os.path.getsize(p) if os.path.exists(p) else 0
    model = max(modele, key=ile_obrazow)

    # 5. korekcja dystorsji
    etap("korekcja", "Prostuje zdjecia (dystorsja obiektywu)")
    run([colmap, "image_undistorter", "--image_path", img, "--input_path", model,
         "--output_path", dense, "--output_type", "COLMAP", "--max_image_size", max_px])
    sp_dense = os.path.join(dense, "sparse")
    run([colmap, "model_converter", "--input_path", sp_dense, "--output_path", sp_dense, "--output_type", "TXT"])
    n_zarej = len(wczytaj_model_txt(sp_dense))
    log(f"Zarejestrowano {n_zarej} z {len(pliki)} zdjec")
    if n_zarej < 0.5 * len(pliki):
        log("Uwaga: mniej niz polowa zdjec zostala uzyta - model moze byc niepelny")

    # 6-7. gesta chmura + siatka
    siatka_ply = None
    if narz["openmvs"]:
        mvs = lambda n: os.path.join(narz["openmvs"], n + EXE)
        etap("chmura", "Licze gesta chmure punktow (OpenMVS) - to najdluzszy etap")
        run([mvs("InterfaceCOLMAP"), "-i", ".", "-o", "scene.mvs", "--image-folder", "images"], cwd=dense)
        poziom = {"szybka": 2, "srednia": 1, "wysoka": 0}.get(jakosc, 1)
        run([mvs("DensifyPointCloud"), "scene.mvs", "--resolution-level", poziom, "-w", "."], cwd=dense)
        etap("siatka", "Buduje siatke trojkatow")
        # rozne wersje OpenMVS roznie nazywaja pliki - probujemy kolejno
        wej = "scene_dense.mvs" if os.path.exists(os.path.join(dense, "scene_dense.mvs")) else "scene.mvs"
        proby = [[wej, "-p", "scene_dense.ply"], [wej]] if os.path.exists(os.path.join(dense, "scene_dense.ply")) else [[wej]]
        for i, argi in enumerate(proby):
            kod, _ = run([mvs("ReconstructMesh")] + argi + ["-w", "."], cwd=dense,
                         dopuszczalny_blad=i < len(proby) - 1)
            if kod == 0:
                break
        kand = [p for p in glob.glob(os.path.join(dense, "*mesh*.ply"))]
        if not kand:
            raise BladPotoku("OpenMVS nie utworzyl siatki (brak pliku *mesh*.ply)")
        siatka_ply = max(kand, key=os.path.getmtime)
    elif narz["cuda"]:
        etap("chmura", "Licze mapy glebi (COLMAP + CUDA) - to najdluzszy etap")
        run([colmap, "patch_match_stereo", "--workspace_path", dense, "--workspace_format", "COLMAP",
             "--PatchMatchStereo.geom_consistency", "true"])
        fused = os.path.join(dense, "fused.ply")
        run([colmap, "stereo_fusion", "--workspace_path", dense, "--workspace_format", "COLMAP",
             "--input_type", "geometric", "--output_path", fused])
        etap("siatka", "Buduje siatke trojkatow (Poisson)")
        siatka_ply = os.path.join(dense, "meshed-poisson.ply")
        run([colmap, "poisson_mesher", "--input_path", fused, "--output_path", siatka_ply])
    else:
        raise BladPotoku("Brak OpenMVS, a COLMAP jest bez CUDA - nie ma czym policzyc gestej siatki. "
                         "Rozpakuj OpenMVS do folderu pc/narzedzia (instrukcja w README).")

    # 8. skala (mata albo naklejka z markerami)
    tryb = ustawienia.get("tryb") or ("mata" if ustawienia.get("mata", True) else "miejsce")
    etap("skala", "Szukam markerow i ustawiam skale w mm")
    V, F = S.wczytaj_ply(siatka_ply)
    log(f"Surowa siatka: {len(V)} wierzcholkow, {len(F)} trojkatow; tryb: {tryb}")
    raport = {"zdjecia": len(pliki), "rozmazane_odrzucone": len(odrz), "zarejestrowane": n_zarej,
              "tryb": tryb, "mata": None, "jednostki": "umowne"}
    obrazy = wczytaj_model_txt(sp_dense)
    C = np.array([d["C"] for d in obrazy.values()])
    osie = np.array([d["R"][2] for d in obrazy.values()])      # kierunek patrzenia aparatu
    if tryb == "mata":
        dop = dopasuj_mate(sp_dense, os.path.join(dense, "images"), log, "mata")
    else:
        dop = None
        for ukl in ("kostka", "mala", "naklejka"):
            dop = dopasuj_mate(sp_dense, os.path.join(dense, "images"), log, ukl,
                               bok_kostki=float(ustawienia.get("kostka_bok_mm", M.KOSTKA_BOK)))
            if dop is not None:
                break
        if dop is None:  # moze jednak lezal na macie
            dop2 = dopasuj_mate(sp_dense, os.path.join(dense, "images"), log, "mata")
            if dop2 is not None:
                dop, tryb = dop2, "mata"
                raport["tryb"] = "mata"
    if dop:
        s, R, t, rap_m = dop
        raport["mata"] = rap_m
        raport["jednostki"] = "mm"
        V = (s * (R @ V.T)).T + t
        C = (s * (R @ C.T)).T + t
        osie = (R @ osie.T).T

    # 9. czyszczenie
    if tryb == "mata" and dop:
        etap("czyszczenie", "Usuwam mate i tlo, zostawiam przedmiot")
        z_ciecie = float(ustawienia.get("odciecie_mm", 1.0))
        zasieg = float(ustawienia.get("zasieg_mm", 250.0))
        maska = (V[:, 2] > z_ciecie) & (np.abs(V[:, 0]) < zasieg) & (np.abs(V[:, 1]) < zasieg) & (V[:, 2] < 2 * zasieg)
        V, F = S.przytnij(V, F, maska)
        if len(F) == 0:
            raise BladPotoku("Po wycieciu maty nic nie zostalo - czy przedmiot lezal na macie?")
        V, F = S.najwieksza_czesc(V, F, min_udzial=0.25)
        V, F, ile = S.zalep_dziury(V, F, 60.0, zamknij_spod_z=z_ciecie + 3.0)
        if ile:
            log(f"Zalepiono dziury: {ile} (wlacznie ze spodem przedmiotu)")
        # Z=0 to powierzchnia maty; dolny ~1 mm jest wyciety razem z mata.
        V -= np.array([(V[:, 0].max() + V[:, 0].min()) / 2, (V[:, 1].max() + V[:, 1].min()) / 2, 0])
    elif tryb == "mata":
        etap("czyszczenie", "Usuwam stol, zostawiam przedmiot")
        n, d, udzial = plaszczyzna_ransac(V)
        if n is not None and udzial > 0.15:
            if np.median(C @ n + d) < 0:
                n, d = -n, -d
            odl = V @ n + d
            szer = 0.004 * np.linalg.norm(V.max(0) - V.min(0))
            inl = odl[np.abs(odl) < szer]
            prog = 3.0 * inl.std() if len(inl) > 100 else szer
            V, F = S.przytnij(V, F, odl > prog)
            log(f"Usunieto plaszczyzne stolu ({udzial*100:.0f}% punktow)")
            z = n
            x = np.cross([0, 1, 0], z) if abs(z[1]) < 0.9 else np.cross([1, 0, 0], z)
            x /= np.linalg.norm(x); y = np.cross(z, x)
            V = (np.stack([x, y, z]) @ V.T).T
            V[:, 2] += d
        V, F = S.najwieksza_czesc(V, F, min_udzial=0.05)
        V -= np.array([V[:, 0].mean(), V[:, 1].mean(), 0])
        log("Bez markerow: model ma jednostki umowne - przeskaluj w Fusion wg jednego zmierzonego wymiaru")
    else:
        # tryb "miejsce": czesc zostaje na swoim miejscu (np. w aucie) - nic nie wycinamy jako stol,
        # zostawiamy wszystko w kuli wokol punktu, na ktory patrzyl aparat.
        etap("czyszczenie", "Zostawiam skanowane miejsce i otoczenie, usuwam dalekie tlo")
        p = punkt_celu(C, osie)
        if dop:
            zasieg = float(ustawienia.get("zasieg_mm", 150.0))
        else:
            zasieg = 0.6 * float(np.median(np.linalg.norm(C - p, axis=1)))
        V, F = S.przytnij(V, F, np.linalg.norm(V - p, axis=1) < zasieg)
        if len(F) == 0:
            raise BladPotoku("Po przycieciu nic nie zostalo - celuj aparatem caly czas w skanowana czesc.")
        V, F = S.najwieksza_czesc(V, F, min_udzial=0.02)
        if dop:
            ukl = dop[3]["uklad"]
            pol, wys_wyc = M.WYCIECIE.get(ukl, (M.NAKLEJKA_BOK / 2 + 4.0, 4.0))
            log(f"Srodek skanu: {p.round(1).tolist()} mm od markerow, promien {zasieg:.0f} mm. Poczatek ukladu (0,0,0) = "
                + ("srodek spodu kostki" if ukl == "kostka" else "srodek naklejki") + ", Z prostopadle do powierzchni.")
            srodki_mk = np.array(dop[3].pop("_srodki_markerow", []) or np.zeros((0, 3)))

            def w_markerach(W):
                m = (np.abs(W[:, 0]) < pol) & (np.abs(W[:, 1]) < pol) & (W[:, 2] < wys_wyc)
                for c in srodki_mk:  # inne kostki/naklejki postawione obok
                    if ukl == "kostka" or c[2] > 5.0:
                        m |= (np.hypot(W[:, 0] - c[0], W[:, 1] - c[1]) < M.KOSTKA_BOK * 0.9) & (W[:, 2] < M.KOSTKA_BOK + 3.0)
                return m
            # wersja z otoczeniem zostaje osobno, glowny wynik = to, co wystaje ponad powierzchnie naklejki
            # dokladna plaszczyzna powierzchni wokol naklejki (papier bywa lekko wygiety)
            pl = S.plaszczyzna_podloza(V, (np.abs(V[:, 2]) < 4.0) & ~w_markerach(V))
            sigma = 0.3
            if pl is not None and abs(pl[0][2]) > 0.98 and abs(pl[1]) < 4.0:
                V, _ = S.obroc_na_plaszczyzne(V, pl[0], pl[1])
                sigma = pl[2]
                log(f"Poziomowanie: korekta {np.degrees(np.arccos(min(1.0, abs(pl[0][2])))):.2f} st., "
                    f"{pl[1]:+.2f} mm, szum powierzchni {sigma:.2f} mm")
            S.zapisz_stl(os.path.join(zadanie_dir, "wynik_otoczenie.stl"), V, F)
            z_ciecie = float(ustawienia.get("odciecie_mm", max(0.6, 3.0 * sigma)))
            Vb, Fb = S.przytnij(V, F, (V[:, 2] > z_ciecie) & ~w_markerach(V))
            if len(Fb) > 500:
                Vb, Fb = S.najwieksza_czesc(Vb, Fb, min_udzial=0.25)
                Vb, Fb, ile = S.zalep_dziury(Vb, Fb, 60.0, zamknij_spod_z=z_ciecie + 3.0)
                if ile:
                    log(f"Zalepiono dziury: {ile} (wlacznie ze spodem przedmiotu)")
                V, F = Vb, Fb
                raport["otoczenie"] = True
                log(f"Bez tla: zostawiono to, co wystaje ponad {z_ciecie:.1f} mm nad powierzchnie, na ktorej leza markery "
                    "(pelny skan z otoczeniem: wynik_otoczenie.stl)")
            else:
                log("Nic nie wystaje ponad powierzchnie naklejki - wynik zawiera otoczenie")
        else:
            V -= p
            log("Bez naklejki: model ma jednostki umowne - przeskaluj w Fusion wg jednego zmierzonego wymiaru")

    cel = int(ustawienia.get("max_trojkatow", 300000))
    V, F, upr = S.uprosc(V, F, cel)
    r_wyg = float(ustawienia.get("wygladzanie_mm", 1.5 if raport["jednostki"] == "mm" else 0.0))
    if r_wyg > 0 and len(V) < 400000:
        V = S.wygladz_mm(V, F, r_wyg)
        log(f"Wygladzono powierzchnie (promien {r_wyg} mm)")
    if upr:
        log(f"Uproszczono siatke do {len(F)} trojkatow")
    wym = (V.max(0) - V.min(0)).tolist()
    raport.update({"trojkaty": int(len(F)), "wymiary": [round(w, 2) for w in wym]})
    S.zapisz_stl(os.path.join(zadanie_dir, "wynik.stl"), V, F)
    S.zapisz_ply(os.path.join(zadanie_dir, "wynik.ply"), V, F)
    jedn = raport["jednostki"]
    log(f"GOTOWE: {len(F)} trojkatow, wymiary {wym[0]:.1f} x {wym[1]:.1f} x {wym[2]:.1f} {jedn}")
    with open(os.path.join(zadanie_dir, "raport.json"), "w", encoding="utf-8") as f:
        json.dump(raport, f, ensure_ascii=False, indent=2)
    postep("gotowe", 100, "Model gotowy")
    return raport
