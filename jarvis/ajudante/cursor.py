"""O cursor da NOVA (Modo Ajudante, 12/11/2026): uma janela transparente por
cima de tudo, que não pega clique, onde a setinha dela anda e clica.

    python -m jarvis.ajudante.cursor          (sobe sozinho quando a NOVA precisa)

O desenho e o movimento são os aprovados em vídeo pelo Léo:
- a setinha tem o MESMO formato do cursor do Linux dele (o tema do sistema,
  hoje o Bibata Modern), pintada no degradê da cor da persona, com borda
  branca, sombra macia e brilho; sem bolinha nenhuma;
- anda como gente: curva leve, acelera e freia (minimum-jerk), longe demora
  mais (Fitts), 15% mais rápido que a primeira versão;
- em todo clique, a onda de gota d'água (3 anéis que crescem e somem) e uma
  apertadinha.

O canal é um socket unix (uma linha JSON por pedido, uma por resposta):
    {"ir": [x, y]}                         anda até lá (responde quando chega)
    {"apontar": [x, y]}                    anda e faz a onda SEM clicar ("me mostra")
    {"clicar": [x, y], "botao": 1, "duplo": false}
    {"arrastar": [x1, y1, x2, y2]}         segura em (x1,y1), leva até (x2,y2) e solta
    {"digitar": "texto"}  {"tecla": "ctrl+s"}  {"rolar": 3}
    {"cor": "#ff6fb5"}  {"esconder": true}  {"ping": true}
Coordenadas: as da tela inteira, em pixels reais.

16/12/2026: a setinha dela anda sozinha; o ponteiro principal só é usado no instante
do clique e INVISÍVEL (o cursor dele some, clica onde ela está e volta) — assim todo
programa trata como um clique normal. No arrasto o ponteiro escondido segue a setinha.
(O 2º mouse de verdade, mouse_dela.py, ficou desligado: o Chromium ignora o clique dele.)
"""
from __future__ import annotations

import json
import math
import os
import socket
import struct
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from jarvis import canal
from jarvis.ajudante import teclado

SOCKET = canal.pasta() / "jarvis-cursor.sock"
MOUSE_DELA_LIGADO = False   # 16/12 19h20: o teclado DELE parou no VS Code e no Brave com o 2º teclado criado; desligado até achar a causa. JARVIS_MOUSE_DELA=1 liga
COR_PADRAO = "#4da3ff"


# ---------------------------------------------------------------------------
# A setinha: o cursor do tema do sistema, repintado na cor dela
# ---------------------------------------------------------------------------

def _tema_do_cursor() -> str:
    for chave in ("org.cinnamon.desktop.interface", "org.gnome.desktop.interface"):
        try:
            import subprocess
            r = subprocess.run(["gsettings", "get", chave, "cursor-theme"], capture_output=True, text=True, timeout=3)
            nome = r.stdout.strip().strip("'")
            if nome:
                return nome
        except Exception:
            pass
    return "Bibata-Modern-Classic"


def tamanho_do_cursor() -> int:
    """O tamanho do cursor do Léo (13/11: o dela tava quase o dobro do dele)."""
    try:
        import subprocess
        r = subprocess.run(["gsettings", "get", "org.cinnamon.desktop.interface", "cursor-size"],
                           capture_output=True, text=True, timeout=3)
        return max(16, int(r.stdout.split()[-1]))
    except Exception:
        try:
            return max(16, int(os.environ.get("XCURSOR_SIZE", "24")))
        except ValueError:
            return 24


def _ler_xcursor(caminho: Path, alvo: int) -> tuple[QImage, int, int] | None:
    """A imagem de um arquivo Xcursor no tamanho do cursor do sistema (`alvo`), com a ponta."""
    try:
        b = caminho.read_bytes()
        n = struct.unpack_from("<I", b, 12)[0]
        melhor = None
        for i in range(n):
            tipo, tam, pos = struct.unpack_from("<III", b, 16 + i * 12)
            if tipo == 0xfffd0002:
                _hl, _t, _s, _v, w, h, xh, yh, _d = struct.unpack_from("<IIIIIIIII", b, pos)
                if not melhor or abs(tam - alvo) < melhor[0]:
                    melhor = (abs(tam - alvo), pos, w, h, xh, yh)
        _dif, pos, w, h, xh, yh = melhor
        img = QImage(b[pos + 36: pos + 36 + w * h * 4], w, h, QImage.Format_ARGB32).copy()
        return img, xh, yh
    except Exception:
        return None


