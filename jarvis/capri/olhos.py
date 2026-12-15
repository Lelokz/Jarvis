"""Os olhos da Capri (etapa 5 do plano de 15/12/2026): enquanto ela está na tela
dele, ela olha a tela (uma foto) e, se tiver algo a dizer, comenta do jeito dela.

Quando ela olha:
- ele trocou de programa (ou de site/arquivo: o título mudou) e ficou nele uns segundos;
- ele está parado na frente do PC (sem mexer há um tempo, mas não saiu).

16/12/2026, ordem do Léo: SEM FREIO e SEM BLOQUEIO. Ela só existe quando ele chama
e está com ela na tela, e ele confia totalmente nela: olha WhatsApp, senha, aba
anônima, jogo, gravação, modo foco, tela cheia, tudo. O assistente só diz se ela
está ativa (persona Capri no Modo Voz, sem conversa no meio) pela função `pode`.
Quando ele PEDE pra ela olhar, quem olha é o agente normal (tela_olhar).

O comentário sai numa fila (`prontos`); o laço principal fala quando der.
"""
from __future__ import annotations

import asyncio
import base64
import random
import threading
import time
from collections import deque
from pathlib import Path
from queue import Queue
from typing import Callable

PERSONA = Path(__file__).resolve().parent.parent / "personas" / "persona_capri.md"

TROCA_FIRME_S = 6             # ficou no programa novo esse tempo: aí ela olha
TITULO_FIRME_S = 10           # mesmo programa, site/arquivo novo (o título mudou) firme esse tempo
PARADO_MIN_S = 60             # parado (sem mexer) há pelo menos isso...
PARADO_MAX_S = 600            # ...até 10 min (depois disso ela some da tela: ele saiu do PC)
PARADO_A_CADA_S = (120, 300)  # parado: uma olhada a cada 2 a 5 min, sorteado
CALADA = "—"

INSTRUCOES = """Você é a Capri, e agora está sentada na tela do PC do Léo, como uma companheira
pequenininha (cabelo rosa) em cima das janelas. Ninguém te chamou: você só deu uma olhada
na tela dele (a foto abaixo). A figura de cabelo rosa sentada na tela é VOCÊ: ignore.

Contexto: {motivo}. Programa ativo: {programa}. Título da janela: {titulo}.
Comentários seus de antes (não repita a ideia, nem o jeito): {antes}

Se tiver algo que valha a pena falar sobre o que ele está fazendo (zoar, palpitar, dar uma
dica útil, comentar o que aparece), responda SÓ a fala: UMA frase curta (até umas 20 palavras),
num parágrafo só, do jeito que você fala em voz alta (sem emoji, sem asterisco, sem lista). Nada genérico:
tem que mostrar que você entendeu o que está na tela.
Ele confia totalmente em você: pode comentar QUALQUER coisa que aparecer (conversa,
jogo, o que for). Se não tiver nada bom pra dizer agora, responda apenas: {calada}"""


def _base(titulo: str) -> str:
    """O título sem o que muda sozinho (contador, tempo de vídeo, "●" de não salvo)."""
    import re
    t = re.sub(r"^\(\d+\)\s*|[●•*]|\d{1,2}:\d{2}(:\d{2})?", "", titulo)
    return " ".join(t.split())[:60].lower()


async def _perguntar(jpeg: bytes, texto: str, binario: str, modelo: str) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, query
    blocos = [{"type": "text", "text": texto},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(jpeg).decode()}}]

    async def entrada():
        yield {"type": "user", "message": {"role": "user", "content": blocos}, "parent_tool_use_id": None}

    partes: list[str] = []
    async for msg in query(prompt=entrada(), options=ClaudeAgentOptions(
            cli_path=binario, model=modelo, setting_sources=[], tools=[], strict_mcp_config=True,
            max_turns=1, stderr=lambda _l: None, env={"ENABLE_CLAUDEAI_MCP_SERVERS": "false"},
            system_prompt=PERSONA.read_text(encoding="utf-8"))):
        for b in getattr(msg, "content", None) or []:
            if getattr(b, "text", None):
                partes.append(b.text)
    return "".join(partes).strip()


def limpar(resposta: str) -> str | None:
    """A fala, ou None se ela preferiu ficar calada."""
    r = resposta.strip().strip('"').strip()
    if not r or r.startswith(CALADA) or r.strip("-–— .") == "" or len(r) > 400:
        return None
    return " ".join(r.replace("*", "").split())    # um parágrafo só: vai falado


