package pl.przemek.skaner3d

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Bundle
import android.os.SystemClock
import android.util.Size
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.button.MaterialButton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.math.acos
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.sqrt

/** Ekran skanowania: podglad aparatu, automatyczne zdjecia przy obchodzeniu przedmiotu, mapa pokrycia. */
class SkanActivity : AppCompatActivity(), SensorEventListener {

    private lateinit var skan: Skan
    private lateinit var podglad: PreviewView
    private lateinit var pokrycie: PokrycieView
    private lateinit var tvLicznik: TextView
    private lateinit var tvPodpowiedz: TextView
    private lateinit var btnAuto: MaterialButton
    private lateinit var btnLatarka: MaterialButton
    private lateinit var blysk: View

    private var aparat: Camera? = null
    private var zdjecie: ImageCapture? = null
    private lateinit var czujniki: SensorManager

    // stan orientacji
    private val macierz = FloatArray(9)
    private var kierunek = floatArrayOf(0f, 1f, 0f)      // wektor patrzenia aparatu w swiecie
    private var azymutAbs = 0f
    private var wDol = 0f
    private var maOrientacje = false
    private var ostatniRuch = 0L                         // kiedy telefon ostatnio sie trzasl
    private var maZyroskop = false

    // stan zdjec
    private var auto = true
    private var zajety = false
    private var ostatnieZdjecie = 0L
    private var ostatniKierunek: FloatArray? = null
    private var startAzymut: Float? = null
    private var latarka = false
    private var liczbaZdjec = 0
    private val plikPokrycia get() = File(skan.katalog, "pokrycie.txt")

