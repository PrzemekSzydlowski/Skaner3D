package pl.przemek.skaner3d

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit

/** Komunikacja z programem Skaner3D na komputerze. */
object Api {
    private val klient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(180, TimeUnit.SECONDS)
        .build()

    private val JSON_TYP = "application/json; charset=utf-8".toMediaType()

    fun baza(adres: String): String {
        var a = adres.trim().trimEnd('/')
        if (!a.startsWith("http://") && !a.startsWith("https://")) a = "http://$a"
        val bezSchematu = a.substringAfter("://")
        if (!Regex(":\\d+$").containsMatchIn(bezSchematu)) a += ":8765"
        return a
    }

    private fun wykonaj(req: Request): String {
        klient.newCall(req).execute().use { r ->
            val tekst = r.body?.string() ?: ""
            if (!r.isSuccessful) throw IOException("Serwer: HTTP ${r.code}")
            return tekst
        }
    }

    private fun get(url: String) = JSONObject(wykonaj(Request.Builder().url(url).build()))

    private fun post(url: String, json: JSONObject = JSONObject()) =
        JSONObject(wykonaj(Request.Builder().url(url).post(json.toString().toRequestBody(JSON_TYP)).build()))

    suspend fun ping(adres: String): JSONObject = withContext(Dispatchers.IO) { get("${baza(adres)}/api/ping") }

    suspend fun noweZadanie(adres: String, nazwa: String, tryb: String, jakosc: String): String =
        withContext(Dispatchers.IO) {
            val j = JSONObject().put("nazwa", nazwa).put("tryb", tryb).put("jakosc", jakosc)
            post("${baza(adres)}/api/zadania", j).getString("id")
        }

    suspend fun wyslijZdjecia(adres: String, id: String, pliki: List<File>, postep: suspend (Int) -> Unit) =
        withContext(Dispatchers.IO) {
            var wyslane = 0
            for (paczka in pliki.chunked(3)) {
                val b = MultipartBody.Builder().setType(MultipartBody.FORM)
                for (f in paczka) b.addFormDataPart("plik", f.name, f.asRequestBody("image/jpeg".toMediaType()))
                var proba = 0
                while (true) {
                    try {
                        wykonaj(Request.Builder().url("${baza(adres)}/api/zadania/$id/zdjecia").post(b.build()).build())
                        break
                    } catch (e: IOException) {
                        proba++
                        if (proba >= 3) throw e
                        Thread.sleep(1500)
                    }
                }
                wyslane += paczka.size
                withContext(Dispatchers.Main) { postep(wyslane) }
            }
        }

    suspend fun licz(adres: String, id: String, jakosc: String): JSONObject = withContext(Dispatchers.IO) {
        post("${baza(adres)}/api/zadania/$id/licz", JSONObject().put("jakosc", jakosc))
    }

    suspend fun stan(adres: String, id: String): JSONObject = withContext(Dispatchers.IO) {
        get("${baza(adres)}/api/zadania/$id")
    }

    suspend fun pobierzStl(adres: String, id: String, cel: File) = withContext(Dispatchers.IO) {
        val req = Request.Builder().url("${baza(adres)}/api/zadania/$id/wynik.stl").build()
        klient.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw IOException("Serwer: HTTP ${r.code}")
            val tmp = File(cel.parentFile, cel.name + ".tmp")
            r.body!!.byteStream().use { wej -> tmp.outputStream().use { wej.copyTo(it) } }
            tmp.renameTo(cel)
        }
    }

    /** Szuka komputera z programem Skaner3D w tej samej sieci Wi-Fi (broadcast UDP). */
    suspend fun szukaj(): String? = withContext(Dispatchers.IO) {
        try {
            DatagramSocket().use { s ->
                s.broadcast = true
                s.soTimeout = 1500
                val dane = "SKANER3D?".toByteArray()
                repeat(2) {
                    s.send(DatagramPacket(dane, dane.size, InetAddress.getByName("255.255.255.255"), 8766))
                }
                val buf = ByteArray(256)
                val pakiet = DatagramPacket(buf, buf.size)
                try {
                    s.receive(pakiet)
                    val czesci = String(pakiet.data, 0, pakiet.length).split(" ")
                    if (czesci.size >= 2 && czesci[0] == "SKANER3D") "${pakiet.address.hostAddress}:${czesci[1]}" else null
                } catch (e: SocketTimeoutException) {
                    null
                }
            }
        } catch (e: Exception) {
            null
        }
    }

    fun opisRaportu(stan: JSONObject): String {
        val r = stan.optJSONObject("raport") ?: return ""
        val w: JSONArray = r.optJSONArray("wymiary") ?: return ""
        val jedn = if (r.optString("jednostki") == "mm") "mm" else "(bez skali)"
        return String.format(
            java.util.Locale.US, "%.1f × %.1f × %.1f %s",
            w.optDouble(0), w.optDouble(1), w.optDouble(2), jedn
        )
    }
}
