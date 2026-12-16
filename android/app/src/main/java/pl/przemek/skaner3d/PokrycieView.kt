package pl.przemek.skaner3d

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.view.View
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * Mapa pokrycia: 3 pierscienie (zewn. = zdjecia z boku, srodek = z ukosa, wewn. = z gory),
 * kazdy podzielony na 24 sektory po 15 stopni wokol przedmiotu.
 */
class PokrycieView(ctx: Context) : View(ctx) {
    companion object {
        const val SEKTORY = 24
        const val PASMA = 3
    }

    val licznik = Array(PASMA) { IntArray(SEKTORY) }
    var kierunek: Float = 0f          // aktualny kierunek telefonu (stopnie, wzgledem startu)
    var pasmo: Int = 0                // aktualne pasmo (0 bok, 1 ukos, 2 gora)
    var aktywny = false

    private val pedzel = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.BUTT }
    private val wskaznik = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; style = Paint.Style.FILL }
    private val tlo = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.argb(140, 0, 0, 0) }
    private val prost = RectF()

    fun dodaj(pasmo: Int, kier: Float) {
        val s = sektor(kier)
        licznik[pasmo.coerceIn(0, PASMA - 1)][s]++
        invalidate()
    }

    fun sektor(kier: Float): Int = (((kier % 360f) + 360f) % 360f / (360f / SEKTORY)).toInt().coerceIn(0, SEKTORY - 1)

    /** Ulamek zapelnionych sektorow w pasmie. */
    fun wypelnienie(p: Int): Float = licznik[p].count { it > 0 } / SEKTORY.toFloat()

    override fun onDraw(c: Canvas) {
        val r = min(width, height) / 2f
        val cx = width / 2f
        val cy = height / 2f
        c.drawCircle(cx, cy, r, tlo)
        val grubosc = r * 0.22f
        pedzel.strokeWidth = grubosc * 0.86f
        val krok = 360f / SEKTORY
        for (p in 0 until PASMA) {
            val promien = r - grubosc * (p + 0.7f)
            prost.set(cx - promien, cy - promien, cx + promien, cy + promien)
            for (s in 0 until SEKTORY) {
                val n = licznik[p][s]
                pedzel.color = when {
                    n >= 2 -> Color.rgb(76, 195, 138)
                    n == 1 -> Color.rgb(255, 138, 61)
                    else -> Color.argb(70, 255, 255, 255)
                }
                // 0 stopni u gory, zgodnie z ruchem wskazowek
                c.drawArc(prost, -90f + s * krok + 1f, krok - 2f, false, pedzel)
            }
        }
        if (aktywny) {
            val promien = r - grubosc * (pasmo + 0.7f)
            val kat = Math.toRadians((kierunek - 90f).toDouble())
            c.drawCircle(
                cx + (promien * cos(kat)).toFloat(),
                cy + (promien * sin(kat)).toFloat(),
                grubosc * 0.38f, wskaznik
            )
        }
    }
}
