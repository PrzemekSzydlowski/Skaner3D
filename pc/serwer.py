"""Skaner3D - serwer na PC. Uruchom: python serwer.py  (albo start_windows.bat)

Telefon wysyla zdjecia, serwer liczy model 3D i oddaje STL.
Panel w przegladarce: http://localhost:8765
"""
import json
import os
import queue
import socket
import threading
import time
import traceback
import uuid

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

import potok

TU = os.path.dirname(os.path.abspath(__file__))
PRACA = os.path.join(TU, "skany")
PORT = 8765
PORT_UDP = 8766
os.makedirs(PRACA, exist_ok=True)


def wczytaj_konfig():
    p = os.path.join(TU, "konfig.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


KONFIG = wczytaj_konfig()
app = Flask(__name__, static_folder=os.path.join(TU, "panel"), static_url_path="/panel")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 ** 3
kolejka = queue.Queue()
blokada = threading.Lock()
anulowane = set()


# --------------------------------------------------------------------------- stan zadan
def katalog(zid):
    if not zid or any(c not in "0123456789abcdef-" for c in zid):
        abort(400)
    d = os.path.join(PRACA, zid)
    if not os.path.isdir(d):
        abort(404)
    return d


def stan(zid):
    p = os.path.join(PRACA, zid, "stan.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"id": zid, "status": "nieznany"}


def zapisz_stan(zid, **zmiany):
    with blokada:
        s = stan(zid)
        s.update(zmiany)
        s["zmieniono"] = time.time()
        p = os.path.join(PRACA, zid, "stan.json")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)
        return s


def pelny_stan(zid):
    s = stan(zid)
    d = os.path.join(PRACA, zid)
    zd = os.path.join(d, "zdjecia")
    s["liczba_zdjec"] = len(os.listdir(zd)) if os.path.isdir(zd) else 0
    s["ma_wynik"] = os.path.exists(os.path.join(d, "wynik.stl"))
    s["ma_otoczenie"] = os.path.exists(os.path.join(d, "wynik_otoczenie.stl"))
    rp = os.path.join(d, "raport.json")
    if os.path.exists(rp):
        with open(rp, encoding="utf-8") as f:
            s["raport"] = json.load(f)
    return s


# --------------------------------------------------------------------------- pracownik
def pracownik():
    while True:
        zid = kolejka.get()
        if zid in anulowane:
            anulowane.discard(zid)
            continue
        d = os.path.join(PRACA, zid)
        open(os.path.join(d, "log.txt"), "w").close()
        zapisz_stan(zid, status="liczy", procent=0, etap="start", komunikat="Start", blad=None,
                    start=time.time())
        try:
            ust = stan(zid).get("ustawienia", {})
            potok.uruchom(
                d, ust,
                postep=lambda e, p, k: zapisz_stan(zid, etap=e, procent=p, komunikat=k),
                anuluj=lambda: zid in anulowane,
                konfig=KONFIG,
            )
            zapisz_stan(zid, status="gotowe", procent=100, koniec=time.time())
        except potok.BladPotoku as e:
            zapisz_stan(zid, status="blad", blad=str(e), koniec=time.time())
        except Exception as e:
            traceback.print_exc()
            with open(os.path.join(d, "log.txt"), "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            zapisz_stan(zid, status="blad", blad=f"Blad programu: {e}", koniec=time.time())
        anulowane.discard(zid)


def odkrywanie_udp():
    """Telefon wysyla broadcast 'SKANER3D?' - odpowiadamy portem HTTP."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("", PORT_UDP))
    except OSError as e:
        print("Odkrywanie UDP niedostepne:", e)
        return
    while True:
        try:
            dane, adres = s.recvfrom(256)
            if dane.strip() == b"SKANER3D?":
                s.sendto(f"SKANER3D {PORT} {socket.gethostname()}".encode(), adres)
        except Exception:
            time.sleep(1)


def adresy_ip():
    ips = set()
    try:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.connect(("8.8.8.8", 80))
        ips.add(u.getsockname()[0])
        u.close()
    except Exception:
        pass
    try:
        for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(i[4][0])
    except Exception:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


# --------------------------------------------------------------------------- API
@app.get("/api/ping")
def ping():
    n = potok.znajdz_narzedzia(KONFIG)
    return jsonify(ok=True, nazwa=socket.gethostname(), colmap=bool(n["colmap"]), openmvs=bool(n["openmvs"]),
                   cuda=n["cuda"], colmap_wersja=n["colmap_wersja"], ip=adresy_ip(), port=PORT)


@app.get("/api/zadania")
def lista():
    ids = [d for d in os.listdir(PRACA) if os.path.isdir(os.path.join(PRACA, d))]
    wyn = [pelny_stan(z) for z in ids]
    wyn.sort(key=lambda s: s.get("utworzono", 0), reverse=True)
    return jsonify(wyn)


@app.post("/api/zadania")
def nowe():
    dane = request.get_json(silent=True) or {}
    zid = uuid.uuid4().hex[:12]
    d = os.path.join(PRACA, zid)
    os.makedirs(os.path.join(d, "zdjecia"))
    ust = {
        "tryb": dane.get("tryb") if dane.get("tryb") in ("mata", "miejsce") else ("mata" if dane.get("mata") else "miejsce"),
        "jakosc": dane.get("jakosc", "srednia") if dane.get("jakosc") in ("szybka", "srednia", "wysoka") else "srednia",
        "max_trojkatow": int(dane.get("max_trojkatow", 300000)),
    }
    if "odciecie_mm" in dane:
        ust["odciecie_mm"] = float(dane["odciecie_mm"])
    nazwa = str(dane.get("nazwa") or time.strftime("Skan %Y-%m-%d %H:%M"))[:80]
    zapisz_stan(zid, id=zid, nazwa=nazwa, status="wysylanie", procent=0, utworzono=time.time(), ustawienia=ust)
    return jsonify(pelny_stan(zid))


@app.post("/api/zadania/<zid>/zdjecia")
def dodaj_zdjecia(zid):
    d = katalog(zid)
    zd = os.path.join(d, "zdjecia")
    ile = 0
    for plik in request.files.getlist("plik"):
        nazwa = os.path.basename(plik.filename or "").replace(" ", "_")
        ext = os.path.splitext(nazwa)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".mp4", ".mov", ".avi", ".mkv", ".webm"):
            continue
        if not nazwa or nazwa.startswith("."):
            nazwa = f"{uuid.uuid4().hex[:8]}{ext}"
        plik.save(os.path.join(zd, nazwa))
        ile += 1
    return jsonify(ok=True, dodano=ile, liczba_zdjec=len(os.listdir(zd)))


@app.post("/api/zadania/<zid>/licz")
def licz(zid):
    katalog(zid)
    s = stan(zid)
    if s.get("status") == "liczy":
        return jsonify(pelny_stan(zid))
    ust = s.get("ustawienia", {})
    dane = request.get_json(silent=True) or {}
    for k in ("tryb", "jakosc", "odciecie_mm", "max_trojkatow", "zasieg_mm"):
        if k in dane:
            ust[k] = dane[k]
    anulowane.discard(zid)
    zapisz_stan(zid, status="w_kolejce", procent=0, komunikat="Czeka w kolejce", blad=None, ustawienia=ust)
    kolejka.put(zid)
    return jsonify(pelny_stan(zid))


@app.post("/api/zadania/<zid>/anuluj")
def anuluj(zid):
    katalog(zid)
    anulowane.add(zid)
    zapisz_stan(zid, status="blad", blad="Anulowano")
    return jsonify(ok=True)


@app.delete("/api/zadania/<zid>")
def usun(zid):
    import shutil
    d = katalog(zid)
    if stan(zid).get("status") == "liczy":
        return jsonify(ok=False, blad="Najpierw anuluj liczenie"), 409
    shutil.rmtree(d, ignore_errors=True)
    return jsonify(ok=True)


@app.get("/api/zadania/<zid>")
def jedno(zid):
    katalog(zid)
    return jsonify(pelny_stan(zid))


@app.get("/api/zadania/<zid>/log")
def log(zid):
    p = os.path.join(katalog(zid), "log.txt")
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    return txt[-20000:], 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.get("/api/zadania/<zid>/<plik>.<ext>")
def wynik(zid, plik, ext):
    if plik not in ("wynik", "wynik_otoczenie") or ext not in ("stl", "ply"):
        abort(404)
    p = os.path.join(katalog(zid), f"{plik}.{ext}")
    if not os.path.exists(p):
        abort(404)
    nazwa = "".join(c if c.isalnum() or c in "-_ " else "_" for c in stan(zid).get("nazwa", "skan")).strip()
    return send_file(p, as_attachment=request.args.get("pobierz") == "1",
                     download_name=f"{nazwa or 'skan'}{'_otoczenie' if plik != 'wynik' else ''}.{ext}")


@app.get("/api/zadania/<zid>/miniatura/<int:n>")
def miniatura(zid, n):
    import cv2
    zd = os.path.join(katalog(zid), "zdjecia")
    pliki = sorted(f for f in os.listdir(zd) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if not pliki:
        abort(404)
    im = cv2.imread(os.path.join(zd, pliki[n % len(pliki)]))
    s = 320 / max(im.shape[:2])
    im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return jpg.tobytes(), 200, {"Content-Type": "image/jpeg"}


@app.get("/")
def panel():
    return send_from_directory(os.path.join(TU, "panel"), "index.html")


@app.get("/podglad/<zid>")
def podglad(zid):
    katalog(zid)
    return send_from_directory(os.path.join(TU, "panel"), "podglad.html")


@app.get("/naklejka.pdf")
def naklejka_pdf():
    p = os.path.join(TU, "naklejki_skaner3d_A4.pdf")
    if not os.path.exists(p):
        import generuj_mate
        generuj_mate.generuj_naklejki(p)
    return send_file(p)


@app.get("/kostka.stl")
def kostka_stl():
    p = os.path.join(TU, "kostka_skaner3d_25mm.stl")
    if not os.path.exists(p):
        import generuj_mate
        generuj_mate.generuj_kostke_stl(p)
    return send_file(p, as_attachment=True, download_name="kostka_skaner3d_25mm.stl")


@app.get("/mata.pdf")
def mata_pdf():
    p = os.path.join(TU, "mata_skaner3d_A4.pdf")
    if not os.path.exists(p):
        import generuj_mate
        generuj_mate.generuj(p)
    return send_file(p)


def main():
    # zadania przerwane przy poprzednim zamknieciu
    for z in os.listdir(PRACA):
        if os.path.isdir(os.path.join(PRACA, z)) and stan(z).get("status") in ("liczy", "w_kolejce"):
            zapisz_stan(z, status="blad", blad="Przerwane (serwer zostal zamkniety) - kliknij Licz ponownie")
    threading.Thread(target=pracownik, daemon=True).start()
    threading.Thread(target=odkrywanie_udp, daemon=True).start()
    n = potok.znajdz_narzedzia(KONFIG)
    print("=" * 60)
    print(" Skaner3D - serwer dziala")
    print(f"   Panel na tym komputerze:  http://localhost:{PORT}")
    for ip in adresy_ip():
        print(f"   Adres dla telefonu:       {ip}:{PORT}")
    print(f"   COLMAP:  {n['colmap'] or 'BRAK - zobacz README'}  {n['colmap_wersja']}")
    print(f"   OpenMVS: {n['openmvs'] or 'BRAK - zobacz README'}")
    print(f"   CUDA:    {'tak' if n['cuda'] else 'nie'}")
    print("=" * 60)
    try:
        from waitress import serve
        serve(app, host="0.0.0.0", port=PORT, threads=8)
    except ImportError:
        app.run(host="0.0.0.0", port=PORT, threaded=True)


if __name__ == "__main__":
    main()