def _seta_padrao() -> tuple[QImage, int, int]:
    """Sem tema legível: uma setinha arredondada desenhada aqui (preta com borda branca)."""
    from PySide6.QtGui import QPainterPath
    img = QImage(96, 96, QImage.Format_ARGB32); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    c = QPainterPath(); c.moveTo(20, 8); c.lineTo(20, 74); c.quadTo(21, 80, 27, 76); c.lineTo(42, 62)
    c.quadTo(46, 58, 52, 58); c.lineTo(72, 58); c.quadTo(80, 57, 74, 50); c.lineTo(28, 6); c.quadTo(20, 0, 20, 8)
    p.setPen(QPen(Qt.white, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.black); p.drawPath(c); p.end()
    return img, 20, 7


# A Capri (14/12/2026): rosa-avermelhada com contorno VERDE (e glitch verde, na pintura).
CAPRI = "capri"
CAPRI_ROSA, CAPRI_VERDE = "#ff1f55", "#00f866"


FORMAS = {"seta": ("left_ptr",), "mao": ("hand2", "pointer", "hand1"), "texto": ("xterm", "text")}


def seta_colorida(cor: str, forma: str = "seta") -> "tuple[QPixmap, float, float]":
    """A setinha na cor da persona: o preto vira degradê, o branco (borda) fica.
    `cor == "capri"`: degradê rosa-avermelhado e a borda vira verde."""
    tema = _tema_do_cursor()
    alvo = tamanho_do_cursor()
    achado = None
    for base in (Path.home() / ".icons", Path.home() / ".local/share/icons", Path("/usr/share/icons")):
        for nome in FORMAS[forma]:
            arq = base / tema / "cursors" / nome
            if not achado and arq.exists():
                achado = _ler_xcursor(arq.resolve(), alvo)
        if achado:
            break
    if not achado and forma != "seta":
        return seta_colorida(cor)            # o tema não tem essa forma: fica a seta
    if not achado:
        img, xh, yh = _seta_padrao()     # 96 px: encolhe pro tamanho do sistema
        k = alvo / 96
        achado = (img.scaled(alvo, alvo, Qt.IgnoreAspectRatio, Qt.SmoothTransformation), round(xh * k), round(yh * k))
    img, xh, yh = achado
    img = img.convertToFormat(QImage.Format_ARGB32)
    capri = cor == CAPRI
    c = QColor(CAPRI_ROSA if capri else cor)
    topo = [c.redF() + (1 - c.redF()) * 0.7, c.greenF() + (1 - c.greenF()) * 0.7, c.blueF() + (1 - c.blueF()) * 0.7]
    meio = [c.redF(), c.greenF(), c.blueF()]
    fundo = [v * 0.72 for v in meio]
    if capri:
        topo, meio, fundo = [1.0, 0.353, 0.525], [1.0, 0.122, 0.333], [0.85, 0.059, 0.267]
    borda = [0.0, 0.973, 0.4] if capri else [1.0, 1.0, 1.0]
    w, h = img.width(), img.height()
    for y in range(h):
        for x in range(w):
            px = img.pixelColor(x, y)
            if px.alpha() == 0:
                continue
            t = min(1.0, max(0.0, (x * 0.35 + y) / (w * 0.35 + h) * 1.25))
            a, b, k = (topo, meio, t / 0.45) if t < 0.45 else (meio, fundo, (t - 0.45) / 0.55)
            g = [a[i] + (b[i] - a[i]) * k for i in range(3)]
            claro = (px.redF() + px.greenF() + px.blueF()) / 3
            img.setPixelColor(x, y, QColor.fromRgbF(*(g[i] + (borda[i] - g[i]) * claro for i in range(3)), px.alphaF()))
    return QPixmap.fromImage(img), float(xh), float(yh)


def reconhecer(cursor: "tuple[int, int, int, int, bytes]") -> str:
    """De que forma é este cursor (largura, altura, ponta, pontos)? Compara com os do tema dele."""
    w, h, _hx, _hy, pontos = cursor
    if not _MODELOS:
        tema, alvo = _tema_do_cursor(), tamanho_do_cursor()
        for forma, nomes in FORMAS.items():
            for base in (Path.home() / ".icons", Path.home() / ".local/share/icons", Path("/usr/share/icons")):
                arq = next((base / tema / "cursors" / n for n in nomes if (base / tema / "cursors" / n).exists()), None)
                achado = _ler_xcursor(arq.resolve(), alvo) if arq else None
                if achado:
                    _MODELOS[forma] = achado[0]
                    break
    melhor, forma = 30.0, "seta"             # diferença média por ponto, de 0 a 255
    for nome, img in _MODELOS.items():
        m = img if (img.width(), img.height()) == (w, h) else img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        b = bytes(m.constBits())
        dif = sum(abs(x - y) for x, y in zip(b, pontos)) / max(1, len(pontos))
        if dif < melhor:
            melhor, forma = dif, nome
    return forma


_MODELOS: dict = {}


# ---------------------------------------------------------------------------
# As mãos de verdade (XTest)
# ---------------------------------------------------------------------------

class Maos:
    APELIDOS = {"ctrl": "Control_L", "control": "Control_L", "shift": "Shift_L", "alt": "Alt_L", "super": "Super_L",
                "enter": "Return", "esc": "Escape", "tab": "Tab", "backspace": "BackSpace", "delete": "Delete",
                "space": "space", "espaco": "space", "cima": "Up", "baixo": "Down", "esquerda": "Left",
                "direita": "Right", "home": "Home", "end": "End", "pageup": "Prior", "pagedown": "Next"}

    def __init__(self) -> None:
        from Xlib import X, XK, display
        from Xlib.ext import xtest
        self.X, self.XK, self.xtest = X, XK, xtest
        self.teclado_dela = None         # 16/12: função (tecla, baixo) do teclado só dela
        self.d = display.Display()
        try:     # sem a apresentação da XFixes, o esconder o cursor trava a conexão (16/12)
            self.d.xfixes_query_version()
        except Exception:  # noqa: BLE001
            pass

    def _kc(self, nome: str) -> int:
        nome = self.APELIDOS.get(nome.lower(), nome)
        s = self.XK.string_to_keysym(nome) or self.XK.string_to_keysym(nome.capitalize())
        if not s and len(nome) == 1:
            s = ord(nome)
        if not s:
            raise ValueError(f"tecla desconhecida: {nome}")
        return self.d.keysym_to_keycode(s)

    def _aperta(self, kc: int, baixo: bool) -> None:
        if self.teclado_dela is not None:
            return self.teclado_dela(kc, baixo)
        self.xtest.fake_input(self.d, self.X.KeyPress if baixo else self.X.KeyRelease, kc)
        self.d.sync()

    def tecla(self, combo: str) -> None:
        cods = [self._kc(p) for p in combo.replace(" ", "").split("+") if p]
        for kc in cods:
            self._aperta(kc, True)
        time.sleep(0.03)
        for kc in reversed(cods):
            self._aperta(kc, False)

    def _toque(self, kc: int, mods: int) -> None:
        """Uma tecla, com Shift e/ou AltGr se a letra precisar."""
        seguras = [k for bit, k in ((teclado.SHIFT, self._shift), (teclado.ALTGR, self._altgr)) if mods & bit]
        for k in seguras:
            self._aperta(k, True)
        try:
            self._aperta(kc, True); time.sleep(0.004); self._aperta(kc, False)
        finally:
            for k in reversed(seguras):
                self._aperta(k, False)

    def _emprestar_tecla(self, ch: str) -> None:
        """Último recurso (senha com um símbolo que o teclado não tem): troca o mapa por um
        instante. Trava o Cinnamon ~1 s por letra (medido 16/12), por isso não é o normal."""
        sym = teclado.Receitas._sym(ch)
        minimo = self.d.display.info.min_keycode
        mapa = self.d.get_keyboard_mapping(minimo, self.d.display.info.max_keycode - minimo + 1)
        vazio = next(minimo + i for i in range(len(mapa) - 1, -1, -1) if not any(mapa[i]))
        self.d.change_keyboard_mapping(vazio, [(sym,) * len(mapa[0])]); self.d.sync(); time.sleep(0.02)
        self._aperta(vazio, True); self._aperta(vazio, False); time.sleep(0.02)
        self.d.change_keyboard_mapping(vazio, [(0,) * len(mapa[0])]); self.d.sync()

    def digitar(self, texto: str, colar=None) -> None:
        """Letra por letra, no ritmo de gente, sem nunca trocar o mapa do teclado. O que não
        tem tecla (emoji, º, travessão) vai por `colar(trecho)`."""
        rec = teclado.Receitas(); rec.atualizar(proprio=self.teclado_dela is not None)
        self._shift, self._altgr = self._kc("shift"), self.d.keysym_to_keycode(0xfe03) or 108
        for trecho, teclas in teclado.pedacos(texto, rec):
            if teclas is None:
                if colar is not None:
                    colar(trecho)
                else:
                    for ch in trecho:
                        self._emprestar_tecla(ch)
            else:
                for n, (kc, mods) in enumerate(teclas):
                    if n:
                        time.sleep(0.012)
                    self._toque(kc, mods)
            time.sleep(teclado.ritmo(trecho[-1], len(texto)))

    # ---- o clique EMPRESTADO ----------------------------------------------------------
    # O normal é o mouse só dela (mouse_dela.py). Este aqui fica pro que só obedece o ponteiro
    # principal (painel, menu do Cinnamon, barra de título): o cursor dele some, o ponteiro vai
    # até a setinha dela, clica e volta pro lugar, e o cursor reaparece.
    def esconder(self, sim: bool) -> None:
        try:
            raiz = self.d.screen().root
            (raiz.xfixes_hide_cursor if sim else raiz.xfixes_show_cursor)()
            self.d.sync()
        except Exception:  # noqa: BLE001 - sem XFixes: só não esconde
            pass

    def _ir(self, x: float, y: float) -> None:
        self.xtest.fake_input(self.d, self.X.MotionNotify, x=int(round(x)), y=int(round(y))); self.d.sync()

    def emprestado(self, x: int, y: int, fazer) -> None:
        """Esconde o cursor dele, põe o ponteiro em (x, y), faz, devolve e mostra."""
        antes = self.onde()
        self.esconder(True)
        try:
            self._ir(x, y); time.sleep(0.03)
            fazer()
            time.sleep(0.04)
        finally:
            self._ir(*antes)
            self.esconder(False)

    def apertar(self, botao: int, baixo: bool) -> None:
        self.xtest.fake_input(self.d, self.X.ButtonPress if baixo else self.X.ButtonRelease, botao); self.d.sync()

    def clique_invisivel(self, x: int, y: int, botao: int = 1, duplo: bool = False) -> None:
        def fazer():
            for _ in range(2 if duplo else 1):
                self.apertar(botao, True); self.apertar(botao, False); time.sleep(0.05)
        self.emprestado(x, y, fazer)

    def rolar_em(self, x: int, y: int, vezes: int, lado: bool = False) -> None:
        b = (6 if vezes > 0 else 7) if lado else (4 if vezes > 0 else 5)
        def fazer():
            for _ in range(abs(vezes)):
                self.apertar(b, True); self.apertar(b, False); time.sleep(0.03)
        self.emprestado(x, y, fazer)

    def onde(self) -> tuple[int, int]:
        p = self.d.screen().root.query_pointer()
        return p.root_x, p.root_y

    def clicar(self, x: int, y: int, botao: int = 1, duplo: bool = False, voltar: bool = True) -> None:
        antes = self.onde()
        self.xtest.fake_input(self.d, self.X.MotionNotify, x=int(x), y=int(y)); self.d.sync()
        time.sleep(0.03)
        for _ in range(2 if duplo else 1):
            self.xtest.fake_input(self.d, self.X.ButtonPress, botao); self.d.sync()
            self.xtest.fake_input(self.d, self.X.ButtonRelease, botao); self.d.sync()
            time.sleep(0.05)
        if voltar:
            time.sleep(0.03)
            self.xtest.fake_input(self.d, self.X.MotionNotify, x=antes[0], y=antes[1]); self.d.sync()

    def arrastar(self, x1: int, y1: int, x2: int, y2: int) -> None:
        """Segura o botão em (x1,y1), anda aos poucos até (x2,y2) e solta (16/12: mover ícone, janela...)."""
        antes = self.onde()
        mover = lambda x, y: (self.xtest.fake_input(self.d, self.X.MotionNotify, x=int(x), y=int(y)), self.d.sync())
        mover(x1, y1); time.sleep(0.08)
        self.xtest.fake_input(self.d, self.X.ButtonPress, 1); self.d.sync(); time.sleep(0.15)
        passos = 25
        for i in range(1, passos + 1):
            u = i / passos
            mover(x1 + (x2 - x1) * u, y1 + (y2 - y1) * u); time.sleep(0.02)
        time.sleep(0.15)
        self.xtest.fake_input(self.d, self.X.ButtonRelease, 1); self.d.sync(); time.sleep(0.05)
        mover(*antes)

    def rolar(self, vezes: int) -> None:
        b = 4 if vezes > 0 else 5
        for _ in range(abs(vezes)):
            self.xtest.fake_input(self.d, self.X.ButtonPress, b); self.d.sync()
            self.xtest.fake_input(self.d, self.X.ButtonRelease, b); self.d.sync()
            time.sleep(0.03)


# ---------------------------------------------------------------------------
# A janela transparente
# ---------------------------------------------------------------------------

def _suave(u: float) -> float:
    return u * u * u * (u * (6 * u - 15) + 10)


class SempreNaFrente(threading.Thread):
    """16/12/2026 ("não aguento mais ver o mouse da Capri por baixo das coisas"): o Linux
    avisa na hora que uma janela ou menu abre, e a setinha volta pra frente de tudo no mesmo
    instante. Antes ela só conferia de 1/4 em 1/4 de segundo, e menu curto ficava por cima."""

    def __init__(self, janela: int, visivel) -> None:
        super().__init__(daemon=True)
        self.janela, self.visivel = janela, visivel
        self.ao_abrir = None             # o mouse dela também quer saber de janela nova

    def run(self) -> None:
        while True:
            try:
                self._vigiar()
            except Exception as e:  # noqa: BLE001 - perdeu a conexão: tenta de novo
                print(f"sempre na frente: {e}", flush=True)
                time.sleep(2)

    def _vigiar(self) -> None:
        from Xlib import X, display
        d = display.Display()
        raiz = d.screen().root
        raiz.change_attributes(event_mask=X.SubstructureNotifyMask)
        minha = d.create_resource_object("window", self.janela)
        recentes: list[float] = []
        while True:
            mexeu, novas = False, []
            for _ in range(max(1, d.pending_events())):
                ev = d.next_event()
                w = getattr(ev, "window", None)
                if ev.type in (X.MapNotify, X.ConfigureNotify, X.CirculateNotify) and w is not None and w.id != self.janela:
                    mexeu = True
                    if ev.type == X.MapNotify:
                        novas.append(w.id)
            if not mexeu or not self.visivel():
                continue
            if raiz.query_tree().children[-1].id != self.janela:
                minha.configure(stack_mode=X.Above); d.flush()
                agora = time.monotonic()
                recentes = [t for t in recentes if agora - t < 1] + [agora]
                if len(recentes) > 40:       # outra janela também insiste em ficar na frente: não briga
                    time.sleep(0.25)
            if self.ao_abrir is not None:
                for n in novas:
                    self.ao_abrir(n)


class Tela(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.X11BypassWindowManagerHint
                         | Qt.WindowTransparentForInput | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.BlankCursor)   # no instante em que aparece ela cobre o mouse: nada de seta dupla
        area = QRectF()
        for s in QGuiApplication.screens():
            area = area.united(QRectF(s.geometry()))
        self.setGeometry(area.toRect())
        self.origem = area.topLeft()
        self.cor(COR_PADRAO)
        self.pos = QPointF(area.center())
        self.anim = None                 # (ini, dur, de, para, controle, evento)
        self.ao_mover = None             # 16/12: o ponteiro (escondido, no arrasto) anda junto com a setinha
        self.ergueu = 0.0                # 16/12: última vez que voltou pra frente de tudo
        self.ondas: list[tuple[float, QPointF]] = []
        self.aperto_ate = 0.0
        self.parado_desde = time.monotonic()
        self.relogio = QTimer(self)
        self.relogio.setInterval(16)
        self.relogio.timeout.connect(self._passo)
        self.sujo = QRect()              # o que foi desenhado no quadro anterior (pra apagar)

    def cor(self, hexa: str) -> None:
        self.capri = hexa == CAPRI
        self.hexa = CAPRI_ROSA if self.capri else hexa
        self.brilho = QColor(self.hexa)
        # cada forma (seta, mãozinha, texto) com a sombra e o brilho já prontos (antes eram
        # refeitos a cada quadro)
        self.formas = {}
        for forma in FORMAS:
            img, hx, hy = seta_colorida(hexa, forma)
            sombras = []
            for cor_s in (QColor(0, 0, 0), QColor(self.hexa)):
                sombra = QPixmap(img.size()); sombra.fill(Qt.transparent)
                q = QPainter(sombra); q.drawPixmap(0, 0, img); q.setCompositionMode(QPainter.CompositionMode_SourceIn)
                q.fillRect(sombra.rect(), cor_s); q.end()
                sombras.append(sombra)
            self.formas[forma] = (img, hx, hy, sombras)
        self.forma("seta")

    def forma(self, qual: str) -> None:
        """16/12: igual a um mouse normal, vira mãozinha em link e "I" em texto."""
        self.seta, self.hx, self.hy, self.sombras = self.formas.get(qual) or self.formas["seta"]
        self.parado_desde = time.monotonic()
        self.update()

    def ir(self, x: float, y: float, evento: threading.Event) -> None:
        para = QPointF(x, y) - self.origem
        de = QPointF(self.pos)
        dist = math.hypot(para.x() - de.x(), para.y() - de.y())
        dur = (18 + dist / 38) / 1.15 / 30          # o tempo do vídeo aprovado
        controle = QPointF((de.x() + para.x()) / 2 + (para.y() - de.y()) * 0.18,
                           (de.y() + para.y()) / 2 - (para.x() - de.x()) * 0.12)
        self.anim = (time.monotonic(), max(0.12, dur), de, para, controle, evento)
        if dist > 3:
            self.forma("seta")
        self._acordar()

    def onda(self, x: float, y: float) -> None:
        self.ondas.append((time.monotonic(), QPointF(x, y) - self.origem))
        self.aperto_ate = time.monotonic() + 0.33
        self._acordar()

    def esconder(self) -> None:
        self.hide(); self.relogio.stop()

    def _acordar(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_(); self.ergueu = time.monotonic()
        self.parado_desde = time.monotonic()
        if not self.relogio.isActive():
            self.relogio.start()

    def _passo(self) -> None:
        agora = time.monotonic()
        # 16/12/2026: menu do botão direito (e outras janelinhas) nasce por cima dela; a
        # setinha volta pra frente de tudo umas 4x por segundo enquanto aparece.
        if agora - self.ergueu > 0.25:
            self.ergueu = agora
            self.raise_()
        if self.anim:
            ini, dur, de, para, ctl, evento = self.anim
            u = min(1.0, (agora - ini) / dur)
            s = _suave(u); w = 1 - s
            self.pos = QPointF(w * w * de.x() + 2 * w * s * ctl.x() + s * s * para.x(),
                               w * w * de.y() + 2 * w * s * ctl.y() + s * s * para.y())
            if self.ao_mover is not None:
                try:
                    self.ao_mover(self.pos.x() + self.origem.x(), self.pos.y() + self.origem.y())
                except Exception:  # noqa: BLE001
                    pass
            if u >= 1:
                self.anim = None
                evento.set()
            self.parado_desde = agora
        self.ondas = [o for o in self.ondas if agora - o[0] < 1.4]
        if self.ondas or agora < self.aperto_ate:
            self.parado_desde = agora
        # 13/11 (as travadinhas no PC dele): a janela é a tela inteira, e redesenhar tudo
        # 60x por segundo pesava. Agora só o cantinho do cursor e das ondas, e nada parada.
        mexendo = agora - self.parado_desde < 0.1
        if mexendo:
            agora_r = self._area()
            self.update(agora_r.united(self.sujo))
            self.sujo = agora_r
            self.relogio.setInterval(16)
        else:
            self.relogio.setInterval(250)
            if getattr(self, "capri", False):
                agora_r = self._area()
                self.update(agora_r.united(self.sujo))
                self.sujo = agora_r
        # Parada há 20 s: some (e o relógio para; nada gasta à toa).
        if agora - self.parado_desde > 20:
            self.esconder()

    def _area(self) -> QRect:
        """Onde há desenho agora: a seta (com folga pro brilho) e as ondas."""
        m = max(self.seta.width(), self.seta.height()) * 2
        r = QRectF(self.pos.x() - m, self.pos.y() - m, 2 * m, 2 * m)
        for _t0, ponto in self.ondas:
            r = r.united(QRectF(ponto.x() - 72, ponto.y() - 72, 144, 144))
        return r.toAlignedRect()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        agora = time.monotonic()
        c = QColor(self.hexa)
        for t0, ponto in self.ondas:
            f = (agora - t0) * 30
            if f < 6:
                cc = QColor(c); cc.setAlphaF(0.45 * (1 - f / 6)); p.setPen(Qt.NoPen); p.setBrush(cc)
                p.drawEllipse(ponto, 5 + f * 1.2, 5 + f * 1.2)
            for k in range(3):
                t = (f - k * 5) / 26
                if t <= 0 or t > 1:
                    continue
                r = 6 + 58 * (1 - (1 - t) ** 2.2)
                cc = QColor(c); cc.setAlphaF((1 - t) * (0.95 if k == 0 else 0.6))
                p.setPen(QPen(cc, 3.2 * (1 - t) + 0.4)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(ponto, r, r * 0.92)
        aperto = 1.0
        resta = self.aperto_ate - agora
        if resta > 0:
            d = (0.33 - resta) * 30
            aperto = 1 - 0.14 * math.sin(math.pi * min(1, max(0, d / 10)))
        k = aperto                       # a seta já vem no tamanho do cursor dele
        p.translate(self.pos)
        p.scale(k, k)
        p.translate(-self.hx, -self.hy)
        # brilho e sombra: a mesma seta, maior e transparente, por baixo
        for dx, dy, cor, alfa, cresce in ((0, self.seta.height() / 16, QColor(0, 0, 0), 0.30, 1.06), (0, 0, c, 0.35, 1.12)):
            p.save(); p.setOpacity(alfa)
            p.translate(self.seta.width() / 2 + dx, self.seta.height() / 2 + dy); p.scale(cresce, cresce)
            p.translate(-self.seta.width() / 2, -self.seta.height() / 2)
            p.drawPixmap(0, 0, self.sombras[0 if cor == QColor(0, 0, 0) else 1]); p.restore()
        if self.capri:
            self._glitch(p)
        p.drawPixmap(0, 0, self.seta)
        if self.capri:
            self._faiscas(p)
        p.end()

    # O glitch da Capri: de vez em quando a seta treme em fantasmas roxo e verde, e
    # pixelzinhos verdes e rosa piscam em volta (o mesmo do vídeo aprovado).
    @staticmethod
    def _hash(n: float) -> float:
        v = math.sin(n * 127.1 + 311.7) * 43758.5453
        return v - math.floor(v)

    def _glitch(self, p: QPainter) -> None:
        q = math.floor(time.monotonic() * 12)
        if self._hash(q) <= 0.7:
            return
        for dx, dy, cor, alfa in ((3, 0, QColor(155, 44, 255), 0.7), (-3, 1, QColor(0, 248, 102), 0.6)):
            fantasma = QPixmap(self.seta.size()); fantasma.fill(Qt.transparent)
            f = QPainter(fantasma); f.drawPixmap(0, 0, self.seta)
            f.setCompositionMode(QPainter.CompositionMode_SourceIn); f.fillRect(fantasma.rect(), cor); f.end()
            p.save(); p.setOpacity(alfa); p.drawPixmap(dx, dy, fantasma); p.restore()

    def _faiscas(self, p: QPainter) -> None:
        w = math.floor(time.monotonic() * 15)
        lado = self.seta.width()
        for i in range(4):
            if self._hash(i + w) > 0.5:
                p.fillRect(QRectF(lado * (0.15 + self._hash(i * 3 + w) * 0.6), lado * (0.1 + self._hash(i * 7 + w) * 0.7),
                                  lado / 7, lado / 10), QColor(0, 248, 102) if i % 2 else QColor(255, 31, 85))


# ---------------------------------------------------------------------------
# O canal
# ---------------------------------------------------------------------------

class Ponte(QObject):
    pedir = Signal(dict, object)        # pedido, evento de resposta


def servir() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    tela = Tela()
    frente = SempreNaFrente(int(tela.winId()), tela.isVisible)
    frente.start()
    maos = Maos()
    from jarvis.ajudante.mouse_dela import MouseDela
    # Sem ele (o X não deixou, ou JARVIS_MOUSE_DELA=0) fica o jeito antigo: o ponteiro
    # principal emprestado e escondido.
    dela = MouseDela.criar() if os.environ.get("JARVIS_MOUSE_DELA", "1" if MOUSE_DELA_LIGADO else "0") == "1" else None
    seguir = {"on": False, "maos": None}
    def ao_mover(x, y):
        if seguir["on"]:
            if seguir["maos"] is None:
                seguir["maos"] = Maos()          # conexão X só da thread do Qt
            seguir["maos"]._ir(x, y)
    tela.ao_mover = ao_mover
    maos_dela = Maos()                   # as mesmas teclas, saindo pelo teclado DELA
    if dela is not None:
        def ao_mover_dela(x, y):
            dela.mover(x, y); ao_mover(x, y)
        tela.ao_mover = ao_mover_dela
        frente.ao_abrir = dela.janela_nova
        dela.janela_nova(int(tela.winId()))
        maos_dela.teclado_dela = dela.apertar_tecla
        import atexit
        import signal as _sinal
        atexit.register(dela.remover)
        # desligou (kill): tira o mouse dela do Linux antes de sair. O relógio deixa o
        # Python rodar o tratador mesmo com o Qt parado esperando.
        _sinal.signal(_sinal.SIGTERM, lambda *_: (dela.remover(), os._exit(0)))
        _sinal.signal(_sinal.SIGINT, lambda *_: (dela.remover(), os._exit(0)))
        acorda_py = QTimer(); acorda_py.timeout.connect(lambda: None); acorda_py.start(500)
        print(f"mouse dela pronto (id {dela.mestre})", flush=True)
    ponte = Ponte()
    copiado: dict = {}

    def no_qt(pedido: dict, ev) -> None:
        if "cor" in pedido:
            tela.cor(pedido["cor"]); ev.set()
        elif "esconder" in pedido:
            tela.esconder(); ev.set()
        elif "ir" in pedido:
            tela.ir(*pedido["ir"], ev)
        elif "onda" in pedido:
            tela.onda(*pedido["onda"]); ev.set()
        elif "forma" in pedido:
            tela.forma(pedido["forma"]); ev.set()
        elif "copiar" in pedido:
            # guarda o que ele tinha copiado e põe o trecho (só emoji e símbolo sem tecla)
            from PySide6.QtCore import QMimeData
            area = app.clipboard()
            for modo in (area.Mode.Clipboard, area.Mode.Selection):
                if modo not in copiado:
                    velho, copia = area.mimeData(modo), QMimeData()
                    for f in (velho.formats() if velho else []):
                        copia.setData(f, velho.data(f))
                    copiado[modo] = copia
                area.setText(pedido["copiar"], modo)
            ev.set()
        elif "descopiar" in pedido:
            for modo, dados in copiado.items():
                app.clipboard().setMimeData(dados, modo)
            copiado.clear(); ev.set()
        else:
            ev.set()
    ponte.pedir.connect(no_qt)

    def pedir_no_qt(pedido: dict, espera: float = 5.0) -> None:
        ev = threading.Event()
        ponte.pedir.emit(pedido, ev)
        ev.wait(espera)

    usando = {"dela": False}             # o último clique foi com o mouse dela?

    def com_o_dela(x: float, y: float, trazer: bool = True) -> bool:
        """Põe o mouse dela no ponto e diz se dá pra clicar com ele. Painel, menu do Cinnamon
        e barra de título só obedecem o mouse principal: aí é o jeito emprestado."""
        if dela is None:
            return False
        dela.mover(x, y)
        try:
            tipo, janela = ("sistema", 0) if trazer and dela.sistema_pedindo() else dela.embaixo(int(x), int(y))
        except Exception as e:  # noqa: BLE001
            print(f"mouse dela: não vi o que tem em {x},{y} ({e})", flush=True)
            tipo, janela = "sistema", 0
        if trazer:
            usando["dela"] = tipo != "sistema"
            if tipo == "janela":
                dela.trazer(janela); dela.mirar(janela); time.sleep(0.06)
        return tipo != "sistema"

    def maos_do_teclado(combo: str = "") -> Maos:
        """O teclado dela; atalho do sistema (Super, Alt+Tab, Ctrl+Alt+T...) só o principal faz."""
        c = combo.lower().replace(" ", "")
        sistema = any(p in ("super", "win", "super_l", "print") for p in c.split("+")) or c.startswith(("alt+tab", "alt+f", "ctrl+alt+"))
        if dela is None or not usando["dela"] or sistema or not dela.alvo_do_teclado():
            return maos
        return maos_dela

    def vestir() -> None:
        """Chegou: a setinha vira a forma certa (mãozinha, texto) pro que está embaixo dela."""
        if dela is None:
            return
        try:
            forma = "seta"
            for espera in (0.04, 0.08):      # o programa leva um instante pra perceber o mouse
                time.sleep(espera)
                forma = next((f for f in map(reconhecer, dela.cursores_daqui()) if f != "seta"), "seta")
                if forma != "seta":
                    break
            pedir_no_qt({"forma": forma})
        except Exception as e:  # noqa: BLE001 - é só enfeite
            print(f"mouse dela: forma ({e})", flush=True)

    def colar(trecho: str) -> None:
        """Cola um trecho que não tem tecla e devolve o que ele tinha copiado. Shift+Insert
        cola tanto no navegador quanto no terminal."""
        pedir_no_qt({"copiar": trecho})
        try:
            time.sleep(0.05); maos_do_teclado().tecla("shift+Insert"); time.sleep(0.25)
        finally:
            pedir_no_qt({"descopiar": True})

    def atender(conexao: socket.socket) -> None:
        with conexao, conexao.makefile("rwb") as f:
            for linha in f:
                try:
                    pedido = json.loads(linha)
                    if "ping" in pedido:
                        pass
                    elif "ir" in pedido:
                        pedir_no_qt({"ir": pedido["ir"]}); vestir()
                    elif "apontar" in pedido:
                        pedir_no_qt({"ir": pedido["apontar"]}); vestir(); pedir_no_qt({"onda": pedido["apontar"]})
                        time.sleep(0.45)
                    elif "clicar" in pedido:
                        x, y = pedido["clicar"]
                        pedir_no_qt({"ir": [x, y]})
                        time.sleep(0.05); vestir()
                        pedir_no_qt({"onda": [x, y]})
                        if com_o_dela(x, y):
                            dela.clicar(int(pedido.get("botao", 1)), bool(pedido.get("duplo")))
                        else:
                            maos.clique_invisivel(x, y, int(pedido.get("botao", 1)), bool(pedido.get("duplo")))
                        time.sleep(0.2)
                    elif "arrastar" in pedido:
                        x1, y1, x2, y2 = pedido["arrastar"]
                        pedir_no_qt({"ir": [x1, y1]})
                        pedir_no_qt({"onda": [x1, y1]})
                        if com_o_dela(x1, y1):
                            # segura, a setinha anda (e o mouse dela junto, arrastando de verdade), solta
                            time.sleep(0.08)
                            dela.botao(1, True); time.sleep(0.15)
                            pedir_no_qt({"ir": [x2, y2]}, espera=8.0)
                            dela.mover(x2, y2); time.sleep(0.15)
                            dela.botao(1, False)
                        else:
                            # o ponteiro some, segura em (x1,y1) e SEGUE a setinha (mesma velocidade) até soltar
                            antes = maos.onde()
                            maos.esconder(True)
                            try:
                                maos._ir(x1, y1); time.sleep(0.05)
                                maos.apertar(1, True); time.sleep(0.12)
                                seguir["on"] = True
                                pedir_no_qt({"ir": [x2, y2]}, espera=8.0)
                                seguir["on"] = False
                                time.sleep(0.03)
                                maos._ir(x2, y2); time.sleep(0.12)
                                maos.apertar(1, False); time.sleep(0.05)
                            finally:
                                seguir["on"] = False
                                maos._ir(*antes)
                                maos.esconder(False)
                        pedir_no_qt({"onda": [x2, y2]})
                        time.sleep(0.2)
                    elif "digitar" in pedido:
                        maos_do_teclado().digitar(str(pedido["digitar"]),
                                                   None if pedido.get("segredo") else colar)   # senha nunca passa pelo copiar e colar
                    elif "tecla" in pedido:
                        maos_do_teclado(str(pedido["tecla"])).tecla(str(pedido["tecla"]))
                    elif "rolar" in pedido:
                        if dela is not None and com_o_dela(*dela.onde(), trazer=False):
                            dela.rolar(int(pedido["rolar"]), bool(pedido.get("lado")))
                        else:
                            # rola onde a SETINHA DELA está (antes rolava onde o mouse dele estava)
                            px, py = tela.pos.x() + tela.origem.x(), tela.pos.y() + tela.origem.y()
                            maos.rolar_em(int(px), int(py), int(pedido["rolar"]), bool(pedido.get("lado")))
                    else:
                        pedir_no_qt(pedido)
                    f.write(b'{"ok": true}\n')
                except Exception as e:  # noqa: BLE001 - o erro volta pra quem pediu
                    f.write((json.dumps({"ok": False, "erro": str(e)}) + "\n").encode())
                f.flush()

    if SOCKET.exists():
        SOCKET.unlink()
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(SOCKET)); os.chmod(SOCKET, 0o600); srv.listen(4)

    def aceitar() -> None:
        while True:
            c, _ = srv.accept()
            threading.Thread(target=atender, args=(c,), daemon=True).start()
    threading.Thread(target=aceitar, daemon=True).start()
    print(f"cursor da NOVA pronto: {SOCKET}", flush=True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(servir())
