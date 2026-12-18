"""Generuje mata_skaner3d_A4.pdf - mate do drukowania (skala 100%!)."""
import io
import sys

import cv2
import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

import mata_uklad as M


def obraz_markera(mid, px=600):
    slownik = cv2.aruco.getPredefinedDictionary(M.SLOWNIK)
    img = cv2.aruco.generateImageMarker(slownik, mid, px)
    ok, png = cv2.imencode(".png", img)
    return ImageReader(io.BytesIO(png.tobytes()))


def generuj(sciezka="mata_skaner3d_A4.pdf"):
    W, H = A4
    c = canvas.Canvas(sciezka, pagesize=A4)
    c.setTitle("Skaner3D - mata z markerami")

    def do_pdf(x, y):  # mm wzgledem srodka -> punkty PDF
        return W / 2 + x * mm, H / 2 + y * mm

    # 1) Losowa faktura (pomaga dopasowac zdjecia, gdy przedmiot jest gladki)
    rng = np.random.default_rng(42)
    wolne = []
    for mid in M.SRODKI:
        cx, cy = M.SRODKI[mid]
        r = M.ROZMIAR_MARKERA / 2 + M.MARGINES_BIALY
        wolne.append((cx - r, cx + r, cy - r, cy + r))
    n = 2600
    xs = rng.uniform(-100, 100, n)
    ys = rng.uniform(-140, 140, n)
    rs = rng.uniform(0.4, 1.6, n)
    szar = rng.uniform(0.45, 0.8, n)
    for x, y, r, g in zip(xs, ys, rs, szar):
        if any(a <= x <= b and d <= y <= e for a, b, d, e in wolne):
            continue
        c.setFillGray(g)
        px, py = do_pdf(x, y)
        c.circle(px, py, r * mm, stroke=0, fill=1)

    # 2) Markery
    s = M.ROZMIAR_MARKERA
    for mid, (cx, cy) in M.SRODKI.items():
        px, py = do_pdf(cx - s / 2, cy - s / 2)
        c.drawImage(obraz_markera(mid), px, py, s * mm, s * mm)

    # 3) Ramka obszaru roboczego
    c.setStrokeGray(0.55)
    c.setDash(3, 3)
    x0, y0 = do_pdf(M.OBSZAR_X[0], M.OBSZAR_Y[0])
    c.rect(x0, y0, (M.OBSZAR_X[1] - M.OBSZAR_X[0]) * mm, (M.OBSZAR_Y[1] - M.OBSZAR_Y[0]) * mm)
    c.setDash()

    # 4) Kontrolka skali 50 mm
    c.setStrokeGray(0)
    c.setLineWidth(1)
    ax, ay = do_pdf(-25, -100)
    bx, by = do_pdf(25, -100)
    c.line(ax, ay, bx, by)
    c.line(ax, ay - 4, ax, ay + 4)
    c.line(bx, by - 4, bx, by + 4)
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 7)
    c.drawCentredString(W / 2, ay + 5, "50 mm - zmierz linijka po wydruku")

    c.setFont("Helvetica", 7)
    c.drawCentredString(W / 2, H / 2 - 92 * mm,
                        "Skaner3D: drukuj w skali 100% (rozmiar rzeczywisty). Przedmiot kladz w ramce.")
    c.showPage()
    c.save()
    return sciezka


