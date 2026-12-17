#!/usr/bin/env python3
"""Jarvis — o cliente de voz.

Dorme escutando só o wake word. Ao ouvir "hey Jarvis", cumprimenta, abre uma
janela de 30s e escuta. Sem fala, volta a dormir sozinho.

**Este arquivo é o corpo, não o cérebro** (ESCOPO §4). Ele cuida de ouvir e
falar: microfone, wake word, VAD, Whisper, voz e o ciclo de vida. Quem decide
o que fazer e executa é o Claude Code inteiro (`jarvis/agente/`): este laço
manda texto e recolhe o que ele devolve — fala, pergunta, coisa para a janela
— sem nunca travar o microfone esperando.

É essa divisão que vai permitir um cliente de celular depois sem reescrever
nada: só o transporte muda.

O `etapa0.py` continua existindo e intocado — é o banco de medição de latência
e o `--autoteste`, que é o primeiro diagnóstico quando algo aqui quebrar.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import datetime as dt
import json
import math
import queue
import os
import re
import signal
import subprocess
import sys
import threading
import time
import tomllib
from datetime import datetime
from enum import Enum, auto
from pathlib import Path

import numpy as np

from jarvis import ajustes, config, cronometro, eventos, ligar, microfone, personas, som, tts, wakeword
from jarvis.agente import sessoes
from jarvis.agente.agente import Agente, ErroDoAgente, Saida
from jarvis.agente.avisos import AvisosWhatsApp
from jarvis.agente import projetos
from jarvis.agente.reflexos import comando_code, comando_code_extra, comando_foco, reflexo
from jarvis.cronometro import Tempos
from jarvis.nucleo import memoria_viva, recados, relogio, tarefas
from jarvis.nucleo.atalhos import normalizar
from jarvis.nucleo.whatsapp import WhatsApp
from jarvis.quem_fala import QuemFala, Voz
from jarvis.ponte import protocolo
from jarvis.ponte.servidor import Pedido, Servidor, ServidorOcupado
from jarvis.registro import Registrador
from jarvis.stt import ErroDeCuda, Transcritor
from jarvis.vad import DetectorDeFala

REGUA = "─" * 56


class Estado(Enum):
    DORMINDO = auto()
    ACORDADO = auto()


# ---------------------------------------------------------------------------
# apoio
# ---------------------------------------------------------------------------


def _vram() -> str:
    import subprocess

    try:
        saida = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        usada, total = saida.stdout.strip().splitlines()[0].split(",")
        return f"{int(usada) / 1024:.1f} GB / {int(total) / 1024:.1f} GB"
    except Exception:
        return "(nvidia-smi indisponível)"


def _partida(rotulo: str, detalhe: str, segundos: float | None = None) -> None:
    tempo = f"{segundos:>6.2f} s" if segundos is not None else ""
    print(f"  {rotulo:<16} {detalhe:<30}{tempo}")


def _linha(rotulo: str, detalhe: str = "") -> None:
    print(f"  {datetime.now():%H:%M:%S}   {rotulo:<18}{detalhe}")


class _PortaoFalso:
    """Substitui o microfone no --teste-ciclo, que não abre stream nenhum."""

    estouros = 0

    def fechar_portao(self) -> None: ...
    def abrir_portao(self) -> None: ...


class Terminal:
    """O terminal como UM assinante dos eventos do ciclo (Etapa 6, passada 2).

    Cada linha aqui é a mesma que o `Ciclo` imprimia direto até a Etapa 5.5, no
    mesmo instante e com o mesmo texto. A promessa da passada 2 é que o terminal
    fica idêntico — e ela foi conferida contra uma saída gravada antes da
    refatoração, linha a linha.
    """

    _TIPOS = frozenset({
        "acordou", "dormiu", "janela", "quase_acerto", "nao_entendi",
        "voce_disse", "jarvis_disse", "tempos", "atividade", "mostrar",
    })

    def __init__(self, nome_do_jarvis: str) -> None:
        self.nome = nome_do_jarvis

    def quer(self, tipo: str) -> bool:
        return tipo in self._TIPOS

    def receber(self, ev: eventos.Evento) -> None:
        tipo = ev["ev"]
        if tipo == "acordou":
            if ev.get("por") == "texto":
                _linha("ACORDOU", "pelo texto digitado")
            else:
                _linha("ACORDOU", f"score {ev['score']:.2f}")
        elif tipo == "dormiu":
            _linha("dormiu", ev["motivo"])
        elif tipo == "janela":
            _linha(ev["rotulo"], f"{ev['janela_s']:g} s")
        elif tipo == "quase_acerto":
            _linha("quase-acerto", f"pico {ev['pico']:.2f}  (áudio gravado)")
        elif tipo == "nao_entendi":
            _linha("não entendi", "(nada transcrito — janela renovada)")
        elif tipo == "voce_disse":
            if ev.get("origem") == "texto":
                print(f'             você (texto): "{ev["texto"]}"')
            else:
                print(f'             você:   "{ev["texto"]}"')
        elif tipo == "jarvis_disse":
            print(f"             {self.nome}: \"{ev['texto']}\"")
        elif tipo == "atividade":
            print(f"             {'':<8}▸ {ev['texto']}")
        elif tipo == "mostrar":
            linhas = ev["texto"].splitlines()
            titulo = f"{ev['titulo']} — " if ev.get("titulo") else ""
            print(f"             {'':<8}[janela] {titulo}{linhas[0] if linhas else ''}"
                  + (f" (+{len(linhas) - 1} linhas)" if len(linhas) > 1 else ""))
        elif tipo == "tempos":
            print(
                f"             {'':<8}stt {ev['stt_s']:.2f}s · "
                f"claude {ev['nucleo_s']:.2f}s · "
                f"tts {ev['tts_s']:.2f}s · "
                f"latência {ev['latencia_s']:.2f}s"
            )


# "Dorme aí": ele volta a dormir na hora, sem esperar a janela de 30s. Para
# quando você vai conversar com outra pessoa e não quer que ele responda.
#
# Fica no CLIENTE, e não no núcleo: dormir e acordar é o ciclo do microfone, e
# o núcleo não sabe o que é isso (ESCOPO §4). Lista fechada contra a fala
# INTEIRA, já normalizada (sem acento, pontuação e artigo): "dorme" casa,
# "o arquivo dorme na pasta" não. Errar aqui custa pouco — no pior caso ele
# dorme e você chama de novo.
COMANDOS_DE_DORMIR = {
    "dorme", "dorme ai", "dorme jarvis", "jarvis dorme", "vai dormir",
    "pode dormir", "pode ir dormir", "vai dormir jarvis", "pode dormir jarvis",
    "dormir", "descansa", "vai descansar", "pode descansar",
    "tchau", "tchau jarvis", "valeu pode dormir", "obrigado pode dormir",
    "volta dormir", "volta pra dormir", "volta para dormir",
    "dormi",  # o Whisper às vezes ouve o "dorme" assim (27/10/2026)
    "dorme friday", "friday dorme", "vai dormir friday", "pode dormir friday", "tchau friday",
}


def e_comando_de_dormir(texto: str) -> bool:
    return normalizar(texto) in COMANDOS_DE_DORMIR


# "Para" com o Claude no meio de uma tarefa interrompe a tarefa. Sem tarefa,
# "para" é o reflexo de pausar a música. A fala INTEIRA, como o "dorme aí".
COMANDOS_DE_PARAR = {
    "para", "parar", "para jarvis", "jarvis para", "para tudo", "cancela",
    "cancela isso", "esquece", "esquece isso", "deixa", "deixa pra la", "chega",
    "pode parar", "para ai", "para isso",
}


# O modo code na prateleira (15/12/2026): "modo code" não entra mais. Pra voltar: False.
MODO_CODE_NA_PRATELEIRA = True

# Pausar SEM cancelar (Modo Ajudante, 12/11/2026): ela congela no passo e espera.
# 14/11: o respiro entre duas falas no meio da tarefa, com o microfone aberto.
ESCUTA_ENTRE_FALAS_S = 1.5

COMANDOS_DE_PAUSAR = {"pausa", "pausar", "pausa ai", "espera", "espera ai", "pera", "pera ai", "calma",
                      "calma ai", "segura", "segura ai",
                      # 13/11: "peraí" vira "perai" (sem espaço) e não pausava de primeira.
                      "perai", "peraê", "perae", "pera la", "espera la", "pera um pouco", "espera um pouco",
                      "pera um pouquinho", "espera um pouquinho", "pera um segundo", "espera um segundo",
                      "pera um minuto", "espera um minuto", "peraí", "pera pera", "calma calma", "opa opa",
                      "opa pera", "opa perai", "opa espera", "nao nao pera", "nao pera", "nao espera", "nao perai"}
# Escritos como se fala; guardados já normalizados ("um" some, "peraí" vira "perai").
COMANDOS_DE_PAUSAR = {normalizar(c) for c in COMANDOS_DE_PAUSAR}
COMANDOS_DE_CONTINUAR = {"continua", "continuar", "pode continuar", "segue", "pode seguir", "vai", "pode ir",
                         "continua ai", "volta", "pode voltar"}


def qml_do_zap(nome: str, mensagens: list, resposta: str = "", ja_vistas: int = 0) -> str:
    """O pop-up do WhatsApp: a peça Conversa com as últimas mensagens e a barra de responder."""
    from jarvis import palco
    lista = ", ".join("{de: %s, texto: %s, hora: %s}" % (
        palco.qml_texto("eu" if eu else "ela"), palco.qml_texto(t[:600]), palco.qml_texto(f"{q:%H:%M}"))
        for q, _quem, t, eu in mensagens[-6:])
    return (f"Conversa {{ contato: {palco.qml_texto(nome)}; campo: true; largura: 440; "
            f"jaVistas: {ja_vistas}; entrar: {'false' if ja_vistas else 'true'}; "
            f"resposta: {palco.qml_texto(resposta)}; mensagens: [{lista}] }}")


def _id_do_zap(chat: str) -> str:
    """O id do pop-up de uma conversa no palco (um por pessoa)."""
    return "zap-" + chat.split("@")[0][-24:]


def e_pedido(texto: str, comandos: set[str]) -> bool:
    palavras = normalizar(texto).split()
    sem_repetir = [p for i, p in enumerate(palavras) if i == 0 or p != palavras[i - 1]]
    return " ".join(sem_repetir) in comandos


def comeca_com_pausa(texto: str) -> bool:
    """"Peraí, que não é esse" / "espera, abre o outro": começa com o peraí e segue
    falando (13/11). Ela cala na hora e escuta o resto como pedido."""
    palavras = normalizar(texto).split()
    return any(" ".join(palavras[:n]) in COMANDOS_DE_PAUSAR for n in (1, 2, 3)) and len(palavras) > 1


def e_pedido_de_parar(texto: str) -> bool:
    # "Para, para." repetido também vale (aconteceu no primeiro teste por voz).
    palavras = normalizar(texto).split()
    sem_repetir = [p for i, p in enumerate(palavras) if i == 0 or p != palavras[i - 1]]
    return " ".join(sem_repetir) in COMANDOS_DE_PARAR


def _emissor_de_terminal(cfg: config.Config) -> eventos.Emissor:
    emissor = eventos.Emissor()
    terminal = Terminal(cfg.persona.nome.lower())
    emissor.assinar(terminal.receber, quer=terminal.quer, nome="terminal")
    return emissor


def _nivel(bloco: bytes) -> float:
    """O volume de um bloco do microfone, de 0 a 1, em escala de decibéis.

    Em dB e não linear porque é assim que o ouvido percebe volume: numa escala
    linear, a diferença entre falar baixo e falar normal quase não mexeria a
    esfera. -60 dBFS é o chão, 0 dBFS o teto.
    """
    amostras = np.frombuffer(bloco, dtype=np.int16).astype(np.float32) / 32768.0
    if amostras.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(amostras * amostras)))
    if rms < 1e-6:
        return 0.0
    return round(min(1.0, max(0.0, (20.0 * math.log10(rms) + 60.0) / 60.0)), 3)


# ---------------------------------------------------------------------------
# o ciclo
# ---------------------------------------------------------------------------


class Ciclo:
    """Máquina de estados dormindo ↔ acordado.

    Recebe blocos de áudio um a um por `passo()`. Quem alimenta é o laço
    principal (microfone) ou o --teste-ciclo (áudio sintético) — a máquina não
    sabe a diferença, e é isso que torna o teste possível sem voz.
    """

    def __init__(
        self,
        cfg: config.Config,
        *,
        detector_vad: DetectorDeFala,
        detector_ww: wakeword.Detector,
        transcritor: Transcritor,
        voz: tts.Voz,
        agente: Agente,
        registrador: Registrador,
        voz_friday: tts.Voz | None = None,
        voz_capri: tts.Voz | None = None,
        portao,
        dispositivo_saida: int | None,
        emissor: eventos.Emissor | None = None,
        avisos: AvisosWhatsApp | None = None,
    ) -> None:
        self.cfg = cfg
        self.agente = agente
        self.avisos = avisos
        # O modo jogo (jarvis/monitor/jogo.py): o nome do jogo aberto, e quem
        # mandou WhatsApp enquanto isso (nome → quantas), para o resumo no fim.
        self.jogo: str | None = None
        self._whats_no_jogo: dict[str, int] = {}
        # O modo gravação (08/11/2026): com o OBS gravando (e não pausado), o Jarvis
        # não fala nada (a voz sairia na faixa do som do PC). Tudo vai só pra janela.
        self.gravando = False
        # Pergunta do Claude esperando a resposta falada: (a saída, até quando
        # a resposta pode COMEÇAR). Depois do prazo vale "não respondeu".
        self._pergunta: tuple[Saida, float] | None = None
        # Vai junto da próxima fala para o Claude (o WhatsApp que acabou de
        # ser anunciado, para "responde que eu chego às oito").
        self._contexto = ""
        # Quem está falando (a voz do Léo ou outra): as travas do agente olham.
        # Sem os arquivos (perfil, modelo), fica desligado e vale como antes.
        try:
            self.quem_fala: QuemFala | None = QuemFala()
            if self.quem_fala.perfil is None:
                self.quem_fala = None
        except Exception as e:
            print(f"  reconhecer a voz: desligado ({e.__class__.__name__}: {e})", flush=True)
            self.quem_fala = None
        self._ultima_voz: tuple[Voz, float] | None = None
        # O pedido em andamento, para medir o tempo quando a resposta chegar.
        self._pedido: tuple[float, object, object] | None = None
        # Onde a voz sai: None = a caixa de som do PC; um número = o cliente
        # da ponte que é um "corpo" (o celular) e fez o último pedido. Volta
        # para o PC quando alguém fala com ele aqui (wake word, janela).
        self._corpo: int | None = None
        # O corpo está no mudo (o botão do app): a resposta vai só em texto.
        self._mudo = False
        # A fala em fluxo (25/10/2026): o locutor fala frase por frase enquanto
        # o Claude escreve, e o texto de cada bloco fica segurado até a voz da
        # frase começar (antes o texto chegava segundos antes da voz). Por
        # bloco: [o que chegou, até onde já apareceu, segurando].
        self._locutor: tts.Locutor | None = None
        self._locutor_corpo: int | None = None
        self._escrita: dict[int, list] = {}
        # Do pedido atual: quando chegou a 1ª frase e quando ela soou.
        self._primeira_frase: float | None = None
        self._primeiro_som: float | None = None
        # O botão Parar (janela e app), conferido NO MEIO da fala: a ponte o
        # marca na hora em que chega (o laço pode estar preso falando).
        self.pediu_parar = lambda: False
        # O ❚❚ da barra (14/11), do mesmo jeito: marcado na hora pela ponte.
        self.pediu_pausar = lambda: False
        self._parou_no_botao = False
        # 14/11/2026 (o Léo): nada de "Parei."/"Pausei." prontos. Parou pela voz: quando o
        # fim da tarefa interrompida chega, ela mesma conta, do jeito dela, o que parou.
        self._contar_parada: tuple[str, str] | None = None   # (o que ele disse, "parar"|"pausar")
        # 14/11: entre uma fala e outra NO MEIO da tarefa o microfone fica aberto um
        # instante (ESCUTA_ENTRE_FALAS_S): enquanto ela fala ele está fechado (anti-eco),
        # e narrando cada clique ela não deixava brecha pro "para" do Léo.
        self._escuta_ate = 0.0
        self._segurada: Saida | None = None
        # Fala antes de fazer (14/11): o porteiro do agente pergunta se tem fala que
        # ainda não começou a tocar (a gerar, na fila do locutor ou esperando a brecha).
        self._sintetizando = False
        self._ditas = self._comecadas = 0
        # A NOVA do celular (14/11) e os pedidos dela de pausar a do PC (escolha do Léo).
        self.lado_cel = None
        self.pedidos_de_pausa: list = []
        agente.voz_carregando = self._voz_carregando
        # Manda um erro só para quem pediu (a ponte põe aqui; ex.: "nova" no
        # meio de uma tarefa).
        self.avisar_cliente = lambda _id, _motivo: None
        # Quem está na ponte agora (a aba Conexões: o celular e o relógio).
        self.quem_conectado = lambda: set()
        self.vad = detector_vad
        self.ww = detector_ww
        self.transcritor = transcritor
        self.voz = voz
        # As duas personas (25/10/2026): "hey Friday" troca a voz, as frases
        # fixas e a marca no pedido; "hey Jarvis" volta. Sem a Friday no
        # config (ou sem a voz dela), fica tudo como antes.
        # A Capri: a voz dela desde 17/12/2026 (Voz B aprovada às cegas); sem ela, a da Friday.
        self._vozes = {"jarvis": voz, "friday": voz_friday or voz, "capri": voz_capri or voz_friday or voz}
        self.persona = "jarvis"
        self.registrador = registrador
        self.portao = portao
        self.dispositivo_saida = dispositivo_saida
        # Quem escuta o que o ciclo faz. Sem emissor dado, é só o terminal: o
        # --teste-ciclo e qualquer uso antigo continuam imprimindo igual.
        self.emissor = emissor or _emissor_de_terminal(cfg)

        self.estado = Estado.DORMINDO
        self.prazo = 0.0
        self.guarda_s = cfg.audio.guarda_pos_fala_ms / 1000

        self.despertares = 0
        self.frases = 0
        self.acoes = 0
        self.vazias = 0
        self.eventos_wake = 0
        self.resumo = cronometro.Resumo()
        self._desde = time.monotonic()
        self.tempo_dormindo = 0.0
        self.tempo_acordado = 0.0

        # O estado que os clientes MOSTRAM. Mais fino que `self.estado`, que só
        # conhece dormindo e acordado: acordado se divide em ouvindo, escutando,
        # pensando e falando, porque é isso que o Léo quer saber olhando, sem
        # precisar ouvir (Etapa 6).
        self._visivel: str | None = None
        self._blocos_acordado = 0
        self._mudar_estado("dormindo")
        # Quem atende quando a NOVA liga (a escolha do instalador; o padrão é o Jarvis).
        if ajustes.ler()["persona_inicial"] == "friday":
            self.trocar_persona("friday")
        # A Capri vai com o corpo até onde o cursor dela vai clicar (15/12/2026).
        from jarvis import ajudante as _aj
        _aj.AO_MIRAR = self._capri_mira

    def _capri_mira(self, x: int, y: int, acao: str) -> None:
        if self.persona != "capri" or not self.agente.no_ajudante:
            return
        self.emissor.emitir("capri_mira", x=x, y=y, acao=acao)
        time.sleep(0.35)   # o tempo do glitch: ela chega e aí o cursor dela clica

    # -- transições --------------------------------------------------------

    def _contabilizar(self) -> None:
        agora = time.monotonic()
        if self.estado is Estado.DORMINDO:
            self.tempo_dormindo += agora - self._desde
        else:
            self.tempo_acordado += agora - self._desde
        self._desde = agora

    @property
    def dormindo(self) -> bool:
        return self.estado is Estado.DORMINDO

    @property
    def calada(self) -> bool:
        """Fazendo uma tarefa com hora marcada sem ele por perto (16/12/2026): nenhum som."""
        t = getattr(self, "tarefas", None)
        return t is not None and t.calada

    def fazer_tarefa(self, persona: str, tarefa: str, instrucoes: str, resumo: str) -> None:
        """Chegou a hora de uma tarefa marcada (jarvis/nucleo/tarefas.py). Dormindo, ela faz
        dormindo: o microfone só escuta o "hey ...", pra TV ou conversa no quarto não virar ordem."""
        self._corpo = None
        self.trocar_persona(persona)
        self._acordou_capri = False
        self.emissor.emitir("voce_disse", texto=resumo, origem="recado")
        self._mudar_estado("pensando")
        # O pedido dele vai como ele falou (as travas leem as falas); o como fazer é contexto.
        self._contexto = instrucoes
        self._ir_pro_claude(tarefa, "hora marcada", None, None, None)

    @property
    def persona_cfg(self) -> config.Persona:
        """As frases fixas da persona ativa ("Pois não?" ou "Oi, chefinho!")."""
        if self.persona == "friday" and self.cfg.persona_friday is not None:
            return self.cfg.persona_friday
        if self.persona == "capri" and self.cfg.persona_capri is not None:
            return self.cfg.persona_capri
        return self.cfg.persona

    def trocar_persona(self, nome: str) -> None:
        """Quem responde a partir de agora: voz, frases fixas e o pedido ao
        Claude. Avisa a janela e o app (a cor do átomo)."""
        if nome == "friday" and self.cfg.friday is None:
            nome = "jarvis"
        if nome == "capri" and self.cfg.persona_capri is None:
            return
        mudou = nome != self.persona
        self.persona = nome
        self.voz = self._vozes.get(nome, self._vozes["jarvis"])
        self.agente.persona = nome
        if mudou:
            self.registrador.registrar_estado("persona", persona=nome)
            self.emitir_cerebro()

    def acordar(self, score: float) -> None:
        if getattr(self, "tarefas", None) is not None:
            self.tarefas.ele_chegou()
        self._corpo = None  # chamaram aqui no PC: a voz volta para a caixa de som
        # Qual palavra acordou: "hey Friday" chama a Friday; "hey Capri", a Capri;
        # "hey Jarvis", ele. (A Capri é só do Léo: voz de outra pessoa desfaz no pedido.)
        friday, capri = self.cfg.friday, self.cfg.capri
        rotulo = getattr(self.ww, "ultimo_rotulo", None)
        if capri is not None and capri.ligada and rotulo == capri.modelo_wake:
            self.trocar_persona("capri")
        else:
            self.trocar_persona("friday" if friday is not None and friday.ligada
                                and rotulo == friday.modelo_wake else "jarvis")
        self._acordou_capri = self.persona == "capri"
        self._contabilizar()
        self.despertares += 1
        self.emissor.emitir("acordou", score=score)
        self.registrador.registrar_estado("acordou", score=round(score, 5))

        # O evento do disparo ainda está juntando o pós-roll, e daqui a uma
        # linha ninguém mais alimenta o detector do wake word. Fechar agora é
        # o que salva o .wav do despertar — sem isto ele morreria no
        # reiniciar(), e seria justamente o áudio mais importante do log.
        pendente = self.ww.fechar_pendente()
        if pendente is not None:
            self._registrar_evento(pendente)

        if self.persona == "capri":
            # A entrada grandona: o raio cai e ela aparece em ~0,6 s. O "oi" espera ela
            # aparecer (antes ela dava oi com a tela ainda vazia). "ouvindo" primeiro: é o
            # que dispara a entrada na tela.
            # 16/12/2026: 0,7 s fixo não bastava (a entrada demora a carregar e ele ouvia o
            # "oi" com a tela vazia). Agora o oi espera a janela avisar que ela está acenando.
            from jarvis.ponte.servidor import CAPRI_APARECEU
            CAPRI_APARECEU.clear()
            self._mudar_estado("ouvindo")
            if not CAPRI_APARECEU.wait(4.0):
                print("  capri: a janela não avisou a entrada em 4 s, dando oi assim mesmo", flush=True)
        self._falar(self.persona_cfg.saudacao)
        self.estado = Estado.ACORDADO
        self._renovar("janela aberta")

    def dormir(self, motivo: str) -> None:
        self._contabilizar()
        self.estado = Estado.DORMINDO
        # Obrigatório: o openWakeWord guarda 2-3s de features. Sem zerar, o
        # "hey Jarvis" que causou este despertar ainda está no buffer dele e
        # pontua de novo assim que voltarmos a dormir — acordando sozinho, em
        # laço, sem o microfone ter captado nada.
        self.ww.reiniciar()
        self.vad.reiniciar()
        # A conversa com o Claude NÃO recomeça (pedido do Léo): ele lembra do
        # papo entre um "dorme aí" e outro. O contexto do WhatsApp anunciado,
        # sim, não atravessa o sono.
        self._contexto = ""
        self._ctx_whats = None
        # 15/12/2026: a Capri só fica na tela enquanto ele quer: dormiu (por qualquer motivo,
        # inclusive 30 s sem resposta) = ela SAI da tela. Antes, no "sem fala", ela ficava, os
        # olhos dela comentavam sozinhos e a entrada grandona voltava a cada minuto.
        if self.persona == "capri":
            self.trocar_persona("jarvis")
        self._mudar_estado("dormindo")
        self.emissor.emitir("dormiu", motivo=motivo)
        self.registrador.registrar_estado("dormiu", motivo=motivo)
        self._anotar()

    def _anotar(self) -> None:
        """A memória automática (14/11/2026): a conversa parou, o anotador lê o pedaço novo
        em segundo plano e guarda sozinho o que vale lembrar (jarvis/agente/anotador.py)."""
        sessao = getattr(self.agente, "sessao", None)
        binario = getattr(self.agente, "binario", None)
        if not sessao or not binario or getattr(self.agente, "casa", None) is None:
            return
        from jarvis.agente import anotador
        from jarvis.agente.triagem import pensar_com_sonnet

        def guardou(feitos: list[str]) -> None:
            if feitos:
                self.registrador.registrar_estado("memoria_automatica", itens=len(feitos))
                print(f"  anotador: guardou {len(feitos)} coisa(s)", flush=True)
        anotador.anotar_depois(self.agente.casa, sessao, pensar_com_sonnet(binario, "sonnet"), guardou)

    def _renovar(self, rotulo: str) -> None:
        if self._corpo is not None and self.estado is Estado.DORMINDO:
            # Conversa pelo celular: o microfone do PC continua dormindo (ele
            # pode estar fora, com outras pessoas em casa).
            self._mudar_estado("dormindo")
            return
        janela = self._janela_s()
        self.prazo = time.monotonic() + janela
        self.emissor.emitir("janela", rotulo=rotulo, janela_s=janela)
        self.registrador.registrar_estado(rotulo, janela_s=janela)
        self._mudar_estado("ouvindo")

    # O modo code (10/11/2026): conversa contínua (o microfone fica aberto mais
    # tempo depois de cada resposta, sem "hey Jarvis") e só a voz do Léo entra.
    JANELA_CODE_S = 120.0

    def _janela_s(self) -> float:
        if getattr(self.agente, "code", None) is not None:
            try:
                escolhida = float(ajustes.ler()["code_janela_s"])
            except Exception:
                escolhida = self.JANELA_CODE_S
            return max(self.cfg.ciclo.janela_s, escolhida)
        return self.cfg.ciclo.janela_s

    def _entrar_projeto(self, proj, falar: bool = True) -> None:
        """Entra no modo code nesse projeto, com os ajustes do Léo (narração e
        quem programa) e o vocabulário do projeto no Whisper."""
        try:
            escolhas = ajustes.ler()
        except Exception:
            escolhas = {}
        self.agente.narracao = escolhas.get("code_narracao", "normal")
        if escolhas.get("code_persona") in ("jarvis", "friday") and hasattr(self, "trocar_persona"):
            self.trocar_persona(escolhas["code_persona"])
        self.agente.entrar_code(proj)
        base = _nomes_do_vocabulario(self.cfg.raiz / "atalhos.toml")
        self.transcritor.usar_vocabulario(base + ["modo code"] + projetos.vocabulario(proj))
        if falar:
            self._falar(f"Modo code no {proj.nome.removeprefix('Projeto ')}. Pode falar.")

    def _desfazer(self, ident: str, arquivo: str) -> str:
        """O Desfazer do cartão "Alterou N arquivos" (ou "desfaz isso"): os
        arquivos voltam como estavam antes daquela resposta. Devolve a frase."""
        if self.agente.ocupado:
            return "Tô no meio de uma coisa. Fala para antes, ou espera eu terminar."
        try:
            r = self.agente.desfazer(ident, arquivo)
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            return f"Não desfiz: {e}."
        self.registrador.registrar_estado("desfez", id=r["id"], arquivos=r["voltaram"])
        self.emissor.emitir("desfeito", id=r["id"], caminho=r["caminho"], desfeito=r["desfeito"],
                            voltaram=r["voltaram"])
        n = len(r["voltaram"])
        return "Desfeito: o arquivo voltou como tava." if n == 1 else f"Desfeito: os {n} arquivos voltaram como tavam."

    def _desfazer_git(self, caminho: str, arquivo: str) -> str:
        """O "Desfazer arquivo" do painel Mudanças: volta ao último commit."""
        if self.agente.ocupado:
            return "Espera ele terminar (ou diz \"para\") pra desfazer."
        if self.agente.code is None or str(self.agente.code.caminho) != caminho:
            return "Só no projeto aberto no modo code."
        from jarvis.agente import desfazer
        try:
            copia = desfazer.desfazer_git(self.agente.code.caminho, arquivo)
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            return f"Não desfiz: {e}."
        self.registrador.registrar_estado("desfez_git", arquivo=arquivo, copia=copia)
        self.emissor.emitir("desfeito", id="", caminho=caminho, desfeito=[], voltaram=[arquivo])
        return f"Voltou ao último commit: {arquivo} (guardei uma cópia de como tava)."

    def criar_projeto(self, nome: str, falar: bool = True) -> str | None:
        """Projeto novo na pasta Projetos do HD e já entra no modo code nele
        (chat novo). Devolve o motivo se não deu."""
        try:
            proj = projetos.criar(nome)
        except (projetos.NomeRuim, OSError) as e:
            if falar:
                self._falar(f"Não deu pra criar: {e}.")
            return str(e)
        self.registrador.registrar_estado("projeto_novo", nome=proj.nome, caminho=str(proj.caminho))
        self._entrar_projeto(proj, falar=False)
        if falar:
            self._falar(f"Criei o projeto {proj.nome} no HD e entrei no modo code. Do que vai ser?")
        return None

    def _modo_code(self, cmd: tuple[str, str], texto: str, voz=None) -> bool:
        """Entrar, trocar, criar e sair do modo code. False = não era (segue pro Claude)."""
        tipo, nome = cmd
        if tipo == "novo":
            self.registrador.registrar_estado("modo_code", pedido="novo", projeto=nome, dito=texto)
            if voz is not None and voz.quem == "outra":
                self._falar("Projeto novo só o dono pede.")
            elif self.agente.ocupado:
                self._falar("Tô no meio de uma coisa. Fala para antes, ou espera eu terminar.")
            elif not nome:
                self._falar("Qual o nome? Fala: cria um projeto novo chamado, e o nome.")
            else:
                self.criar_projeto(nome)
            self._renovar("janela reiniciada")
            return True
        if tipo == "trocar":
            achados = projetos.achar(nome)
            if not achados and not projetos.eh_o_da_nova(nome):
                return False   # "troca a música": não é projeto
            tipo = "entrar"
        self.registrador.registrar_estado("modo_code", pedido=tipo, projeto=nome, dito=texto)
        if self.agente.ocupado:
            self._falar("Tô no meio de uma coisa. Fala para antes, ou espera eu terminar.")
            self._renovar("janela reiniciada")
            return True
        if tipo == "sair":
            if self.agente.code is None:
                self._falar("Não tô no modo code.")
            else:
                self.agente.entrar_code(None)
                self.transcritor.usar_vocabulario(_nomes_do_vocabulario(self.cfg.raiz / "atalhos.toml"))
                self._falar("Saí do modo code.")
            self._renovar("janela reiniciada")
            return True
        if projetos.eh_o_da_nova(nome):
            self._falar("Esse não. O projeto da NOVA eu não mexo, é regra tua.")
            self._renovar("janela reiniciada")
            return True
        achados = projetos.achar(nome)
        if not achados:
            todos = [p.nome.removeprefix("Projeto ") for p in projetos.listar()]
            self._falar(f"Não achei esse projeto. Tenho: {', '.join(todos[:-1])} e {todos[-1]}." if len(todos) > 1
                        else "Não achei esse projeto.")
        elif len(achados) > 1:
            nomes = [p.nome for p in achados[:3]]
            self._falar(f"Qual deles: {', '.join(nomes[:-1])} ou {nomes[-1]}?")
        else:
            self._entrar_projeto(achados[0])
        self._renovar("janela reiniciada")
        return True

    def _falar(
        self, texto: str, *, acao: str | None = None, perguntando: bool = False,
        opcoes: list[str] | None = None, mostrar: str | None = None, so_voz: bool = False,
    ) -> tts.TemposDaFala:
        """Fala com o portão anti-eco fechado.

        `so_voz`: só o som, sem a fala entrar na conversa (o "ouvir de novo"
        da janela e do app, 11/11/2026).

        Sem isto o microfone pega a própria voz do Jarvis: o VAD dispara e ele
        se responde, e — pior neste etapa — o wake word pode se ouvir e acordar
        de novo em laço.

        `mostrar` é o texto da janela quando não é o falado: o bloco inteiro,
        quando só falta dizer o resto dele (o começo já foi em frases).
        """
        # Uma fala de cada vez, na ordem: a que está em fluxo termina antes.
        self._esperar_locutor()
        mostrar = texto if mostrar is None else mostrar
        # As opções da pergunta vão junto: a janela mostra como botões.
        extra = {"opcoes": list(opcoes)} if perguntando and opcoes else {}
        if not texto.strip() and mostrar:
            # Tudo já foi falado em frases: falta só o texto inteiro na janela.
            self.emissor.emitir("jarvis_disse", texto=mostrar, acao=acao,
                                perguntando=perguntando, **extra)
            return tts.TemposDaFala(primeiro_audio_s=0.0, sintese_total_s=0.0,
                                    reproducao_s=0.0, duracao_audio_s=0.0)
        if self._corpo is not None:
            return self._falar_no_corpo(texto, acao=acao, perguntando=perguntando, extra=extra,
                                        mostrar=mostrar, so_voz=so_voz)
        if self.gravando or self.calada:
            self.emissor.emitir("jarvis_disse", texto=mostrar, acao=acao, perguntando=perguntando, **extra)
            return tts.TemposDaFala(primeiro_audio_s=0.0, sintese_total_s=0.0,
                                    reproducao_s=0.0, duracao_audio_s=0.0)
        self.portao.fechar_portao()

        def ao_comecar() -> None:
            # Texto, estado "falando" e voz saem juntos: antes o texto chegava
            # na janela uns 2 s antes do som (o tempo de gerar a voz).
            self._sintetizando = False      # a voz começou: a ação que esperava pode ir
            self._mudar_estado("falando")
            if not so_voz:
                self.emissor.emitir(
                    "jarvis_disse", texto=mostrar, acao=acao, perguntando=perguntando, **extra
                )

        self._sintetizando = True
        try:
            # A barra do Modo Ajudante: cada frase quando começa a tocar (a legenda
            # anda junto) e o volume da voz dela (as barrinhas pulam de verdade).
            return tts.falar(self.voz, texto, dispositivo=self.dispositivo_saida,
                             ao_comecar=ao_comecar, parar=self._checar_parar,
                             ao_trecho=lambda frase, dur: self.emissor.emitir("fala_trecho", texto=frase, dur=round(dur, 3)),
                             ao_nivel=lambda v: self.emissor.quer("fala_nivel") and self.emissor.emitir("fala_nivel", v=round(v, 3)))
        finally:
            self._sintetizando = False
            time.sleep(self.guarda_s)
            self.portao.abrir_portao()
            self.ww.reiniciar()
            self.vad.reiniciar()

    def _falar_no_corpo(
        self, texto: str, *, acao: str | None, perguntando: bool, extra: dict, mostrar: str,
        so_voz: bool = False,
    ) -> tts.TemposDaFala:
        """A voz vai para o celular, pedaço por pedaço, pelos eventos "voz"
        da ponte. Sem portão: o microfone do PC não ouve o celular. No mudo,
        só o texto: a voz nem é gerada."""
        if self._mudo:
            self.emissor.emitir("jarvis_disse", texto=mostrar, acao=acao, perguntando=perguntando,
                                **extra)
            return tts.TemposDaFala(primeiro_audio_s=0.0, sintese_total_s=0.0,
                                    reproducao_s=0.0, duracao_audio_s=0.0)
        inicio = time.monotonic()
        primeiro: float | None = None
        duracao = 0.0
        try:
            for trecho in self.voz.sintetizar(texto):
                if self._checar_parar():
                    break
                if primeiro is None:
                    primeiro = time.monotonic() - inicio
                    self._mudar_estado("falando")
                    if not so_voz:
                        self.emissor.emitir("jarvis_disse", texto=mostrar, acao=acao,
                                            perguntando=perguntando, **extra)
                self.emissor.emitir("voz", para=self._corpo, taxa=trecho.taxa,
                                    pcm=base64.b64encode(trecho.pcm).decode("ascii"))
                duracao += len(trecho.pcm) / 2 / trecho.taxa
        finally:
            if primeiro is None and not so_voz:  # a voz falhou: o texto chega mesmo assim
                self.emissor.emitir("jarvis_disse", texto=mostrar, acao=acao,
                                    perguntando=perguntando, **extra)
            self.emissor.emitir("voz", para=self._corpo, fim=True)
        total = time.monotonic() - inicio
        return tts.TemposDaFala(primeiro_audio_s=primeiro or 0.0, sintese_total_s=total,
                                reproducao_s=0.0, duracao_audio_s=duracao)

    # -- a fala em fluxo: frase por frase, enquanto o Claude escreve -------

    @property
    def em_fluxo(self) -> bool:
        return self._locutor is not None

    def _com_voz(self) -> bool:
        return not (self._corpo is not None and self._mudo) and not self.calada

    def _escrever(self, bloco: int, delta: str) -> None:
        """O texto enquanto ele escreve. Com voz, fica segurado e aparece frase
        a frase, quando a voz de cada uma começa."""
        e = self._escrita.setdefault(bloco, ["", 0, self._com_voz()])
        e[0] += delta
        if not e[2]:
            self._liberar(bloco, len(e[0]))

    def _liberar(self, bloco: int, ate: int) -> None:
        e = self._escrita.get(bloco)
        if e is not None and ate > e[1]:
            self.emissor.emitir("escrevendo", bloco=bloco, delta=e[0][e[1]:ate])
            e[1] = ate

    def _soltar(self, bloco: int) -> None:
        """O bloco não fica mais segurado: o que chegou aparece, e o que vier, na hora."""
        e = self._escrita.get(bloco)
        if e is not None:
            e[2] = False
            self._liberar(bloco, len(e[0]))

    def _frase(self, s: Saida) -> None:
        bloco = int(s.titulo or 0)
        if not s.texto:
            # Acabaram as frases do bloco: o resto do texto (lista, código)
            # aparece quando a última frase começar a soar.
            if self._locutor is not None and not self._locutor.fechado:
                self._locutor.dizer("", (bloco, None))
                self._locutor.fechar()
            else:
                self._soltar(bloco)
            return
        if not self._com_voz():
            return
        if self._locutor is not None and self._locutor.fechado:
            self._esperar_locutor()  # o bloco anterior ainda falando: na ordem
        if self._locutor is None:
            self._acordar_se_dormindo()
            if self._primeira_frase is None:
                self._primeira_frase = time.monotonic()
            self._locutor_corpo = self._corpo
            if self._corpo is None and not self._capri_ouve_falando():
                self.portao.fechar_portao()
            self._locutor = tts.Locutor(self.voz, no_pc=self._corpo is None,
                                        dispositivo=self.dispositivo_saida,
                                        ao_trecho=self._trecho_do_locutor,
                                        ao_nivel=lambda v: self.emissor.quer("fala_nivel")
                                        and self.emissor.emitir("fala_nivel", v=round(v, 3)))
        self._ditas += 1
        self._locutor.dizer(s.texto, (bloco, s.ate))

    def _trecho_do_locutor(self, texto: str, dur: float, atraso: float) -> None:
        """A legenda da barra (13/11): a frase sai quando o som DELA começa, não quando
        o pedaço entra na fila da placa (atraso = o que ainda toca antes)."""
        loc = self._locutor

        def emitir():
            # 13/11: cortada (peraí, Parar, fala nova), a legenda do resto não aparece mais.
            if loc is None or not loc.cancelado:
                # 15/12: "falando" junto com a frase (o aviso "comecou" só é lido na
                # volta do laço e chegava depois: a 1ª frase curta saía sem boca nem balão)
                self._mudar_estado("falando")
                self.emissor.emitir("fala_trecho", texto=texto, dur=round(dur, 3))
        if atraso > 0.05:
            threading.Timer(atraso, emitir).start()
        else:
            emitir()

    def atender_locutor(self) -> None:
        """Os avisos do locutor. Chamado a cada volta do laço (e enquanto
        outra fala espera por ele)."""
        loc = self._locutor
        if loc is None:
            return
        for tipo, valor in loc.avisos():
            if tipo == "comecou":
                bloco, ate = valor
                if ate is not None:
                    self._comecadas += 1
                if ate is None:
                    self._soltar(bloco)
                else:
                    self._liberar(bloco, ate)
                if loc.primeiro_som is not None:
                    if self._primeiro_som is None:
                        self._primeiro_som = loc.primeiro_som
                    self._mudar_estado("falando")
            elif tipo == "trecho":
                self.emissor.emitir("voz", para=self._locutor_corpo, taxa=valor.taxa,
                                    pcm=base64.b64encode(valor.pcm).decode("ascii"))
            elif tipo == "acabou":
                self._locutor = None
                self._ditas = self._comecadas = 0
                if self._locutor_corpo is None:
                    time.sleep(self.guarda_s)
                    self.portao.abrir_portao()
                    self.ww.reiniciar()
                    self.vad.reiniciar()
                else:
                    self.emissor.emitir("voz", para=self._locutor_corpo, fim=True)
                if loc.cancelado:  # parou no meio: o texto que faltava aparece
                    for b in list(self._escrita):
                        self._soltar(b)
                if self.agente.ocupado:
                    self._mudar_estado("pensando")

    def _esperar_locutor(self) -> None:
        """Termina a fala em fluxo antes de outra (uma de cada vez, na ordem)."""
        if self._locutor is None:
            return
        self._locutor.fechar()
        while self._locutor is not None:
            self._checar_parar()
            self.atender_locutor()
            time.sleep(0.01)

    def _pausar(self, pausar: bool) -> None:
        """Pausa (ou continua) o que ela está fazendo na tela, sem cancelar nada."""
        from jarvis import ajudante as _aj
        if pausar:
            _aj.PAUSA.set()
        else:
            _aj.PAUSA.clear()
        self.registrador.registrar_estado("pausa" if pausar else "continuou")
        self.emissor.emitir("ajudante_pausa", pausado=pausar)

    def _checar_parar(self) -> bool:
        """Apertaram Parar (ou o ✕ da barra)? Então para tudo agora. E o ❚❚ da barra:
        pausa agora. Chamado no meio da fala e a cada volta do laço."""
        if self.pediu_parar():
            self._parar_tudo()
            return True
        if self.pediu_pausar():
            return self._pausa_do_botao()
        return False

    def passo_cel(self) -> None:
        """A cada volta do laço: a NOVA do celular, e o "parar a do PC" que ele escolheu lá."""
        if self.lado_cel is None:
            return
        from jarvis import ajudante as _aj
        while self.pedidos_de_pausa:
            self.pedidos_de_pausa.pop()
            if not _aj.PAUSA.is_set():
                self.registrador.registrar_estado("pausada_pelo_celular")
                self._pausa_do_botao()
                self.lado_cel.pausou_o_pc = True
        self.lado_cel.passo()

    def retomar_o_pc(self) -> None:
        """A do celular terminou: a do PC continua de onde parou (o ❚❚ de novo)."""
        from jarvis import ajudante as _aj
        if _aj.PAUSA.is_set():
            self.registrador.registrar_estado("continuou_depois_do_celular")
            self._pausa_do_botao()

    def _voz_carregando(self) -> bool:
        """Tem fala que ainda não começou a tocar? (chamado da thread do agente)"""
        return self._segurada is not None or self._sintetizando or self._ditas > self._comecadas

    def _descartar_falas(self) -> None:
        """Parou (para, peraí, ❚❚, ✕): as falas da tarefa que ainda iam sair não saem
        mais; o resto (o fim, a janela) segue na ordem."""
        self._segurada = None
        resto = []
        while True:
            try:
                s = self.agente.saidas.get_nowait()
            except queue.Empty:
                break
            if s.tipo != "falar":
                resto.append(s)
        for s in resto:
            self.agente.saidas.put(s)

    def _pausa_do_botao(self) -> bool:
        """O ❚❚ da barra (14/11): pausado, cala na hora (voz, legenda e tarefa) e a
        próxima fala dele manda, igual ao "peraí"; apertado de novo, continua.
        Devolve True quando é pra cortar a fala que está tocando."""
        from jarvis import ajudante as _aj
        if _aj.PAUSA.is_set():
            if self.agente.ocupado:
                self._pausar(False)
            else:   # como se ele falasse "continua" pausado: é com ela (não é a música)
                self._responder("continua", origem="texto")
            return False
        self._pausar(True)
        self._descartar_falas()
        if self._locutor is not None:
            self._locutor.cancelar()
        if self.agente.ocupado:
            self._parou_no_botao = True      # o "Parei." só aparece: pausa é silêncio
            self.agente.interromper()
        self._renovar("janela reiniciada")
        return True

    def _parar_tudo(self) -> None:
        """O botão Parar: cala a voz na hora (a frase tocando e as que vinham
        depois) e interrompe o Claude, que para de pensar e de escrever. Antes
        ele só parava depois de terminar de falar (o Léo, 26/10/2026)."""
        from jarvis import ajudante as _aj
        if _aj.PAUSA.is_set():          # parar solta a pausa (senão a trava seguraria a tarefa)
            self._pausar(False)
        self.registrador.registrar_estado("interrompeu", texto="(botão Parar)")
        self._parou_no_botao = True
        self._descartar_falas()
        if self._locutor is not None:
            self._locutor.cancelar()
        if self._pergunta is not None:
            saida, _ = self._pergunta
            self._pergunta = None
            self.agente.responder(saida, None)
        if self.agente.ocupado:
            self.agente.interromper()

    # -- laço --------------------------------------------------------------

    def passo(self, bloco: bytes) -> None:
        if self.estado is Estado.DORMINDO:
            self._dormindo(bloco)
        else:
            self._acordado(bloco)

    # 15/12/2026: o modelo da "Hey Capri" aprendeu só o "Capri" e disparava com "Mas,
    # Capri" (nota ~1,0), até ditando no VS Code. O Whisper confere o que foi dito: só
    # acorda com "ei/hey" (ou "rei", como o Whisper às vezes escreve) logo antes de "Capri".
    _CHAMOU_CAPRI = re.compile(r"\b(h?ei+|h?ey+|rei|ê|oi)\b[\s,.!?]*c[aá]p?ri", re.IGNORECASE)

    def _chamada_da_capri_confere(self) -> bool:
        import numpy as np
        audio = np.frombuffer(self.ww.audio_recente(), dtype=np.int16).astype(np.float32) / 32768
        try:
            texto = self.transcritor.transcrever(audio).texto
        except Exception:  # noqa: BLE001 - sem Whisper, vale o modelo (como antes)
            return True
        ok = bool(self._CHAMOU_CAPRI.search(texto or ""))
        if not ok:
            self.registrador.registrar_estado("capri_recusada", ouvido=texto)
            print(f"  hey capri recusado: ouvi {texto!r}", flush=True)
        return ok

    def _dormindo(self, bloco: bytes) -> None:
        disparou, evento = self.ww.processar(bloco)
        if evento is not None:
            self._registrar_evento(evento)
        if disparou:
            capri = self.cfg.capri
            if (capri is not None and capri.ligada and getattr(self.ww, "ultimo_rotulo", None) == capri.modelo_wake
                    and not self._chamada_da_capri_confere()):
                self.ww.reiniciar()
                return
            self.acordar(self.ww.ultimo_score)

    def _registrar_evento(self, evento: wakeword.Evento) -> None:
        self.eventos_wake += 1
        self.registrador.registrar_wake(
            pico=evento.pico,
            disparou=evento.disparou,
            pcm=evento.pcm,
            taxa=self.cfg.audio.taxa_amostragem,
            frames=evento.frames,
        )
        if not evento.disparou:
            # Quase-acerto: não acordou, mas chegou perto. É o dado que explica
            # um acordar indevido meses depois.
            self.emissor.emitir("quase_acerto", pico=evento.pico)

    # ---- "Mas, Capri" (15/12/2026, pedido do Léo; substitui o "peraí" pra Capri) ----
    # Enquanto a Capri fala ou trabalha, o microfone fica ABERTO (a entrada "NOVA -
    # microfone sem eco" tira a voz dela) e o detector da "Hey Capri" escuta junto: ele
    # dispara com qualquer "Capri". Disparou = ela pausa TUDO na hora (voz, cursor,
    # tarefa) e escuta; o que ele disser depois manda (continuar, parar, desfazer, mudar).
    def _capri_ouve_falando(self) -> bool:
        from jarvis import som
        return (self.persona == "capri" and self._corpo is None
                and os.environ.get("PULSE_SOURCE") == som.SEM_ECO)

    def _mas_capri(self, bloco: bytes) -> bool:
        capri = self.cfg.capri
        if self.persona != "capri" or capri is None or not capri.ligada:
            return False
        if not (self.agente.ocupado or self._locutor is not None):
            return False
        from jarvis import ajudante as _aj
        if _aj.PAUSA.is_set():
            return False
        disparou, _ = self.ww.processar(bloco)
        if not disparou or getattr(self.ww, "ultimo_rotulo", None) != capri.modelo_wake:
            return False
        self.ww.reiniciar()
        self.vad.reiniciar()
        self.registrador.registrar_estado("mas_capri")
        print("  mas, capri: pausou tudo e está escutando", flush=True)
        self._pausar(True)
        self._descartar_falas()
        if self._locutor is not None:
            self._locutor.cancelar()
        self._contar_parada = None          # calada: ela escuta, não conta onde parou
        if self.agente.ocupado:
            self.agente.interromper()
        self._renovar("mas capri")
        return True

    def _acordado(self, bloco: bytes) -> None:
        if self._mas_capri(bloco):
            return
        if self._locutor is not None and not self._locutor.cancelado and self._capri_ouve_falando():
            # Ela falando com o microfone aberto: só o "Mas, Capri" vale (o resto é ela).
            return
        segmento = self.vad.processar(bloco)
        self._talvez_nivel(bloco)

        if segmento is None:
            # O que os clientes mostram enquanto você fala é o VAD, não uma
            # suposição: `falando` é atualizado a cada bloco de 32 ms.
            if self.vad.falando:
                self._mudar_estado("escutando")
            elif self._visivel == "escutando":
                # A fala era curta demais e o VAD a descartou.
                self._mudar_estado("pensando" if self.agente.ocupado else "ouvindo")
            agora = time.monotonic()
            # A pergunta do Claude venceu sem resposta: vale "não respondeu".
            # Com o VAD em fala, espera a frase: ela começou dentro do prazo.
            if self._pergunta is not None and agora >= self._pergunta[1] \
                    and not self.vad.falando:
                saida, _ = self._pergunta
                self._pergunta = None
                self.registrador.registrar_estado("pergunta_sem_resposta", pergunta=saida.texto)
                self.agente.responder(saida, None)
                self._mudar_estado("pensando")
            # Nunca dormir no meio de uma frase, nem com o Claude trabalhando
            # ou esperando resposta: a resposta dele tem que ser ouvida.
            if agora >= self.prazo and not self.vad.falando and \
                    not self.agente.ocupado and self._pergunta is None \
                    and self.agente.saidas.empty() and self._locutor is None:
                self.dormir(f"{self.cfg.ciclo.janela_s:g} s sem fala")
            return

        self._mudar_estado("pensando")
        transcricao = self.transcritor.transcrever(segmento.audio)

        if not transcricao.texto:
            # O VAD ouviu, o Whisper não achou palavra. Fica calado (não ecoar
            # alucinação é regra desde a Etapa 0), mas a janela reinicia: você
            # falou, e deixar o relógio correr puniria você por uma falha dele.
            self.vazias += 1
            self.emissor.emitir("nao_entendi")
            self.registrador.registrar_descarte(
                "transcricao vazia",
                {"duracao_s": round(segmento.duracao_total_s, 3)},
            )
            self._renovar("janela reiniciada")
            return

        self._corpo = None
        self._responder(
            transcricao.texto, origem="voz", segmento=segmento, transcricao=transcricao,
            voz=self._identificar(segmento.audio),
        )

    def _responder(
        self,
        texto: str,
        *,
        origem: str,
        segmento=None,
        transcricao=None,
        voz: Voz | None = None,
    ) -> None:
        """Entrega a fala ao Claude (ou a um reflexo) e volta a ouvir.

        Um caminho só para voz e para texto digitado. **Não espera a
        resposta:** uma tarefa pode levar minutos e perguntar no meio, e o
        microfone tem que continuar ouvindo ("para", a resposta da pergunta).
        O que o Claude devolve chega por `atender_agente()`.
        """
        # Modo code: só a voz do Léo entra (decisão dele, 10/11/2026). A TV, um
        # vídeo ou outra pessoa do lado são ignorados, sem gastar nada.
        if getattr(self.agente, "code", None) is not None and voz is not None and voz.quem == "outra":
            self.registrador.registrar_estado("code_outra_voz_ignorada", texto=texto, nota=round(voz.nota, 3))
            self._mudar_estado("ouvindo")
            return
        # Tela bloqueada: só o Léo (decisão dele, 23/10/2026). Outra voz nem
        # chega ao Claude. Digitado (voz None) vale como ele.
        if voz is not None and voz.quem != "leo":
            from jarvis.nucleo import tela
            # A tarefa marcada desbloqueou sozinha: pra outra voz, continua bloqueada.
            t = getattr(self, "tarefas", None)
            if tela.bloqueada() or (t is not None and t.bloquear_no_fim):
                if t is not None:
                    t.volta_a_calar()
                self.registrador.registrar_estado("tela_bloqueada_outra_voz", texto=texto, quem=voz.quem)
                self.dormir("tela bloqueada: só o dono")
                return
        if getattr(self, "tarefas", None) is not None and origem in ("voz", "texto"):
            self.tarefas.ele_chegou(certeza=True)
        self._mudar_estado("pensando")
        self.emissor.emitir("voce_disse", texto=texto, origem=origem)
        # A Capri (14/12/2026): chamada pelo nome, e SÓ pelo Léo. A voz de outra pessoa
        # dizendo "Capri" não troca nada (digitado ou fala curta valem como ele).
        if personas.chamou_capri(texto) and (voz is None or voz.quem != "outra"):
            self.trocar_persona("capri")
        elif (getattr(self, "_acordou_capri", False) and self.persona == "capri"
              and voz is not None and voz.quem == "outra"):
            # "Hey Capri" na voz de outra pessoa: quem atende é a Friday.
            self.trocar_persona("friday")
        self._acordou_capri = False

        # 1. A resposta a uma pergunta dele (permissão, dúvida).
        if self._pergunta is not None:
            saida, _ = self._pergunta
            self._pergunta = None
            self.registrador.registrar_estado("resposta_a_pergunta",
                                              pergunta=saida.texto, resposta=texto)
            self.agente.responder(saida, texto, voz)
            self._mudar_estado("pensando")
            return

        # 2. "Dorme aí". Com tarefa em andamento ela continua, e o resultado
        #    acorda o Jarvis para ser dito.
        if e_comando_de_dormir(texto):
            # 14/11/2026: nada de "Tá bom." pronto. Vai pro Claude, que responde do jeito
            # dela (no meio de uma tarefa: termina e depois dorme). Ela dorme quando a
            # resposta acabar, mesmo se esquecer a ferramenta ou o Claude falhar.
            self.registrador.registrar_estado("pediu_para_dormir", texto=texto)
            self.agente.dormir_ao_terminar = True
            nota = (f"[Ele pediu pra você DORMIR (disse: «{texto}»). Responda do seu jeito, bem curto. "
                    "Se você está no meio de uma tarefa, diga que termina e depois dorme, e termine. "
                    "Você dorme sozinha quando a resposta acabar.]")
            if self.agente.ocupado:
                self.agente.pedir(texto, origem, nota, voz)
                self._mudar_estado("pensando")
                return
            self._contexto = "\n".join(p for p in (self._contexto, nota) if p)
            self._ir_pro_claude(texto, origem, voz, segmento, transcricao)
            return

        # 2b. O modo code: entrar, trocar de projeto, sair (do corpo, não do Claude).
        # 15/12/2026 (Léo): o modo code foi pra PRATELEIRA junto com o Modo Janela.
        cmd = None if MODO_CODE_NA_PRATELEIRA else comando_code(texto, getattr(self.agente, "code", None) is not None)
        if cmd is not None and self._modo_code(cmd, texto, voz):
            return
        # 2b'. O modo foco: "modo foco por uma hora", "sai do modo foco".
        minutos = comando_foco(texto)
        if minutos is not None:
            self._falar(self.definir_foco(minutos))
            self._renovar("janela reiniciada")
            return
        # 2c. Dentro do modo code: "desfaz isso" e "modo plano"/"pergunta antes"/
        #     "pode fazer sozinho"/"só olhar" (etapa 3 do tchan).
        extra = comando_code_extra(texto) if getattr(self.agente, "code", None) is not None else None
        if extra is not None:
            self.registrador.registrar_estado("modo_code", pedido=extra[0], valor=extra[1], dito=texto)
            if extra[0] == "desfazer":
                self._falar(self._desfazer("", ""))
            else:
                ajustes.mudar(code_permissao=extra[1])
                self.emitir_ajustes()
                self._falar({"auto": "Beleza, faço sozinho e te conto.",
                             "perguntar": "Beleza, pergunto antes de mudar cada arquivo.",
                             "plano": "Beleza, te conto o plano antes de mexer.",
                             "olhar": "Beleza, só olho e explico, sem mudar nada."}[extra[1]])
            self._renovar("janela reiniciada")
            return

        # 3. Com o Claude trabalhando: "para" interrompe; o resto entra na
        #    tarefa (medido: ele incorpora a fala nova).
        from jarvis import ajudante as _aj
        if not _aj.PAUSA.is_set() and e_pedido(texto, COMANDOS_DE_PAUSAR) \
                and (self.agente.ocupado or self.agente.no_ajudante):
            # 13/11: pausar = parar o cursor E soltar a tarefa, pra ele poder explicar.
            self._pausar(True)
            self._descartar_falas()
            if self._locutor is not None:
                self._locutor.cancelar()
            if self.agente.ocupado:
                # O fim da tarefa interrompida chega daqui a pouco: aí ela conta (_fim).
                self._contar_parada = (texto, "pausar")
                self.agente.interromper()
                self._mudar_estado("pensando")
            else:
                self._contar_parada = None
                self._pedir_conta_da_parada(texto, "pausar")
            return
        if comeca_com_pausa(texto) and (self.agente.ocupado or self.agente.no_ajudante):
            # "Peraí, ..." no meio da fala: a voz e a legenda param já; o resto é pedido.
            self._descartar_falas()
            if self._locutor is not None:
                self._locutor.cancelar()
            self.registrador.registrar_estado("interrompeu_falando", texto=texto)
        # 13/11 (2º): a pausa dura até ele falar de novo. O que ele disser depois do
        # "peraí" MANDA: ordem nova ou correção ela faz na hora, sem esperar "continua".
        pausada = _aj.PAUSA.is_set()
        if pausada:
            self._pausar(False)
            if e_pedido(texto, COMANDOS_DE_CONTINUAR):
                nota = ("[O Léo disse 'continua': siga a tarefa que foi pausada de onde parou. "
                        "Olhe a tela antes.]")
            else:
                nota = ("[O Léo tinha te pausado e agora disse isto. É o que vale AGORA: se for "
                        "ordem ou correção, faça já (a tela está liberada); se ele explicou algo da "
                        "tarefa, siga a tarefa levando isso em conta; se for só pergunta, responda.]")
            self._contexto = "\n".join(p for p in (self._contexto, nota) if p)
            # Ordem nova depois do peraí segue o caminho normal (até reflexo, "aumenta o
            # volume"); só o "continua" é com ELA, nunca a música (14/11: ia pro reflexo).
            pausada = e_pedido(texto, COMANDOS_DE_CONTINUAR)
        if self.agente.ocupado:
            if e_pedido_de_parar(texto):
                self.registrador.registrar_estado("interrompeu", texto=texto)
                self._descartar_falas()    # as falas que esperavam a brecha não saem mais (14/11)
                if self._locutor is not None:
                    self._locutor.cancelar()
                self._contar_parada = (texto, "parar")
                self.agente.interromper()
            else:
                self.registrador.registrar_estado("fala_no_meio", texto=texto)
                contexto = self._tirar_contexto()
                self.agente.pedir(texto, origem, contexto, voz)
            self._mudar_estado("pensando")
            return

        # 4. Reflexo: pausa, volta, volume. 0 s, sem o Claude.
        # Pausada/continuando no Modo Ajudante: é com ela ("continua" não é a música).
        r = None if pausada else reflexo(texto, self.cfg.midia.limite_confirmacao, self.cfg.midia.passo_volume)
        if r is not None:
            # OBS: o modo gravação muda ANTES da confirmação ("Gravando." não pode
            # sair na gravação; "Gravação parada." já pode ser falado).
            if r.acao in ("obs:gravar", "obs:continuar"):
                self.definir_gravacao(True)
            elif r.acao in ("obs:parar", "obs:pausar"):
                self.definir_gravacao(False)
            self.acoes += 1 if r.acao else 0
            self.registrador.registrar_estado("decisao", resposta=r.fala, acao=r.acao,
                                              origem="reflexo", dito=texto)
            self._falar(r.fala, acao=r.acao)
            self._renovar("janela reiniciada")
            return

        # 5. O Claude.
        self._ir_pro_claude(texto, origem, voz, segmento, transcricao)

    def _ir_pro_claude(self, texto, origem, voz, segmento, transcricao) -> None:
        contexto = self._tirar_contexto()
        if origem in ("voz", "texto"):
            nota = self._nota_das_copias()
            feitas = ""
            if getattr(self, "tarefas", None) is not None and not self.agente.ocupado:
                feitas = tarefas.por_contar(self.tarefas.feitas)
            contexto = "\n".join(p for p in (contexto, nota, feitas) if p)
        if origem in ("voz", "texto") and self._primeira_da_manha():
            nota = ("[Primeira conversa do dia no PC, de manhã: junto com o que ele "
                    "pediu, dê o briefing do \"Bom dia\" (CLAUDE.md da casa), curto.]")
            contexto = "\n".join(p for p in (nota, contexto) if p)
        self.registrador.registrar_estado("pedido", texto=texto, origem=origem,
                                          contexto=contexto or None)
        self._pedido = (time.monotonic(), segmento, transcricao)
        self._primeira_frase = self._primeiro_som = None
        self._parou_no_botao = False
        self.agente.pedir(texto, origem, contexto, voz)

    def _primeira_da_manha(self) -> bool:
        """O briefing da manhã: só no PC (o Léo de manhã vai para a escola; no fim
        de semana acorda e vai direto para o computador), no primeiro pedido ao
        Claude do dia, antes das 14h. O dia do último fica em `.ultimo-briefing`,
        na casa, para religar o Jarvis não repetir."""
        agora = datetime.now()
        if agora.hour >= 14:
            return False
        marca = self.agente.casa / ".ultimo-briefing"
        hoje = agora.date().isoformat()
        try:
            if marca.read_text().strip() == hoje:
                return False
        except OSError:
            pass
        marca.write_text(hoje + "\n")
        return True

    # -- o que o Claude devolve --------------------------------------------

    def atender_agente(self) -> None:
        """Recolhe o que o Claude mandou. Chamado a cada volta do laço (e nunca com o
        Léo falando). Uma fala no meio da tarefa por vez, e entre duas o microfone
        fica aberto ESCUTA_ENTRE_FALAS_S: se ele começar a falar ("para", "peraí"),
        o laço espera a frase dele antes da próxima (14/11)."""
        while True:
            if self._segurada is not None:
                saida, self._segurada = self._segurada, None
            else:
                try:
                    saida = self.agente.saidas.get_nowait()
                except queue.Empty:
                    return
            if saida.tipo == "falar" and time.monotonic() < self._escuta_ate:
                self._segurada = saida
                return
            self._saida(saida)
            if saida.tipo == "falar":
                self._escuta_ate = time.monotonic() + ESCUTA_ENTRE_FALAS_S
                return

    def _saida(self, s: Saida) -> None:
        if s.tipo == "parcial":
            # O texto enquanto ele escreve: só para a janela (fora do log e do
            # histórico), no ritmo da voz (`_escrever`).
            if s.janela == "descartar":
                if self._locutor is not None:
                    self._locutor.cancelar()
                self._escrita.clear()
                self.emissor.emitir("escrevendo", fim=True, descartar=True)
            else:
                self._escreveu = True
                self._escrever(int(s.titulo or 0), s.texto)
            return
        if s.tipo == "frase":
            self._frase(s)
            return
        if s.tipo == "atividade":
            self.acoes += 1
            self.registrador.registrar_estado("atividade", texto=s.texto)
            self.emissor.emitir("atividade", texto=s.texto)
        elif s.tipo == "mostrar":
            self.registrador.registrar_estado("mostrar", titulo=s.titulo, texto=s.texto)
            self.emissor.emitir("mostrar", titulo=s.titulo, texto=s.texto)
        elif s.tipo == "zap_mandado":    # mandou no WhatsApp: o pop-up mostra e fecha (13/11)
            dados = json.loads(s.texto)
            self.zap_mandado(dados["jid"], dados["texto"])
        elif s.tipo == "capri_lugar":    # 16/12/2026: ele mandou a Capri pra um lugar da tela
            self.emissor.emitir("capri_lugar", **json.loads(s.texto))
        elif s.tipo == "palco":          # o palco do Ajudante (13/11/2026): a janela desenha
            self.emissor.emitir("palco", **json.loads(s.texto))
        elif s.tipo == "ajudante":       # o Modo Ajudante: a janela vira a barrinha (12/11/2026)
            self.emissor.emitir("ajudante", ligado=s.texto == "ligar")
        elif s.tipo == "falar":
            self._acordar_se_dormindo()
            self.registrador.registrar_estado("fala_no_meio_da_tarefa", fala=s.texto)
            self._falar(s.texto if s.resto is None else s.resto, mostrar=s.texto)
            self._mudar_estado("pensando")
        elif s.tipo == "perguntar" and self.calada:
            # Ninguém pra responder: decide ou para.
            self.registrador.registrar_estado("pergunta_sem_ele", texto=s.texto[:300])
            self.agente.responder(s, tarefas.SEM_ELE)
        elif s.tipo == "perguntar":
            self._acordar_se_dormindo()
            fala = _pergunta_falada(s.texto, s.opcoes)
            self.registrador.registrar_estado("pergunta", fala=fala, opcoes=s.opcoes)
            self._falar(fala, perguntando=True, opcoes=s.opcoes)
            # O prazo conta de quando ele TERMINA de perguntar.
            self._pergunta = (s, time.monotonic() + self.cfg.agente.validade_pergunta_s)
            self._renovar("pergunta feita")
        elif s.tipo == "desbloqueio":
            # O pedido de desbloquear: o app mostra "Desbloquear o PC?" (se
            # estiver conectado na hora; fechado, busca em /desbloqueio).
            from jarvis.nucleo import desbloqueio
            pedido = desbloqueio.pendente()
            if pedido is not None:
                self.registrador.registrar_estado("pediu_desbloqueio", id=pedido["id"])
                self.emissor.emitir("desbloqueio", id=pedido["id"], expira_em=pedido["expira_em"])
        elif s.tipo == "fim" and self.calada:
            # A tarefa marcada acabou sem ele por perto: nada falado; ela conta quando ele chamar.
            self._pedido = None
            self.agente.bloquear_ao_terminar = self.agente.dormir_ao_terminar = False
            self.registrador.registrar_estado("resposta", fala=s.texto, interrompido=s.interrompido)
            self.emissor.emitir("jarvis_disse", texto=s.texto or "Feito.", acao="tarefa:marcada", perguntando=False)
            self._fim_da_escrita()
            self.tarefas.terminou(s.texto, s.interrompido)
            self.atualizar_aviso()
            self.dormir("tarefa marcada pronta")
        elif s.tipo == "fim":
            if getattr(self, "tarefas", None) is not None:
                self.tarefas.terminou(s.texto, s.interrompido)    # era com ele por perto: fala normal
            self._fim(s)
            if getattr(self, "_rotina_do_recado", None):
                threading.Thread(target=self._avisar_rotina_feita, args=(s.texto, s.interrompido),
                                 daemon=True).start()
            if getattr(self.agente, "bloquear_ao_terminar", False):
                # Só agora, com a resposta já falada (antes bloqueava no meio).
                self.agente.bloquear_ao_terminar = False
                from jarvis.nucleo import tela
                self.registrador.registrar_estado("bloqueou_a_tela")
                tela.bloquear()
            # O que ainda estava "escrevendo" (interrompido, sem fala) fica
            # como texto normal na janela.
            self._fim_da_escrita()
            self.atualizar_aviso()
            if getattr(self.agente, "dormir_ao_terminar", False):
                # 13/11: ela entendeu que era pra dormir (ferramenta dormir), já falou: dorme.
                self.agente.dormir_ao_terminar = False
                self.registrador.registrar_estado("pediu_para_dormir", texto="(entendido pelo Claude)")
                self.dormir("você pediu")
        elif s.tipo == "code":
            # Entrou/saiu do modo code: a janela e o app mostram o projeto (no "cerebro").
            self.registrador.registrar_estado("modo_code_ativo", projeto=s.texto)
            self.emitir_cerebro()
            # O Plano e o Terminal são do projeto que saiu.
            self.emissor.emitir("plano", itens=[])
            self.emissor.emitir("terminal", limpar=True)
        elif s.tipo in ("alteracoes", "terminal", "plano", "contexto"):
            # Os painéis do modo code (etapa 3 do tchan, 11/11/2026).
            dados = json.loads(s.texto)
            if s.tipo == "alteracoes":
                self.registrador.registrar_estado("alteracoes", id=dados["id"], arquivos=len(dados["arquivos"]))
            if s.tipo == "plano":
                self.emissor.emitir("plano", itens=dados)
            else:
                self.emissor.emitir(s.tipo, **dados)
        elif s.tipo == "sessao":
            # Chat novo ou retomado: a janela troca a conversa que mostra.
            falas = []
            if s.janela == "continuada":
                try:
                    falas = sessoes.falas(self.agente.casa, s.texto)
                except Exception as e:
                    self.registrador.registrar_estado("conversa_erro", erro=str(e))
            self.registrador.registrar_estado("conversa", id=s.texto, como=s.janela)
            self.emissor.emitir("conversa_atual", id=s.texto, falas=falas)
        elif s.tipo == "erro":
            fala = {"limite": self._fala_de_limite(self.agente.limite.volta_em),
                    "offline": self.persona_cfg.sem_internet,
                    "sem_conta": self.persona_cfg.sem_conta}.get(
                        s.texto, self.persona_cfg.cerebro_falhou)
            self.registrador.registrar_estado("erro_do_claude", tipo=s.texto, detalhe=s.titulo)
            self._fim_da_escrita()
            self._pedido = None
            self._acordar_se_dormindo()
            self._falar(fala)
            self.atualizar_aviso()
            if getattr(self.agente, "dormir_ao_terminar", False):
                self.agente.dormir_ao_terminar = False   # ele tinha pedido pra dormir
                self.dormir("você pediu")
                return
            self._renovar("janela reiniciada")

    def _fim_da_escrita(self) -> None:
        """Fecha o texto em pedaços do turno, se houve (beta 0.5)."""
        for bloco in list(self._escrita):
            self._soltar(bloco)
        self._escrita.clear()
        if getattr(self, "_escreveu", False):
            self._escreveu = False
            self.emissor.emitir("escrevendo", fim=True, descartar=False)

    def _fim(self, s: Saida) -> None:
        pedido, self._pedido = self._pedido, None
        claude_s = time.monotonic() - pedido[0] if pedido else 0.0
        if s.interrompido and self._locutor is not None:
            self._locutor.cancelar()
        # O que já está sendo falado em frases termina antes do painel e do resto.
        self._esperar_locutor()
        primeira_frase, primeiro_som = self._primeira_frase, self._primeiro_som
        self._primeira_frase = self._primeiro_som = None
        if s.janela:
            self.emissor.emitir("mostrar", titulo="", texto=s.janela)
        if s.interrompido and self._contar_parada is not None and not self._parou_no_botao:
            # Parou pela voz: ela mesma conta o que parou (14/11/2026, nada de "Parei." pronto).
            dito, como = self._contar_parada
            self._contar_parada = None
            self.registrador.registrar_estado("resposta", fala="", interrompido=True,
                                              claude_s=round(claude_s, 2))
            self._pedir_conta_da_parada(dito, como)
            return
        self._contar_parada = None
        # Interrompido sem ser pela voz (os botões, que são calados): nada de "Parei." pronto.
        fala_texto = "" if s.interrompido else s.texto
        self.registrador.registrar_estado("resposta", fala=fala_texto, janela=s.janela,
                                          interrompido=s.interrompido, claude_s=round(claude_s, 2))
        if not fala_texto:
            # O Claude achou que não era com ele (vídeo, TV, conversa com
            # outra pessoa): fica calado e NÃO reinicia a janela de 30 s, para
            # voltar a dormir sozinho no tempo de sempre.
            self.emissor.emitir("ignorado", texto="")
            if self.estado is Estado.ACORDADO:
                self._mudar_estado("ouvindo")
            return
        self._acordar_se_dormindo()
        falta = fala_texto if s.resto is None or s.interrompido else s.resto
        if s.interrompido and self._parou_no_botao:
            # Quem apertou Parar quer silêncio: o "Parei." só aparece.
            self.emissor.emitir("jarvis_disse", texto=fala_texto, acao=None, perguntando=False)
            fala = tts.TemposDaFala(primeiro_audio_s=0.0, sintese_total_s=0.0,
                                    reproducao_s=0.0, duracao_audio_s=0.0)
        else:
            fala = self._falar(falta, mostrar=fala_texto)
        self._parou_no_botao = False
        if primeiro_som is not None and primeira_frase is not None and pedido:
            # Fala em fluxo: o Claude até a 1ª frase; a voz, dela até soar.
            nucleo_s, tts_s = primeira_frase - pedido[0], primeiro_som - primeira_frase
        else:
            nucleo_s, tts_s = claude_s, fala.primeiro_audio_s

        # Tempos e .wav só existem para o que foi FALADO: texto digitado não
        # tem segmento, nem Whisper, nem espera de silêncio para medir.
        if pedido and pedido[1] is not None and pedido[2] is not None:
            segmento, transcricao = pedido[1], pedido[2]
            tempos = Tempos(
                duracao_segmento_s=segmento.duracao_total_s,
                espera_silencio_s=segmento.espera_silencio_s,
                stt_s=transcricao.segundos,
                nucleo_s=nucleo_s,
                tts_primeiro_s=tts_s,
                tts_total_s=fala.sintese_total_s,
                reproducao_s=fala.reproducao_s,
            )
            self.frases += 1
            self.resumo.adicionar(tempos)
            self.registrador.registrar_frase(
                segmento=segmento,
                texto=transcricao.texto,
                tempos=tempos,
                idioma=transcricao.idioma,
                probabilidade_idioma=transcricao.probabilidade_idioma,
            )
            self.emissor.emitir(
                "tempos",
                stt_s=transcricao.segundos,
                nucleo_s=nucleo_s,
                tts_s=tts_s,
                latencia_s=tempos.latencia_percebida_s,
            )
        self.atualizar_aviso()
        # A janela reinicia quando ELE termina de responder, não quando você
        # termina de falar.
        self._renovar("janela reiniciada")

    def _nota_das_copias(self) -> str:
        """A pasta dos grupos (14/11/2026): ele mexeu no original de uma cópia; ela pergunta
        (uma vez por mudança), na próxima vez que ele falar com ela, se atualiza."""
        try:
            from jarvis.grupo import pasta
            mudados = pasta.mudados()
            if not mudados:
                return ""
            pasta.marcar_perguntado(mudados)
        except Exception:  # noqa: BLE001 - o HD fora não atrapalha o pedido
            return ""
        lista = "; ".join(f"«{m['nome']}» na pasta do grupo «{m['pasta']}» (original: {m['origem']})"
                          for m in mudados)
        return ("[Cópias na pasta de grupo cujo ORIGINAL ele mexeu depois: " + lista + ". Junto com a "
                "resposta, pergunte numa frase, do seu jeito, se ele quer atualizar a cópia (pasta_do_grupo, "
                "acao atualizar, com o caminho do original). Se não quiser, deixe como está.]")

    def _falar_pedido_do_grupo(self, a: dict) -> None:
        """O pedido do grupo que espera o sim dele: além da notificação do app, se ele está
        no PC ela fala, com a frase que ELA pensou no grupo (nada de frase pronta, 14/11)."""
        from jarvis import presenca
        fala = str(a.get("fala") or "").strip()
        if not fala or self.jogo or self.gravando or self.em_foco():
            return
        if self._pergunta is not None or self._locutor is not None or self.agente.ocupado:
            return    # ela está no meio de outra coisa: fica a notificação do app
        if not presenca.no_pc():
            return
        corpo, self._corpo = self._corpo, None
        try:
            self._ctx_whats = (
                f"[Pedido de liberação de um grupo do WhatsApp (id {a['id']}): {a['quem']} pediu "
                f"«{a['pedido']}». Você acabou de falar disso pra ele: «{fala}». Se ele responder que sim "
                "ou que não, use pedido_do_grupo com esse id.]", time.monotonic() + 120)
            if self.estado is Estado.DORMINDO:
                self._acordar_por_texto()
            self.registrador.registrar_estado("pedido_do_grupo_falado", id=a["id"])
            self._falar(fala, acao="grupo:pedido")
            self._renovar("janela aberta")
        finally:
            self._corpo = corpo

    def _pedir_conta_da_parada(self, dito: str, como: str) -> None:
        """Ela parou (ou pausou) pela voz dele: o Claude conta, curto e do jeito dela."""
        if como == "parar":
            nota = (f"[Ele te mandou PARAR (disse: «{dito}») e você já parou: a tarefa foi interrompida. "
                    "Diga, do seu jeito e bem curto, que parou e o quê. NÃO retome a tarefa nem faça mais nada.]")
        else:
            nota = (f"[Ele te PAUSOU (disse: «{dito}»): você parou onde estava e a tela está travada. Diga, "
                    "do seu jeito e bem curto, que está esperando ele. NÃO continue nem mexa em nada até ele falar.]")
        self.registrador.registrar_estado("contar_parada", como=como)
        self._pedido = (time.monotonic(), None, None)
        self._primeira_frase = self._primeiro_som = None
        self.agente.pedir("", "voz", nota, None)
        self._mudar_estado("pensando")

    def _acordar_se_dormindo(self) -> None:
        """O Claude terminou ou perguntou com o Jarvis dormindo (o Léo disse
        "dorme aí" no meio da tarefa): acorda sem saudação para dizer. Na
        conversa pelo celular, não: a resposta vai para lá."""
        if self.estado is Estado.DORMINDO and self._corpo is None and not self.calada:
            self._acordar_por_texto()

    def _fala_de_limite(self, volta_em: float | None) -> str:
        p = self.persona_cfg
        if not volta_em:
            return p.limite_acabou_sem_hora
        volta = dt.datetime.fromtimestamp(volta_em)
        hora = relogio.hora_falada(volta).removeprefix("É ").removeprefix("São ").rstrip(".")
        hora = ("ao " if hora.startswith("meio-dia") else "à " if hora.startswith(("meia", "uma"))
                else "às ") + hora
        minutos = max(1, round((volta_em - dt.datetime.now().timestamp()) / 60))
        h, m = divmod(minutos, 60)
        falta = (f"{h} hora{'s' if h > 1 else ''}" if h else "") + \
                (" e " if h and m else "") + (f"{m} minuto{'s' if m > 1 else ''}" if m else "")
        return p.limite_acabou.format(hora=hora, falta=falta)

    # -- aviso do cérebro de nuvem (limite / sem internet) ---------------------

    def atualizar_aviso(self, conferir_internet: bool = False) -> None:
        """Manda para a janela o estado do Claude, só quando muda.

        `conferir_internet` é o relógio de 30 s do laço: sem ele, o aviso de
        "sem internet" só sairia no próximo pedido, mesmo com a rede de volta.
        """
        if conferir_internet:
            self.agente.conferir_internet()
        # O uso da assinatura (a página de Ajustes da janela), só quando muda.
        uso = getattr(self.agente, "uso", {})
        if uso and uso != getattr(self, "_ultimo_uso", None):
            self._ultimo_uso = dict(uso)
            self.emissor.emitir("uso", **uso)
            # O histórico (Ajustes → Uso: o gasto por dia e o ritmo; etapa 4 do tchan).
            try:
                from jarvis.nucleo import estatisticas
                code = getattr(self.agente, "code", None)
                estatisticas.registrar(uso, getattr(self.agente, "_modelo_atual", ""), code.nome if code else "")
            except OSError:
                pass
        s = self.agente.situacao()
        chave = (s.get("tipo"), s.get("volta_em") if s.get("tipo") == "limite" else None)
        if chave == getattr(self, "_ultimo_aviso", None):
            return
        self._ultimo_aviso = chave
        # "situacao", e não "tipo": o emitir() já usa `tipo` como nome do evento.
        self.emissor.emitir("aviso", situacao=s.get("tipo", "ok"),
                            volta_em=s.get("volta_em"), uso_5h=s.get("uso_5h"))

    # -- WhatsApp: chegou mensagem ------------------------------------------

    # -- proativa (13/12/2026, fase 4, etapa 5) -----------------------------------------

    def longe(self) -> bool:
        """Ele está longe do PC: a tela bloqueada (olhado no máximo a cada 20 s)."""
        t = getattr(self, "tarefas", None)
        if t is not None and t.bloquear_no_fim:
            return True          # quem desbloqueou foi a tarefa marcada, não ele
        agora = time.monotonic()
        visto = getattr(self, "_longe_visto", (-1e9, False))
        if agora - visto[0] > 20:
            from jarvis.nucleo import tela
            try:
                visto = (agora, bool(tela.bloqueada()))
            except Exception:
                visto = (agora, False)
            self._longe_visto = visto
        return visto[1]

    def proativo(self, titulo: str, texto: str, *, serio: bool = False, quem: str = "") -> None:
        """Longe do PC: o aviso vai por mensagem pro WhatsApp dele; sério (PC esquentando, disco
        lotado, mensagem urgente) também liga, se o horário deixar (no silêncio, ligação só em
        emergência, e isso aqui nunca é). No PC: só falado, como sempre (sem chegar em dobro)."""
        lado, chamador = getattr(self, "lado_whats", None), getattr(self, "chamador", None)
        if lado is None or not texto or not self.longe():
            return
        if serio and chamador is not None:
            threading.Thread(target=chamador.pro_leo, args=(f"{titulo}: {texto}", False, self.persona, quem),
                             daemon=True, name="nova-proativa").start()
        else:
            lado.avisar(f"*{titulo}*\n{texto}")

    def anunciar_whatsapp(self) -> None:
        """O que a triagem decidiu (jarvis/agente/triagem.py, 13/11/2026): fala
        CURTO e abre o pop-up da conversa no palco, e fica ouvindo pra ele
        responder sem "hey Jarvis". Nada vai pro chat da janela."""
        # Com uma pergunta do Claude no ar, o aviso espera: a próxima fala do
        # Léo é a resposta dela, e um aviso no meio embaralharia as duas. Com
        # uma resposta sendo falada em frases, também: não corta no meio.
        if self.avisos is None or self._pergunta is not None or self._locutor is not None:
            return
        aviso = self.avisos.checar()
        if aviso is None:
            return
        # Ele respondeu pelo celular com o pop-up aberto: fecha.
        for chat in aviso.fechar:
            self._ctx_whats = None     # respondeu pelo celular: o aviso morreu
            self.registrador.registrar_estado("whatsapp_respondeu_no_celular")
            self.emissor.emitir("palco", acao="fechar", id=_id_do_zap(chat))
        if not aviso.falar:
            return
        # 13/12/2026 (etapa 5): longe do PC, o urgente vira mensagem da NOVA e ligação (horário deixando).
        if aviso.urgente:
            for fala, (nome, _n) in zip(aviso.falar, aviso.nomes or [("", 0)] * len(aviso.falar)):
                self.proativo("Urgente no teu WhatsApp", fala, serio=True, quem=nome)
        # 12/12/2026 (o Léo): o pop-up é só pra quando ela NÃO pode falar. Em foco ela fica
        # calada e mostra só a mensagem nova (de pessoa); falando, nada de pop-up.
        if self.em_foco() and not (self.jogo or self.gravando) and not aviso.urgente and aviso.popups:
            for p in aviso.popups:
                self._abrir_zap(p["chat"], p["nome"], p["mensagens"])
            return
        # Jogando, gravando ou em foco: só o urgente passa. O resto entra no
        # resumo que ele ouve quando sair (e no "tem mensagem?").
        if (self.jogo or self.gravando or self.em_foco()) and not aviso.urgente:
            for fala, (nome, n) in zip(aviso.falar, aviso.nomes or []):
                self._whats_no_jogo[nome] = self._whats_no_jogo.get(nome, 0) + n
                self.registrador.registrar_estado("whatsapp_no_jogo", fala=fala)
                from jarvis.agente import triagem
                triagem.guardar_pendente(triagem.Decisao("", nome, False, "depois", resumo=fala))
            return
        # O aviso é SEMPRE na caixa de som do PC, nunca no celular (decisão do
        # Léo: "imagina no meio da aula"; lá o próprio WhatsApp já notifica).
        corpo, self._corpo = self._corpo, None
        try:
            # 13/11 (4ª vez): o aviso NÃO fica guardado até a próxima fala dele: vale 90 s e
            # morre na hora que ele responde (pop-up, voz ou celular). Às 19:40 ele acordou a
            # Friday e o aviso velho foi junto, e ela lembrou de novo uma conversa já respondida.
            self._ctx_whats = (aviso.contexto, time.monotonic() + 90)
            dormia = self.estado is Estado.DORMINDO
            if dormia and aviso.ouvir:
                self._acordar_por_texto()
            for fala in aviso.falar:
                self.registrador.registrar_estado("whatsapp_recebida", fala=fala, ouvir=aviso.ouvir)
                self._falar(fala, acao="whatsapp:recebida")
            if aviso.ouvir:
                self._renovar("janela aberta")
            elif dormia:
                # Som tocando: avisou e volta a dormir, sem ouvir o vídeo.
                self._mudar_estado("dormindo")
        finally:
            self._corpo = corpo

    def _tirar_contexto(self) -> str:
        """O que vai junto da fala pro Claude: o contexto de sempre + o aviso de WhatsApp,
        se ainda vale (90 s e ninguém respondeu ainda)."""
        partes = [self._contexto]
        ctx = getattr(self, "_ctx_whats", None)
        if ctx and time.monotonic() < ctx[1]:
            partes.append(ctx[0])
        self._contexto, self._ctx_whats = "", None
        return "\n".join(p for p in partes if p)

    def _abrir_zap(self, chat: str, nome: str, mensagens: list, resposta: str = "", ja_vistas: int = 0) -> None:
        """O pop-up do WhatsApp no palco (a peça Conversa, com a barra de responder)."""
        qml = qml_do_zap(nome, mensagens, resposta, ja_vistas)
        if not resposta:   # o que o pop-up mostrou: a resposta se digita embaixo disso, sem trazer as antigas
            self._zap_msgs = {**getattr(self, "_zap_msgs", {}), chat: list(mensagens)}
        self.emissor.emitir("palco", acao="mostrar", id=_id_do_zap(chat), onde="direita", qml=qml, chave="", chat=chat)
        if self.avisos is not None:
            if resposta:
                self.avisos.fechou(chat)
            else:
                self.avisos.abriu(chat)

    def zap_mandado(self, chat: str, texto: str) -> None:
        """A NOVA mandou no WhatsApp (pela voz ou pela caixinha): se o pop-up dessa
        conversa está aberto, a resposta se digita nele, vai, e o pop-up fecha."""
        self._ctx_whats = None         # respondeu: o aviso morreu
        if self.avisos is None or self.agente.whatsapp is None:
            return
        w = self.agente.whatsapp
        aberto = next((c for c in list(self.avisos.abertos) if w.pessoa(c) == w.pessoa(chat)), None)
        if aberto is None:
            return
        msgs = getattr(self, "_zap_msgs", {}).get(aberto)
        if msgs is None:
            try:
                msgs = w.conversa(aberto, 6)
            except Exception:
                msgs = []
            # O que acabou de ir já está no banco: tira, pra ele aparecer se digitando.
            if msgs and msgs[-1][3] and msgs[-1][2].strip() == texto.strip():
                msgs = msgs[:-1]
        self._abrir_zap(aberto, w.nome_de(aberto), msgs, resposta=texto, ja_vistas=len(msgs[-6:]))
        ident = _id_do_zap(aberto)
        threading.Timer(3.0 + len(texto) * 0.04, lambda: self.emissor.emitir("palco", acao="fechar", id=ident)).start()

    def escrever_no_zap(self, chat: str, texto: str) -> None:
        """O Léo escreveu na caixinha do pop-up: ele escreveu = ele mandou."""
        w = self.agente.whatsapp
        if w is None:
            return
        ok, erro = w.enviar(chat, texto)
        self.registrador.registrar_estado("whatsapp_pela_caixinha", ok=ok, erro=erro)
        if ok:
            # Conta como da NOVA (senão a triagem acharia que ele respondeu pelo celular).
            self.agente.enviados_whats = (self.agente.enviados_whats
                                          + [(w.pessoa(chat), dt.datetime.now(), texto)])[-50:]
            self.zap_mandado(chat, texto)
        else:
            self._falar("Não consegui mandar.", acao="whatsapp:erro")

    # -- texto digitado (Etapa 6) ------------------------------------------

    def atender_texto(self, texto: str) -> None:
        """Um pedido digitado num cliente, atendido como se tivesse sido falado.

        **Roda na thread de áudio, nunca na do socket.** O ciclo guarda estado
        de conversa — a pergunta do Claude esperando resposta — e duas threads
        nele fariam uma resposta falada e uma digitada se atropelarem.

        Decisão do Léo: digitar acorda mesmo dormindo, e a resposta sai na voz.
        Sem a saudação: ela existe para confirmar que o wake word pegou, e aqui
        o próprio texto já é o comando.
        """
        self._corpo = None
        if self.estado is Estado.DORMINDO:
            self._acordar_por_texto()
        self.registrador.registrar_estado("texto_digitado", texto=texto)
        self._responder(texto, origem="texto")

    def emitir_som(self) -> None:
        """Os aparelhos de som para os Ajustes da janela."""
        if not getattr(self, "som_ativo", False):
            return
        try:
            self.emissor.emitir("som", **som.listar())
        except Exception:
            pass  # o servidor de som piscou: a janela pede de novo ao abrir os Ajustes

    def investigacao_pronta(self, r: dict) -> None:
        """O Modo Investigação terminou e ele está no PC: ela conta do jeito dela."""
        self.registrador.registrar_estado("investigacao_pronta", assunto=r.get("assunto"), ok=r.get("ok"))
        if r.get("ok"):
            nota = (f"[O Modo Investigação que ele pediu terminou ({r.get('minutos')} min): {r.get('assunto')}. "
                    f"Pasta: {r.get('pasta')}. Resumo: {r.get('resumo')} Relatório completo: {r.get('relatorio')}. "
                    f"Arquivos achados: {', '.join(r.get('arquivos') or []) or 'nenhum'}.] Conte pra ele em "
                    "poucas frases o que achou e mostre o relatório (resumido, com os links principais e as "
                    "imagens, se tiver) pra ele ver.")
        else:
            nota = (f"[O Modo Investigação sobre {r.get('assunto')} parou com um problema ({r.get('erro', '')}). "
                    f"O que tinha ficou em {r.get('pasta')}.] Conte pra ele curto.")
        self._responder(nota, origem="recado")

    def do_recado(self, recado: str) -> None:
        """Chegou a hora de um recado que o Jarvis deixou para si mesmo
        (jarvis/nucleo/recados.py): vira um pedido, e ele faz do jeito dele."""
        self.registrador.registrar_estado("recado", texto=recado[:300])
        # Rotina marcada (13/11/2026): quando ela terminar, o Léo recebe no
        # WhatsApp (o chat com ele mesmo, como o desbloqueio) o que ela fez.
        if "rotina" in recado.lower():
            self._rotina_do_recado = recado
        self._responder(f"[Chegou a hora de um recado que VOCÊ deixou para si mesmo: {recado}] "
                        "Faça o que anotou.", origem="recado")

    def _avisar_rotina_feita(self, fala: str, interrompido: bool) -> None:
        recado, self._rotina_do_recado = getattr(self, "_rotina_do_recado", None), None
        w = getattr(self.agente, "whatsapp", None)
        if not recado or w is None:
            return
        try:
            eu = w.meu_jid()
            if not eu:
                return
            texto = (f"⏰ Rotina marcada: {recado}\n"
                     + ("(parou no meio) " if interrompido else "") + (fala or "Feito.")).strip()
            ok, erro = w.enviar(eu, texto[:1500])
            self.registrador.registrar_estado("rotina_avisada", ok=ok, erro=erro)
        except Exception as e:  # noqa: BLE001
            self.registrador.registrar_estado("rotina_avisada", ok=False, erro=str(e))

    def do_organizador(self, tipo: str, dados: dict) -> bool:
        """O que o organizador fez (jarvis/organizador). False = agora não dá
        (jogando, de noite, Claude ocupado): quem chamou guarda e tenta depois.
        Mover sempre aparece na janela; pasta nova e pergunta, ele fala."""
        from pathlib import Path
        hora = time.localtime().tm_hour
        pode_falar = 8 <= hora < 23 and not self.jogo
        if tipo == "movido":
            m = dados["movido"]
            destino = Path(m["destino"])
            self.registrador.registrar_estado("organizador_moveu", destino=str(destino))
            if m["pasta_nova"] and pode_falar:
                if self._pergunta is not None or self._locutor is not None:
                    return False
                return self.alertar(f"Criei a pasta {destino.parent.name} e guardei lá: {destino.stem}.")
            self.emissor.emitir("jarvis_disse", texto=f"Organizei: **{destino.name}** → {destino.parent}",
                                acao="organizador:moveu", perguntando=False)
            return True
        # Pergunta: o Claude pergunta do jeito dele e, com a resposta, move e anota no mapa.
        if not pode_falar or self.agente.ocupado or self._pergunta is not None or self._locutor is not None:
            return False
        item = dados["item"]
        self._responder(
            f"[O organizador de arquivos não soube onde guardar `{item}`. O que ele viu: {dados['relatorio']} "
            f"A dúvida dele: {dados['pergunta']}] Pergunte ao Léo, curto. Com a resposta, mova com "
            f"`cd ~/Projetos/Jarvis && .venv/bin/python -m jarvis.organizador mover '<item>' '<pasta absoluta>' "
            f"'<nome sem extensão>'` e acrescente a linha `tipo de coisa → pasta` em organizador-mapa.md "
            f"da tua casa. Sem resposta, deixe como está (fica pendente).", origem="organizador")
        return True

    def definir_jogo(self, nome: str | None) -> str | None:
        """O que a vigia viu. Ao sair do jogo, devolve o resumo do WhatsApp que
        chegou enquanto isso (para falar como um alerta), ou None."""
        if nome == self.jogo:
            return None
        antes, self.jogo = self.jogo, nome
        self.agente.jogo = nome
        self.registrador.registrar_estado("modo_jogo", jogo=nome or "")
        self.emitir_cerebro()   # a janela mostra "Modo jogo" embaixo do estado
        if nome or not antes or self.gravando or self.em_foco():
            return None
        return self._resumo_do_whats("jogava")

    def definir_gravacao(self, gravando: bool) -> str | None:
        """O OBS começou ou parou de gravar (pausado conta como parado: dá pra falar).
        Ao parar, devolve o resumo do WhatsApp que chegou enquanto isso, ou None."""
        if gravando == self.gravando:
            return None
        self.gravando = gravando
        self.registrador.registrar_estado("modo_gravacao", gravando=gravando)
        self.emitir_cerebro()
        if gravando or self.jogo or self.em_foco():
            return None
        return self._resumo_do_whats("gravava")

    # -- o modo foco (etapa 4 do tchan, 11/11/2026) ---------------------------
    # Fica quieta: o WhatsApp vai pro resumo (como no modo jogo), recados e
    # alertas esperam, e o celular não notifica. O "hey Jarvis" continua.

    def fazendo_agora(self) -> dict:
        """Pra triagem do WhatsApp saber se vale interromper."""
        partes = []
        if self.jogo:
            partes.append(f"jogando {self.jogo}")
        if self.gravando:
            partes.append("gravando vídeo")
        if self.em_foco():
            partes.append("em MODO FOCO (só urgente)")
        try:
            from jarvis.nucleo import tela
            if tela.bloqueada():
                partes.append("longe do PC (tela bloqueada)")
        except Exception:
            pass
        return {"fazendo": ", ".join(partes) or "no PC"}

    def em_foco(self) -> bool:
        agora = time.monotonic()
        cache = getattr(self, "_foco_cache", (-99.0, False))
        if agora - cache[0] > 2:
            cache = (agora, ajustes.em_foco())
            self._foco_cache = cache
        return cache[1]

    def definir_foco(self, minutos: int) -> str:
        """0 = desliga, -1 = até desligar. Devolve a frase."""
        ate = 0 if minutos == 0 else -1 if minutos < 0 else time.time() + minutos * 60
        estava = ajustes.em_foco()
        ajustes.mudar(foco_ate=ate)
        self._foco_cache = (-99.0, False)
        self.registrador.registrar_estado("modo_foco", minutos=minutos)
        self.emitir_ajustes()
        if minutos == 0:
            if not estava:
                return "O modo foco já tava desligado."
            if not (self.jogo or self.gravando):
                self._fim_do_foco = self._resumo_do_whats("tava no foco") or ""
            return "Saí do modo foco."
        quando = "até tu desligar" if minutos < 0 else "até as " + time.strftime("%H:%M", time.localtime(ate))
        return f"Modo foco {quando}. Fico quieta, só falo se tu me chamar." if self.persona == "friday" \
            else f"Modo foco {quando}. Fico quieto, só falo se você me chamar."

    def checar_foco(self) -> str | None:
        """Do laço: o foco acabou pelo tempo, ou ele desligou e chegou WhatsApp
        enquanto isso: a frase pra falar (como um alerta)."""
        pendente = getattr(self, "_fim_do_foco", None)
        if pendente is not None:
            self._fim_do_foco = None
            return pendente or None
        ate = ajustes.ler()["foco_ate"]
        if ate > 0 and ate <= time.time():
            ajustes.mudar(foco_ate=0)
            self._foco_cache = (-99.0, False)
            self.registrador.registrar_estado("modo_foco", minutos=0, por="tempo")
            self.emitir_ajustes()
            resumo = None if (self.jogo or self.gravando) else self._resumo_do_whats("tava no foco")
            return "Acabou o modo foco." + (" " + resumo if resumo else "")
        return None

    def _resumo_do_whats(self, fazendo: str) -> str | None:
        if not self._whats_no_jogo:
            return None
        quem, self._whats_no_jogo = self._whats_no_jogo, {}
        total = sum(quem.values())
        partes = [f"{n} de {nome}" for nome, n in sorted(quem.items(), key=lambda x: -x[1])]
        lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1]
        if total == 1:
            return f"Enquanto você {fazendo}, chegou uma mensagem no WhatsApp, de {next(iter(quem))}."
        return f"Enquanto você {fazendo}, chegaram {total} mensagens no WhatsApp: {lista}."

    def alertar(self, fala: str) -> bool:
        """O alerta do Monitor do Sistema (jarvis/monitor/alerta.py): uma frase
        pronta, falada direto, sem passar pelo Claude. False = agora não dá
        (pergunta no ar ou resposta sendo falada): quem chamou tenta de novo."""
        if self._pergunta is not None or self._locutor is not None or self.calada:
            return False
        self.registrador.registrar_estado("alerta_do_monitor", fala=fala)
        corpo, self._corpo = self._corpo, None   # sempre na caixa de som do PC, como o WhatsApp
        try:
            dormia = self.estado is Estado.DORMINDO
            self._falar(fala, acao="monitor:alerta")
            if dormia:
                self._mudar_estado("dormindo")
        finally:
            self._corpo = corpo
        return True

    def capri_pode_olhar(self, firme: bool = False) -> bool:
        """Os olhos da Capri (jarvis/capri/olhos.py): ela ativa no Modo Voz e sem conversa
        no meio (pra não falar por cima). 16/12/2026, ordem do Léo: nada mais bloqueia
        (jogo, gravação, foco, WhatsApp, senha: ele confia totalmente nela)."""
        return (self.persona == "capri" and self.agente.no_ajudante and self.estado is Estado.DORMINDO
                and not self.agente.ocupado and self._pergunta is None and self._locutor is None)

    def comentar_capri(self, fala: str) -> bool:
        """Um comentário espontâneo dela sobre a tela. False = agora não dá (descarta)."""
        if not self.capri_pode_olhar(firme=True):
            return False
        self.registrador.registrar_estado("capri_comentou", fala=fala)
        # Se ele responder, o cérebro sabe do que ela estava falando.
        self.agente.nota_ajudante = (f"você (Capri) acabou de olhar a tela dele sozinha e comentou em voz alta: "
                                     f"\"{fala}\"")
        corpo, self._corpo = self._corpo, None
        try:
            self._falar(fala, acao="capri:olhou")
            self._mudar_estado("dormindo")
        finally:
            self._corpo = corpo
        return True

    def do_grupo(self, tipo: str, valor: str) -> None:
        """O que o Jarvis do grupo da família manda para cá (jarvis/grupo)."""
        if tipo == "notificar":
            self.emissor.emitir("notificacao")
        elif tipo == "aprovacao":
            from jarvis.nucleo import aprovacoes
            for a in aprovacoes.pendentes():
                if a["id"] == valor:
                    self.registrador.registrar_estado("pedido_do_grupo", quem=a["quem"], pedido=a["pedido"])
                    self.emissor.emitir("aprovacao", id=a["id"], quem=a["quem"], pedido=a["pedido"])
                    # 13/12/2026 (fase 4): também por mensagem no WhatsApp dele (sim/não escrito).
                    if getattr(self, "lado_whats", None) is not None:
                        self.lado_whats.aprovacao(a)
                    self._falar_pedido_do_grupo(a)
        elif tipo == "executar":
            # Aprovado pelo dono no celular: o Jarvis do PC faz, como um pedido digitado.
            self.registrador.registrar_estado("grupo_aprovado", texto=valor[:300])
            self._responder(valor, origem="grupo")

    def emitir_ajustes(self) -> None:
        # conexoes: o estado de cada uma, para a aba Conexões (beta 0.17.0).
        from jarvis import conexoes, vozes
        import socket
        dados = ajustes.ler()
        # reconhece_voz: tem o perfil da voz do dono; sem ele, toda voz vale como a dele.
        self.emissor.emitir("ajustes", **dados, pc=socket.gethostname(),
                            reconhece_voz=self.quem_fala is not None,
                            conexoes=conexoes.estado(self.cfg, dados, self.quem_conectado()),
                            conectores=getattr(self.agente, "conectores", list)(),
                            # As vozes dubladas: achadas ou não (Ajustes → Voz e som).
                            vozes=vozes.estado())

    def emitir_cerebro(self) -> None:
        cor = self.cfg.friday.cor if self.persona == "friday" and self.cfg.friday else ""
        self.emissor.emitir("cerebro", persona=self.persona, cor_persona=cor, **self.agente.cerebro,
                            jogo=self.jogo or "", gravando=self.gravando,
                            code=self.agente.code.nome if getattr(self.agente, "code", None) else "",
                            code_caminho=str(self.agente.code.caminho) if getattr(self.agente, "code", None) else "",
                            local=self.agente.local_disponivel(), local_nome=self.cfg.agente.nome_local)

    def atender_pedido(self, pedido: Pedido) -> None:
        """Um pedido da ponte. Da janela (sem voz própria), é o texto
        digitado de sempre. De um corpo (o celular), é atendido LÁ: a voz sai
        nele e o PC continua dormindo. Roda na thread de áudio."""
        # 14/11/2026: do app/relógio é a NOVA do celular, com a conversa dela.
        if getattr(pedido, "lado", "pc") == "cel" and self.lado_cel is not None \
                and pedido.tipo in self.lado_cel.TIPOS:
            self.lado_cel.atender(pedido)
            return
        if pedido.tipo in ("nova", "continuar"):
            ok = self.agente.nova_conversa() if pedido.tipo == "nova" \
                else self.agente.continuar_conversa(pedido.valor)
            if not ok:
                self.avisar_cliente(pedido.cliente, "Espera ele terminar o pedido (ou diz "
                                                    "\"para\") pra trocar de conversa.")
            return
        if pedido.tipo == "repetir":
            self._repetir(pedido)
            return
        if pedido.tipo == "avaliar":
            # Gostei / não gostei: vira nota na memória viva (ela aprende o jeito
            # que o Léo gosta de resposta).
            try:
                d = json.loads(pedido.valor)
                gostou = "GOSTOU" if d["nota"] == "boa" else "NÃO GOSTOU"
                memoria_viva.gravar_depois("avaliacao", f"O Léo {gostou} desta resposta: {d['texto'][:1500]}",
                                           "botao")
            except (ValueError, KeyError) as e:
                self.avisar_cliente(pedido.cliente, f"Não guardei a avaliação ({e})")
            return
        if pedido.tipo == "code":
            # A janela/app escolheu um projeto ("" = sair do modo code).
            if self.agente.ocupado:
                self.avisar_cliente(pedido.cliente, "Espera ele terminar (ou diz \"para\") pra trocar de projeto.")
                return
            if not pedido.valor:
                if self.agente.code is not None:
                    self.agente.entrar_code(None)
                    self.transcritor.usar_vocabulario(_nomes_do_vocabulario(self.cfg.raiz / "atalhos.toml"))
                return
            proj = next((p for p in projetos.listar() if str(p.caminho) == pedido.valor), None)
            if proj is None:
                self.avisar_cliente(pedido.cliente, "Esse projeto não pode no modo code.")
                return
            self._entrar_projeto(proj, falar=False)
            return
        if pedido.tipo == "novo_agendado":
            # O campo "Novo: o quê e quando…" da tela Agendados (etapa 5): vira um
            # pedido, e ela anota no jeito dela (uma vez ou repetindo).
            self._responder(f"[Pela tela Agendados] Deixa isso marcado (uma vez ou repetindo, "
                            f"conforme o pedido) e confirma em uma frase: {pedido.valor}", origem="texto")
            return
        if pedido.tipo == "foco":
            # O Modo foco de Ajustes → Tempo e foco (janela e app): sem falar.
            self.definir_foco(int(pedido.valor))
            return
        if pedido.tipo in ("desfazer", "desfazer_git"):
            d = json.loads(pedido.valor)
            if pedido.tipo == "desfazer":
                msg = self._desfazer(d["id"], d["arquivo"])
            else:
                msg = self._desfazer_git(d["caminho"], d["arquivo"])
            if not msg.startswith(("Desfeito", "Voltou")):
                self.avisar_cliente(pedido.cliente, msg)   # o certo aparece no próprio cartão
            return
        if pedido.tipo == "novo_projeto":
            # O "+ Novo projeto" da lista do Code (janela e app).
            if self.agente.ocupado:
                self.avisar_cliente(pedido.cliente, "Espera ele terminar (ou diz \"para\") pra criar o projeto.")
                return
            motivo = self.criar_projeto(pedido.valor, falar=False)
            if motivo:
                self.avisar_cliente(pedido.cliente, f"Não deu pra criar: {motivo}.")
            return
        if pedido.tipo == "git":
            # Os botões Commit e Push: o clique já é o OK do Léo.
            if self.agente.code is None:
                self.avisar_cliente(pedido.cliente, "Só no modo code.")
                return
            texto = ("Faz o commit das mudanças agora (o Léo apertou o botão Commit: já está aprovado). "
                     "Mensagem curta em português, sem linhas de assinatura. Conta em uma frase.") \
                if pedido.valor == "commit" else \
                ("Faz o push agora (o Léo apertou o botão Push: já está aprovado). Conta em uma frase.")
            self._responder(texto, origem="texto")
            return
        if pedido.tipo == "whats_escrever":
            dados = json.loads(pedido.valor)
            threading.Thread(target=self.escrever_no_zap, args=(dados["chat"], dados["texto"]), daemon=True).start()
            return
        if pedido.tipo == "entrar_ajudante":
            # 13/11: o Modo Voz é o principal: a janela sumiu = ela está na tela dele.
            if not self.agente.no_ajudante:
                self.agente.no_ajudante = True
                self.agente.nota_ajudante = "ele fechou a janela: de volta ao Modo Voz (barra + palco na tela dele)"
            return
        if pedido.tipo == "sair_ajudante":
            # A janela abriu (ou o ✕ da barra).
            from jarvis import ajudante as _aj
            if self.agente.no_ajudante:
                self.agente.no_ajudante = False
                # 13/11: sem isso ela achava que ainda estava no modo e não religava a barra.
                self.agente.nota_ajudante = "o Léo abriu a janela: agora é o Modo Janela"
            if _aj.PAUSA.is_set():
                self._pausar(False)
            return
        if pedido.tipo == "pausar":
            # O ❚❚ da barra: a ponte já marcou na hora; se a fala não pegou, pega aqui.
            self._checar_parar()
            return
        if pedido.tipo == "fechar_barra":
            # O ✕ da barra (14/11): para tudo (a ponte já marcou o Parar) e ela dorme.
            self._checar_parar()
            self._descartar_falas()
            if self._locutor is not None:
                self._locutor.cancelar()
            if self.agente.ocupado:
                self.agente.interromper()
            self.registrador.registrar_estado("fechou_a_barra")
            if self.agente.ocupado:
                # O fim da tarefa interrompida ainda vai chegar: dorme logo depois dele
                # (senão o fim a acordava de novo), calada (_parou_no_botao).
                self._parou_no_botao = True
                self.agente.dormir_ao_terminar = True
            else:
                self.dormir("fechou a barra")
            return
        if pedido.tipo == "parar":
            # O botão Parar da janela e do app: cala e interrompe na hora.
            self.pediu_parar()  # já tratado aqui: desmarca
            if self._locutor is not None or self._pergunta is not None or self.agente.ocupado:
                self._parar_tudo()
            elif self.estado is Estado.ACORDADO:
                # Acordado e ouvindo, sem nada rodando (o Parar dentro do campo,
                # beta 0.18.5): ele volta a dormir na hora.
                self.dormir("botão parar")
            return
        if pedido.tipo == "som":
            try:
                escolha = json.loads(pedido.valor or "{}")
            except ValueError:
                return
            if escolha and getattr(self, "som_ativo", False):
                som.guardar(escolha.get("saida"), escolha.get("entrada"))
                som.aplicar()
                if "entrada" in escolha and hasattr(self.portao, "trocar"):
                    self.portao.trocar()  # a saída vale já na próxima fala
                self.registrador.registrar_estado("som", **som.escolha())
            self.emitir_som()
            return
        if pedido.tipo == "ajustes":
            try:
                novos = json.loads(pedido.valor or "{}")
            except ValueError:
                return
            if novos:
                self.registrador.registrar_estado("ajustes", **ajustes.mudar(**novos))
            self.emitir_ajustes()
            return
        if pedido.tipo == "cerebro":
            try:
                escolha = json.loads(pedido.valor)
            except ValueError:
                return
            if escolha.get("persona"):
                self.trocar_persona(escolha["persona"])
            if escolha.get("modelo") or escolha.get("esforco"):
                self.agente.definir_cerebro(escolha.get("modelo"), escolha.get("esforco"))
            self.registrador.registrar_estado("cerebro", **self.agente.cerebro)
            self.emitir_cerebro()
            return
        if pedido.anexos:
            # Vai junto do pedido para o Claude, como o contexto do WhatsApp.
            nota = ("[Anexos que o usuário mandou, já no PC (imagem: abra com o Read; "
                    "vídeo: tire alguns quadros com ffmpeg e olhe): "
                    + ", ".join(pedido.anexos) + "]")
            self._contexto = "\n".join(p for p in (self._contexto, nota) if p)
        if not pedido.voz:
            if pedido.tipo == "falar":
                self.atender_texto(pedido.valor)
            return
        self._corpo = pedido.cliente
        self._mudo = pedido.mudo
        if pedido.tipo == "falar":
            self.registrador.registrar_estado("texto_do_celular", texto=pedido.valor)
            self._responder(pedido.valor, origem="celular")
            return
        # "ouvir": a fala gravada no celular, num arquivo que a porta remota
        # deixou na pasta da ponte. Lê, apaga e transcreve.
        caminho = Path(pedido.valor)
        try:
            pcm = caminho.read_bytes()
        except OSError:
            pcm = b""
        finally:
            caminho.unlink(missing_ok=True)
        audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768
        self._mudar_estado("pensando")
        transcricao = self.transcritor.transcrever(audio) if len(audio) >= 1600 else None
        if transcricao is None or not transcricao.texto:
            self.vazias += 1
            self.registrador.registrar_descarte("audio do celular vazio",
                                                {"duracao_s": round(len(audio) / 16000, 3)})
            self._falar("Não peguei o áudio. Fala de novo?")
            self._mudar_estado("dormindo" if self.estado is Estado.DORMINDO else "ouvindo")
            return
        self.registrador.registrar_estado("fala_do_celular", texto=transcricao.texto,
                                          stt_s=round(transcricao.segundos, 2))
        self._responder(transcricao.texto, origem="celular", voz=self._identificar(audio))

    def _identificar(self, audio: np.ndarray) -> Voz | None:
        """Quem falou. Fala curta ("sim", "pode") não dá para reconhecer:
        herda a voz da última fala reconhecida, se foi há menos de 2 min (a
        resposta curta é de quem fez o pedido)."""
        if self.quem_fala is None:
            return None
        try:
            voz = self.quem_fala.quem(audio)
        except Exception as e:
            self.registrador.registrar_estado("voz_erro", erro=f"{e.__class__.__name__}: {e}")
            return None
        agora = time.monotonic()
        herdou = False
        if voz.quem == "curta" and self._ultima_voz and agora - self._ultima_voz[1] < 120:
            voz, herdou = Voz(self._ultima_voz[0].quem, self._ultima_voz[0].nota, voz.segundos), True
        elif voz.quem != "curta":
            self._ultima_voz = (voz, agora)
        self.registrador.registrar_estado("voz", quem=voz.quem, nota=round(voz.nota, 3),
                                          segundos=round(voz.segundos, 2), herdou=herdou)
        return voz

    def _acordar_por_texto(self) -> None:
        self._contabilizar()
        self.despertares += 1
        self.emissor.emitir("acordou", por="texto")
        self.registrador.registrar_estado("acordou", por="texto")
        pendente = self.ww.fechar_pendente()
        if pendente is not None:
            self._registrar_evento(pendente)
        self.vad.reiniciar()
        self.estado = Estado.ACORDADO

    # -- o que os clientes veem --------------------------------------------

    def _repetir(self, pedido: Pedido) -> None:
        """"Ouvir de novo": fala o texto de uma resposta outra vez, só a voz
        (nada entra na conversa e o Claude não é chamado). No PC, ou no celular
        se o pedido veio dele com voz."""
        if self.agente.ocupado or self._locutor is not None or self._pergunta is not None \
                or self._visivel in ("pensando", "falando", "escutando"):
            self.avisar_cliente(pedido.cliente, "Espera ele terminar pra ouvir de novo.")
            return
        texto = re.sub(r"```.*?```", " ", pedido.valor, flags=re.S)   # código não se lê em voz alta
        texto = " ".join(re.sub(r"[*_`#>|]+", "", texto).split())
        if not texto:
            return
        antes = self._visivel
        corpo, mudo = self._corpo, self._mudo
        if pedido.voz:
            self._corpo, self._mudo = pedido.cliente, False
        else:
            self._corpo = None
        try:
            self._falar(texto, so_voz=True)
        finally:
            self._corpo, self._mudo = corpo, mudo
            self._mudar_estado(antes)

    def _mudar_estado(self, nome: str) -> None:
        """Emite o estado visível só quando ele MUDA."""
        if nome != self._visivel:
            self._visivel = nome
            self.emissor.emitir("estado", estado=nome)

    def _talvez_nivel(self, bloco: bytes) -> None:
        """Um nível a cada dois blocos (~15 por segundo), e só se alguém quer.

        Um a cada dois porque o bloco do Silero é de 32 ms: todo bloco seriam
        31 mensagens por segundo, mais do que uma animação precisa.
        """
        self._blocos_acordado += 1
        if self._blocos_acordado % 2 == 0 and self.emissor.quer("nivel"):
            self.emissor.emitir("nivel", v=_nivel(bloco))

    # -- fim ---------------------------------------------------------------

    def formatar_resumo(self) -> str:
        self._contabilizar()
        total = self.tempo_dormindo + self.tempo_acordado or 1.0
        por_despertar = self.frases / self.despertares if self.despertares else 0.0
        linhas = [
            "",
            REGUA,
            "  RESUMO DA SESSÃO",
            REGUA,
            f"  despertares{self.despertares:>43}",
            f"  frases dentro da janela{self.frases:>31}",
            f"  ações executadas{self.acoes:>38}",
            f"  frases por despertar{por_despertar:>34.1f}",
            f"  transcrições vazias{self.vazias:>35}",
            f"  eventos de wake word gravados{self.eventos_wake:>25}",
            REGUA,
            f"  tempo dormindo{self.tempo_dormindo / 60:>36.1f} min"
            f"  ({self.tempo_dormindo / total:.0%})",
            f"  tempo acordado{self.tempo_acordado / 60:>36.1f} min"
            f"  ({self.tempo_acordado / total:.0%})",
            REGUA,
        ]
        return "\n".join(linhas) + "\n" + self.resumo.formatar(
            descartados=self.vad.descartados_curtos, vazias=self.vazias
        )


# ---------------------------------------------------------------------------
# montagem
# ---------------------------------------------------------------------------


def _montar(cfg: config.Config):
    """Carrega as quatro peças e reporta o custo de partida de cada uma."""
    inicio = time.monotonic()
    detector_vad = DetectorDeFala(cfg.vad, cfg.audio.taxa_amostragem)
    _partida("VAD", "Silero via pysilero-vad", time.monotonic() - inicio)

    detector_ww = wakeword.Detector(
        cfg.wakeword,
        cfg.dir_modelos_wake,
        amostras_por_bloco=detector_vad.amostras_por_bloco,
        taxa=cfg.audio.taxa_amostragem,
        # "Hey Friday" no mesmo detector (divide o mel e o embedding).
        extras={**({cfg.friday.modelo_wake: cfg.friday.limiar} if cfg.friday and cfg.friday.ligada else {}),
                **({cfg.capri.modelo_wake: cfg.capri.limiar} if cfg.capri and cfg.capri.ligada else {})} or None,
    )
    _partida("wake word", detector_ww.descricao, detector_ww.segundos_de_carga)

    transcritor = Transcritor(cfg.stt)
    # 14/11/2026: a NOVA do celular também transcreve (o áudio do app): uma de cada vez na placa.
    _transcrever, _trava_do_whisper = transcritor.transcrever, threading.Lock()

    def _transcrever_com_trava(*a, **k):
        with _trava_do_whisper:
            return _transcrever(*a, **k)
    transcritor.transcrever = _transcrever_com_trava
    _partida("Whisper", transcritor.descricao, transcritor.segundos_de_carga)
    _partida("aquecimento", "(1ª inferência, descartada)", transcritor.aquecer())

    voz = tts.criar_voz(cfg.tts, cfg.dir_vozes)
    _partida("voz", voz.nome, voz.segundos_de_carga)
    voz_friday = None
    if cfg.friday is not None and cfg.friday.ligada:
        voz_friday = tts.criar_voz_friday(cfg.tts, cfg.friday.socket, cfg.dir_vozes)
        _partida("voz da Friday", voz_friday.nome, voz_friday.segundos_de_carga)
    voz_capri = None
    if voz_friday is not None and cfg.capri is not None and cfg.capri.ligada:
        voz_capri = tts.criar_voz_capri(cfg.tts, cfg.friday.socket, voz_friday)

    w = cfg.whatsapp
    whatsapp = WhatsApp(w.banco, w.api, w.avisar_grupos) if w.ativo else None
    if whatsapp is not None:
        # 14/11/2026: o número próprio da NOVA. Só depois de pareado (o chip dela) e com a
        # ponte dela logada; antes disso, tudo segue no número do Léo (regra dele).
        from jarvis.nucleo import whatsapp_nova
        if (whatsapp_nova.PASTA / "store" / "whatsapp.db").is_file():
            for _ in range(20):   # a ponte dela sobe junto (jarvis.sh) e leva uns segundos
                if whatsapp_nova.logada():
                    whatsapp.nova = whatsapp_nova.WhatsAppDaNova(whatsapp)
                    break
                time.sleep(1)
            _partida("WhatsApp NOVA", "conectado" if whatsapp.nova else "não respondeu: grupos no do Léo")
    agente = Agente(cfg.agente, cfg.persona.nome, whatsapp=whatsapp, persona_cfg=cfg.persona)
    agente.cor_friday = cfg.friday.cor if cfg.friday is not None else None
    # O Modo Investigação (13/12/2026): roda no Opus em segundo plano; o resultado entra numa
    # fila e o laço principal entrega (PC falado, ou WhatsApp se pediu por lá / está longe).
    import queue as _fila_mod
    from jarvis.investigacao.investigador import Investigador
    investigacoes_prontas: _fila_mod.Queue = _fila_mod.Queue()
    investigador = Investigador(agente.binario, investigacoes_prontas.put)
    investigador.prontas = investigacoes_prontas     # o laço de conversar() entrega daqui
    agente.investigador = investigador

    # O Claude Code sobe AQUI, e não no primeiro pedido: o "pronto" tem que
    # ser verdade. A mensagem antes é de propósito (terminal parado sem
    # explicação parece travado).
    aviso = "  Claude           abrindo o Claude Code..."
    # No terminal o aviso é reescrito no lugar; num log ele fica como linha
    # própria. O "\r" não apaga nada quando a saída não é um terminal, e sem
    # esta checagem o log sai com os dois textos grudados na mesma linha.
    terminal = sys.stdout.isatty()
    print(aviso, end="" if terminal else "\n", flush=True)
    segundos = agente.iniciar()
    if terminal:
        print("\r" + " " * len(aviso) + "\r", end="")
    _partida("Claude", f"{cfg.agente.modelo} ({cfg.agente.effort}), Claude Code inteiro, "
                       f"modo {cfg.agente.modo_permissao}", segundos)

    # Os nomes do atalhos.toml vão para o Whisper como vocabulário. Medido:
    # sem vocabulário 4/15 dos nomes sobrevivem à fala rápida, com 9/15, sem
    # custo de latência.
    nomes = _nomes_do_vocabulario(cfg.raiz / "atalhos.toml")
    transcritor.usar_vocabulario(nomes)
    _partida(
        "vocabulário",
        f"{len(nomes)} nomes do atalhos.toml"
        if transcritor.vocabulario
        else "desligado no config.toml",
    )

    # O Whisper fica residente: a Etapa 0 mediu ~6,4s de carga mais ~1,9s de
    # aquecimento, e pagar isso a cada acordar mataria a sensação de resposta.
    # Só o ciclo lógico dorme.
    _partida("VRAM em uso", f"{_vram()}   (residente)")
    _partida("janela", f"{cfg.ciclo.janela_s:g} s")

    return detector_vad, detector_ww, transcritor, voz, agente, voz_friday, voz_capri


def _nomes_do_vocabulario(caminho: Path) -> list[str]:
    try:
        with caminho.open("rb") as f:
            return list(tomllib.load(f).keys())
    except (OSError, tomllib.TOMLDecodeError):
        return []


def _pergunta_falada(pergunta: str, opcoes: list[str]) -> str:
    """A pergunta, com as opções ditas quando ela não as diz sozinha."""
    nomes = [o for o in opcoes if o]
    simples = {normalizar(o) for o in nomes} <= {"sim", "nao", "pode", "cancelar", "nao pode"}
    ditas = all(normalizar(o) in normalizar(pergunta) for o in nomes)
    if not nomes or simples or ditas:
        return pergunta
    lista = ", ".join(nomes[:-1]) + " ou " + nomes[-1] if len(nomes) > 1 else nomes[0]
    return f"{pergunta} {lista}?"


def _abrir_ponte(
    cfg: config.Config, registrador: Registrador, emissor: eventos.Emissor
) -> Servidor | None:
    """Abre o canal para os outros clientes (Etapa 6).

    **Nunca impede o assistente de subir.** Desligada, ocupada por outro Jarvis
    ou com erro, ele avisa e segue — a voz funciona igual sem cliente nenhum.
    """
    if not cfg.ponte.ligada:
        _partida("ponte", "desligada no config.toml")
        return None
    caminho = protocolo.caminho_socket(cfg.ponte.socket)
    servidor = Servidor(
        caminho,
        fila_max=cfg.ponte.fila_max,
        sessao={
            "v": protocolo.VERSAO,
            "nome": cfg.persona.nome,
            "log": str(registrador.caminho_jsonl),
        },
    )
    try:
        servidor.iniciar()
    except ServidorOcupado:
        servidor.encerrar()
        _partida("ponte", "OCUPADA — outra NOVA já responde nela; seguindo sem")
        return None
    except OSError as e:
        servidor.encerrar()
        _partida("ponte", f"não abriu ({e}); seguindo sem")
        return None
    except Exception as e:
        # Defeito da própria ponte, e não do sistema. Pego aqui de propósito:
        # o teste da passada 2 achou um — com o socket deixado por um Jarvis
        # morto, a ponte caía em AttributeError, e esta função, que só
        # esperava OSError, teria derrubado o assistente inteiro na subida
        # seguinte a um travamento. É a promessa da docstring virando código.
        servidor.encerrar()
        _partida("ponte", f"defeito ao abrir ({e.__class__.__name__}: {e}); seguindo sem")
        return None
    emissor.assinar(servidor.receber, quer=servidor.quer, nome="ponte")
    _partida("ponte", str(caminho))
    return servidor


# ---------------------------------------------------------------------------
# modos
# ---------------------------------------------------------------------------


def teste_ciclo(cfg: config.Config) -> int:
    """Exercita a máquina de estados sem microfone.

    Alimenta a mesma `Ciclo.passo()` do laço real com silêncio sintético e
    força um despertar. Prova as transições, os `reiniciar()` e o portão sem
    depender da voz do Léo — que é o que eu não consigo produzir.
    """
    print("\nTESTE DO CICLO (sem microfone)\n" + REGUA)
    janela_curta = 3.0
    cfg = dataclasses.replace(cfg, ciclo=config.Ciclo(janela_s=janela_curta))

    try:
        detector_vad, detector_ww, transcritor, voz, agente, voz_friday, voz_capri = _montar(cfg)
    except (ErroDeCuda, ErroDoAgente, wakeword.ModeloAusente, FileNotFoundError) as e:
        print(f"\n{e}\n", file=sys.stderr)
        return 1

    ciclo = Ciclo(
        cfg,
        detector_vad=detector_vad,
        detector_ww=detector_ww,
        transcritor=transcritor,
        voz=voz,
        voz_friday=voz_friday,
        voz_capri=voz_capri,
        agente=agente,
        registrador=Registrador.criar(cfg, prefixo="teste-ciclo"),
        portao=_PortaoFalso(),
        dispositivo_saida=None,
    )

    silencio = b"\x00" * (detector_vad.amostras_por_bloco * 2)
    print(REGUA)

    _linha("estado inicial", ciclo.estado.name)
    if ciclo.estado is not Estado.DORMINDO:
        print("  FALHOU: deveria começar dormindo.")
        return 1

    # Silêncio enquanto dorme: não pode acordar sozinho.
    for _ in range(30):
        ciclo.passo(silencio)
    if ciclo.estado is not Estado.DORMINDO:
        print("  FALHOU: acordou com silêncio.")
        return 1
    _linha("1s de silêncio", "continuou dormindo — ok")

    # Força o despertar: fala a saudação de verdade e abre a janela.
    ciclo.acordar(0.99)
    if ciclo.estado is not Estado.ACORDADO:
        print("  FALHOU: não acordou.")
        return 1

    # Silêncio dentro da janela até ela vencer.
    limite = time.monotonic() + janela_curta + 3
    while ciclo.estado is Estado.ACORDADO and time.monotonic() < limite:
        ciclo.passo(silencio)

    if ciclo.estado is not Estado.DORMINDO:
        print(f"  FALHOU: não voltou a dormir depois de {janela_curta:g}s.")
        return 1

    # E depois de dormir, continua dormindo (o reset do wake word funcionou).
    for _ in range(30):
        ciclo.passo(silencio)
    if ciclo.estado is not Estado.DORMINDO:
        print("  FALHOU: acordou sozinho depois de dormir (buffer não zerou).")
        return 1
    _linha("depois de dormir", "não acordou sozinho — ok")

    print(REGUA)
    print("  PASSOU — dorme, acorda, escuta a janela e volta a dormir.\n")
    return 0


def conversar(cfg: config.Config) -> int:
    print(f"\n{cfg.persona.nome} — cliente de voz")

    try:
        indice_entrada = microfone.resolver(cfg.audio.dispositivo_entrada, entrada=True)
        indice_saida = microfone.resolver(cfg.audio.dispositivo_saida, entrada=False)
    except ValueError as e:
        print(f"\n{e}\n", file=sys.stderr)
        return 1
    # Sem aparelho fixo no config.toml: vale o que foi escolhido nos Ajustes
    # da janela (beta 0.6.0), pelo servidor de som do Linux (jarvis/som.py).
    usar_som = not cfg.audio.dispositivo_entrada.strip() and not cfg.audio.dispositivo_saida.strip() \
        and som.disponivel()
    if usar_som:
        som.aplicar()
        indice_entrada = indice_saida = som.DISPOSITIVO
        lista = som.listar()
        _partida("microfone", next((e["nome"] for e in lista["entradas"] if e["id"] == lista["entrada"]),
                                   f"{lista['padrao_entrada']} (padrão do sistema)"))
    else:
        _partida("microfone", microfone.nome_do_dispositivo(indice_entrada, entrada=True))

    try:
        detector_vad, detector_ww, transcritor, voz, agente, voz_friday, voz_capri = _montar(cfg)
    except ErroDeCuda as e:
        print(f"\nCUDA não subiu:\n{e}\n", file=sys.stderr)
        return 1
    except (ErroDoAgente, wakeword.ModeloAusente, FileNotFoundError) as e:
        print(f"\n{e}\n", file=sys.stderr)
        return 1

    registrador = Registrador.criar(cfg, prefixo="jarvis")
    emissor = _emissor_de_terminal(cfg)
    ponte = _abrir_ponte(cfg, registrador, emissor)
    if ponte is not None:
        # A seção de memória e a barra lateral da janela pedem por aqui. Só
        # leem arquivos: rodam na thread da ponte sem tocar na conversa.
        ponte.provedor_memoria = agente.memoria_para_janela
        ponte.provedor_conversas = lambda: sessoes.listar(agente.casa)
        ponte.provedor_conversa = lambda sessao: sessoes.falas(agente.casa, sessao)
        ponte.provedor_renomear = lambda sessao, titulo: sessoes.renomear(agente.casa, sessao, titulo)
        ponte.provedor_apagar = lambda sessao: sessoes.apagar(agente.casa, sessao)
        ponte.provedor_fixar = lambda sessao, sim: sessoes.fixar(agente.casa, sessao, sim)
        from jarvis import conectar
        ponte.provedor_conexao = lambda dados: conectar.agir(cfg, dados, ponte.quem_conectado())

    mic: microfone.Microfone | None = None
    ciclo: Ciclo | None = None
    try:
        with microfone.Microfone(
            taxa=cfg.audio.taxa_amostragem,
            amostras_por_bloco=detector_vad.amostras_por_bloco,
            dispositivo=indice_entrada,
        ) as mic:
            _checar_nivel(mic)
            print(f"\n  log              {registrador.caminho_jsonl}")
            print(
                f"  áudio wake       {registrador.dir_audio_wake}/"
                f"  (teto {cfg.log.max_audios_wake})"
            )
            # A triagem do WhatsApp (13/11/2026): o Sonnet lê a conversa e decide se chama.
            triagem_ciclo: list = []
            triagem_whats = None
            if agente.whatsapp is not None:
                from jarvis.agente.triagem import Triagem, pensar_com_sonnet
                triagem_whats = Triagem(agente.whatsapp, estado=lambda: triagem_ciclo[0].fazendo_agora() if triagem_ciclo else {},
                                        pensar=pensar_com_sonnet(agente.binario),
                                        enviados=lambda: agente.enviados_whats,
                                        persona=lambda: getattr(agente, "persona", "jarvis"))
                triagem_whats.start()
            ciclo = Ciclo(
                cfg,
                detector_vad=detector_vad,
                detector_ww=detector_ww,
                transcritor=transcritor,
                voz=voz,
                voz_friday=voz_friday,
                voz_capri=voz_capri,
                agente=agente,
                registrador=registrador,
                portao=mic,
                dispositivo_saida=indice_saida,
                emissor=emissor,
                avisos=AvisosWhatsApp(agente.whatsapp, cfg.persona, cfg.whatsapp.ler_conteudo,
                                      lambda: agente.enviados_whats, triagem=triagem_whats),
            )
            triagem_ciclo.append(ciclo)
            if ponte is not None:
                ciclo.avisar_cliente = ponte.avisar
                ciclo.pediu_parar = ponte.consumir_parar
                ciclo.pediu_pausar = ponte.consumir_pausar
                ciclo.quem_conectado = ponte.quem_conectado
            ciclo.som_ativo = usar_som
            ciclo.tarefas = tarefas.Executor(ciclo, agente.casa)
            ciclo.emitir_cerebro()
            ciclo.emitir_som()
            ciclo.emitir_ajustes()
            # A NOVA do celular (14/11/2026): o app e o relógio com a conversa DELES, separada
            # da do PC, e trabalhando ao mesmo tempo (jarvis/lado_celular.py).
            # 13/12/2026: só com a porta remota ligada (o app foi aposentado; sem ela, ninguém fala com esta).
            if ponte is not None and cfg.remoto.ligada:
                from jarvis.lado_celular import LadoCelular
                agente_cel = Agente(cfg.agente, cfg.persona.nome, whatsapp=agente.whatsapp, persona_cfg=cfg.persona)
                agente_cel.lado, agente_cel.no_ajudante = "cel", False
                agente_cel.cor_friday = agente.cor_friday
                agente_cel.pc_ocupado = lambda: agente.ocupado
                agente_cel.pausar_o_pc = lambda: ciclo.pedidos_de_pausa.append(1)
                ciclo.lado_cel = LadoCelular(agente_cel, emissor, transcritor, lambda: ciclo.voz,
                                             lambda: getattr(agente, "persona", "jarvis"), registrador, cfg.persona,
                                             avisar=ponte.avisar, retomar_o_pc=ciclo.retomar_o_pc,
                                             quem_fala=lambda: ciclo.quem_fala)
                threading.Thread(target=agente_cel.iniciar, daemon=True, name="nova-celular").start()
            print(REGUA)
            _linha("dormindo", 'diga "hey Jarvis"  (ctrl+c encerra)')

            ciclo.atualizar_aviso()
            proximo_aviso = time.monotonic() + 30
            # O Jarvis no grupo da família (WhatsApp): só com o grupo ligado nos Ajustes.
            grupo = None
            if agente.whatsapp is not None:
                from jarvis.grupo.familia import GrupoFamilia
                from jarvis.grupo import voz_no_whats
                # O pedido ao dono vai para o WhatsApp dele se o app não estiver conectado.
                # Com o número da NOVA conectado, os grupos falam por ele (o do Léo nunca responde em grupo).
                grupo = GrupoFamilia(agente.whatsapp.nova or agente.whatsapp, agente.binario, cfg.agente.modelo_rapido or "sonnet",
                                     app_desde=ponte.app_desde if ponte is not None else None,
                                     transcrever=transcritor.transcrever_mensagem,
                                     # A resposta em áudio: a mesma voz do PC, de cada um.
                                     falar=lambda p, t: voz_no_whats.gravar(
                                         (voz_capri if p == "capri" and voz_capri else voz_friday if p in ("friday", "capri") and voz_friday else voz), t))
                grupo.start()
                # As ligações (14/11/2026): só no número próprio da NOVA (a ponte dela atende).
                if agente.whatsapp.nova is not None:
                    from jarvis.grupo.ligacao import Ligacoes
                    ligacoes = Ligacoes(grupo, transcritor.transcrever_mensagem,
                                        lambda p: (voz_capri if p == "capri" and voz_capri else voz_friday if p in ("friday", "capri") and voz_friday else voz))
                    ligacoes.start()
                    # 12/12/2026 (fase 4): o Léo no privado dela = a NOVA completa, sempre no Sonnet.
                    from dataclasses import replace as _trocar
                    from jarvis.lado_whats import LadoWhats, LigacaoDoDono
                    from jarvis.liberacao import Liberacao

                    def _nova_do_whats():
                        a = Agente(_trocar(cfg.agente, modelo="claude-sonnet-5-5", modelo_rapido=""),
                                   cfg.persona.nome, whatsapp=agente.whatsapp, persona_cfg=cfg.persona)
                        a.lado, a.no_ajudante, a.pelo_whats = "cel", False, True
                        a.investigador = agente.investigador     # o trabalho no Opus; a conversa segue no Sonnet
                        a.cor_friday = agente.cor_friday
                        a.pc_ocupado = lambda: agente.ocupado
                        return a
                    agente_whats = _nova_do_whats()
                    lado_whats = LadoWhats(agente_whats, grupo)
                    # 13/12/2026 (regra dele): voz que não é a dele pede o sim por escrito no WhatsApp,
                    # na voz do PC, no áudio e na ligação (escrito do número dele: direto).
                    liberacao = Liberacao(lado_whats.mandar_liberacao)
                    lado_whats.liberacao = liberacao
                    agente_whats.liberar_por_whats = agente.liberar_por_whats = liberacao.pedir
                    reconhecer = None
                    if ciclo.quem_fala is not None:
                        reconhecer = ciclo.quem_fala.so_o_dono
                        if grupo._audios is not None:
                            grupo._audios.reconhecer = reconhecer

                    # 13/12/2026 (etapa 5): a NOVA liga pra fora (recado pra alguém; pro Léo, só urgente).
                    from jarvis.ligacoes_pra_fora import Chamador
                    chamador = Chamador(ligacoes, grupo, lado_whats.avisar)
                    ciclo.chamador = chamador
                    agente.ligar_para = agente_whats.ligar_para = chamador.pra_alguem
                    grupo.ligar_pro_dono = chamador.pro_leo

                    def _nova_da_ligacao():
                        a = _nova_do_whats()
                        a.liberar_por_whats = liberacao.pedir
                        a.ligar_para = chamador.pra_alguem
                        a.saidas = agente_whats.saidas     # o que ela mostrar vai pro WhatsApp dele
                        return a
                    ligacoes.do_dono = LigacaoDoDono(_nova_da_ligacao, reconhecer)
                    grupo.para_o_dono = lado_whats.atender
                    # 13/12/2026 (etapa 4): o que ia pro app vira mensagem dela pro WhatsApp dele.
                    grupo.avisar_o_dono = lado_whats.avisar
                    ciclo.lado_whats = lado_whats
                    threading.Thread(target=agente_whats.iniciar, daemon=True, name="nova-whats").start()
            proximo_whats = time.monotonic() + cfg.whatsapp.intervalo_s
            proximo_desligar = 0.0
            # O alerta do Monitor do Sistema: lê o PC na thread dele e deixa as falas aqui.
            from jarvis.monitor.alerta import Vigia
            vigia = Vigia()
            vigia.start()
            alertas: list[str] = []   # o que a vigia mandou falar e ainda não deu
            # Os olhos da Capri (15/12/2026): ela olha a tela sozinha de vez em quando.
            from jarvis.capri.olhos import Olhos
            olhos_capri = Olhos(lambda firme=False: ciclo.capri_pode_olhar(firme), agente.binario,
                                registrar=ciclo.registrador.registrar_estado)
            olhos_capri.start()
            # O organizador de arquivos: olha Downloads, prints e gravações numa thread.
            import queue as _fila
            from jarvis.organizador.nucleo import Vigia as VigiaDoOrganizador
            do_organizador: _fila.Queue = _fila.Queue()
            organizador_espera: list[tuple[str, dict]] = []

            def _organizar_sempre() -> None:
                vigia_org = VigiaDoOrganizador(lambda tipo, dados: do_organizador.put((tipo, dados)))
                while True:
                    try:
                        vigia_org.uma_volta()
                    except Exception as e:
                        print(f"  organizador: {e}", flush=True)
                    time.sleep(10)
            threading.Thread(target=_organizar_sempre, daemon=True, name="organizador").start()
            # O modo gravação: pergunta ao OBS a cada 2 s se está gravando (fechado: não).
            from jarvis.nucleo import obs as _obs
            obs_gravando = [False]

            def _olhar_obs() -> None:
                while True:
                    e = _obs.estado()
                    obs_gravando[0] = e["gravando"] and not e["pausado"]
                    time.sleep(2)
            threading.Thread(target=_olhar_obs, daemon=True, name="obs").start()
            while True:
                # O "Desligar NOVA" do Windows (lá não existe o SIGTERM): vira o ctrl+c de sempre.
                if time.monotonic() >= proximo_desligar:
                    proximo_desligar = time.monotonic() + 1
                    if ligar.pediram_desligar():
                        raise KeyboardInterrupt
                if time.monotonic() >= proximo_aviso:
                    ciclo.atualizar_aviso(conferir_internet=True)
                    proximo_aviso = time.monotonic() + 30
                    # Os lembretes do número da NOVA (abrir o WhatsApp Business; dia 10, pagar).
                    try:
                        from jarvis.nucleo import lembretes_nova
                        lado = getattr(ciclo, "lado_whats", None)
                        lembretes_nova.verificar(mandar=lado.avisar if lado is not None else None)
                    except Exception as e:
                        print(f"  lembretes da NOVA: {e}", flush=True)
                    # O limite do Claude e o backup do mês: mensagem no WhatsApp dele (etapa 4).
                    if getattr(ciclo, "lado_whats", None) is not None:
                        try:
                            from jarvis import avisos_whats
                            # O uso é da conta toda: vale o mais novo entre a NOVA do PC e a do WhatsApp.
                            uso = {k: max((u.get(k) for u in (agente.uso, ciclo.lado_whats.agente.uso) if u.get(k)),
                                          key=lambda j: float(j.get("uso") or 0), default={})
                                   for k in avisos_whats.JANELAS}
                            for texto in avisos_whats.limite(uso):
                                ciclo.lado_whats.avisar(texto)
                            texto = avisos_whats.backup()
                            if texto:
                                ciclo.lado_whats.avisar(texto)
                        except Exception as e:
                            print(f"  avisos no WhatsApp: {e}", flush=True)
                    # O Modo Investigação terminou: pelo WhatsApp se foi pedido lá ou ele está longe;
                    # senão ela conta no PC.
                    prontas = agente.investigador.prontas if agente.investigador is not None else None
                    while prontas is not None and not prontas.empty():
                        r = prontas.get_nowait()
                        lado = getattr(ciclo, "lado_whats", None)
                        if lado is not None and (r.get("origem") == "whats" or ciclo.longe()):
                            lado.investigacao_pronta(r)
                        else:
                            ciclo.investigacao_pronta(r)
                    # O relógio interno: recados que ele deixou para si mesmo.
                    if not ciclo.em_foco() and not ciclo.calada:   # no modo foco (ou numa tarefa calada), esperam
                        for recado in recados.vencidos(agente.casa / recados.NOME):
                            ciclo.proativo("Lembrete", recado)
                            ciclo.do_recado(recado)
                    fim_do_foco = ciclo.checar_foco()
                    if fim_do_foco:
                        alertas.append(fim_do_foco)
                    # Os avisos do Painel do Canal (comentário com pergunta, marcos):
                    # pela fila do alerta; jogando ou gravando, esperam.
                    try:
                        from jarvis.youtube import avisos as avisos_do_canal
                        do_canal = avisos_do_canal.pegar(ocupado=bool(vigia.jogo) or obs_gravando[0])
                        for aviso_canal in do_canal:
                            ciclo.proativo("Canal", aviso_canal)
                        alertas.extend(do_canal)
                    except Exception as e:  # noqa: BLE001 - o canal nunca derruba o Jarvis
                        print(f"  canal: {e}", flush=True)
                # As tarefas com hora marcada (16/12/2026): olha todo segundo; ela acorda antes.
                ciclo.tarefas.passo()
                # Nunca no meio de você falando: espera a frase acabar.
                if time.monotonic() >= proximo_whats and not ciclo.vad.falando and not ciclo.calada:
                    ciclo.anunciar_whatsapp()
                    proximo_whats = time.monotonic() + cfg.whatsapp.intervalo_s
                resumo = ciclo.definir_jogo(vigia.jogo)
                if resumo:
                    alertas.append(resumo)
                resumo = ciclo.definir_gravacao(obs_gravando[0])
                if resumo:
                    alertas.append(resumo)
                novo = vigia.pegar()
                if novo:
                    # Esquentando demais ou disco passando de 98 %: sério (liga); o resto, mensagem.
                    ciclo.proativo("PC", novo, serio="graus" in novo or "passou de 98" in novo)
                if novo:
                    alertas.append(novo)
                if alertas and not ciclo.vad.falando and not ciclo.em_foco() and ciclo.alertar(alertas[0]):
                    alertas.pop(0)
                if not olhos_capri.prontos.empty() and not ciclo.vad.falando:
                    ciclo.comentar_capri(olhos_capri.prontos.get_nowait())   # não deu agora: perdeu a graça, descarta
                while not do_organizador.empty():
                    organizador_espera.append(do_organizador.get_nowait())
                if organizador_espera and not ciclo.vad.falando and ciclo.do_organizador(*organizador_espera[0]):
                    organizador_espera.pop(0)
                do_grupo = grupo.pegar() if grupo is not None else None
                if do_grupo is not None:
                    ciclo.do_grupo(*do_grupo)
                # Com a voz em fluxo o portão fecha e não chega bloco: espera
                # pouco, para os avisos do locutor (texto no ritmo da voz).
                bloco = mic.ler_bloco(0.02 if ciclo.em_fluxo else 0.5)
                if bloco is not None:
                    ciclo.passo(bloco)
                ciclo.atender_locutor()
                ciclo.passo_cel()
                # O que o Claude devolveu (fala, pergunta, janela). Nunca no
                # meio de você falando: espera a frase acabar.
                if not ciclo.vad.falando:
                    ciclo.atender_agente()
                # Texto digitado num cliente. Atendido AQUI, na thread de áudio,
                # e só com o VAD fora de fala: quem digita enquanto fala espera
                # a frase acabar, em vez de ter a própria voz cortada.
                if ponte is not None and not ciclo.vad.falando:
                    pedido = ponte.proximo_pedido()
                    if pedido is not None:
                        ciclo.atender_pedido(pedido)

    except KeyboardInterrupt:
        print()
    finally:
        if ciclo is not None:
            pendente = detector_ww.fechar_pendente()
            if pendente is not None:
                registrador.registrar_wake(
                    pico=pendente.pico,
                    disparou=pendente.disparou,
                    pcm=pendente.pcm,
                    taxa=cfg.audio.taxa_amostragem,
                    frames=pendente.frames,
                )
            print(ciclo.formatar_resumo())
        if mic is not None and mic.estouros:
            print(f"  blocos perdidos pelo PortAudio: {mic.estouros}")
        print(f"  registro em {registrador.caminho_jsonl}\n")
        # Fecha o Claude Code. A conversa fica salva por ele: ligando de novo
        # em menos de 3 h, ela continua.
        agente.encerrar()
        if ciclo is not None and getattr(ciclo, "lado_cel", None) is not None:
            try:
                ciclo.lado_cel.agente.encerrar()   # a NOVA do celular (14/11)
            except Exception:  # noqa: BLE001
                pass
        if ponte is not None:
            ponte.encerrar()
    return 0


def _checar_nivel(mic: microfone.Microfone, segundos: float = 1.0) -> None:
    """Mede o microfone antes de começar.

    O Fifine tem mute no próprio corpo, invisível para o PipeWire — ele reporta
    `Mudo: não` enquanto o hardware entrega silêncio digital. Sem esta
    checagem, o Jarvis ficaria "dormindo" para sempre e pareceria bug de
    software.
    """
    picos = []
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        bloco = mic.ler_bloco(timeout=0.3)
        if bloco is not None:
            picos.append(np.abs(np.frombuffer(bloco, dtype=np.int16)).max())

    if not picos:
        _partida("nível do mic", "SEM BLOCOS — nada chegou")
        return
    pico = int(max(picos))
    if pico < 50:
        _partida("nível do mic", f"PICO {pico}/32767 — praticamente silêncio")
        print("\n  ATENÇÃO: este microfone não está captando nada.")
        print("  A NOVA nunca vai acordar. Confira o mute físico do Fifine")
        print("  ou escolha outra entrada com --listar-dispositivos.\n")
    else:
        _partida("nível do mic", f"pico {pico}/32767 — captando")


def listar_dispositivos() -> int:
    print("\nENTRADAS (microfone)")
    for d in microfone.listar_dispositivos():
        if d.canais_entrada:
            marca = " ← padrão do sistema" if d.padrao_entrada else ""
            print(f"  [{d.indice:>2}] {d.nome}{marca}")
    print("\nSAÍDAS (alto-falante)")
    for d in microfone.listar_dispositivos():
        if d.canais_saida:
            marca = " ← padrão do sistema" if d.padrao_saida else ""
            print(f"  [{d.indice:>2}] {d.nome}{marca}")
    print("\nFixe um deles em dispositivo_entrada/dispositivo_saida no config.toml.\n")
    return 0


# ---------------------------------------------------------------------------


def _desligar_como_ctrl_c(*_) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    # Diagnóstico (15/12/2026): `kill -USR2 <pid>` escreve no log o que cada linha
    # de execução está fazendo (pra achar o que gasta processador; não muda nada).
    import faulthandler
    import signal as _sinal
    faulthandler.register(_sinal.SIGUSR2, all_threads=True)
    # Ligado pelo jarvis.sh, o assistente roda em segundo plano, e o bash faz
    # programa em segundo plano IGNORAR o ctrl+c. Então o "desligar" manda
    # SIGTERM, e ele vira o mesmo ctrl+c de sempre: fecha o microfone, apaga
    # o socket e grava o resumo, em vez de morrer no meio.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, _desligar_como_ctrl_c)
    p = argparse.ArgumentParser(
        description="NOVA — assistente por voz com wake word (Etapa 0.6)."
    )
    p.add_argument("--listar-dispositivos", action="store_true")
    p.add_argument(
        "--teste-ciclo",
        action="store_true",
        help="exercita a máquina de estados sem microfone",
    )
    p.add_argument("--config", type=Path, default=None)
    args = p.parse_args(argv)

    if args.listar_dispositivos:
        return listar_dispositivos()

    try:
        cfg = config.carregar(args.config)
    except (FileNotFoundError, ValueError) as e:
        print(f"\n{e}\n", file=sys.stderr)
        return 1

    if args.teste_ciclo:
        return teste_ciclo(cfg)
    return conversar(cfg)


if __name__ == "__main__":
    sys.exit(main())
