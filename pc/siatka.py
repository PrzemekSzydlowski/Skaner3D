"""Wczytywanie/zapis siatek (PLY, STL) i czyszczenie - tylko numpy + scipy."""
import struct

import numpy as np

_TYPY = {
    "char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1",
    "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
    "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
    "float": "f4", "float32": "f4", "double": "f8", "float64": "f8",
}


def wczytaj_ply(sciezka):
    """Zwraca (wierzcholki Nx3 float64, trojkaty Mx3 int64)."""
    with open(sciezka, "rb") as f:
        dane = f.read()
    koniec = dane.index(b"end_header") + len(b"end_header")
    while dane[koniec:koniec + 1] in (b"\r", b"\n"):
        koniec += 1
    naglowek = dane[:koniec].decode("ascii", "replace").splitlines()
    fmt = None
    elementy = []  # [nazwa, liczba, [wlasciwosci]]
    for l in naglowek:
        p = l.split()
        if not p:
            continue
        if p[0] == "format":
            fmt = p[1]
        elif p[0] == "element":
            elementy.append([p[1], int(p[2]), []])
        elif p[0] == "property":
            if p[1] == "list":
                elementy[-1][2].append(("list", p[2], p[3], p[4]))
            else:
                elementy[-1][2].append((p[1], p[2]))
    ciało = dane[koniec:]
    if fmt == "ascii":
        return _ply_ascii(ciało.decode("ascii").split(), elementy)
    end = "<" if fmt == "binary_little_endian" else ">"
    poz = 0
    V = F = None
    for nazwa, n, props in elementy:
        if all(pr[0] != "list" for pr in props):
            dt = np.dtype([(pr[1], end + _TYPY[pr[0]]) for pr in props])
            arr = np.frombuffer(ciało, dt, n, poz)
            poz += dt.itemsize * n
            if nazwa == "vertex":
                V = np.stack([arr["x"], arr["y"], arr["z"]], 1).astype(np.float64)
            continue
        # element z lista (face) - zakladamy trojkaty, sprawdzamy
        pola = []
        for pr in props:
            if pr[0] == "list":
                pola.append((pr[3] + "_n", end + _TYPY[pr[1]]))
                pola.append((pr[3], end + _TYPY[pr[2]], (3,)))
            else:
                pola.append((pr[1], end + _TYPY[pr[0]]))
        dt = np.dtype(pola)
        arr = None
        if poz + dt.itemsize * n <= len(ciało):
            arr = np.frombuffer(ciało, dt, n, poz)
            lista = [pr for pr in props if pr[0] == "list"]
            if not all((arr[pr[3] + "_n"] == 3).all() for pr in lista):
                arr = None
        if arr is not None:
            poz += dt.itemsize * n
            if nazwa == "face":
                klucz = next(pr[3] for pr in props if pr[0] == "list")
                F = arr[klucz].astype(np.int64)
        else:
            F, poz = _lista_wolno(ciało, poz, n, props, end, nazwa)
    if V is None or F is None:
        raise ValueError("PLY bez wierzcholkow lub scian")
    return V, F


def _lista_wolno(buf, poz, n, props, end, nazwa):
    trojkaty = []
    for _ in range(n):
        twarz = None
        for pr in props:
            if pr[0] == "list":
                tn = np.dtype(end + _TYPY[pr[1]])
                k = int(np.frombuffer(buf, tn, 1, poz)[0]); poz += tn.itemsize
                ti = np.dtype(end + _TYPY[pr[2]])
                idx = np.frombuffer(buf, ti, k, poz); poz += ti.itemsize * k
                if twarz is None:
                    twarz = idx
            else:
                poz += np.dtype(_TYPY[pr[0]]).itemsize
        for j in range(1, len(twarz) - 1):  # triangulacja wielokatow
            trojkaty.append((twarz[0], twarz[j], twarz[j + 1]))
    return (np.array(trojkaty, np.int64).reshape(-1, 3) if nazwa == "face" else None), poz


def _ply_ascii(tokeny, elementy):
    i = 0
    V = F = None
    for nazwa, n, props in elementy:
        if nazwa == "vertex":
            k = len(props)
            arr = np.array(tokeny[i:i + n * k], float).reshape(n, k)
            i += n * k
            nm = [pr[1] for pr in props]
            V = arr[:, [nm.index("x"), nm.index("y"), nm.index("z")]]
        elif nazwa == "face":
            tr = []
            for _ in range(n):
                k = int(tokeny[i]); idx = list(map(int, tokeny[i + 1:i + 1 + k])); i += 1 + k
                for j in range(1, k - 1):
                    tr.append((idx[0], idx[j], idx[j + 1]))
            F = np.array(tr, np.int64)
        else:
            i += n * len(props)
    return V, F


