"""O mouse DELA (16/12/2026, pedido do Léo): um segundo mouse de verdade no X11.

Antes a setinha da NOVA era só um desenho, e quem clicava/arrastava era o mouse
DELE (pulava pro lugar e voltava): ele viu o mouse dele correndo de um lado pro
outro e odiou. Agora o Linux tem dois mouses (MPX, "xinput create-master"): o
dele, que ela nunca toca, e o dela, que anda junto com a setinha desenhada e
clica onde ela está.

    m = MouseDela.criar()    # None se o X não deixar (aí volta o jeito antigo)
    m.mover(x, y); m.clicar(); m.botao(1, True); m.rolar(-3); m.remover()

Coordenadas: as da tela inteira, em pixels reais.
"""
from __future__ import annotations

import ctypes as C
import re
import subprocess
import threading

NOME = "NOVA"     # o xinput cria "NOVA pointer", "NOVA XTEST pointer", "NOVA keyboard"...


def _ids() -> dict[str, int]:
    lista = subprocess.run(["xinput", "list", "--short"], capture_output=True, text=True, timeout=5).stdout
    return {n.strip(): int(i) for n, i in re.findall(r"[⎡⎜⎣↳\s]*(.+?)\s+id=(\d+)", lista)}


class MouseDela:
    def __init__(self, mestre: int, teste: int) -> None:
        self.mestre = mestre
        self._trava = threading.Lock()
        self.X = C.CDLL("libX11.so.6")
        self.Xi = C.CDLL("libXi.so.6")
        self.Xt = C.CDLL("libXtst.so.6")
        self.X.XInitThreads()
        self.X.XOpenDisplay.restype = C.c_void_p
        self.X.XDefaultRootWindow.restype = C.c_ulong
        self.Xi.XOpenDevice.restype = C.c_void_p
        self.d = C.c_void_p(self.X.XOpenDisplay(None))
        if not self.d:
            raise OSError("sem tela X")
        self.dev = C.c_void_p(self.Xi.XOpenDevice(self.d, C.c_ulong(teste)))
        if not self.dev:
            raise OSError("não abriu o XTEST do mouse dela")
        self.raiz = C.c_ulong(self.X.XDefaultRootWindow(self.d))

    @classmethod
    def criar(cls) -> "MouseDela | None":
        """Cria (ou reaproveita, se sobrou de antes) o mouse dela."""
        try:
            ids = _ids()
            if f"{NOME} pointer" not in ids:
                subprocess.run(["xinput", "create-master", NOME], check=True, timeout=5)
                ids = _ids()
            return cls(ids[f"{NOME} pointer"], ids[f"{NOME} XTEST pointer"])
        except Exception as e:  # noqa: BLE001 - sem o mouse dela, volta o jeito antigo
            print(f"mouse dela: não deu ({e}); usando o jeito antigo", flush=True)
            return None

    def mover(self, x: float, y: float) -> None:
        eixos = (C.c_int * 2)(int(round(x)), int(round(y)))
        with self._trava:
            self.Xt.XTestFakeDeviceMotionEvent(self.d, self.dev, 0, 0, eixos, 2, C.c_ulong(0))
            self.X.XFlush(self.d)

    def botao(self, b: int, aperta: bool) -> None:
        eixos = (C.c_int * 2)(0, 0)
        with self._trava:
            self.Xt.XTestFakeDeviceButtonEvent(self.d, self.dev, int(b), int(bool(aperta)), eixos, 0, C.c_ulong(0))
            self.X.XFlush(self.d)

    def clicar(self, b: int = 1, duplo: bool = False) -> None:
        import time
        for _ in range(2 if duplo else 1):
            self.botao(b, True); time.sleep(0.03)
            self.botao(b, False); time.sleep(0.06)

    def rolar(self, vezes: int) -> None:
        import time
        b = 4 if vezes > 0 else 5
        for _ in range(abs(vezes)):
            self.clicar(b); time.sleep(0.02)

    def onde(self) -> tuple[int, int]:
        r, ch = C.c_ulong(), C.c_ulong()
        rx, ry, wx, wy = (C.c_double() for _ in range(4))
        bt = (C.c_int * 3)(); mods = (C.c_int * 4)(); grp = (C.c_int * 4)()
        with self._trava:
            self.Xi.XIQueryPointer(self.d, self.mestre, self.raiz, C.byref(r), C.byref(ch), C.byref(rx), C.byref(ry),
                                   C.byref(wx), C.byref(wy), bt, mods, grp)
        return round(rx.value), round(ry.value)

    def remover(self) -> None:
        """Tira o mouse dela do Linux (quando o cursor da NOVA fecha)."""
        try:
            subprocess.run(["xinput", "remove-master", f"{NOME} pointer"], timeout=5)
        except Exception:  # noqa: BLE001
            pass
