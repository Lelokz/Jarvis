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


class _Bilhete(C.Structure):
    _fields_ = [("n", C.c_uint)]


_TIPO_ERRO = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)
_ERRO = _TIPO_ERRO(lambda _d, _e: 0)


class MouseDela:
    def __init__(self, mestre: int, teste: int, teclado: int, teste_teclado: int) -> None:
        self.mestre, self.teclado = mestre, teclado
        self.alvo = 0                    # a janela onde o teclado DELA escreve
        self.Xf = None
        self._vistas: set[int] = set()          # janelas onde o cursor dela já foi escondido
        self._postos: dict[int, tuple] = {}     # o último cursor que cada programa pôs pro mouse dela
        self.janelas: set[int] = set()   # as que já existiam quando ela escolheu o alvo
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
        self.kdev = C.c_void_p(self.Xi.XOpenDevice(self.d, C.c_ulong(teste_teclado)))
        if not self.kdev:
            raise OSError("não abriu o XTEST do teclado dela")
        self.X.XSetErrorHandler(_ERRO)    # janela que fechou no meio não derruba o processo
        self.raiz = C.c_ulong(self.X.XDefaultRootWindow(self.d))
        # 16/12 (2ª versão): a setinha do Linux do mouse dela fica INVISÍVEL (só a setinha
        # desenhada aparece; antes as duas brigavam e piscavam). O cursor vale por janela,
        # então é posto na janela onde o mouse dela está, a cada movimento e 4x por segundo.
        self.X.XCreateBitmapFromData.restype = C.c_ulong
        self.X.XCreatePixmapCursor.restype = C.c_ulong
        vazio = (C.c_char * 8)()
        bm = self.X.XCreateBitmapFromData(self.d, self.raiz, vazio, 26, 1)
        cor = (C.c_ubyte * 16)()     # um XColor zerado (16 bytes): a cor não importa, a máscara é vazia
        # um por nível de janela: com o MESMO na de fora e na de dentro, o X marca "herdado" e
        # depois ignora o pedido de tirar (dix/window.c, ChangeWindowDeviceCursor)
        self.invisiveis = [C.c_ulong(self.X.XCreatePixmapCursor(self.d, C.c_ulong(bm), C.c_ulong(bm), cor, cor, n, 0))
                           for n in range(26)]       # a ponta diz o nível (pra saber qual está valendo)
        self._meu_olho = self._olho(self.d)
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
            return cls(ids[f"{NOME} pointer"], ids[f"{NOME} XTEST pointer"], ids[f"{NOME} keyboard"],
                       ids[f"{NOME} XTEST keyboard"])
        except Exception as e:  # noqa: BLE001 - sem o mouse dela, volta o jeito antigo
            print(f"mouse dela: não deu ({e}); usando o jeito antigo", flush=True)
            return None

    def mover(self, x: float, y: float) -> None:
        eixos = (C.c_int * 2)(int(round(x)), int(round(y)))
        with self._trava:
            self.Xt.XTestFakeDeviceMotionEvent(self.d, self.dev, 0, 0, eixos, 2, C.c_ulong(0))
            self._conferir(self._meu_olho, self._caminho(self.d))

    def _caminho(self, d) -> list[int]:
        """As janelas debaixo do mouse dela, da de fora até a mais funda (a que decide o cursor)."""
        r, ch = C.c_ulong(), C.c_ulong()
        rx, ry, wx, wy = (C.c_double() for _ in range(4))
        bt = (C.c_int * 3)(); mods = (C.c_int * 4)(); grp = (C.c_int * 4)()
        jan, caminho = self.raiz.value, [self.raiz.value]
        for _ in range(24):
            ch.value = 0
            self.Xi.XIQueryPointer(d, self.mestre, C.c_ulong(jan), C.byref(r), C.byref(ch), C.byref(rx), C.byref(ry),
                                   C.byref(wx), C.byref(wy), bt, mods, grp)
            if not ch.value:
                break
            jan = ch.value
            caminho.append(jan)
        return caminho

    def _esconder(self, d, caminho: list[int]) -> None:
        for nivel, jan in enumerate(caminho):
            self.Xi.XIDefineCursor(d, self.mestre, C.c_ulong(jan), self.invisiveis[min(nivel, 25)])
        self.X.XFlush(d)
        if len(self._vistas) > 5000:
            self._vistas.clear(); self._postos.clear()
        self._vistas.update(caminho)

    def janela_nova(self, janela: int) -> None:
        """Abriu algo (menu, janela): já nasce sem a setinha do Linux pro mouse dela."""
        with self._trava:
            self.Xi.XIDefineCursor(self.d, self.mestre, C.c_ulong(janela), self.invisiveis[1])
            self.X.XFlush(self.d)

    def _olho(self, d=None) -> "tuple":
        """Uma conexão que enxerga o cursor do mouse DELA (o do Léo é outro)."""
        if self.Xf is None:
            Xf, xcb = C.CDLL("libxcb-xfixes.so.0"), C.CDLL("libX11-xcb.so.1")
            self.libc = C.CDLL(None)
            self.libc.free.argtypes = [C.c_void_p]
            xcb.XGetXCBConnection.restype = C.c_void_p
            Xf.xcb_xfixes_get_cursor_image.restype = Xf.xcb_xfixes_query_version.restype = _Bilhete
            Xf.xcb_xfixes_get_cursor_image.argtypes = [C.c_void_p]
            Xf.xcb_xfixes_query_version.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32]
            for f in (Xf.xcb_xfixes_get_cursor_image_reply, Xf.xcb_xfixes_query_version_reply):
                f.restype = C.c_void_p; f.argtypes = [C.c_void_p, _Bilhete, C.c_void_p]
            Xf.xcb_xfixes_get_cursor_image_cursor_image.restype = C.c_void_p
            Xf.xcb_xfixes_get_cursor_image_cursor_image.argtypes = [C.c_void_p]
            self.Xcb, self.Xf = xcb, Xf
        d = d or C.c_void_p(self.X.XOpenDisplay(None))
        con = self.Xcb.XGetXCBConnection(d)
        self.libc.free(self.Xf.xcb_xfixes_query_version_reply(con, self.Xf.xcb_xfixes_query_version(con, 4, 0), None))
        self.Xi.XISetClientPointer(d, C.c_ulong(0), self.mestre)
        self.X.XSync(d, 0)
        return d, con

    def _olhar_e_esconder(self, olho, caminho: list[int], tirar: bool) -> "tuple[int, int, int, int, bytes] | None":
        """O cursor que estaria aparecendo: (largura, altura, ponta x, ponta y, pontos). Vai tudo
        numa remessa só (tira, pergunta, esconde): o Linux só desenha quando acaba de atender."""
        d, con = olho
        if tirar:
            for jan in reversed(caminho):
                self.Xi.XIUndefineCursor(d, self.mestre, C.c_ulong(jan))
        bilhete = self.Xf.xcb_xfixes_get_cursor_image(con)
        self._esconder(d, caminho)
        r = self.Xf.xcb_xfixes_get_cursor_image_reply(con, bilhete, None)
        if not r:
            return None
        try:
            w, h, hx, hy = (C.c_uint16 * 4).from_address(r + 12)
            return w, h, hx, hy, C.string_at(self.Xf.xcb_xfixes_get_cursor_image_cursor_image(r), w * h * 4)
        finally:
            self.libc.free(r)

    def cursores_daqui(self) -> list:
        """Os cursores que o programa quer mostrar onde ela está (o do navegador e o dos outros)."""
        with self._trava:
            caminho = self._caminho(self.d)
            self._conferir(self._meu_olho, caminho)
            natural = self._olhar_e_esconder(self._meu_olho, caminho, True)
        return [c for c in (natural, self._postos.get(caminho[-1])) if c and c[1] > 1]

    def _conferir(self, olho, caminho: list[int]) -> None:
        """Esconde e, antes, guarda o que o programa tinha posto só pro mouse dela (editor,
        pastas... fazem assim; o navegador não). Sempre com a _trava."""
        ja_vista = caminho[-1] in self._vistas
        c = self._olhar_e_esconder(olho, caminho, False)
        if not c or not ja_vista:
            return
        if c[1] > 1:
            self._postos[caminho[-1]] = c
        elif c[2] < min(len(caminho) - 1, 25):
            self._postos.pop(caminho[-1], None)          # o programa tirou o dele: volta a ser seta

    def _vigiar(self) -> None:
        """16/12/2026 (a setinha dupla piscando, provada na imagem crua da tela): cada programa
        põe o cursor DELE pro mouse dela quando ela entra ou passa por um texto/link. O Linux
        avisa toda troca de cursor; no mesmo instante ela fica invisível de novo."""
        olho = self._olho()
        d = olho[0]
        Xfl = C.CDLL("libXfixes.so.3")
        b, e = C.c_int(), C.c_int()
        Xfl.XFixesQueryExtension(d, C.byref(b), C.byref(e))
        Xfl.XFixesSelectCursorInput(d, self.raiz, C.c_ulong(1))
        ev = (C.c_long * 24)()
        while True:
            with self._trava:
                self._conferir(olho, self._caminho(d))
            self.X.XNextEvent(d, ev)                 # dorme até algum cursor mudar
            while self.X.XPending(d):
                self.X.XNextEvent(d, ev)

    # ---- onde ela está clicando ------------------------------------------------------

    def embaixo(self, x: int, y: int) -> "tuple[str, int]":
        """O que tem no ponto, na visão de quem clica (a setinha transparente não conta):
        ("janela", id) conteúdo de um programa; ("popup", id) menu ou lista aberta;
        ("sistema", 0) painel, menu do Cinnamon, barra de título, área vazia."""
        from Xlib import X, display
        d = display.Display()
        try:
            raiz = d.screen().root
            r, ch = C.c_ulong(), C.c_ulong()
            rx, ry, wx, wy = (C.c_double() for _ in range(4))
            bt = (C.c_int * 3)(); mods = (C.c_int * 4)(); grp = (C.c_int * 4)()
            with self._trava:
                self.Xi.XIQueryPointer(self.d, self.mestre, self.raiz, C.byref(r), C.byref(ch), C.byref(rx), C.byref(ry),
                                       C.byref(wx), C.byref(wy), bt, mods, grp)
            topo = ch.value
            if not topo:
                return "sistema", 0
            lista = raiz.get_full_property(d.intern_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            for c in (lista.value if lista else []):
                try:
                    w = d.create_resource_object("window", c)
                    pai = w
                    while pai.id != topo:
                        pai = pai.query_tree().parent
                        if not pai or pai.id == raiz.id:
                            break
                    if not pai or pai.id != topo:
                        continue
                    g = w.get_geometry(); o = raiz.translate_coords(w, 0, 0)
                    ox, oy = o.x, o.y
                    dentro = ox <= x < ox + g.width and oy <= y < oy + g.height
                    return ("janela", c) if dentro else ("sistema", 0)
                except Exception:  # noqa: BLE001 - fechou no meio
                    continue
            w = d.create_resource_object("window", topo)
            classe = " ".join(w.get_wm_class() or ()).lower()
            if w.get_attributes().override_redirect and "cinnamon" not in classe and "screensaver" not in classe and "muffin" not in classe and classe:
                return "popup", topo
            return "sistema", 0
        finally:
            d.close()

    def _janelas(self) -> "tuple[int, set[int]]":
        """(a janela ativa dele, todas as abertas)"""
        from Xlib import X, display
        d = display.Display()
        try:
            raiz = d.screen().root
            a = raiz.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
            l = raiz.get_full_property(d.intern_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            return (int(a.value[0]) if a and a.value else 0), set(l.value if l else [])
        finally:
            d.close()

    def sistema_pedindo(self) -> bool:
        """O próprio Cinnamon está com o teclado (menu, Alt+F2, pedido de senha do sistema) ou
        a tela está bloqueada: só o teclado principal chega lá. Sem isto, a senha que ela digita
        numa janela do sistema cairia no último programa em que ela clicou."""
        from Xlib import X, display
        d = display.Display()
        try:
            raiz = d.screen().root
            l = raiz.get_full_property(d.intern_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            clientes = set(l.value if l else [])
            for w in raiz.query_tree().children:
                try:
                    if "screensaver" in " ".join(w.get_wm_class() or ()).lower() and w.get_attributes().map_state == X.IsViewable \
                            and w.get_geometry().width > 200:
                        return True
                except Exception:  # noqa: BLE001 - fechou no meio
                    continue
            # menu do painel, Alt+F2, pedido de senha: o Cinnamon segura o teclado sem mudar o
            # foco, então só ele sabe dizer (modalCount > 0)
            r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.Cinnamon", "--object-path", "/org/Cinnamon",
                                "--method", "org.Cinnamon.Eval", "Main.modalCount"], capture_output=True, text=True, timeout=2)
            m = re.search(r"true, '(\d+)'", r.stdout)
            if m:
                return int(m.group(1)) > 0
            foco = d.get_input_focus().focus
            if isinstance(foco, int):
                return False
            w = foco
            while w and w.id != raiz.id:
                if w.id in clientes:
                    return False
                w = w.query_tree().parent
            return foco.id != raiz.id and foco.get_geometry().width > 200    # a "sem foco" do Cinnamon tem 1 ponto
        except Exception:  # noqa: BLE001
            return False
        finally:
            d.close()

    def mirar(self, janela: int) -> None:
        """O teclado DELA passa a escrever nesta janela. O dele continua onde estava."""
        self.alvo, self.janelas = janela, self._janelas()[1]
        with self._trava:
            self.Xi.XISetFocus(self.d, self.teclado, C.c_ulong(janela), C.c_ulong(0))
            self.X.XSync(self.d, 0)

    def trazer(self, janela: int) -> None:
        """Traz a janela pra frente sem tirar o teclado dele de onde está."""
        from Xlib import X, display, protocol
        d = display.Display()
        try:
            w = d.create_resource_object("window", janela)
            d.screen().root.send_event(
                protocol.event.ClientMessage(window=w, client_type=d.intern_atom("_NET_RESTACK_WINDOW"),
                                             data=(32, [2, 0, X.Above, 0, 0])),
                event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            d.sync()
        finally:
            d.close()

    def alvo_do_teclado(self) -> bool:
        """Antes de digitar: se abriu uma janela NOVA depois do clique dela (programa, aba de
        salvar...), é nela que se escreve. Se foi ele que trocou de janela, ela fica na dela.
        False = não tem onde escrever com o teclado dela."""
        if self.sistema_pedindo():
            return False
        ativa, abertas = self._janelas()
        if ativa and (ativa not in self.janelas or self.alvo not in abertas):
            self.mirar(ativa)
        return self.alvo in abertas

    def apertar_tecla(self, kc: int, baixo: bool) -> None:
        with self._trava:
            self.Xt.XTestFakeDeviceKeyEvent(self.d, self.kdev, int(kc), int(bool(baixo)), None, 0, C.c_ulong(0))
            self.X.XSync(self.d, 0)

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