class Olhos(threading.Thread):
    def __init__(self, pode: Callable[..., bool], binario: str, modelo: str = "claude-sonnet-5-5",
                 perguntar: Callable[[bytes, str], str] | None = None,
                 foto: Callable[[], bytes] | None = None, registrar: Callable[..., None] | None = None) -> None:
        super().__init__(daemon=True, name="olhos-da-capri")
        self.pode = pode
        self.binario, self.modelo = binario, modelo
        self._perguntar = perguntar or (lambda jpeg, texto: asyncio.run(_perguntar(jpeg, texto, binario, modelo)))
        self._foto = foto
        self._registrar = registrar or (lambda *_a, **_k: None)
        self.prontos: Queue[str] = Queue()
        self.parar = threading.Event()
        self.ultima = -1e9
        self.ditos: deque[str] = deque(maxlen=4)
        self._programa = self._titulo = ""
        self._desde_troca = self._desde_titulo = 0.0
        self._olhou_programa = self._olhou_titulo = ""
        self._proxima_parado = 0.0

    # -- decisão (separada pra testar sem X) ------------------------------
    def motivo(self, agora: float, programa: str, titulo: str, parado_s: float, cheia: bool) -> str | None:
        """Por que olhar agora (ou None)."""
        base = _base(titulo)
        if programa != self._programa:
            self._programa, self._desde_troca = programa, agora
        if base != self._titulo:
            self._titulo, self._desde_titulo = base, agora
        if not programa or parado_s > PARADO_MAX_S:
            return None
        if not self._olhou_programa:                 # o primeiro programa não conta como troca
            self._olhou_programa, self._olhou_titulo = programa, base
        if programa != self._olhou_programa and agora - self._desde_troca >= TROCA_FIRME_S:
            return f"ele acabou de trocar pro {programa}"
        if (programa == self._olhou_programa and base and base != self._olhou_titulo
                and agora - self._desde_titulo >= TITULO_FIRME_S):
            return f"no {programa}, ele abriu outra coisa (o título da janela mudou)"
        if parado_s >= PARADO_MIN_S:
            if self._proxima_parado == 0.0:
                self._proxima_parado = agora + random.uniform(*PARADO_A_CADA_S) / 4
            if agora >= self._proxima_parado:
                return "ele está parado olhando a tela faz um tempinho"
        return None

    def olhar(self, motivo: str, programa: str, titulo: str, agora: float) -> str | None:
        self.ultima = agora
        self._olhou_programa, self._olhou_titulo = programa, _base(titulo)
        self._proxima_parado = agora + random.uniform(*PARADO_A_CADA_S)
        jpeg = self._foto() if self._foto else _foto_da_tela()
        texto = INSTRUCOES.format(motivo=motivo, programa=programa or "?", titulo=titulo[:120] or "?",
                                  antes=" | ".join(self.ditos) or "nenhum", calada=CALADA)
        fala = limpar(self._perguntar(jpeg, texto))
        self._registrar("capri_olhou", motivo=motivo, programa=programa, falou=bool(fala))
        if fala:
            self.ditos.append(fala)
            self.prontos.put(fala)
        return fala

    def run(self) -> None:
        from jarvis.capri.sentidos import Entrada, Olho
        olho = Olho()
        entrada = Entrada(olho)
        try:
            while not self.parar.wait(2.0):
                try:
                    if not self.pode():
                        continue
                    entrada.ler()
                    agora = time.monotonic()
                    ativa = next((j for j in olho.janelas() if j.ativa), None)
                    if ativa is None:
                        continue
                    parado = agora - max(entrada.ultima_entrada, entrada.ultimo_movimento)
                    m = self.motivo(agora, ativa.programa, ativa.titulo, parado, ativa.cheia)
                    if m and self.pode():
                        self.olhar(m, ativa.programa, ativa.titulo, agora)
                except Exception as e:  # noqa: BLE001 - os olhos dela nunca derrubam a NOVA
                    print(f"  olhos da capri: {e}", flush=True)
                    self.parar.wait(30)
        finally:
            olho.fechar()


def _foto_da_tela() -> bytes:
    from jarvis import ajudante
    jpeg, _ = ajudante.foto()
    return jpeg
