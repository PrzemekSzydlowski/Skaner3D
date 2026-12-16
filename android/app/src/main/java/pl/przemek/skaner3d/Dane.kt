package pl.przemek.skaner3d

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class Ustawienia(ctx: Context) {
    private val p = ctx.getSharedPreferences("ustawienia", Context.MODE_PRIVATE)

    var serwer: String
        get() = p.getString("serwer", "") ?: ""
        set(v) {
            p.edit().putString("serwer", v).apply()
        }

    var jakosc: String
        get() = p.getString("jakosc", "srednia") ?: "srednia"
        set(v) {
            p.edit().putString("jakosc", v).apply()
        }

    /** "miejsce" = czesc zostaje na miejscu (np. w aucie) + naklejka, "mata" = czesc zdjeta, lezy na macie A4 */
    var tryb: String
        get() = p.getString("tryb", "miejsce") ?: "miejsce"
        set(v) {
            p.edit().putString("tryb", v).apply()
        }
}

/** Jeden skan = jeden folder ze zdjeciami + plik skan.json */
class Skan(val katalog: File) {
    var nazwa: String = ""
    var utworzono: Long = System.currentTimeMillis()
    var tryb: String = "miejsce"
    var serwerId: String? = null
    var wyslaneZdjecia: Int = 0
    var status: String = "nowy"      // nowy, wysylanie, w_kolejce, liczy, gotowe, blad
    var komunikat: String = ""
    var procent: Int = 0
    var wymiary: String = ""

    val zdjecia: List<File>
        get() = katalog.listFiles { f -> f.name.endsWith(".jpg") }?.sortedBy { it.name } ?: emptyList()

    val plikStl: File get() = File(katalog, "wynik.stl")

    fun zapisz() {
        val j = JSONObject()
        j.put("nazwa", nazwa)
        j.put("utworzono", utworzono)
        j.put("tryb", tryb)
        j.put("serwerId", serwerId ?: "")
        j.put("wyslaneZdjecia", wyslaneZdjecia)
        j.put("status", status)
        j.put("komunikat", komunikat)
        j.put("procent", procent)
        j.put("wymiary", wymiary)
        File(katalog, "skan.json").writeText(j.toString())
    }

    fun nastepnyPlik(): File {
        val n = (zdjecia.mapNotNull { it.name.removePrefix("img_").removeSuffix(".jpg").toIntOrNull() }.maxOrNull() ?: 0) + 1
        return File(katalog, String.format(Locale.US, "img_%04d.jpg", n))
    }

    companion object {
        fun wczytaj(kat: File): Skan? {
            val f = File(kat, "skan.json")
            if (!f.exists()) return null
            return try {
                val j = JSONObject(f.readText())
                Skan(kat).apply {
                    nazwa = j.optString("nazwa", kat.name)
                    utworzono = j.optLong("utworzono", kat.lastModified())
                    tryb = j.optString("tryb", if (j.optBoolean("mata", false)) "mata" else "miejsce")
                    serwerId = j.optString("serwerId", "").ifEmpty { null }
                    wyslaneZdjecia = j.optInt("wyslaneZdjecia", 0)
                    status = j.optString("status", "nowy")
                    komunikat = j.optString("komunikat", "")
                    procent = j.optInt("procent", 0)
                    wymiary = j.optString("wymiary", "")
                }
            } catch (e: Exception) {
                null
            }
        }
    }
}

object Magazyn {
    fun glowny(ctx: Context): File = File(ctx.filesDir, "skany").apply { mkdirs() }

    fun lista(ctx: Context): List<Skan> =
        (glowny(ctx).listFiles()?.filter { it.isDirectory }?.mapNotNull { Skan.wczytaj(it) } ?: emptyList())
            .sortedByDescending { it.utworzono }

    fun nowy(ctx: Context, tryb: String): Skan {
        val teraz = Date()
        val id = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(teraz)
        val kat = File(glowny(ctx), id).apply { mkdirs() }
        return Skan(kat).apply {
            nazwa = "Skan " + SimpleDateFormat("dd.MM HH:mm", Locale.getDefault()).format(teraz)
            this.tryb = tryb
            zapisz()
        }
    }
}
