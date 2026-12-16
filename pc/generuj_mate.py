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
    """Kartka A4 z 6 naklejkami 60x60 mm (wszystkie takie same - na skan uzywaj JEDNEJ)."""
    W, H = A4
    c = canvas.Canvas(sciezka, pagesize=A4)
    c.setTitle("Skaner3D - naklejki z markerami")
    bok = M.NAKLEJKA_BOK
    s = M.NAKLEJKA_MARKER
    for kol in range(2):
        for rz in range(3):
            # srodek naklejki w mm wzgledem lewego dolnego rogu strony
            sx = 105 + (kol - 0.5) * 85
            sy = 148.5 + (1 - rz) * 85
            c.setStrokeGray(0.6)
            c.setDash(2, 2)
            c.rect((sx - bok / 2) * mm, (sy - bok / 2) * mm, bok * mm, bok * mm)
            c.setDash()
            for mid, (cx, cy) in M.NAKLEJKA_SRODKI.items():
                c.drawImage(obraz_markera(mid), (sx + cx - s / 2) * mm, (sy + cy - s / 2) * mm, s * mm, s * mm)
            c.setFillGray(0.4)
            c.setFont("Helvetica", 6)
            c.drawCentredString(sx * mm, (sy - bok / 2 - 4) * mm, "Skaner3D - wytnij po linii")
    c.setFont("Helvetica-Bold", 8)
    c.setFillGray(0)
    c.drawCentredString(W / 2, 12 * mm, "Drukuj w skali 100%. Kwadrat markera = 20 mm. Na jeden skan przyklej JEDNA naklejke, plasko, obok czesci.")
    c.showPage()
    c.save()
    return sciezka


if __name__ == "__main__":
    print(generuj(*(sys.argv[1:2] or [])))
    print(generuj_naklejki())
