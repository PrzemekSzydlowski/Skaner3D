# Skaner3D

Do czego to jest: masz np. plastik w aucie i chcesz do niego wydrukować pasującą część. Skanujesz plastik telefonem, otwierasz go w Fusion 360 jako model 3D **w milimetrach** i projektujesz na nim swoją część.

```
1. W aucie: naklejka z markerami obok plastiku -> aplikacja robi zdjęcia (Wi-Fi niepotrzebne)
2. W domu:  "Wyślij i licz" -> komputer liczy model 3D (COLMAP + OpenMVS)
3. Fusion:  Wstaw siatkę (STL, mm) -> rysujesz swoją część dopasowaną do skanu -> druk
```

Są dwa tryby (wybierasz w aplikacji):

| Tryb | Kiedy | Co dostajesz |
|---|---|---|
| **Na swoim miejscu (naklejka)**, domyślny | część zostaje zamontowana, np. w aucie | skan części z otoczeniem w promieniu ok. 15 cm; (0,0,0) = środek naklejki |
| **Zdjęta, na macie A4** | część da się wyjąć i położyć na stole | sam przedmiot stojący na Z=0, bez stołu |

## 1. Markery (element fizyczny) - wybierz jedno

**Kostka 25 mm (najdokładniejsza)**: `pc/kostka_skaner3d_25mm.stl`
1. Wydrukuj z **jasnego** filamentu (biały/szary), bez podpór, spodem do stołu.
2. Z `pc/naklejki_skaner3d_A4.pdf` (część B) wytnij jeden komplet 5 naklejek 20×20 mm (id 30–34) i wklej w ramki na 5 ścianach (bez spodu).
   **Dowolna naklejka na dowolną ścianę i w dowolnym obrocie** – program sam to rozpozna.
3. Postaw kostkę obok skanowanej części. Środek spodu kostki = punkt (0,0,0) w Fusion.
4. Jeśli suwmiarka pokaże inny bok niż 25,0 mm, wpisz go w `konfig`/ustawieniach jako `kostka_bok_mm`.

**Mała naklejka 30×30 mm**: `pc/naklejki_skaner3d_A4.pdf` (część A) – jedna na skan, płasko obok części.

Drukuj PDF w **skali 100%** i sprawdź linijką: marker małej naklejki = 11 mm, marker kostki = 16 mm.
Stara duża naklejka 60×60 i mata A4 nadal działają.

## 2. Komputer (Windows 11 albo Linux)

1. Zainstaluj **Python 3.10–3.12** (python.org, zaznacz „Add Python to PATH”).
2. Pobierz **COLMAP** ze strony GitHub `colmap/colmap` → *Releases*:
   - masz kartę **NVIDIA**: wersja `windows-cuda`,
   - nie masz NVIDII: wersja `windows-nocuda`.
3. Pobierz **OpenMVS** ze strony GitHub `cdcseacave/openMVS` → *Releases* (paczka Windows x64). Jeśli w Releases nie ma wersji na Windows, weź ją z zakładki *Actions → Artifacts*.
4. Rozpakuj oba programy do folderu `pc/narzedzia/`. Program sam znajdzie `colmap.exe` i `DensifyPointCloud.exe` w podfolderach.
5. Uruchom `pc/start_windows.bat`. Przy pierwszym uruchomieniu zainstaluje biblioteki, co potrwa kilka minut.
6. **Windows zapyta o zaporę: kliknij „Zezwól”** dla sieci prywatnej. Bez tego telefon nie połączy się z komputerem.

Otworzy się panel `http://localhost:8765`. W czarnym oknie zobaczysz adres dla telefonu, np. `192.168.1.20:8765`.

Linux: `pc/start_linux.sh`, a COLMAP i OpenMVS instalujesz z pakietów lub kompilujesz.

> Jeśli program nie znajduje narzędzi, skopiuj `konfig.przyklad.json` jako `konfig.json` i wpisz w nim ścieżki.

