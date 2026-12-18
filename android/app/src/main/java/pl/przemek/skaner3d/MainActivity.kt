package pl.przemek.skaner3d

import android.content.ContentValues
import android.content.Intent
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.google.android.material.button.MaterialButton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.coroutines.launch
import java.io.File

class MainActivity : AppCompatActivity() {

    private lateinit var ust: Ustawienia
    private lateinit var tvSerwer: TextView
    private lateinit var etAdres: EditText
    private lateinit var lista: LinearLayout
    private val wysylane = mutableSetOf<String>()        // katalogi skanow wysylanych teraz
    private val postepWysylania = mutableMapOf<String, Int>()

    private val POMARANCZ = Color.rgb(255, 138, 61)
    private val KARTA = Color.rgb(24, 29, 32)
    private val SZARY = Color.rgb(140, 152, 158)
    private val TRYBY = listOf("miejsce", "mata")
    private val TRYBY_OPIS = listOf("Na swoim miejscu, np. w aucie (naklejka lub kostka)", "Zdjęta, leży na macie A4")
    private val JAKOSCI = listOf("szybka", "srednia", "wysoka")
    private val JAKOSCI_OPIS = listOf("Szybka (podgląd)", "Średnia (zalecana)", "Wysoka (wolno, detale)")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ust = Ustawienia(this)
        zbudujEkran()
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                if (ust.serwer.isBlank()) szukajSerwera() else sprawdzSerwer()
                while (true) {
                    aktualizujZdalne()
                    delay(3000)
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        odswiezListe()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun karta(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(16), dp(14), dp(16), dp(14))
        background = GradientDrawable().apply { setColor(KARTA); cornerRadius = dp(14).toFloat() }
    }

