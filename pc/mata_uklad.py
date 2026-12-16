"""Uklady markerow ArUco (wspolne dla generatora PDF i potoku).

Dwa tryby:
  MATA      - kartka A4, przedmiot lezy na niej (czesc zdjeta, np. na stole)
  NAKLEJKA  - mala karta 6x6 cm przyklejana obok czesci, ktora zostaje na miejscu (np. w aucie)

Uklad wspolrzednych (milimetry): poczatek w srodku kartki/naklejki,
X w prawo, Y w strone gornej krawedzi, Z prostopadle do kartki (od niej na zewnatrz).
"""
import cv2

SLOWNIK = cv2.aruco.DICT_4X4_50
STRONA_A4 = (210.0, 297.0)

# ---- mata A4
ROZMIAR_MARKERA = 30.0          # bok markera w mm
MARGINES_BIALY = 6.0            # biala ramka wokol markera
SRODKI = {
    0: (-80.0, 125.0), 1: (0.0, 125.0), 2: (80.0, 125.0), 3: (80.0, 0.0),
    4: (80.0, -125.0), 5: (0.0, -125.0), 6: (-80.0, -125.0), 7: (-80.0, 0.0),
}
OBSZAR_X = (-80.0 + ROZMIAR_MARKERA / 2 + MARGINES_BIALY, 80.0 - ROZMIAR_MARKERA / 2 - MARGINES_BIALY)
OBSZAR_Y = (-125.0 + ROZMIAR_MARKERA / 2 + MARGINES_BIALY, 125.0 - ROZMIAR_MARKERA / 2 - MARGINES_BIALY)

# ---- naklejka 60x60 mm (4 markery po 20 mm)
NAKLEJKA_BOK = 60.0
NAKLEJKA_MARKER = 20.0
NAKLEJKA_SRODKI = {10: (-13.0, 13.0), 11: (13.0, 13.0), 12: (13.0, -13.0), 13: (-13.0, -13.0)}

UKLADY = {
    "mata": {mid: (c, ROZMIAR_MARKERA) for mid, c in SRODKI.items()},
    "naklejka": {mid: (c, NAKLEJKA_MARKER) for mid, c in NAKLEJKA_SRODKI.items()},
}


def narozniki(uklad, mid):
    """4 narozniki markera w kolejnosci OpenCV: lewy-gorny, prawy-gorny, prawy-dolny, lewy-dolny."""
    (cx, cy), s = UKLADY[uklad][mid]
    h = s / 2.0
    return [(cx - h, cy + h, 0.0), (cx + h, cy + h, 0.0), (cx + h, cy - h, 0.0), (cx - h, cy - h, 0.0)]


def narozniki_markera(mid):  # zgodnosc wstecz (mata)
    return narozniki("mata", mid)
