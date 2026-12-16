"""Uklady markerow ArUco (wspolne dla generatorow PDF/STL i potoku).

Uklady (milimetry, poczatek w srodku, Z do gory / od powierzchni):
  mata      - kartka A4, przedmiot lezy na niej (czesc zdjeta, np. na stole)
  naklejka  - duza naklejka 60x60 mm (4 markery po 20 mm), id 10-13
  mala      - mala naklejka 30x30 mm (4 markery po 11 mm), id 20-23
  kostka    - drukowana kostka 25 mm z naklejkami 20x20 mm (marker 16 mm) na 5 scianach, id 30-34.
              Naklejki mozna przykleic na dowolna sciane i w dowolnym obrocie - program sam to rozpozna.
              Poczatek (0,0,0) = srodek SPODU kostki, czyli punkt na powierzchni, na ktorej stoi.
"""
import numpy as np
import cv2

SLOWNIK = cv2.aruco.DICT_4X4_50
STRONA_A4 = (210.0, 297.0)

# ---- mata A4
ROZMIAR_MARKERA = 30.0
MARGINES_BIALY = 6.0
SRODKI = {
    0: (-80.0, 125.0), 1: (0.0, 125.0), 2: (80.0, 125.0), 3: (80.0, 0.0),
    4: (80.0, -125.0), 5: (0.0, -125.0), 6: (-80.0, -125.0), 7: (-80.0, 0.0),
}
OBSZAR_X = (-80.0 + ROZMIAR_MARKERA / 2 + MARGINES_BIALY, 80.0 - ROZMIAR_MARKERA / 2 - MARGINES_BIALY)
OBSZAR_Y = (-125.0 + ROZMIAR_MARKERA / 2 + MARGINES_BIALY, 125.0 - ROZMIAR_MARKERA / 2 - MARGINES_BIALY)

# ---- duza naklejka 60x60
NAKLEJKA_BOK = 60.0
NAKLEJKA_MARKER = 20.0
NAKLEJKA_SRODKI = {10: (-13.0, 13.0), 11: (13.0, 13.0), 12: (13.0, -13.0), 13: (-13.0, -13.0)}

# ---- mala naklejka 30x30
MALA_BOK = 30.0
MALA_MARKER = 11.0
MALA_SRODKI = {20: (-7.0, 7.0), 21: (7.0, 7.0), 22: (7.0, -7.0), 23: (-7.0, -7.0)}

# ---- kostka
KOSTKA_BOK = 25.0          # bok kostki (wydruk)
KOSTKA_NAKLEJKA = 20.0     # naklejka z biala ramka
KOSTKA_MARKER = 16.0       # czarny kwadrat markera
KOSTKA_RAMKA_W = 20.4      # wewnetrzny wymiar ramki na scianie (luz na naklejke)
KOSTKA_RAMKA_SZER = 1.2    # szerokosc listewki ramki
KOSTKA_RAMKA_WYS = 0.6     # wysokosc listewki ramki
PAPIER = 0.1               # grubosc papieru
KOSTKA_ID = [30, 31, 32, 33, 34]


def _plaskie(srodki, bok):
    out = {}
    for mid, (cx, cy) in srodki.items():
        h = bok / 2.0
        out[mid] = np.array([(cx - h, cy + h, 0.0), (cx + h, cy + h, 0.0),
                             (cx + h, cy - h, 0.0), (cx - h, cy - h, 0.0)])
    return out


def sciany_kostki(bok=KOSTKA_BOK):
    """5 scian (bez spodu): srodek sciany na naklejce, wektor 'w prawo' i 'w gore' patrzac na sciane z zewnatrz."""
    h = bok / 2.0 + PAPIER
    z0 = bok / 2.0
    X, Y, Z = np.eye(3)
    return [
        (np.array([0, 0, bok + PAPIER]), X, Y),          # gora
        (np.array([h, 0, z0]), Y, Z),                     # +X
        (np.array([-h, 0, z0]), -Y, Z),                   # -X
        (np.array([0, h, z0]), -X, Z),                    # +Y
        (np.array([0, -h, z0]), X, Z),                    # -Y
    ]


def narozniki_kostki(bok=KOSTKA_BOK, marker=KOSTKA_MARKER):
    """Lista 5 scian, kazda: 4 narozniki markera (lewy-gorny, prawy-gorny, prawy-dolny, lewy-dolny)."""
    h = marker / 2.0
    wyn = []
    for c, u, v in sciany_kostki(bok):
        wyn.append(np.array([c - u * h + v * h, c + u * h + v * h, c + u * h - v * h, c - u * h - v * h]))
    return wyn


UKLADY = {
    "mata": _plaskie(SRODKI, ROZMIAR_MARKERA),
    "naklejka": _plaskie(NAKLEJKA_SRODKI, NAKLEJKA_MARKER),
    "mala": _plaskie(MALA_SRODKI, MALA_MARKER),
}
# kostka nie ma stalego przypisania id->sciana (rozpoznawane automatycznie)
ID_KOSTKI = set(KOSTKA_ID)

# obszar do wyciecia z wyniku (pol-bok w XY, wysokosc Z)
WYCIECIE = {
    "naklejka": (NAKLEJKA_BOK / 2 + 4.0, 4.0),
    "mala": (MALA_BOK / 2 + 3.0, 3.0),
    "kostka": (KOSTKA_BOK / 2 + 3.0, KOSTKA_BOK + 3.0),
}


def narozniki(uklad, mid):
    return [tuple(p) for p in UKLADY[uklad][mid]]


def narozniki_markera(mid):  # zgodnosc wstecz (mata)
    return narozniki("mata", mid)
