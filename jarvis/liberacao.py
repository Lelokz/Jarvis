"""O "sim" do Léo por escrito no WhatsApp (13/12/2026, fase 4, regra dele).

Mensagem escrita do número dele: a NOVA faz direto (ele já está escrevendo). Voz (microfone do
PC, áudio no WhatsApp, ligação): se a voz é a dele, faz direto; se não é, a NOVA escreve pra ele,
do número dela, e só faz com um "sim" por escrito. Sem resposta em 3 minutos, não faz.

Um pedido por vez (o segundo espera o primeiro). A resposta chega pelo privado dele com a NOVA
(`LadoWhats.atender` passa aqui antes de tudo).
"""
from __future__ import annotations

import threading
import time
from typing import Callable

ESPERA_S = 180


class Liberacao:
    def __init__(self, mandar: Callable[[str, str], bool]) -> None:
        self._mandar = mandar              # (texto, persona) -> mandou?
        self._fila = threading.Lock()      # um pedido por vez
        self._trava = threading.Lock()
        self._evento: threading.Event | None = None
        self._resposta: bool | None = None

    def esperando(self) -> bool:
        return self._evento is not None

    def pedir(self, texto: str, persona: str = "jarvis", espera: float = ESPERA_S) -> bool:
        """Manda a pergunta e espera o sim/não dele. Bloqueia (até `espera` segundos)."""
        return self.perguntar(texto, persona, espera) is True

    def perguntar(self, texto: str, persona: str = "jarvis", espera: float = ESPERA_S,
                  ainda_vale: Callable[[], bool] | None = None) -> bool | None:
        """Como `pedir`, mas None = não respondeu (ou `ainda_vale` deixou de valer: ele
        respondeu por outro lado, pela voz no PC)."""
        with self._fila:
            if ainda_vale is not None and not ainda_vale():
                return None
            evento = threading.Event()
            with self._trava:
                self._evento, self._resposta = evento, None
            try:
                if not self._mandar(texto, persona):
                    return None
                fim = time.monotonic() + espera
                while not evento.wait(min(1.0, max(0.0, fim - time.monotonic()))):
                    if time.monotonic() >= fim or (ainda_vale is not None and not ainda_vale()):
                        return None
                with self._trava:
                    return self._resposta
            finally:
                with self._trava:
                    self._evento = None

    def resposta(self, texto: str) -> bool:
        """Uma mensagem dele: se for o sim/não de um pedido esperando, resolve e devolve True."""
        from jarvis.agente.agente import sim_ou_nao
        with self._trava:
            if self._evento is None:
                return False
            sn = sim_ou_nao(texto)
            if sn is None:
                return False
            self._resposta = sn
            self._evento.set()
            return True
