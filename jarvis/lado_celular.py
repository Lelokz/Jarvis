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
import time
from pathlib import Path

import numpy as np

LADO = "cel"
# O que o Claude sabe quando a fala veio da conversa contínua do celular.
CONTINUA = ("[Conversa contínua pelo celular: o microfone ficou aberto, como no PC. Se a fala claramente "
            "não é com você, ou foi cortada no meio da ideia, responda só [calado].]")


class LadoCelular:
    def __init__(self, agente, emissor, transcritor, voz_atual, persona_atual, registrador=None,
                 persona_cfg=None, trava_do_whisper: threading.Lock | None = None,
                 avisar=lambda cliente, motivo: None, retomar_o_pc=lambda: None,
                 quem_fala=lambda: None) -> None:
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
        self._fluxo = False        # o app toca a voz frase por frase (07/12/2026)
        self._quem_fala = quem_fala           # () -> o QuemFala do PC (ou None)
        self._ultima_do_dono = 0.0            # quando a voz do Léo passou pela última vez
        self._falas_prontas: queue.Queue = queue.Queue()   # a voz, uma frase de cada vez e em ordem
        self._geracao = 0          # sobe no Parar: o que estava na fila de antes não sai
        self._escrevendo = False   # tem texto em pedaços aberto no app
        threading.Thread(target=self._laco_da_voz, daemon=True, name="cel-voz").start()
        self._pergunta = None      # a Saida "perguntar" esperando a resposta dele
        self._texto_ouvido: queue.Queue = queue.Queue()   # o áudio do celular já em texto
        self.pausou_o_pc = False   # ele escolheu "parar a do PC": quando ela terminar, o PC continua
        self.avisar = avisar
        self.retomar_o_pc = retomar_o_pc

    # -- o que chega do app -------------------------------------------------------

    TIPOS = ("falar", "ouvir", "parar", "nova", "continuar")

    def atender(self, pedido) -> None:
        so_dono = getattr(pedido, "so_dono", False)
        # Na contínua a fala pode ser de outra pessoa: quem pediu só muda depois de conferir.
        if not so_dono:
            self._anotar_quem(pedido)
        if pedido.tipo == "parar":
            self._geracao += 1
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
            if not so_dono:
                self._emitir("estado", estado="pensando")
            threading.Thread(target=self._transcrever,
                             args=(Path(pedido.valor), contexto, pedido if so_dono else None),
                             daemon=True, name="cel-ouvir").start()

    def _anotar_quem(self, pedido) -> None:
        self._cliente, self._quer_voz, self._mudo = pedido.cliente, bool(pedido.voz), bool(pedido.mudo)
        self._fluxo = bool(getattr(pedido, "fluxo", False))

    def _e_o_dono(self, audio: np.ndarray):
        """A `Voz` se for a do Léo, None se não for (ou se não deu pra conferir)."""
        try:
            q = self._quem_fala()
            if q is None:
                print("  celular: sem o perfil da voz, a fala da conversa contínua foi ignorada", flush=True)
                return None
            agora = time.monotonic()
            voz = q.so_o_dono(audio, na_conversa=agora - self._ultima_do_dono < 60)
        except Exception as e:  # noqa: BLE001 - na dúvida, não é mensagem
            print(f"  celular: não deu pra conferir a voz ({e.__class__.__name__})", flush=True)
            return None
        if self.registrador is not None:
            self.registrador.registrar_estado("voz_celular", quem=voz.quem, nota=round(voz.nota, 3),
                                              segundos=round(voz.segundos, 2))
        if voz.quem != "leo":
            return None
        self._ultima_do_dono = agora
        return voz

    def _transcrever(self, caminho: Path, contexto: str, conferir=None) -> None:
        try:
            pcm = caminho.read_bytes()
        except OSError:
            pcm = b""
        finally:
            caminho.unlink(missing_ok=True)
        audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768
        texto, voz = "", None
        if conferir is not None:
            voz = self._e_o_dono(audio)
            self.emissor.emitir("voz", fim=True, para=conferir.cliente, minha=voz is not None)
            if voz is None:
                return   # outra pessoa: nem é transcrito
            self._anotar_quem(conferir)
            self._emitir("estado", estado="pensando")
        if len(audio) >= 1600:
            with self._whisper:
                t = self.transcritor.transcrever(audio)
            texto = (t.texto or "").strip() if t is not None else ""
        self._texto_ouvido.put((texto, contexto, voz))

    def _pedir(self, texto: str, contexto: str = "", voz=None) -> None:
        texto = texto.strip()
        if not texto:
            return
        self._emitir("voce_disse", texto=texto, origem="celular")
        if self.registrador is not None:
            self.registrador.registrar_estado("pedido_do_celular", texto=texto)
        if self._pergunta is not None:
            saida, self._pergunta = self._pergunta, None
            self.agente.responder(saida, texto, voz)
        else:
            self.agente.persona = self.persona_atual()
            if voz is not None:
                contexto = "\n".join(p for p in (contexto, CONTINUA) if p)
            self.agente.pedir(texto, "celular", contexto, voz)
        self._emitir("estado", estado="pensando")

    # -- o que sai dela -----------------------------------------------------------

    def passo(self) -> None:
        """A cada volta do laço: o áudio que virou texto, e o que a NOVA do celular mandou."""
        try:
            texto, contexto, voz = self._texto_ouvido.get_nowait()
            if texto:
                self._pedir(texto, contexto, voz)
            elif voz is not None:    # conversa contínua: barulho ou suspiro, continua ouvindo
                if not self.agente.ocupado:
                    self._emitir("estado", estado="ouvindo")
                    self._acabou(calado=True)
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
        if s.tipo in ("parcial", "frase") and self._fluxo:
            self._em_pedacos(s)
            return
        if s.tipo in ("parcial", "frase", "palco", "ajudante", "zap_mandado", "code",
                      "alteracoes", "terminal", "plano", "contexto"):
            return   # o app mostra a fala inteira; palco e modo code são do PC
        if s.tipo == "atividade":
            self._emitir("atividade", texto=s.texto)
        elif s.tipo == "mostrar":
            self._emitir("mostrar", titulo=s.titulo, texto=s.texto)
        elif s.tipo == "falar":
            self._dizer(s.texto, resto=s.resto)
            self._emitir("estado", estado="pensando")
        elif s.tipo == "perguntar":
            self._pergunta = s
            self._dizer(s.texto, perguntando=True, opcoes=list(s.opcoes or []))
            self._emitir("estado", estado="ouvindo")
            self._acabou()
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
            # Parou pelo botão Parar do app: em silêncio, como os botões da barra (14/11/2026).
            if s.interrompido:
                self._geracao += 1
            texto = "" if s.interrompido else s.texto
            falou = bool(texto) and not texto.rstrip().endswith("[calado]")
            if s.janela and not s.interrompido:   # a resposta formatada (lista, tabela) inteira
                self._emitir("mostrar", titulo="", texto=s.janela)
            if falou:
                self._dizer(texto, resto=s.resto)
            self._fechar_texto(descartar=not falou and not s.interrompido)
            self._emitir("estado", estado="ouvindo")
            dormir = bool(getattr(self.agente, "dormir_ao_terminar", False))
            if dormir:
                self.agente.dormir_ao_terminar = False
            if not self.agente.ocupado:
                self._acabou(calado=not falou and not s.interrompido, dormir=dormir)
            if self.pausou_o_pc:      # a do PC estava pausada por ele: ela continua de onde parou
                self.pausou_o_pc = False
                self.retomar_o_pc()
        elif s.tipo == "erro":
            self._dizer("Deu um problema aqui do meu lado. Tenta de novo?" if s.texto != "limite"
                        else "Acabou o meu limite por agora.")
            self._fechar_texto()
            self._emitir("estado", estado="ouvindo")
            self._acabou()

    # -- a resposta em pedaços (07/12/2026): a voz sai na 1ª frase pronta --------------

    def _em_pedacos(self, s) -> None:
        if s.tipo == "frase":
            if s.texto and "[calado]" not in s.texto:
                self._falar(s.texto)
        elif s.janela == "descartar":
            self._geracao += 1
            self._fechar_texto(descartar=True)
        elif s.texto:
            self._escrevendo = True
            self._emitir("escrevendo", bloco=int(s.titulo or 0), delta=s.texto)

    def _fechar_texto(self, descartar: bool = False) -> None:
        if self._escrevendo:
            self._escrevendo = False
            self._emitir("escrevendo", fim=True, descartar=descartar)

    def _acabou(self, calado: bool = False, dormir: bool = False) -> None:
        """A resposta inteira saiu: o app pode voltar a ouvir (depois de tocar tudo)."""
        if self._fluxo:
            self._falas_prontas.put((None, self._cliente, self._geracao, {"calado": calado, "dormir": dormir}))

    def _falar(self, texto: str) -> None:
        if self._quer_voz and not self._mudo and texto.strip():
            self._falas_prontas.put((texto, self._cliente, self._geracao, None))

    def _laco_da_voz(self) -> None:
        while True:
            texto, cliente, geracao, acabou = self._falas_prontas.get()
            if acabou is not None:
                self.emissor.emitir("voz", fim=True, para=cliente, acabou=True, **acabou)
            elif geracao == self._geracao:
                self._voz(texto, cliente, geracao)

    def _dizer(self, texto: str, perguntando: bool = False, opcoes: list | None = None,
               resto: str | None = None) -> None:
        """`resto`: o que falta FALAR quando as frases já saíram (None = nada saiu)."""
        extra = {"opcoes": opcoes} if perguntando and opcoes else {}
        self._emitir("jarvis_disse", texto=texto, acao=None, perguntando=perguntando, **extra)
        self._falar(texto if resto is None or not self._fluxo else resto)

    def _voz(self, texto: str, cliente: int, geracao: int) -> None:
        """A voz vai SÓ pro aparelho que pediu (evento "voz" com `para`)."""
        with self._voz_trava:
            try:
                for trecho in self.voz_atual().sintetizar(texto):
                    if geracao != self._geracao:   # apertou Parar no meio
                        break
                    self.emissor.emitir("voz", para=cliente, taxa=trecho.taxa,
                                        pcm=base64.b64encode(trecho.pcm).decode("ascii"))
            except Exception as e:  # noqa: BLE001 - a voz caiu: o texto já chegou
                print(f"  celular: a voz falhou ({e})", flush=True)
            finally:
                self.emissor.emitir("voz", fim=True, para=cliente)

    def _emitir(self, tipo: str, **dados) -> None:
        self.emissor.emitir(tipo, lado=LADO, **dados)

    @property
    def ocupado(self) -> bool:
        return bool(self.agente.ocupado)
