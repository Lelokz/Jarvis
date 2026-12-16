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
        # 16/12 (2ª versão): a setinha do Linux do mouse dela fica INVISÍVEL (só a setinha
        # desenhada aparece; antes as duas brigavam e piscavam). O cursor vale por janela,
        # então é posto na janela onde o mouse dela está, a cada movimento e 4x por segundo.
        self.X.XCreateBitmapFromData.restype = C.c_ulong
        self.X.XCreatePixmapCursor.restype = C.c_ulong
        vazio = (C.c_char * 8)()
        bm = self.X.XCreateBitmapFromData(self.d, self.raiz, vazio, 1, 1)
        cor = (C.c_ubyte * 16)()     # um XColor zerado (16 bytes): a cor não importa, a máscara é vazia
        self.invisivel = C.c_ulong(self.X.XCreatePixmapCursor(self.d, C.c_ulong(bm), C.c_ulong(bm), cor, cor, 0, 0))
        self._escondida: set[int] = set()
        self._vigia = threading.Thread(target=self._vigiar, daemon=True)
        self._vigia.start()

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
        self.esconder_setinha_do_linux()

    def _janela_embaixo(self) -> int:
        """A janela mais funda onde o mouse dela está (é a que decide o cursor)."""
        r, ch = C.c_ulong(), C.c_ulong()
        rx, ry, wx, wy = (C.c_double() for _ in range(4))
        bt = (C.c_int * 3)(); mods = (C.c_int * 4)(); grp = (C.c_int * 4)()
        jan = self.raiz.value
        for _ in range(24):
            ch.value = 0
            self.Xi.XIQueryPointer(self.d, self.mestre, C.c_ulong(jan), C.byref(r), C.byref(ch), C.byref(rx), C.byref(ry),
                                   C.byref(wx), C.byref(wy), bt, mods, grp)
            if not ch.value:
                return jan
            jan = ch.value
        return jan

    def esconder_setinha_do_linux(self) -> None:
        try:
            with self._trava:
                jan = self._janela_embaixo()
                if jan not in self._escondida:
                    self.Xi.XIDefineCursor(self.d, self.mestre, C.c_ulong(jan), self.invisivel)
                    self.X.XFlush(self.d)
                    self._escondida.add(jan)
                    if len(self._escondida) > 5000:
                        self._escondida.clear()
        except Exception:  # noqa: BLE001 - nunca derruba o clique
            pass

    def _vigiar(self) -> None:
        """Menu que abre embaixo dela parada também esconde (4x por segundo)."""
        import time
        while True:
            time.sleep(0.25)
            self.esconder_setinha_do_linux()

    def ativar_em(self, x: int, y: int) -> None:
        """Igual ao clique de um mouse normal: a janela clicada vira a ATIVA (e o teclado
        vai pra ela). O Cinnamon só faz isso sozinho pro mouse principal. Menus e popups
        (override-redirect) não são ativados: eles já são da janela que os abriu."""
        try:
            from Xlib import X, display, protocol
            d = display.Display()
            raiz = d.screen().root
            NET_ATIVA = d.intern_atom("_NET_ACTIVE_WINDOW")
            lista = raiz.get_full_property(d.intern_atom("_NET_CLIENT_LIST_STACKING"), X.AnyPropertyType)
            clientes = list(lista.value) if lista else []
            topo = None
            for filho in reversed(raiz.query_tree().children):        # de cima pra baixo
                a = filho.get_attributes()
                if a.map_state != X.IsViewable:
                    continue
                g = filho.get_geometry()
                if g.x <= x < g.x + g.width and g.y <= y < g.y + g.height:
                    topo = (filho, a.override_redirect)
                    break
            if topo is None or topo[1]:
                d.close(); return
            # o cliente (janela do programa) cujo quadro é esse filho da raiz
            alvo = None
            for c in reversed(clientes):
                w = d.create_resource_object("window", c)
                pai = w
                try:
                    while True:
                        q = pai.query_tree()
                        if q.parent.id == raiz.id:
                            break
                        pai = q.parent
                except Exception:  # noqa: BLE001
                    continue
                if pai.id == topo[0].id:
                    alvo = c
                    break
            if alvo is None:
                d.close(); return
            atual = raiz.get_full_property(NET_ATIVA, X.AnyPropertyType)
            if atual and atual.value and atual.value[0] == alvo:
                d.close(); return
            ev = protocol.event.ClientMessage(window=d.create_resource_object("window", alvo), client_type=NET_ATIVA,
                                              data=(32, [2, X.CurrentTime, 0, 0, 0]))
            raiz.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            d.flush()
            import time
            time.sleep(0.12)
            d.close()
        except Exception as e:  # noqa: BLE001
            print(f"mouse dela: não ativou a janela ({e})", flush=True)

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

    def rolar(self, vezes: int, lado: bool = False) -> None:
        """Rodinha: positivo = pra cima (ou pra esquerda, com lado=True)."""
        import time
        b = (6 if vezes > 0 else 7) if lado else (4 if vezes > 0 else 5)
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