    private fun lp(gora: Int = 12) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(gora) }

    private fun tekst(t: String, rozmiar: Float = 15f, kolor: Int = Color.WHITE, gruby: Boolean = false) =
        TextView(this).apply {
            text = t; textSize = rozmiar; setTextColor(kolor)
            if (gruby) typeface = Typeface.DEFAULT_BOLD
        }

    private fun przycisk(t: String, glowny: Boolean = false, klik: () -> Unit) = MaterialButton(this).apply {
        text = t
        isAllCaps = false
        if (!glowny) {
            setBackgroundColor(Color.rgb(38, 48, 52))
            setTextColor(Color.WHITE)
        }
        setOnClickListener { klik() }
    }

    // ------------------------------------------------------------------ ekran
    private fun zbudujEkran() {
        val przewijanie = ScrollView(this)
        val k = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(20), dp(16), dp(40))
        }
        przewijanie.addView(k)

        k.addView(tekst("SKANER 3D", 26f, POMARANCZ, true))
        k.addView(tekst("Zdjęcia telefonem → model STL na komputerze → Fusion 360", 13f, SZARY))

        // --- serwer
        val ks = karta()
        ks.addView(tekst("Komputer (program Skaner3D)", 16f, gruby = true))
        tvSerwer = tekst("Sprawdzam...", 13f, SZARY)
        ks.addView(tvSerwer, lp(4))
        etAdres = EditText(this).apply {
            hint = "np. 192.168.1.20:8765"
            setText(ust.serwer)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
        }
        ks.addView(etAdres, lp(6))
        val rzad = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        rzad.addView(przycisk("Szukaj w Wi-Fi") { lifecycleScope.launch { szukajSerwera() } },
            LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(6) })
        rzad.addView(przycisk("Połącz") {
            ust.serwer = etAdres.text.toString().trim()
            lifecycleScope.launch { sprawdzSerwer() }
        }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(6) })
        ks.addView(rzad, lp(6))
        k.addView(ks, lp(18))

        // --- ustawienia skanu
        val ku = karta()
        ku.addView(tekst("Ustawienia", 16f, gruby = true))
        ku.addView(tekst("Gdzie jest skanowana część?", 13f, SZARY), lp(8))
        val spTryb = Spinner(this).apply {
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, TRYBY_OPIS)
            setSelection(TRYBY.indexOf(ust.tryb).coerceAtLeast(0))
            onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: android.widget.AdapterView<*>?, v: View?, poz: Int, id: Long) {
                    ust.tryb = TRYBY[poz]
                }

                override fun onNothingSelected(p: android.widget.AdapterView<*>?) {}
            }
        }
        ku.addView(spTryb, lp(2))
        ku.addView(tekst("Jakość liczenia na komputerze:", 13f, SZARY), lp(8))
        val spinner = Spinner(this).apply {
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, JAKOSCI_OPIS)
            setSelection(JAKOSCI.indexOf(ust.jakosc).coerceAtLeast(0))
            onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: android.widget.AdapterView<*>?, v: View?, poz: Int, id: Long) {
                    ust.jakosc = JAKOSCI[poz]
                }

                override fun onNothingSelected(p: android.widget.AdapterView<*>?) {}
            }
        }
        ku.addView(spinner, lp(2))
        val rzadPdf = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        rzadPdf.addView(przycisk("Naklejki (PDF)") { otworzUrl("/naklejka.pdf") },
            LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(6) })
        rzadPdf.addView(przycisk("Mata A4 (PDF)") { otworzUrl("/mata.pdf") },
            LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(6) })
        ku.addView(rzadPdf, lp(6))
        k.addView(ku, lp(12))

        k.addView(przycisk("＋  NOWY SKAN", glowny = true) {
            val s = Magazyn.nowy(this, ust.tryb)
            otworzSkaner(s)
        }.apply { textSize = 18f; minimumHeight = dp(64) }, lp(18))

        k.addView(tekst("Część w aucie: połóż obok niej kostkę z markerami albo przyklej płasko małą naklejkę (daje wymiary w mm) · " +
                "celuj cały czas w część i obejdź ją z różnych stron i wysokości · dobre światło · " +
                "błyszczące posyp talkiem · 40–120 zdjęć. Wi-Fi niepotrzebne w aucie — wyślesz w domu.", 12f, SZARY), lp(8))

        k.addView(tekst("Twoje skany", 18f, gruby = true), lp(22))
        lista = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        k.addView(lista, lp(4))
        setContentView(przewijanie)
    }

    private fun otworzSkaner(s: Skan) {
        startActivity(Intent(this, SkanActivity::class.java).putExtra("katalog", s.katalog.absolutePath))
    }

    private fun otworzUrl(sciezka: String) {
        if (ust.serwer.isBlank()) {
            Toast.makeText(this, "Najpierw połącz się z komputerem", Toast.LENGTH_SHORT).show(); return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Api.baza(ust.serwer) + sciezka)))
        } catch (e: Exception) {
            Toast.makeText(this, "Brak przeglądarki", Toast.LENGTH_SHORT).show()
        }
    }

    // ------------------------------------------------------------------ serwer
    private suspend fun szukajSerwera() {
        tvSerwer.text = "Szukam komputera w sieci Wi-Fi..."
        val adres = Api.szukaj()
        if (adres != null) {
            ust.serwer = adres
            etAdres.setText(adres)
            sprawdzSerwer()
        } else {
            tvSerwer.text = "Nie znaleziono. Uruchom program na PC (start_windows.bat) i wpisz adres pokazany w jego oknie."
            tvSerwer.setTextColor(Color.rgb(255, 93, 93))
        }
    }

    private suspend fun sprawdzSerwer() {
        if (ust.serwer.isBlank()) {
            tvSerwer.text = "Wpisz adres komputera albo naciśnij Szukaj"; return
        }
        try {
            val p = Api.ping(ust.serwer)
            val braki = mutableListOf<String>()
            if (!p.optBoolean("colmap")) braki.add("COLMAP")
            if (!p.optBoolean("openmvs") && !p.optBoolean("cuda")) braki.add("OpenMVS")
            tvSerwer.text = "Połączono: ${p.optString("nazwa")} (${ust.serwer})" +
                    (if (p.optBoolean("cuda")) " · CUDA" else "") +
                    (if (braki.isNotEmpty()) "\nNa komputerze brakuje: ${braki.joinToString()} — zobacz README" else "")
            tvSerwer.setTextColor(if (braki.isEmpty()) Color.rgb(76, 195, 138) else Color.rgb(255, 200, 120))
        } catch (e: Exception) {
            tvSerwer.text = "Brak połączenia z ${ust.serwer}. Czy telefon i komputer są w tej samej sieci Wi-Fi, a program działa?"
            tvSerwer.setTextColor(Color.rgb(255, 93, 93))
        }
    }

    private suspend fun aktualizujZdalne() {
        if (ust.serwer.isBlank()) return
        var zmiana = false
        for (s in Magazyn.lista(this)) {
            val id = s.serwerId ?: continue
            if (s.status != "w_kolejce" && s.status != "liczy") continue
            try {
                val st = Api.stan(ust.serwer, id)
                val nowy = st.optString("status")
                s.procent = st.optInt("procent")
                s.komunikat = if (nowy == "blad") st.optString("blad") else st.optString("komunikat")
                if (nowy == "gotowe") {
                    s.wymiary = Api.opisRaportu(st)
                    try {
                        Api.pobierzStl(ust.serwer, id, s.plikStl)
                    } catch (e: Exception) {
                        s.komunikat = "Model gotowy, ale nie udało się pobrać STL: ${e.message}"
                    }
                }
                if (nowy in listOf("w_kolejce", "liczy", "gotowe", "blad")) s.status = nowy
                s.zapisz()
                zmiana = true
            } catch (e: Exception) {
                // serwer chwilowo niedostepny - sprobuj pozniej
            }
        }
        if (zmiana) odswiezListe()
    }

    // ------------------------------------------------------------------ wysylanie
    private fun wyslijILicz(s: Skan) {
        if (ust.serwer.isBlank()) {
            Toast.makeText(this, "Najpierw połącz się z komputerem", Toast.LENGTH_SHORT).show(); return
        }
        val zdjecia = s.zdjecia
        if (zdjecia.size < 10) {
            Toast.makeText(this, "Za mało zdjęć (${zdjecia.size}). Zrób co najmniej 25–30.", Toast.LENGTH_LONG).show(); return
        }
        val klucz = s.katalog.absolutePath
        if (klucz in wysylane) return
        wysylane.add(klucz)
        lifecycleScope.launch {
            try {
                val id = s.serwerId
                // zdjecia juz sa na komputerze? (inny komputer/nowa kopia programu ich nie ma -> wyslij od nowa)
                val juzSa = id != null && s.wyslaneZdjecia == zdjecia.size && try {
                    Api.stan(ust.serwer, id); true
                } catch (e: Exception) {
                    false
                }
                if (juzSa) {
                    Api.licz(ust.serwer, id!!, ust.jakosc)
                } else {
                    s.status = "wysylanie"; s.komunikat = "Zmniejszam zdjęcia..."; s.zapisz(); odswiezListe()
                    withContext(Dispatchers.IO) { zdjecia.forEach { Zdjecia.zmniejsz(it) } }
                    s.komunikat = "Wysyłam zdjęcia..."; s.zapisz(); odswiezListe()
                    val nowe = Api.noweZadanie(ust.serwer, s.nazwa, s.tryb, ust.jakosc)
                    s.serwerId = nowe
                    s.wyslaneZdjecia = 0
                    s.zapisz()
                    Api.wyslijZdjecia(ust.serwer, nowe, zdjecia) { n ->
                        postepWysylania[klucz] = n * 100 / zdjecia.size
                        odswiezListe()
                    }
                    s.wyslaneZdjecia = zdjecia.size
                    Api.licz(ust.serwer, nowe, ust.jakosc)
                }
                s.status = "w_kolejce"; s.komunikat = "Czeka na liczenie"; s.procent = 0
                s.plikStl.delete()
                s.zapisz()
            } catch (e: Exception) {
                s.status = "blad"; s.komunikat = "Wysyłanie nie powiodło się: ${e.message}"; s.zapisz()
            } finally {
                wysylane.remove(klucz)
                postepWysylania.remove(klucz)
                odswiezListe()
            }
        }
    }

    // ------------------------------------------------------------------ STL
    private fun udostepnij(s: Skan) {
        val f = s.plikStl
        if (!f.exists()) return
        val kopia = File(s.katalog, bezpiecznaNazwa(s.nazwa) + ".stl")
        f.copyTo(kopia, overwrite = true)
        val uri = FileProvider.getUriForFile(this, "$packageName.pliki", kopia)
        val i = Intent(Intent.ACTION_SEND).apply {
            type = "application/octet-stream"
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, s.nazwa)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        startActivity(Intent.createChooser(i, "Wyślij model STL"))
    }

    private fun zapiszWPobranych(s: Skan) {
        if (Build.VERSION.SDK_INT < 29) return
        val wart = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, bezpiecznaNazwa(s.nazwa) + ".stl")
            put(MediaStore.Downloads.MIME_TYPE, "application/octet-stream")
        }
        val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, wart)
        if (uri == null) {
            Toast.makeText(this, "Nie udało się zapisać", Toast.LENGTH_SHORT).show(); return
        }
        contentResolver.openOutputStream(uri)?.use { wy -> s.plikStl.inputStream().use { it.copyTo(wy) } }
        Toast.makeText(this, "Zapisano w Pobranych", Toast.LENGTH_SHORT).show()
    }

    /** Kopiuje zdjecia skanu do Galerii (Obrazy/Skaner3D/<nazwa>), skad mozna je skopiowac kablem na komputer. */
    private fun zdjeciaDoGalerii(s: Skan) {
        if (Build.VERSION.SDK_INT < 29) return
        val folder = "Pictures/Skaner3D/" + bezpiecznaNazwa(s.nazwa)
        Toast.makeText(this, "Kopiuję zdjęcia do Galerii...", Toast.LENGTH_SHORT).show()
        lifecycleScope.launch {
            val ile = withContext(Dispatchers.IO) {
                var n = 0
                for (f in s.zdjecia) {
                    Zdjecia.zmniejsz(f)
                    val wart = ContentValues().apply {
                        put(MediaStore.Images.Media.DISPLAY_NAME, f.name)
                        put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                        put(MediaStore.Images.Media.RELATIVE_PATH, folder)
                    }
                    val uri = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, wart) ?: continue
                    contentResolver.openOutputStream(uri)?.use { wy -> f.inputStream().use { it.copyTo(wy) } }
                    n++
                }
                n
            }
            AlertDialog.Builder(this@MainActivity)
                .setTitle("Zdjęcia w Galerii")
                .setMessage("Skopiowano $ile zdjęć do folderu:\nPamięć wewnętrzna → $folder\n\n" +
                        "Podłącz telefon kablem (tryb: przesyłanie plików), skopiuj ten folder na komputer " +
                        "i przeciągnij zdjęcia na panel Skaner3D w przeglądarce (localhost:8765).")
                .setPositiveButton("OK", null)
                .show()
        }
    }

    private fun bezpiecznaNazwa(n: String) =
        n.map { if (it.isLetterOrDigit() || it == '-' || it == '_') it else '_' }.joinToString("").ifEmpty { "skan" }

    private fun zmienNazwe(s: Skan) {
        val et = EditText(this).apply { setText(s.nazwa); setSingleLine() }
        AlertDialog.Builder(this)
            .setTitle("Nazwa skanu")
            .setView(et)
            .setPositiveButton("Zapisz") { _, _ ->
                s.nazwa = et.text.toString().trim().ifEmpty { s.nazwa }
                s.zapisz(); odswiezListe()
            }
            .setNegativeButton("Anuluj", null)
            .show()
    }

    private fun usun(s: Skan) {
        AlertDialog.Builder(this)
            .setTitle("Usunąć skan?")
            .setMessage("„${s.nazwa}” razem ze zdjęciami zostanie usunięty z telefonu.")
            .setPositiveButton("Usuń") { _, _ -> s.katalog.deleteRecursively(); odswiezListe() }
            .setNegativeButton("Anuluj", null)
            .show()
    }

    // ------------------------------------------------------------------ lista skanow
    private val miniatury = mutableMapOf<String, android.graphics.Bitmap?>()

    private fun miniatura(f: File): android.graphics.Bitmap? =
        miniatury.getOrPut(f.absolutePath) { wczytajMiniature(f) }

    private fun wczytajMiniature(f: File): android.graphics.Bitmap? {
        val opcje = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.absolutePath, opcje)
        var probka = 1
        while (opcje.outWidth / probka > 320) probka *= 2
        return BitmapFactory.decodeFile(f.absolutePath, BitmapFactory.Options().apply { inSampleSize = probka })
    }

    private fun odswiezListe() {
        if (!::lista.isInitialized) return
        lista.removeAllViews()
        val skany = Magazyn.lista(this)
        if (skany.isEmpty()) {
            lista.addView(tekst("Brak skanów. Naciśnij „Nowy skan”.", 14f, SZARY), lp(8))
            return
        }
        for (s in skany) {
            val klucz = s.katalog.absolutePath
            val zdj = s.zdjecia
            val k = karta()
            val gora = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            val img = ImageView(this).apply {
                scaleType = ImageView.ScaleType.CENTER_CROP
                zdj.firstOrNull()?.let { setImageBitmap(miniatura(it)) }
                background = GradientDrawable().apply { setColor(Color.BLACK); cornerRadius = dp(8).toFloat() }
                clipToOutline = true
            }
            gora.addView(img, LinearLayout.LayoutParams(dp(84), dp(64)))
            val opis = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0) }
            opis.addView(tekst(s.nazwa, 16f, gruby = true).apply { setOnClickListener { zmienNazwe(s) } })
            val statusTxt = when {
                klucz in wysylane -> "Wysyłanie ${postepWysylania[klucz] ?: 0}%"
                s.status == "nowy" -> "Gotowy do wysłania"
                s.status == "wysylanie" -> "Wysyłanie przerwane"
                s.status == "w_kolejce" -> "W kolejce na komputerze"
                s.status == "liczy" -> "Liczy się: ${s.procent}%"
                s.status == "gotowe" -> "Model gotowy" + if (s.wymiary.isNotEmpty()) ": ${s.wymiary}" else ""
                s.status == "blad" -> "Błąd"
                else -> s.status
            }
            opis.addView(tekst("${zdj.size} zdjęć · $statusTxt", 13f,
                if (s.status == "gotowe") Color.rgb(76, 195, 138) else SZARY))
            gora.addView(opis, LinearLayout.LayoutParams(0, -2, 1f))
            k.addView(gora)

            val liczy = s.status == "liczy" || s.status == "w_kolejce" || klucz in wysylane
            if (liczy) {
                val pasek = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
                    max = 100
                    progress = if (klucz in wysylane) postepWysylania[klucz] ?: 0 else s.procent
                    isIndeterminate = s.status == "w_kolejce" && klucz !in wysylane
                }
                k.addView(pasek, lp(8))
            }
            if (s.komunikat.isNotEmpty() && (liczy || s.status == "blad")) {
                k.addView(tekst(s.komunikat, 12f, if (s.status == "blad") Color.rgb(255, 93, 93) else SZARY), lp(4))
            }

            val przyciski = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            fun dodaj(t: String, glowny: Boolean = false, akcja: () -> Unit) {
                przyciski.addView(przycisk(t, glowny, akcja),
                    LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(8) })
            }
            if (!liczy) {
                if (s.status == "gotowe" && s.plikStl.exists()) {
                    dodaj("Wyślij STL", true) { udostepnij(s) }
                    if (Build.VERSION.SDK_INT >= 29) dodaj("Zapisz w Pobranych") { zapiszWPobranych(s) }
                    if (Build.VERSION.SDK_INT >= 29) dodaj("Zdjęcia do Galerii") { zdjeciaDoGalerii(s) }
                    dodaj("Podgląd 3D") { otworzUrl("/podglad/${s.serwerId}") }
                    dodaj("Licz znowu") { wyslijILicz(s) }
                } else {
                    dodaj("Wyślij i licz", true) { wyslijILicz(s) }
                    if (Build.VERSION.SDK_INT >= 29) dodaj("Zdjęcia do Galerii (kabel)") { zdjeciaDoGalerii(s) }
                }
                dodaj("Dodaj zdjęcia") { otworzSkaner(s) }
                dodaj("Usuń") { usun(s) }
            } else if (s.serwerId != null && klucz !in wysylane) {
                dodaj("Podgląd na PC") { otworzUrl("/") }
            }
            if (przyciski.childCount > 0) {
                val hs = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
                hs.addView(przyciski)
                k.addView(hs, lp(10))
            }
            lista.addView(k, lp(10))
        }
    }
}
