package com.lelokz.jarvis

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.compose.runtime.mutableStateMapOf
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * O app se atualiza sozinho (beta 0.10.0): baixa o APK novo da porta remota e
 * entrega ao instalador do Android. Fica só o "Atualizar este app?" do
 * sistema, que nenhum app pode pular. Antes era o Chrome baixando, com os
 * avisos de "app desconhecido" a cada vez (pedido do Léo, 23/10/2026).
 */
object Atualizador {
    private val cliente = OkHttpClient.Builder().callTimeout(3, TimeUnit.MINUTES).build()
    private val principal = Handler(Looper.getMainLooper())

    // A ordem que o Léo pediu (14/11/2026): baixou → o Android pergunta "Instalar?" →
    // SÓ depois do toque dele aparece "Instalando…". A notificação "Atualização pendente"
    // só vem se passar 1 minuto e ele não tiver respondido (sinal de que o aviso do
    // Android não abriu). Antes os dois apareciam na hora em que o download acabava.
    /** pacote → "baixado" (esperando o toque em Instalar) ou "instalando" (ele tocou). */
    val fase = mutableStateMapOf<String, String>()
    const val ESPERA_DO_TOQUE_MS = 60_000L
    private val confirmacoes = mutableMapOf<String, Intent>()   // a tela "Instalar?" do Android
    private val lembretes = mutableMapOf<String, Runnable>()
    private val progressoNoPedido = mutableMapOf<Int, Float>()   // sessão → progresso quando o Android perguntou
    private val ultimoProgresso = mutableMapOf<Int, Float>()

    /** Roda na thread principal. */
    private fun naPrincipal(f: () -> Unit) {
        if (Looper.myLooper() == Looper.getMainLooper()) f() else principal.post(f)
    }

    /** O Android quer o toque dele: abre a tela e só avisa depois de 1 minuto sem resposta. */
    fun pediuConfirmacao(c: Context, pacote: String, sessao: Int, confirmar: Intent) = naPrincipal {
        confirmacoes[pacote] = confirmar
        progressoNoPedido[sessao] = ultimoProgresso[sessao] ?: 0f
        if (fase[pacote] != "instalando") fase[pacote] = "baixado"
        lembretes.remove(pacote)?.let { principal.removeCallbacks(it) }
        val lembrete = Runnable {
            lembretes.remove(pacote)
            if (fase[pacote] == "baixado") ResultadoDaInstalacao.notificar(c.applicationContext, confirmar)
        }
        lembretes[pacote] = lembrete
        principal.postDelayed(lembrete, ESPERA_DO_TOQUE_MS)
        try { c.startActivity(confirmar) } catch (e: Exception) { }
    }

    /** Tocou no retângulo com o download pronto: abre de novo o "Instalar?" do Android. */
    fun abrirConfirmacao(c: Context, pacote: String) {
        val confirmar = confirmacoes[pacote] ?: return
        try { c.startActivity(confirmar) } catch (e: Exception) { }
    }

    private fun parouDeEsperar(c: Context, pacote: String) {
        lembretes.remove(pacote)?.let { principal.removeCallbacks(it) }
        c.getSystemService(android.app.NotificationManager::class.java)?.cancel(ResultadoDaInstalacao.NOTIFICACAO)
    }

    /** Ele tocou em Instalar (o Android começou a instalar de verdade). */
    private fun tocouEmInstalar(c: Context, pacote: String) {
        if (fase[pacote] != "baixado") return
        fase[pacote] = "instalando"
        parouDeEsperar(c, pacote)
    }

    /** Cancelou, falhou ou terminou: limpa tudo. */
    fun acabou(c: Context, pacote: String) = naPrincipal {
        fase.remove(pacote)
        confirmacoes.remove(pacote)
        parouDeEsperar(c, pacote)
    }

    /** Fica de olho na sessão: o progresso só anda depois que ele toca em Instalar. */
    private fun vigiar(c: Context, instalador: PackageInstaller, id: Int, pacote: String) {
        instalador.registerSessionCallback(object : PackageInstaller.SessionCallback() {
            override fun onCreated(sessao: Int) {}
            override fun onBadgingChanged(sessao: Int) {}
            override fun onActiveChanged(sessao: Int, ativa: Boolean) {}
            override fun onProgressChanged(sessao: Int, progresso: Float) {
                if (sessao != id) return
                ultimoProgresso[sessao] = progresso
                val antes = progressoNoPedido[sessao] ?: return   // o Android ainda não perguntou
                if (progresso > antes + 0.005f) tocouEmInstalar(c, pacote)
            }
            override fun onFinished(sessao: Int, deuCerto: Boolean) {
                if (sessao != id) return
                instalador.unregisterSessionCallback(this)
                progressoNoPedido.remove(sessao); ultimoProgresso.remove(sessao)
                acabou(c, pacote)
            }
        }, principal)
    }

