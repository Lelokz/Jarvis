"""A NOVA do celular (14/11/2026, pedido do Léo): o app e o relógio têm a SUA conversa,
separada da do PC. "O que eu converso no app não é pra aparecer na janela. O que eu converso
na janela não é pra aparecer no app." E as duas trabalham ao mesmo tempo: pelo celular ela
continua mexendo no PC quando ele pede (a tela do PC, o Remote Control...).

É um segundo `Agente` (outro Claude Code, a outra conversa). Aqui chega o que o app pede
(texto, áudio gravado, parar, nova conversa) e daqui sai, só pro lado do celular (`lado="cel"`
nos eventos), a fala dela, o que ela está fazendo e a voz, pro aparelho que pediu.

Roda dentro do laço de áudio (`passo()` a cada volta), sem nunca travá-lo: transcrever e
gerar a voz vão pra threads.
"""
from __future__ import annotations

import base64
import queue
import threading
from pathlib import Path

import numpy as np

LADO = "cel"


class LadoCelular:
    def __init__(self, agente, emissor, transcritor, voz_atual, persona_atual, registrador=None,
                 persona_cfg=None, trava_do_whisper: threading.Lock | None = None,
                 avisar=lambda cliente, motivo: None, retomar_o_pc=lambda: None) -> None:
        self.agente = agente
        self.emissor = emissor
        self.transcritor = transcritor
        self.voz_atual = voz_atual            # () -> a voz da persona de agora (a mesma do PC)
        self.persona_atual = persona_atual    # () -> "jarvis" | "friday"
        self.registrador = registrador
        self.persona_cfg = persona_cfg
        self._whisper = trava_do_whisper or threading.Lock()
        self._voz_trava = threading.Lock()
        self._cliente = 0          # quem pediu por último (a voz vai pra ele)
        self._quer_voz = False
        self._mudo = False
        self._pergunta = None      # a Saida "perguntar" esperando a resposta dele
        self._texto_ouvido: queue.Queue = queue.Queue()   # o áudio do celular já em texto
        self.pausou_o_pc = False   # ele escolheu "parar a do PC": quando ela terminar, o PC continua
        self.avisar = avisar
        self.retomar_o_pc = retomar_o_pc

    # -- o que chega do app -------------------------------------------------------

    TIPOS = ("falar", "ouvir", "parar", "nova", "continuar")

    def atender(self, pedido) -> None:
        self._cliente, self._quer_voz, self._mudo = pedido.cliente, bool(pedido.voz), bool(pedido.mudo)
        if pedido.tipo == "parar":
            if self.agente.ocupado:
                self.agente.interromper()
            return
        if pedido.tipo in ("nova", "continuar"):
            ok = self.agente.nova_conversa() if pedido.tipo == "nova" else self.agente.continuar_conversa(pedido.valor)
            if not ok:
                self.avisar(pedido.cliente, "Espera ela terminar (ou toca em Parar) pra trocar de conversa.")
            return
        contexto = ""
        if pedido.anexos:
            contexto = ("[Anexos que o usuário mandou, já no PC (imagem: abra com o Read; vídeo: tire alguns "
                        "quadros com ffmpeg e olhe): " + ", ".join(pedido.anexos) + "]")
        if pedido.tipo == "falar":
            self._pedir(pedido.valor, contexto)
        elif pedido.tipo == "ouvir":
            self._emitir("estado", estado="pensando")
            threading.Thread(target=self._transcrever, args=(Path(pedido.valor), contexto),
                             daemon=True, name="cel-ouvir").start()

    def _transcrever(self, caminho: Path, contexto: str) -> None:
        try:
            pcm = caminho.read_bytes()
        except OSError:
            pcm = b""
        finally:
            caminho.unlink(missing_ok=True)
        audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768
        texto = ""
        if len(audio) >= 1600:
            with self._whisper:
                t = self.transcritor.transcrever(audio)
            texto = (t.texto or "").strip() if t is not None else ""
        self._texto_ouvido.put((texto, contexto))

    def _pedir(self, texto: str, contexto: str = "") -> None:
        texto = texto.strip()
        if not texto:
            return
        self._emitir("voce_disse", texto=texto, origem="celular")
        if self.registrador is not None:
            self.registrador.registrar_estado("pedido_do_celular", texto=texto)
        if self._pergunta is not None:
            saida, self._pergunta = self._pergunta, None
            self.agente.responder(saida, texto, None)
        else:
            self.agente.persona = self.persona_atual()
            self.agente.pedir(texto, "celular", contexto, None)
        self._emitir("estado", estado="pensando")

    # -- o que sai dela -----------------------------------------------------------

    def passo(self) -> None:
        """A cada volta do laço: o áudio que virou texto, e o que a NOVA do celular mandou."""
        try:
            texto, contexto = self._texto_ouvido.get_nowait()
            if texto:
                self._pedir(texto, contexto)
            else:
                self._dizer("Não peguei o áudio. Fala de novo?")
                self._emitir("estado", estado="ouvindo")
        except queue.Empty:
            pass
        while True:
            try:
                s = self.agente.saidas.get_nowait()
            except queue.Empty:
                return
            self._saida(s)

    def _saida(self, s) -> None:
        if s.tipo in ("parcial", "frase", "palco", "ajudante", "zap_mandado", "code",
                      "alteracoes", "terminal", "plano", "contexto"):
            return   # o app mostra a fala inteira; palco e modo code são do PC
        if s.tipo == "atividade":
            self._emitir("atividade", texto=s.texto)
        elif s.tipo == "mostrar":
            self._emitir("mostrar", titulo=s.titulo, texto=s.texto)
        elif s.tipo == "falar":
            self._dizer(s.texto)
            self._emitir("estado", estado="pensando")
        elif s.tipo == "perguntar":
            self._pergunta = s
            self._dizer(s.texto, perguntando=True, opcoes=list(s.opcoes or []))
            self._emitir("estado", estado="ouvindo")
        elif s.tipo == "desbloqueio":
            from jarvis.nucleo import desbloqueio
            p = desbloqueio.pendente()
            if p is not None:
                self.emissor.emitir("desbloqueio", id=p["id"], expira_em=p["expira_em"])
        elif s.tipo == "sessao":
            falas = []
            if s.janela == "continuada":
                try:
                    from jarvis.agente import sessoes
                    falas = sessoes.falas(self.agente.casa, s.texto)
                except Exception:  # noqa: BLE001
                    falas = []
            self._emitir("conversa_atual", id=s.texto, falas=falas)
        elif s.tipo == "fim":
            texto = s.texto
            if s.interrompido:
                texto = getattr(self.persona_cfg, "parei", "Parei.") if self.persona_cfg else "Parei."
            if texto and not texto.rstrip().endswith("[calado]"):
                self._dizer(texto)
            self._emitir("estado", estado="ouvindo")
            if self.pausou_o_pc:      # a do PC estava pausada por ele: ela continua de onde parou
                self.pausou_o_pc = False
                self.retomar_o_pc()
        elif s.tipo == "erro":
            self._dizer("Deu um problema aqui do meu lado. Tenta de novo?" if s.texto != "limite"
                        else "Acabou o meu limite por agora.")
            self._emitir("estado", estado="ouvindo")

    def _dizer(self, texto: str, perguntando: bool = False, opcoes: list | None = None) -> None:
        extra = {"opcoes": opcoes} if perguntando and opcoes else {}
        self._emitir("jarvis_disse", texto=texto, acao=None, perguntando=perguntando, **extra)
        if self._quer_voz and not self._mudo and texto.strip():
            threading.Thread(target=self._voz, args=(texto, self._cliente), daemon=True, name="cel-voz").start()

    def _voz(self, texto: str, cliente: int) -> None:
        """A voz vai SÓ pro aparelho que pediu (evento "voz" com `para`)."""
        with self._voz_trava:
            try:
                for trecho in self.voz_atual().sintetizar(texto):
                    self.emissor.emitir("voz", para=cliente, taxa=trecho.taxa,
                                        pcm=base64.b64encode(trecho.pcm).decode("ascii"))
            except Exception as e:  # noqa: BLE001 - a voz caiu: o texto já chegou
                print(f"  celular: a voz falhou ({e})", flush=True)
            finally:
                self.emissor.emitir("voz", para=cliente, fim=True)

    def _emitir(self, tipo: str, **dados) -> None:
        self.emissor.emitir(tipo, lado=LADO, **dados)

    @property
    def ocupado(self) -> bool:
        return bool(self.agente.ocupado)
