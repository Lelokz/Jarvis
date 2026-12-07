package com.lelokz.jarvis

import kotlin.math.abs
import kotlin.math.log2
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/**
 * A voz mais alta sem chiado (07/12/2026, o Léo: "muito baixa mesmo com o som
 * no máximo"). `porcento` é o quanto SOA: 120 = soa uns 20% mais alto (+2,6 dB;
 * dobrar o que se ouve pede +10 dB). O pico que passaria do limite abaixa só
 * naquele instante, com a subida e a descida suaves, em vez de estourar.
 */
object Ganho {
    private const val TETO = 0.97f * 32767f

    fun aplicar(pcm: ByteArray, taxa: Int, porcento: Int): ByteArray {
        if (porcento == 100 || pcm.size < 2) return pcm
        val ganho = if (porcento <= 0) 0f else 10.0.pow(10.0 * log2(porcento / 100.0) / 20.0).toFloat()
        val n = pcm.size / 2
        val x = FloatArray(n) { ((pcm[2 * it + 1].toInt() shl 8) or (pcm[2 * it].toInt() and 0xff)).toShort() * ganho }
        val passo = max(1, taxa / 200)   // 5 ms
        val blocos = (n + passo - 1) / passo
        // Quanto cada bloco precisa abaixar para o pico dele caber.
        val cabe = FloatArray(blocos) { b ->
            var pico = 0f
            for (i in b * passo until min(n, (b + 1) * passo)) pico = max(pico, abs(x[i]))
            if (pico > TETO) TETO / pico else 1f
        }
        // Já abaixado ANTES do pico, e voltando devagar (~60 ms).
        val alvo = FloatArray(blocos) { min(cabe[it], min(cabe[max(0, it - 1)], cabe[min(blocos - 1, it + 1)])) }
        for (b in 1 until blocos) alvo[b] = min(alvo[b], alvo[b - 1] + 0.08f)
        val saida = ByteArray(pcm.size)
        for (i in 0 until n) {
            val b = i / passo
            val de = alvo[b]
            val ate = alvo[min(blocos - 1, b + 1)]
            val g = de + (ate - de) * (i % passo) / passo
            val v = (x[i] * g).toInt().coerceIn(-32768, 32767)
            saida[2 * i] = v.toByte()
            saida[2 * i + 1] = (v shr 8).toByte()
        }
        return saida
    }
}