    /** O Android deixa o Jarvis instalar? Na primeira vez, não: abre o ajuste dele. */
    fun podeInstalar(c: Context): Boolean {
        if (c.packageManager.canRequestPackageInstalls()) return true
        c.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${c.packageName}"))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        return false
    }

    /** Baixa e manda instalar. Roda fora da thread principal. Devolve o erro, ou "" se foi. */
    // `apk` e `pacote`: o app do Painel do Canal se instala pelo mesmo caminho (app beta 0.23.0).
    fun baixarEInstalar(c: Context, base: String, apk: String = "jarvis.apk", pacote: String = c.packageName,
                        progresso: (Float) -> Unit): String {
        val arquivo = File(c.cacheDir, apk)
        try {
            cliente.newCall(Request.Builder().url("${base.trimEnd('/')}/$apk").build()).execute().use { r ->
                if (!r.isSuccessful) return "O PC não entregou o app (${r.code})."
                val corpo = r.body ?: return "Veio vazio."
                val total = corpo.contentLength()
                var baixado = 0L
                var ultimo = -1
                arquivo.outputStream().use { saida ->
                    corpo.byteStream().use { entrada ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            val n = entrada.read(buffer)
                            if (n < 0) break
                            saida.write(buffer, 0, n)
                            baixado += n
                            val pct = if (total > 0) (baixado * 100 / total).toInt() else -1
                            if (pct != ultimo) { ultimo = pct; if (pct >= 0) progresso(pct / 100f) }
                        }
                    }
                }
            }
        } catch (e: Exception) {
            return "Sem conexão com o PC."
        }
        return try {
            val instalador = c.packageManager.packageInstaller
            val parametros = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
                .apply { setAppPackageName(pacote) }
            val id = instalador.createSession(parametros)
            naPrincipal { vigiar(c.applicationContext, instalador, id, pacote) }
            instalador.openSession(id).use { sessao ->
                sessao.openWrite(apk.removeSuffix(".apk"), 0, arquivo.length()).use { saida ->
                    arquivo.inputStream().use { it.copyTo(saida) }
                    sessao.fsync(saida)
                }
                // Mutável: o instalador põe o resultado nos extras.
                val resposta = PendingIntent.getBroadcast(c, id, Intent(c, ResultadoDaInstalacao::class.java)
                    .putExtra("pacote", pacote).putExtra("sessao", id),
                    PendingIntent.FLAG_UPDATE_CURRENT or
                        (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0))
                sessao.commit(resposta.intentSender)
            }
            naPrincipal { if (fase[pacote] == null) fase[pacote] = "baixado" }
            ""
        } catch (e: Exception) {
            "Não deu pra instalar (${e.message})."
        } finally {
            arquivo.delete()
        }
    }
}

/** O instalador responde aqui: precisa da confirmação do Léo, deu certo ou falhou. */
class ResultadoDaInstalacao : BroadcastReceiver() {
  companion object {
    const val NOTIFICACAO = 79

    /** Só chamada depois de 1 minuto sem ele responder ao "Instalar?" do Android. */
    fun notificar(c: Context, confirmar: Intent) {
        val gerente = c.getSystemService(android.app.NotificationManager::class.java)
        gerente.createNotificationChannel(android.app.NotificationChannel("atualizacao", "Atualização do app",
            android.app.NotificationManager.IMPORTANCE_HIGH))
        val abrir = PendingIntent.getActivity(c, 5, confirmar, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val aviso = android.app.Notification.Builder(c, "atualizacao")
            .setContentTitle("Atualização pendente")
            .setContentText("O aviso de instalar não abriu. Toca pra instalar")
            .setSmallIcon(R.drawable.ic_notificacao)
            .setContentIntent(abrir)
            .setAutoCancel(true)
            .setTimeoutAfter(15 * 60 * 1000L)
            .build()
        try { gerente.notify(NOTIFICACAO, aviso) } catch (e: SecurityException) { }
    }
  }

    override fun onReceive(c: Context, intent: Intent) {
        val pacote = intent.getStringExtra("pacote") ?: c.packageName
        val sessao = intent.getIntExtra("sessao", intent.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1))
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirmar = if (Build.VERSION.SDK_INT >= 33)
                    intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                else intent.getParcelableExtra(Intent.EXTRA_INTENT)
                confirmar ?: return
                confirmar.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                // Abre o "Instalar?" do Android. A notificação só se ele não responder em 1 minuto.
                Atualizador.pediuConfirmacao(c.applicationContext, pacote, sessao, confirmar)
            }
            PackageInstaller.STATUS_SUCCESS -> Atualizador.acabou(c.applicationContext, pacote)
            else -> {
                Atualizador.acabou(c.applicationContext, pacote)
                if (pacote == c.packageName) (c.applicationContext as? App)?.jarvis?.let {
                    // Cancelou ou falhou: dá para tentar de novo pelo retângulo.
                    it.atualizando.value = -1f
                    it.aviso.value = "A atualização não foi: ${intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "cancelada"}"
                }
            }
        }
    }
}