def zapisz_stl(sciezka, V, F, nazwa=b"Skaner3D"):
    t = V[F].astype(np.float32)
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    dl = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.where(dl > 0, nrm / np.maximum(dl, 1e-20), 0).astype(np.float32)
    rek = np.zeros(len(F), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rek["n"] = nrm
    rek["v"] = t
    with open(sciezka, "wb") as f:
        f.write(nazwa.ljust(80, b" ")[:80])
        f.write(struct.pack("<I", len(F)))
        f.write(rek.tobytes())


def zapisz_ply(sciezka, V, F):
    with open(sciezka, "wb") as f:
        f.write((f"ply\nformat binary_little_endian 1.0\nelement vertex {len(V)}\n"
                 "property float x\nproperty float y\nproperty float z\n"
                 f"element face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        f.write(V.astype("<f4").tobytes())
        rek = np.zeros(len(F), np.dtype([("n", "u1"), ("i", "<i4", 3)]))
        rek["n"] = 3
        rek["i"] = F
        f.write(rek.tobytes())


def usun_nieuzywane(V, F):
    uzyte, nowe = np.unique(F, return_inverse=True)
    return V[uzyte], nowe.reshape(-1, 3)


def najwieksza_czesc(V, F, min_udzial=0.0):
    """Zostawia najwieksza spojna czesc siatki (oraz czesci >= min_udzial jej rozmiaru)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if len(F) == 0:
        return V, F
    r = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
    c = np.concatenate([F[:, 1], F[:, 2], F[:, 0]])
    g = coo_matrix((np.ones(len(r), np.int8), (r, c)), shape=(len(V), len(V)))
    n, etyk = connected_components(g, directed=False)
    et_tr = etyk[F[:, 0]]
    licz = np.bincount(et_tr, minlength=n)
    prog = licz.max() * max(min_udzial, 1e-9) if min_udzial > 0 else licz.max()
    zostaw = licz >= prog
    return usun_nieuzywane(V, F[zostaw[et_tr]])


def przytnij(V, F, maska_wierzcholkow):
    """Zostawia trojkaty, ktorych wszystkie wierzcholki spelniaja maske."""
    ok = maska_wierzcholkow[F].all(axis=1)
    return usun_nieuzywane(V, F[ok])


def uprosc(V, F, cel_trojkatow):
    """Opcjonalne upraszczanie (pip install fast-simplification)."""
    if len(F) <= cel_trojkatow:
        return V, F, False
    try:
        import fast_simplification
    except ImportError:
        return V, F, False
    red = 1.0 - cel_trojkatow / len(F)
    V2, F2 = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32), red)
    return V2.astype(np.float64), F2.astype(np.int64), True


def wygladz_taubin(V, F, iteracje=10, lam=0.5, mu=-0.53):
    """Wygladzanie Taubina: usuwa chropowatosc, prawie nie zmniejsza przedmiotu."""
    from scipy.sparse import coo_matrix, diags
    if len(F) == 0 or iteracje <= 0:
        return V
    n = len(V)
    r = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    c = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    A = coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    st = np.asarray(A.sum(1)).ravel()
    st[st == 0] = 1
    W = diags(1.0 / st) @ A
    # wierzcholki brzegowe (krawedzie otwartej siatki) zostaja na miejscu
    kr = np.sort(np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).reshape(-1, 2), axis=1)
    u, ile = np.unique(kr, axis=0, return_counts=True)
    brzeg = np.zeros(n, bool)
    brzeg[u[ile == 1].ravel()] = True
    V = V.copy()
    for _ in range(iteracje):
        for wsp in (lam, mu):
            d = W @ V - V
            d[brzeg] = 0
            V = V + wsp * d
    return V


def plaszczyzna_podloza(V, maska, prog=3.0, iteracje=300, rng=None):
    """RANSAC + najmniejsze kwadraty na wierzcholkach z maski. Zwraca (n, d, sigma) z n.v + d = 0."""
    rng = rng or np.random.default_rng(0)
    P = V[maska]
    if len(P) < 100:
        return None
    if len(P) > 80000:
        P = P[rng.choice(len(P), 80000, replace=False)]
    najl, nb, db = -1, None, None
    for _ in range(iteracje):
        a, b, c = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(b - a, c - a)
        dl = np.linalg.norm(n)
        if dl < 1e-9:
            continue
        n /= dl
        if n[2] < 0:
            n = -n
        d = -n @ a
        ile = int((np.abs(P @ n + d) < prog).sum())
        if ile > najl:
            najl, nb, db = ile, n, d
    for p in (prog, prog * 0.5, prog * 0.3):
        inl = P[np.abs(P @ nb + db) < p]
        c = inl.mean(0)
        nb = np.linalg.svd(inl - c, full_matrices=False)[2][-1]
        if nb[2] < 0:
            nb = -nb
        db = -nb @ c
    odl = P @ nb + db
    sigma = float(np.std(odl[np.abs(odl) < prog * 0.3]))
    return nb, db, sigma


def obroc_na_plaszczyzne(V, n, d):
    """Przeksztalca tak, by plaszczyzna n.v+d=0 stala sie Z=0 (z zachowaniem X/Y mozliwie bez zmian)."""
    z = n / np.linalg.norm(n)
    x = np.array([1.0, 0, 0]) - z[0] * z
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    V2 = (R @ V.T).T
    V2[:, 2] += d
    return V2, R


def normalne_wierzcholkow(V, F):
    t = V[F]
    fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, F[:, k], fn)
    return vn / (np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12)


def wygladz_mm(V, F, promien=1.5, przejscia=2):
    """Wygladzanie w promieniu (mm) wzdluz normalnych: usuwa chropowatosc skanu,
    nie zaokragla obrysu i nie miesza gory z bokiem przedmiotu."""
    from scipy.spatial import cKDTree
    if len(F) == 0 or promien <= 0:
        return V
    for _ in range(przejscia):
        vn = normalne_wierzcholkow(V, F)
        drzewo = cKDTree(V)
        sasiedzi = drzewo.query_ball_point(V, promien)
        nowe = V.copy()
        sig = promien / 2.0
        for i, s in enumerate(sasiedzi):
            if len(s) < 4:
                continue
            s = np.asarray(s)
            d = V[s] - V[i]
            w = np.exp(-(np.einsum("ij,ij->i", d, d)) / (sig * sig)) * np.clip(vn[s] @ vn[i], 0, 1) ** 2
            sw = w.sum()
            if sw > 0:
                nowe[i] = V[i] + ((w * (d @ vn[i])).sum() / sw) * vn[i]
        V = nowe
    return V


def petle_brzegowe(F):
    """Zamkniete petle krawedzi brzegowych (dziury). Zwraca liste list indeksow (w kierunku polkrawedzi)."""
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    klucze = set(map(tuple, he.tolist()))
    brzeg = [(a, b) for a, b in he.tolist() if (b, a) not in klucze]
    nast = {}
    for a, b in brzeg:
        nast.setdefault(a, []).append(b)
    uzyte = set()
    petle = []
    for a, b in brzeg:
        if (a, b) in uzyte:
            continue
        petla = [a]
        uzyte.add((a, b))
        cur = b
        for _ in range(200000):
            if cur == a:
                break
            petla.append(cur)
            kand = [x for x in nast.get(cur, []) if (cur, x) not in uzyte]
            if not kand:
                petla = None
                break
            uzyte.add((cur, kand[0]))
            cur = kand[0]
        if petla and len(petla) >= 3 and cur == a:
            petle.append(petla)
    return petle


def zalep_dziury(V, F, max_obwod=60.0, zamknij_spod_z=None):
    """Zalepia dziury o obwodzie < max_obwod (mm). Jesli zamknij_spod_z podane - zamyka tez
    najwieksza petle lezaca nisko (spod przedmiotu stojacego na powierzchni). Zwraca (V, F, ile)."""
    petle = petle_brzegowe(F)
    if not petle:
        return V, F, 0
    nowe_V, nowe_F = [V], [F]
    n = len(V)
    ile = 0
    najw = max(petle, key=len)
    for p in petle:
        P = V[p]
        obw = float(np.linalg.norm(np.roll(P, -1, 0) - P, axis=1).sum())
        spod = (zamknij_spod_z is not None and p is najw and np.median(P[:, 2]) < zamknij_spod_z)
        if obw > max_obwod and not spod:
            continue
        c = P.mean(0)
        if spod:
            c[2] = P[:, 2].min()
        nowe_V.append(c[None])
        idx = np.array(p)
        tri = np.stack([np.roll(idx, -1), idx, np.full(len(idx), n)], 1)  # (b, a, srodek)
        nowe_F.append(tri)
        n += 1
        ile += 1
    return np.vstack(nowe_V), np.vstack(nowe_F), ile
