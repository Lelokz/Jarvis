"""Os olhos da Capri (etapa 5 do plano de 15/12/2026): de vez em quando ela olha a
tela do Léo (uma foto) e, se tiver algo a dizer, comenta do jeito dela.

Quando ela olha:
- ele trocou de programa e ficou nele uns segundos;
- ele está parado na frente do PC (sem mexer há um tempo, mas não saiu).

O assistente diz se pode (persona Capri, Modo Voz, dormindo, sem jogo, gravação,
foco ou tela cheia) pela função `pode`. Cada olhada custa limite, então tem freio:
um intervalo mínimo entre olhadas e um teto por hora. Quando ele PEDE pra ela
olhar, quem olha é o agente normal (tela_olhar); aqui é só o espontâneo.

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

ENTRE_OLHADAS_S = 240         # nunca duas olhadas em menos de 4 min
POR_HORA = 8                  # teto de olhadas por hora
TROCA_FIRME_S = 6             # ficou no programa novo esse tempo: aí ela olha
PARADO_MIN_S = 90             # parado (sem mexer) há pelo menos isso...
PARADO_MAX_S = 600            # ...mas não tanto que ele já saiu do PC
PARADO_A_CADA_S = (600, 1200) # parado: uma olhada a cada 10 a 20 min, sorteado
CALADA = "—"

# Programas onde ela não olha (conversa e senha são dele).
PRIVADOS = ("whatsapp", "telegram", "discord", "bitwarden", "keepass", "seahorse", "1password",
            "kwallet", "banco", "bank", "nubank", "bancointer", "itau", "bradesco", "caixa", "anônim",
            "anonim", "private", "incognito")

INSTRUCOES = """Você é a Capri, e agora está sentada na tela do PC do Léo, como uma companheira
pequenininha (cabelo rosa) em cima das janelas. Ninguém te chamou: você só deu uma olhada
na tela dele (a foto abaixo). A figura de cabelo rosa sentada na tela é VOCÊ: ignore.

Contexto: {motivo}. Programa ativo: {programa}. Título da janela: {titulo}.
Comentários seus de antes (não repita a ideia, nem o jeito): {antes}

Se tiver algo que valha a pena falar sobre o que ele está fazendo (zoar, palpitar, dar uma
dica útil, comentar o que aparece), responda SÓ a fala: UMA frase curta (até umas 20 palavras),
num parágrafo só, do jeito que você fala em voz alta (sem emoji, sem asterisco, sem lista). Nada genérico:
tem que mostrar que você entendeu o que está na tela.
Se não tiver nada bom pra dizer, ou se for algo pessoal/sensível (conversa, senha, banco,
documento), responda apenas: {calada}
Na dúvida, fique calada: comentar demais irrita."""


def _privado(programa: str, titulo: str) -> bool:
    t = f"{programa} {titulo}".lower()
    return any(p in t for p in PRIVADOS)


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
        self.olhadas: deque[float] = deque()
        self.ultima = -1e9
        self.ditos: deque[str] = deque(maxlen=4)
        self._programa = ""
        self._desde_troca = 0.0
        self._olhou_programa = ""
        self._proxima_parado = 0.0

    # -- freio ------------------------------------------------------------
    def pode_gastar(self, agora: float) -> bool:
        while self.olhadas and agora - self.olhadas[0] > 3600:
            self.olhadas.popleft()
        return agora - self.ultima >= ENTRE_OLHADAS_S and len(self.olhadas) < POR_HORA

    # -- decisão (separada pra testar sem X) ------------------------------
    def motivo(self, agora: float, programa: str, titulo: str, parado_s: float, cheia: bool) -> str | None:
        """Por que olhar agora (ou None)."""
        if programa != self._programa:
            self._programa, self._desde_troca = programa, agora
        if cheia or not programa or _privado(programa, titulo):
            return None
        if parado_s > PARADO_MAX_S:
            return None
        if not self.pode_gastar(agora):
            return None
        if (self._olhou_programa and programa != self._olhou_programa
                and agora - self._desde_troca >= TROCA_FIRME_S):
            return f"ele acabou de trocar pro {programa}"
        if not self._olhou_programa:
            self._olhou_programa = programa      # o primeiro programa não conta como troca
        if parado_s >= PARADO_MIN_S:
            if self._proxima_parado == 0.0:
                self._proxima_parado = agora + random.uniform(*PARADO_A_CADA_S) / 4
            if agora >= self._proxima_parado:
                return "ele está parado olhando a tela faz um tempinho"
        return None

    def olhar(self, motivo: str, programa: str, titulo: str, agora: float) -> str | None:
        self.ultima = agora
        self.olhadas.append(agora)
        self._olhou_programa = programa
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
                    if m and self.pode(True):      # agora sim confere a tela bloqueada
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