    private val prosbaAparat = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) uruchomAparat() else {
            Toast.makeText(this, "Bez dostępu do aparatu nie da się skanować", Toast.LENGTH_LONG).show()
            finish()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val kat = File(intent.getStringExtra("katalog") ?: run { finish(); return })
        skan = Skan.wczytaj(kat) ?: run { finish(); return }
        czujniki = getSystemService(SENSOR_SERVICE) as SensorManager
        liczbaZdjec = skan.zdjecia.size
        zbudujEkran()
        wczytajPokrycie()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            uruchomAparat()
        } else {
            prosbaAparat.launch(Manifest.permission.CAMERA)
        }
        lifecycleScope.launch {
            while (true) {
                petla()
                delay(120)
            }
        }
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    @SuppressLint("ClickableViewAccessibility")
    private fun zbudujEkran() {
        val korzen = FrameLayout(this)
        podglad = PreviewView(this).apply { scaleType = PreviewView.ScaleType.FILL_CENTER }
        korzen.addView(podglad, FrameLayout.LayoutParams(-1, -1))

        blysk = View(this).apply { setBackgroundColor(Color.WHITE); alpha = 0f }
        korzen.addView(blysk, FrameLayout.LayoutParams(-1, -1))

        val gora = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(180), dp(14))
            background = GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(Color.argb(200, 0, 0, 0), Color.TRANSPARENT)
            )
        }
        tvLicznik = TextView(this).apply {
            textSize = 22f; setTextColor(Color.WHITE); typeface = Typeface.DEFAULT_BOLD
        }
        tvPodpowiedz = TextView(this).apply { textSize = 15f; setTextColor(Color.rgb(255, 200, 160)) }
        gora.addView(tvLicznik)
        gora.addView(tvPodpowiedz)
        korzen.addView(gora, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))

        pokrycie = PokrycieView(this)
        korzen.addView(pokrycie, FrameLayout.LayoutParams(dp(150), dp(150), Gravity.TOP or Gravity.END).apply {
            topMargin = dp(12); rightMargin = dp(12)
        })

        val dol = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(12), dp(16), dp(12), dp(28))
            background = GradientDrawable(
                GradientDrawable.Orientation.BOTTOM_TOP,
                intArrayOf(Color.argb(210, 0, 0, 0), Color.TRANSPARENT)
            )
        }
        btnAuto = MaterialButton(this).apply { setOnClickListener { auto = !auto; odswiezPrzyciski() } }
        btnLatarka = MaterialButton(this).apply {
            setOnClickListener {
                latarka = !latarka
                aparat?.cameraControl?.enableTorch(latarka)
                odswiezPrzyciski()
            }
        }
        val migawka = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.WHITE)
                setStroke(dp(5), Color.rgb(255, 138, 61))
            }
            setOnClickListener { zrobZdjecie(reczne = true) }
        }
        val btnGotowe = MaterialButton(this).apply {
            text = "Gotowe"
            setOnClickListener { finish() }
        }
        val waga = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(4); marginEnd = dp(4) }
        dol.addView(btnAuto, LinearLayout.LayoutParams(waga))
        dol.addView(btnLatarka, LinearLayout.LayoutParams(waga))
        dol.addView(migawka, LinearLayout.LayoutParams(dp(76), dp(76)).apply { marginStart = dp(8); marginEnd = dp(8) })
        dol.addView(btnGotowe, LinearLayout.LayoutParams(waga))
        korzen.addView(dol, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))

        // dotknij podgladu = ustaw ostrosc w tym miejscu
        podglad.setOnTouchListener { v, e ->
            if (e.action == MotionEvent.ACTION_UP) {
                val punkt = podglad.meteringPointFactory.createPoint(e.x, e.y)
                aparat?.cameraControl?.startFocusAndMetering(
                    FocusMeteringAction.Builder(punkt).setAutoCancelDuration(4, TimeUnit.SECONDS).build()
                )
                v.performClick()
            }
            true
        }
        setContentView(korzen)
        odswiezPrzyciski()
    }

    private fun odswiezPrzyciski() {
        btnAuto.text = if (auto) "Auto: WŁ" else "Auto: WYŁ"
        btnLatarka.text = if (latarka) "Światło: WŁ" else "Światło"
    }

    private fun uruchomAparat() {
        val przyszly = ProcessCameraProvider.getInstance(this)
        przyszly.addListener({
            val dostawca = przyszly.get()
            val prev = Preview.Builder().build().also { it.setSurfaceProvider(podglad.surfaceProvider) }
            val rozdz = ResolutionSelector.Builder()
                .setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY)
                .setResolutionStrategy(
                    ResolutionStrategy(Size(4032, 3024), ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER)
                )
                .build()
            val cap = ImageCapture.Builder()
                .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                .setResolutionSelector(rozdz)
                .setJpegQuality(95)
                .build()
            try {
                dostawca.unbindAll()
                aparat = dostawca.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, prev, cap)
                zdjecie = cap
            } catch (e: Exception) {
                Toast.makeText(this, "Błąd aparatu: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }, ContextCompat.getMainExecutor(this))
    }

    // ------------------------------------------------------------------ czujniki
    override fun onResume() {
        super.onResume()
        czujniki.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)?.let {
            czujniki.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME)
        }
        val zyro = czujniki.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
        maZyroskop = zyro != null
        zyro?.let { czujniki.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME) }
    }

    override fun onPause() {
        super.onPause()
        czujniki.unregisterListener(this)
        skan.zapisz()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onSensorChanged(e: SensorEvent) {
        when (e.sensor.type) {
            Sensor.TYPE_ROTATION_VECTOR -> {
                SensorManager.getRotationMatrixFromVector(macierz, e.values)
                // aparat patrzy wzdluz -Z urzadzenia; macierz: urzadzenie -> swiat (wschod, polnoc, gora)
                val dx = -macierz[2]
                val dy = -macierz[5]
                val dz = -macierz[8]
                kierunek = floatArrayOf(dx, dy, dz)
                wDol = Math.toDegrees(asin((-dz).coerceIn(-1f, 1f).toDouble())).toFloat()
                azymutAbs = if (wDol > 60f) {
                    // patrzac z gory uzyj kierunku gornej krawedzi telefonu
                    Math.toDegrees(atan2(macierz[1].toDouble(), macierz[4].toDouble())).toFloat()
                } else {
                    Math.toDegrees(atan2(dx.toDouble(), dy.toDouble())).toFloat()
                }
                maOrientacje = true
            }
            Sensor.TYPE_GYROSCOPE -> {
                val w = sqrt(e.values[0] * e.values[0] + e.values[1] * e.values[1] + e.values[2] * e.values[2])
                if (w > 0.35f) ostatniRuch = SystemClock.elapsedRealtime()
            }
        }
    }

    private fun pasmo(): Int = when {
        wDol < 30f -> 0
        wDol < 60f -> 1
        else -> 2
    }

    private fun wzgledny(az: Float): Float = az - (startAzymut ?: az)

    private fun katMiedzy(a: FloatArray, b: FloatArray): Float {
        val d = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]).coerceIn(-1f, 1f)
        return Math.toDegrees(acos(d.toDouble())).toFloat()
    }

    // ------------------------------------------------------------------ petla automatycznych zdjec
    private fun petla() {
        val teraz = SystemClock.elapsedRealtime()
        val stabilny = !maZyroskop || teraz - ostatniRuch > 180
        if (maOrientacje) {
            pokrycie.aktywny = true
            pokrycie.kierunek = wzgledny(azymutAbs)
            pokrycie.pasmo = pasmo()
            pokrycie.invalidate()
        }
        val obrot = ostatniKierunek?.let { katMiedzy(it, kierunek) } ?: 999f
        if (auto && !zajety && zdjecie != null && stabilny && maOrientacje && obrot >= 6f && teraz - ostatnieZdjecie > 450) {
            zrobZdjecie(reczne = false)
        }
        val n = liczbaZdjec
        tvLicznik.text = String.format(Locale.getDefault(), "Zdjęcia: %d", n)
        tvPodpowiedz.text = when {
            zdjecie == null -> "Uruchamiam aparat..."
            !stabilny -> "Wolniej — trzymaj telefon stabilnie"
            n == 0 -> if (skan.tryb == "miejsce") "Kostka lub naklejka obok części? Celuj w część i powoli zmieniaj kąt"
                      else if (auto) "Skieruj aparat na przedmiot i powoli obchodź go dookoła" else "Naciśnij migawkę, żeby zrobić zdjęcie"
            skan.tryb == "miejsce" -> when {
                n < 25 -> "Przesuwaj telefon łukiem: z lewej, z prawej, z góry i z dołu. Markery mają być często w kadrze"
                n < 50 -> "Dobrze! Dorób ujęcia z bliska krawędzi i mocowań (zatrzaski, otwory)"
                else -> "Wystarczy. Naciśnij Gotowe (wyślesz w domu przez Wi-Fi)"
            }
            pokrycie.wypelnienie(0) < 0.75f -> "Okrąż przedmiot nisko, z boku (zewnętrzny pierścień)"
            pokrycie.wypelnienie(1) < 0.75f -> "Podnieś telefon i okrąż jeszcze raz z ukosa (~45°)"
            pokrycie.wypelnienie(2) < 0.4f -> "Na koniec kilka zdjęć z góry"
            else -> "Świetnie! Dorób zbliżenia detali albo naciśnij Gotowe"
        }
    }

    private fun zrobZdjecie(reczne: Boolean) {
        val cap = zdjecie ?: return
        if (zajety) return
        zajety = true
        val plik = skan.nastepnyPlik()
        val kierZdj = kierunek.copyOf()
        val azZdj = azymutAbs
        val pasZdj = pasmo()
        if (startAzymut == null) startAzymut = azZdj
        cap.takePicture(
            ImageCapture.OutputFileOptions.Builder(plik).build(),
            ContextCompat.getMainExecutor(this),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(wynik: ImageCapture.OutputFileResults) {
                    zajety = false
                    liczbaZdjec++
                    ostatnieZdjecie = SystemClock.elapsedRealtime()
                    ostatniKierunek = kierZdj
                    pokrycie.dodaj(pasZdj, wzgledny(azZdj))
                    plikPokrycia.appendText(String.format(Locale.US, "%d %.1f\n", pasZdj, azZdj))
                    lifecycleScope.launch(Dispatchers.IO) { Zdjecia.zmniejsz(plik) }
                    if (skan.status == "gotowe" || skan.status == "blad") {
                        skan.status = "nowy"
                    }
                    blysk.alpha = 0.5f
                    blysk.animate().alpha(0f).setDuration(180).start()
                    blysk.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
                }

                override fun onError(e: ImageCaptureException) {
                    zajety = false
                    ostatnieZdjecie = SystemClock.elapsedRealtime()
                    if (reczne) Toast.makeText(this@SkanActivity, "Błąd zdjęcia: ${e.message}", Toast.LENGTH_SHORT).show()
                }
            }
        )
    }

    private fun wczytajPokrycie() {
        if (!plikPokrycia.exists()) return
        plikPokrycia.readLines().forEach { l ->
            val p = l.trim().split(" ")
            if (p.size == 2) {
                val pas = p[0].toIntOrNull() ?: return@forEach
                val az = p[1].toFloatOrNull() ?: return@forEach
                if (startAzymut == null) startAzymut = az
                pokrycie.dodaj(pas, wzgledny(az))
            }
        }
    }
}
