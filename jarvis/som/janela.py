"""A janela de Som (PySide6 + QML, no estilo do Monitor). Só ouve o microfone na primeira aba e visível."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
import shiboken6

from jarvis.interface.instancia import Instancia
from jarvis.monitor.janela import FONTES, Icones, _tema_de_icones
from jarvis.som import aparelhos, escuta

AQUI = Path(__file__).resolve().parent
SEGURA = 0.8          # s: o que ele acabou de mexer vale mais do que a leitura (senão a bolinha treme)
MUDA = ("sink", "source", "server", "card")


class Dados(QObject):
    mudou = Signal()
    abaMudou = Signal()
    avisosMudou = Signal()
    nivelMudou = Signal()
    acaoMudou = Signal()

    def __init__(self, aba: int = 0) -> None:
        super().__init__()
        self._som = aparelhos.Som()
        self._estado = self._som.estado
        self._avisos: list = []
        self._volume_avisos, self._amplifica = 100.0, False
        self._nivel, self._falando = 0.0, False
        self._testando, self._gravacao = "", ""
        self._aba, self._visivel = aba, True
        self._mexido: dict[tuple, tuple] = {}         # (id, campo) -> (valor, até quando)
        self._fazer: dict[tuple, object] = {}         # arrastando, só o último valor interessa
        self._trava = threading.Lock()
        self._reler, self._tem_o_que_fazer = threading.Event(), threading.Event()
        self._ouvido = escuta.Ouvido(self._por_nivel)
        for f in (self._ler_sempre, self._avisado, self._trabalhar):
            threading.Thread(target=f, daemon=True).start()
        self._pedir(("opcoes",), self._ler_opcoes)

    # ---- ler ----

    def _avisado(self) -> None:
        """O sistema de som conta quando algo muda; não precisa ficar perguntando."""
        while True:
            try:
                p = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=aparelhos.AMBIENTE)
                self._p_avisos = p
                self._reler.set()
                for linha in p.stdout:
                    if linha.split(" on ")[-1].startswith(MUDA):
                        self._reler.set()
                p.wait()
            except OSError as e:
                print("som:", repr(e), file=sys.stderr, flush=True)
            time.sleep(1)           # o som do PC reiniciou

    def _ler_sempre(self) -> None:
        while True:
            self._reler.wait(SEGURA if self._mexido else None)
            time.sleep(0.04)        # junta os avisos que vêm de monte
            self._reler.clear()
            if not self._visivel:
                continue
            try:
                novo = self._som.ler()
            except Exception as e:
                print("som:", repr(e), file=sys.stderr, flush=True)
                time.sleep(1)
                self._reler.set()
                continue
            with self._trava:
                agora = time.monotonic()
                self._mexido = {k: v for k, v in self._mexido.items() if v[1] > agora}
                self._estado = {k: [self._com_mexido(x) for x in v] for k, v in novo.items()}
            self.mudou.emit()
            self._ligar_ouvido()

    def _com_mexido(self, x: dict) -> dict:
        meu = {campo: v for (ident, campo), (v, _) in self._mexido.items() if ident == x["id"]}
        return {**x, **meu} if meu else x

    def _ler_opcoes(self) -> None:
        self._avisos, self._volume_avisos, self._amplifica = aparelhos.avisos(), aparelhos.volume_avisos(), aparelhos.amplifica()
        self.avisosMudou.emit()

    def _ligar_ouvido(self) -> None:
        e = next((x for x in self._estado["entradas"] if x["padrao"]), None)
        self._ouvido.ouvir(e["aparelho"] if e and not e["mudo"] and self._aba == 0 and self._visivel else None)

    def _por_nivel(self, nivel: float, falando: bool) -> None:
        self._nivel, self._falando = nivel, falando
        self.nivelMudou.emit()

    # ---- mudar ----

    def _pedir(self, chave: tuple, funcao) -> None:
        self._fazer[chave] = funcao
        self._tem_o_que_fazer.set()

    def _trabalhar(self) -> None:
        while True:
            self._tem_o_que_fazer.wait()
            self._tem_o_que_fazer.clear()
            while self._fazer:
                try:
                    self._fazer.pop(next(iter(self._fazer)))()
                except Exception as e:
                    print("som:", repr(e), file=sys.stderr, flush=True)
                    self._mexido.clear()      # não deu: a tela volta a mostrar a verdade
                self._reler.set()

    def _mexer(self, ident: str, campo: str, valor, funcao) -> None:
        with self._trava:
            self._mexido[(ident, campo)] = (valor, time.monotonic() + SEGURA)
            self._estado = {k: [self._com_mexido(x) for x in v] for k, v in self._estado.items()}
        self.mudou.emit()
        self._pedir((ident, campo), funcao)

    @Slot(str, float)
    def volume(self, ident: str, v: float) -> None:
        self._mexer(ident, "volume", v, lambda: self._som.volume(ident, v))

    @Slot(str, float)
    def equilibrio(self, ident: str, v: float) -> None:
        pct = next((x["volume"] for x in self._estado["saidas"] if x["id"] == ident), 0)
        self._mexer(ident, "equilibrio", v, lambda: self._som.volume(ident, pct, v))

    @Slot(str, bool)
    def mudo(self, ident: str, sim: bool) -> None:
        self._mexer(ident, "mudo", sim, lambda: self._som.mudo(ident, sim))

    @Slot(str)
    def escolher(self, ident: str) -> None:
        self._pedir(("escolher", ident), lambda: self._som.escolher(ident))

    @Slot(str, str)
    def mandarPrograma(self, ident: str, alvo: str) -> None:
        self._pedir(("mandar", ident), lambda: self._som.mandar(ident, alvo))

    @Slot(bool)
    def porAmplifica(self, sim: bool) -> None:
        self._amplifica = sim
        self.avisosMudou.emit()

        def fazer():
            aparelhos.por_amplifica(sim)
            if not sim:
                for x in self._estado["saidas"]:
                    if x["volume"] > 100 and x["ativa"]:
                        self._som.volume(x["id"], 100)
        self._pedir(("amplifica",), fazer)

    # ---- avisos do Mint ----

    @Slot(str, bool)
    def ligarAviso(self, ident: str, sim: bool) -> None:
        self._avisos = [{**a, "ligado": sim} if a["id"] == ident else a for a in self._avisos]
        self.avisosMudou.emit()
        self._pedir(("aviso", ident), lambda: aparelhos.ligar_aviso(ident, sim))

    @Slot(bool)
    def todosAvisos(self, sim: bool) -> None:
        for a in self._avisos:
            if a["ligado"] != sim:
                self.ligarAviso(a["id"], sim)

    @Slot(float)
    def porVolumeAvisos(self, v: float) -> None:
        self._volume_avisos = v
        self.avisosMudou.emit()
        self._pedir(("volume dos avisos",), lambda: aparelhos.por_volume_avisos(v))

    @Slot(str)
    def ouvirAviso(self, ident: str) -> None:
        threading.Thread(target=lambda: subprocess.run(["paplay", "--property=media.role=event", aparelhos.arquivo_do_aviso(ident)],
                                                       stderr=subprocess.DEVNULL), daemon=True).start()

    # ---- testes ----

    def _acao(self, campo: str, valor: str) -> None:
        setattr(self, campo, valor)
        self.acaoMudou.emit()

    @Slot(str)
    def testar(self, lado: str) -> None:
        if self._testando:
            return
        self._acao("_testando", lado)

        def fazer():
            try:
                escuta.tocar(escuta.so_de_um_lado(aparelhos.arquivo_do_aviso("notification"), lado), 2)
            except Exception as e:
                print("som:", repr(e), file=sys.stderr, flush=True)
            finally:
                self._acao("_testando", "")
        threading.Thread(target=fazer, daemon=True).start()

    @Slot()
    def gravar(self) -> None:
        e = next((x for x in self._estado["entradas"] if x["padrao"]), None)
        if self._gravacao or e is None:
            return
        self._acao("_gravacao", "gravando")

        def fazer():
            try:
                som = escuta.gravar(e["aparelho"])
                self._acao("_gravacao", "tocando")
                escuta.tocar(som)
            except Exception as erro:
                print("som:", repr(erro), file=sys.stderr, flush=True)
            finally:
                self._acao("_gravacao", "")
        threading.Thread(target=fazer, daemon=True).start()

    # ---- janela ----

    def por_visivel(self, sim: bool) -> None:
        if sim != self._visivel:
            self._visivel = sim
            self._ligar_ouvido()
            self._reler.set()

    def fechar(self) -> None:
        self._visivel = False
        self._ouvido.ouvir(None)
        if getattr(self, "_p_avisos", None):
            self._p_avisos.terminate()

    def _por_aba(self, n: int) -> None:
        if n != self._aba and 0 <= n < 3:
            self._aba = n
            self.abaMudou.emit()
            self._ligar_ouvido()
            self._pedir(("opcoes",), self._ler_opcoes)

    aba = Property(int, lambda self: self._aba, _por_aba, notify=abaMudou)
    saidas = Property("QVariantList", lambda self: self._estado["saidas"], notify=mudou)
    entradas = Property("QVariantList", lambda self: self._estado["entradas"], notify=mudou)
    tocando = Property("QVariantList", lambda self: self._estado["tocando"], notify=mudou)
    ouvindo = Property("QVariantList", lambda self: self._estado["ouvindo"], notify=mudou)
    avisos = Property("QVariantList", lambda self: self._avisos, notify=avisosMudou)
    volumeAvisos = Property(float, lambda self: self._volume_avisos, notify=avisosMudou)
    amplifica = Property(bool, lambda self: self._amplifica, notify=avisosMudou)
    nivel = Property(float, lambda self: self._nivel, notify=nivelMudou)
    falando = Property(bool, lambda self: self._falando, notify=nivelMudou)
    testando = Property(str, lambda self: self._testando, notify=acaoMudou)
    gravacao = Property(str, lambda self: self._gravacao, notify=acaoMudou)


def abrir(aba: int = 0, retrato: str | None = None, tamanho: tuple[int, int] | None = None, espera: float = 2, preparar=None) -> int:
    """`retrato`: foto da janela depois de `espera` s e sai. `preparar(raiz, dados)` roda antes da foto."""
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("Som")
    app.setDesktopFileName("nova-som")
    _tema_de_icones()
    app.setWindowIcon(QIcon.fromTheme("jarvis-atomo"))
    instancia = Instancia(nome="jarvis-som")
    if retrato is None and not instancia.tomar():
        return 0       # já estava aberta: ela vem para a frente
    for fonte in FONTES.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(fonte))

    dados = Dados(aba)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("tema", Icones())
    engine.rootContext().setContextProperty("som", dados)
    engine.load(QUrl.fromLocalFile(str(AQUI / "Som.qml")))
    if not engine.rootObjects():
        return 1
    raiz = engine.rootObjects()[0]
    janela = shiboken6.wrapInstance(shiboken6.getCppPointer(raiz)[0], QQuickWindow)
    if tamanho:
        janela.resize(*tamanho)
    janela.visibilityChanged.connect(lambda *_: dados.por_visivel(janela.isVisible() and janela.visibility() != QWindow.Visibility.Minimized))

    def mostrar() -> None:
        janela.show()
        janela.raise_()
        janela.requestActivate()
    instancia.mostrarPedido.connect(mostrar)

    if retrato:
        def foto() -> None:
            if preparar:
                preparar(janela, dados)
            janela.grabWindow().save(retrato)
            app.quit()
        QTimer.singleShot(int(espera * 1000), foto)
    codigo = app.exec()
    dados.fechar()
    instancia.soltar()
    sys.stdout.flush()
    os._exit(codigo)       # as threads que esperam o sistema de som não seguram a saída
