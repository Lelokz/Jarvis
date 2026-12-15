"""Os sentidos da Capri: o que está na tela agora, lido direto do X11 (leve,
sem foto). Serve à companheira (interface) e aos olhos (assistente).

- `janelas()`: as janelas normais à vista, de baixo pra cima, com o retângulo
  que se VÊ (sem a sombra invisível das janelas GTK), qual está ativa, se está
  maximizada ou em tela cheia, o programa e o título;
- `Entrada`: o mouse (posição e botões) e o teclado, pra saber se ele está
  usando a tela (digitando, clicando) ou só parado olhando.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from Xlib import X, Xatom, display, error
from Xlib.ext import screensaver

TIPOS_OK = ("_NET_WM_WINDOW_TYPE_NORMAL", "_NET_WM_WINDOW_TYPE_DIALOG")


@dataclass
class Janela:
    id: int
    x: int
    y: int
    w: int
    h: int
    ativa: bool = False
    maximizada: bool = False
    cheia: bool = False
    programa: str = ""
    titulo: str = ""
    pid: int = 0

    def como_dict(self) -> dict:
        return {"id": self.id, "x": self.x, "y": self.y, "w": self.w, "h": self.h, "ativa": self.ativa,
                "maximizada": self.maximizada, "cheia": self.cheia, "programa": self.programa,
                "titulo": self.titulo}


class Olho:
    """Uma conexão com o X só desta thread (o Xlib não divide conexão entre threads)."""

    def __init__(self) -> None:
        self.d = display.Display()
        self.raiz = self.d.screen().root
        self._at: dict[str, int] = {}

    def at(self, nome: str) -> int:
        if nome not in self._at:
            self._at[nome] = self.d.intern_atom(nome)
        return self._at[nome]

    def _prop(self, jan, nome: str, tipo=X.AnyPropertyType):
        try:
            p = jan.get_full_property(self.at(nome), tipo)
        except error.XError:
            return None
        return p.value if p is not None else None

    def ativa(self) -> int:
        v = self._prop(self.raiz, "_NET_ACTIVE_WINDOW")
        return int(v[0]) if v is not None and len(v) else 0

    def janelas(self, ignorar_pid: int | None = None) -> list[Janela]:
        """As janelas normais da área de trabalho atual, de baixo pra cima (a última é a da frente)."""
        lista = self._prop(self.raiz, "_NET_CLIENT_LIST_STACKING")
        if lista is None:
            return []
        atual = self._prop(self.raiz, "_NET_CURRENT_DESKTOP")
        atual = int(atual[0]) if atual is not None and len(atual) else 0
        ativa = self.ativa()
        st_esc, st_max_v, st_max_h, st_cheia = (self.at(n) for n in (
            "_NET_WM_STATE_HIDDEN", "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ",
            "_NET_WM_STATE_FULLSCREEN"))
        tipos_ok = {self.at(n) for n in TIPOS_OK}
        saida = []
        for wid in lista:
            try:
                jan = self.d.create_resource_object("window", int(wid))
                tipo = self._prop(jan, "_NET_WM_WINDOW_TYPE")
                if tipo is not None and len(tipo) and int(tipo[0]) not in tipos_ok:
                    continue
                mesa = self._prop(jan, "_NET_WM_DESKTOP")
                if mesa is not None and len(mesa) and int(mesa[0]) not in (atual, 0xFFFFFFFF):
                    continue
                estado = set(int(v) for v in (self._prop(jan, "_NET_WM_STATE") or []))
                if st_esc in estado:
                    continue
                pid = self._prop(jan, "_NET_WM_PID")
                pid = int(pid[0]) if pid is not None and len(pid) else 0
                if ignorar_pid and pid == ignorar_pid:
                    continue
                attrs = jan.get_attributes()
                if attrs.map_state != X.IsViewable:
                    continue
                g = jan.get_geometry()
                pos = jan.translate_coords(self.raiz, 0, 0)
                x, y, w, h = -pos.x, -pos.y, g.width, g.height
                # A moldura do gerenciador (barra de título) por fora; a sombra GTK por dentro.
                fora = self._prop(jan, "_NET_FRAME_EXTENTS")
                if fora is not None and len(fora) == 4:
                    e, d_, c, b = (int(v) for v in fora)
                    x, y, w, h = x - e, y - c, w + e + d_, h + c + b
                dentro = self._prop(jan, "_GTK_FRAME_EXTENTS")
                if dentro is not None and len(dentro) == 4:
                    e, d_, c, b = (int(v) for v in dentro)
                    x, y, w, h = x + e, y + c, w - e - d_, h - c - b
                if w < 40 or h < 30:
                    continue
                classe = ""
                try:
                    wc = jan.get_wm_class()
                    classe = (wc[1] if wc else "") or ""
                except error.XError:
                    pass
                nome = self._prop(jan, "_NET_WM_NAME")
                if isinstance(nome, bytes):
                    nome = nome.decode("utf-8", "replace")
                saida.append(Janela(int(wid), x, y, w, h, ativa=int(wid) == ativa,
                                    maximizada=st_max_v in estado and st_max_h in estado,
                                    cheia=st_cheia in estado, programa=str(classe),
                                    titulo=str(nome or "")[:120], pid=pid))
            except error.XError:
                continue   # fechou no meio da leitura
        return saida

    def fechar(self) -> None:
        try:
            self.d.close()
        except Exception:  # noqa: BLE001
            pass


@dataclass
class Entrada:
    """O mouse e o teclado. `ler()` 20–30 vezes por segundo."""
    olho: Olho
    mouse: tuple[int, int] = (0, 0)
    botoes: int = 0
    ultima_tecla: float = 0.0        # monotonic da última tecla/clique (usando a tela)
    ultimo_movimento: float = 0.0    # monotonic da última mexida do mouse
    ultima_entrada: float = 0.0      # qualquer coisa (o protetor de tela do X conta tudo)
    _ss: bool = field(default=True)

    def ler(self) -> None:
        agora = time.monotonic()
        try:
            p = self.olho.raiz.query_pointer()
        except error.XError:
            return
        pos = (int(p.root_x), int(p.root_y))
        mexeu = pos != self.mouse
        if mexeu:
            self.ultimo_movimento = agora
        self.mouse = pos
        botoes = int(p.mask) & (X.Button1Mask | X.Button2Mask | X.Button3Mask)
        if botoes and not self.botoes:
            self.ultima_tecla = agora    # clicou
        self.botoes = botoes
        try:
            teclas = self.olho.d.query_keymap()
            if any(teclas):
                self.ultima_tecla = agora
        except error.XError:
            pass
        if self._ss:
            try:
                ocioso = screensaver.query_info(self.olho.raiz).idle / 1000.0
                self.ultima_entrada = agora - ocioso
                # mexeu em algo que não é o mouse e a amostra de tecla não pegou (tecla rápida, rolagem)
                if ocioso < 0.12 and agora - self.ultimo_movimento > 0.3:
                    self.ultima_tecla = max(self.ultima_tecla, agora - ocioso)
            except Exception:  # noqa: BLE001 - sem a extensão: só o que deu pra ver
                self._ss = False
        if not self._ss:
            self.ultima_entrada = max(self.ultima_tecla, self.ultimo_movimento)


def meu_pid() -> int:
    return os.getpid()