def generuj_naklejki(sciezka="naklejki_skaner3d_A4.pdf"):
    """A4: male naklejki 30x30 mm (id 20-23) oraz komplety naklejek na kostke (id 30-34, 20x20 mm)."""
    W, H = A4
    c = canvas.Canvas(sciezka, pagesize=A4)
    c.setTitle("Skaner3D - naklejki z markerami")

    def ramka(x, y, bok):  # x,y = lewy dolny rog w mm
        c.setStrokeGray(0.65)
        c.setLineWidth(0.4)
        c.setDash(1.5, 1.5)
        c.rect(x * mm, y * mm, bok * mm, bok * mm)
        c.setDash()

    def marker(mid, cx, cy, bok):
        c.drawImage(obraz_markera(mid, 400), (cx - bok / 2) * mm, (cy - bok / 2) * mm, bok * mm, bok * mm)

    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(12 * mm, (H / mm - 14) * mm, "Skaner3D - naklejki z markerami (drukuj w skali 100%)")
    c.setFont("Helvetica", 8)
    c.drawString(12 * mm, (H / mm - 20) * mm,
                 "A) MALA NAKLEJKA 30x30 mm - jedna na skan, plasko obok czesci. Kontrola: kwadrat markera = 11 mm.")

    # A) male naklejki: 5 x 2
    bok = M.MALA_BOK
    for rz in range(2):
        for kol in range(5):
            x = 14 + kol * 37
            y = H / mm - 60 - rz * 37
            ramka(x, y, bok)
            for mid, (cx, cy) in M.MALA_SRODKI.items():
                marker(mid, x + bok / 2 + cx, y + bok / 2 + cy, M.MALA_MARKER)

    c.setFillGray(0)
    c.setFont("Helvetica", 8)
    yb = H / mm - 108
    c.drawString(12 * mm, yb * mm,
                 "B) NAKLEJKI NA KOSTKE 20x20 mm - komplet = 5 roznych (id 30-34), po jednej na kazda sciane oprocz spodu.")
    c.drawString(12 * mm, (yb - 5) * mm,
                 "Mozesz je nakleic na dowolna sciane i w dowolnym obrocie - program sam rozpozna. Kontrola: kwadrat markera = 16 mm.")
    # B) kostka: 6 kompletow po 5 (id 30..34 po kolei), 7 w rzedzie
    bk = M.KOSTKA_NAKLEJKA
    for n in range(30):
        mid = M.KOSTKA_ID[n % 5]
        x = 14 + (n % 7) * 26
        y = yb - 32 - (n // 7) * 26
        ramka(x, y, bk)
        marker(mid, x + bk / 2, y + bk / 2, M.KOSTKA_MARKER)
    c.setFillGray(0)
    c.setFont("Helvetica", 7)
    c.drawString(12 * mm, 14 * mm, "Wycinaj po przerywanych liniach. Biala ramka wokol markera musi zostac. "
                                   "Kostke drukuj z jasnego filamentu (kostka_skaner3d_25mm.stl).")
    c.showPage()
    c.save()
    return sciezka


def generuj_komplety_kostki(sciezka="naklejki_kostka_komplety_A4.pdf", ile=6):
    """A4: tylko naklejki na kostke, kazdy komplet (id 30-34) w osobnym, podpisanym rzedzie."""
    W, H = A4
    c = canvas.Canvas(sciezka, pagesize=A4)
    c.setTitle("Skaner3D - komplety naklejek na kostke")
    bk = M.KOSTKA_NAKLEJKA
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(15 * mm, (H / mm - 15) * mm, "Skaner3D - naklejki na kostke (drukuj w skali 100%)")
    c.setFont("Helvetica", 8.5)
    c.drawString(15 * mm, (H / mm - 22) * mm,
                 "1 kostka = 1 RZAD (komplet 30, 31, 32, 33, 34). Po jednej naklejce na kazda sciane oprocz spodu.")
    c.drawString(15 * mm, (H / mm - 27) * mm,
                 "Dowolna naklejka na dowolna sciane, w dowolnym obrocie. Na jednym skanie uzywaj tylko JEDNEJ kostki.")
    c.drawString(15 * mm, (H / mm - 32) * mm, "Kontrola wydruku: czarny kwadrat markera = 16 mm.")
    for k in range(ile):
        y = H / mm - 70 - k * 36
        c.setFillGray(0)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(15 * mm, (y + 8) * mm, f"Komplet {k + 1}")
        for j, mid in enumerate(M.KOSTKA_ID):
            x = 45 + j * 30
            c.setStrokeGray(0.65)
            c.setLineWidth(0.4)
            c.setDash(1.5, 1.5)
            c.rect(x * mm, y * mm, bk * mm, bk * mm)
            c.setDash()
            c.drawImage(obraz_markera(mid, 400), (x + (bk - M.KOSTKA_MARKER) / 2) * mm,
                        (y + (bk - M.KOSTKA_MARKER) / 2) * mm, M.KOSTKA_MARKER * mm, M.KOSTKA_MARKER * mm)
            c.setFillGray(0.35)
            c.setFont("Helvetica", 7)
            c.drawCentredString((x + bk / 2) * mm, (y - 4) * mm, str(mid))
    c.showPage()
    c.save()
    return sciezka


def generuj_kostke_stl(sciezka="kostka_skaner3d_25mm.stl", bok=None):
    """Kostka z ramkami na naklejki na 5 scianach (bez spodu). Kilka zachodzacych na siebie bryl -
    slicery (Bambu Studio, Cura, Orca) lacza je same."""
    import numpy as np
    from siatka import zapisz_stl
    bok = bok or M.KOSTKA_BOK
    V_all, F_all = [], []

    def prostopadloscian(mn, mx):
        x0, y0, z0 = mn
        x1, y1, z1 = mx
        V = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                      [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
        F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                      [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
        n = sum(len(v) for v in V_all)
        V_all.append(V)
        F_all.append(F + n)

    h = bok / 2.0
    prostopadloscian((-h, -h, 0), (h, h, bok))
    wi = M.KOSTKA_RAMKA_W / 2.0
    sz = M.KOSTKA_RAMKA_SZER
    wy = M.KOSTKA_RAMKA_WYS
    zakl = 0.3  # wejscie listewki w kostke, zeby bryly na pewno sie stykaly
    for c, u, v in M.sciany_kostki(bok):
        nrm = np.cross(u, v)
        c0 = c - nrm * M.PAPIER
        for a in (-1, 1):
            for kier, prost in ((u, v), (v, u)):
                # listewka rownolegla do 'prost', przesunieta wzdluz 'kier'
                srodek = c0 + kier * a * (wi + sz / 2) + nrm * (wy - zakl) / 2
                polowy = np.abs(kier) * sz / 2 + np.abs(prost) * (wi + sz) + np.abs(nrm) * (wy + zakl) / 2
                prostopadloscian(srodek - polowy, srodek + polowy)
    zapisz_stl(sciezka, np.vstack(V_all), np.vstack(F_all), b"Skaner3D kostka")
    return sciezka


if __name__ == "__main__":
    print(generuj(*(sys.argv[1:2] or [])))
    print(generuj_naklejki())
    print(generuj_kostke_stl())
    print(generuj_komplety_kostki())