**Czas liczenia** przy 60 zdjęciach i jakości „średniej”: z kartą NVIDIA około 5–15 minut, bez niej około 20–60 minut. Najwięcej trwa etap „chmura”.

## 3. Aplikacja na telefon (APK)

Tak samo jak w twoich poprzednich aplikacjach:

1. Utwórz nowe repozytorium na GitHubie, np. `Skaner3D`, i wrzuć do niego **cały** folder (razem z `.github`).
2. GitHub sam zbuduje APK: zakładka **Actions → Buduj APK Skaner3D → Artifacts → Skaner3D-apk**.
3. Zainstaluj APK na telefonie.

W aplikacji naciśnij **Szukaj w Wi-Fi** (telefon i komputer muszą być w tej samej sieci) albo wpisz adres z okna programu i naciśnij **Połącz**.

## 4. Jak skanować (część w aucie)

1. Przyklej naklejkę obok plastiku. Zadbaj o dobre światło: dzień, otwarte drzwi, ewentualnie lampka. Możesz też włączyć „Światło” w aplikacji.
2. W aplikacji wybierz tryb **„Na swoim miejscu, np. w aucie”** → **Nowy skan**.
3. Celuj cały czas w plastik i powoli przesuwaj telefon łukiem: z lewej, z prawej, z góry i z dołu, na ile pozwala miejsce. Aplikacja sama robi zdjęcie co kilka stopni. Naklejka ma być widoczna na wielu zdjęciach.
4. Dorób zbliżenia ważnych miejsc: zatrzasków, otworów, krawędzi. Celuj w 40–120 zdjęć.
5. **Gotowe**. Skan zostaje w telefonie. W domu, w tym samym Wi-Fi co komputer: **Wyślij i licz**.
6. Po kilku–kilkudziesięciu minutach STL pobierze się sam: **Wyślij STL** / **Zapisz w Pobranych** / **Podgląd 3D**.

Możesz też nagrać film telefonem i przeciągnąć go do panelu na komputerze. Program sam wybierze z filmu ostre klatki.

### Co skanuje się źle (i co z tym zrobić)

| Problem | Rozwiązanie |
|---|---|
| błyszczące, przezroczyste, czarne | spray matujący albo talk / suchy szampon (zmywalne) |
| gładki, jednolity kolor | naklej kawałki taśmy malarskiej albo nanieś kropki markerem |
| bardzo cienkie elementy | podejdź bliżej, użyj jakości „wysokiej” |
| spód przedmiotu | zeskanuj drugi raz odwrócony (dwa modele połączysz w Fusion) |

## 5. Fusion 360

1. **Wstaw → Wstaw siatkę** (*Insert → Insert Mesh*) → wybierz STL → jednostki **mm**.
2. Środek naklejki to punkt (0,0,0), a płaszczyzna naklejki to XY. Masz więc punkt odniesienia w aucie.
3. Skan traktuj jako **wzór**: twórz szkice na płaszczyznach przy skanie, odrysowuj kształt i wyciągaj bryłę swojej części tak, żeby przylegała do skanu. Zbędne otoczenie możesz ukryć albo wyciąć na zakładce *Siatka*.
4. Wymiary pasowań (otwory, zatrzaski, wałki) zawsze sprawdź suwmiarką. Skan telefonem daje dokładność rzędu 0,5–1 mm, więc daj luz około 0,3–0,5 mm i najpierw wydrukuj szybką próbkę.

## Problemy

- **„Nie udało się połączyć zdjęć”**: za mało zdjęć, za duże obroty między nimi albo przedmiot bez faktury (patrz tabela wyżej).
- **„Za mało markerów”**: naklejka (lub mata) musi być ostra i widoczna na wielu zdjęciach. Model powstanie wtedy bez skali; w Fusion przeskaluj go według jednego zmierzonego wymiaru.
- **Telefon nie widzi komputera**: sprawdź zaporę Windows (port 8765 TCP i 8766 UDP) i czy telefon nie jest w sieci „gość”.
- Pełny log każdego skanu jest w panelu (przycisk **Log**) i w `pc/skany/<id>/log.txt`.
