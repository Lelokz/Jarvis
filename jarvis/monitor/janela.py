"""A janela do Monitor do Sistema (PySide6 + QML, no estilo da NOVA): Desempenho, Programas,
Armazenamento e Inicialização. Cada aba só lê o PC enquanto está na tela."""

from __future__ import annotations

import os
import queue
import sys
import threading
import time
import urllib.parse
from collections import deque
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon, QPixmap, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider, QQuickWindow
import shiboken6

from jarvis.interface import atomo_icone
from jarvis.interface.instancia import Instancia
from jarvis.monitor import espaco, inicio
from jarvis.monitor.leitura import LIMITES, Monitor
from jarvis.monitor.programas import Programas

AQUI = Path(__file__).resolve().parent
FONTES = AQUI.parent / "interface" / "fontes"
ABAS = ("desempenho", "programas", "armazenamento", "inicio")
HISTORIA = 60          # leituras no gráfico (1 por segundo)


class Icones(QQuickImageProvider):
    """image://tema/<nome do ícone do sistema, ou caminho>"""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, nome, tamanho, pedido):
        nome = urllib.parse.unquote(nome)
        lado = max(16, pedido.width() if pedido.width() > 0 else 64)
        p = (QIcon(nome) if nome.startswith("/") else QIcon.fromTheme(nome)).pixmap(lado, lado)
        if p.isNull():         # 1x1: o QML mostra a letra no lugar
            p = QPixmap(1, 1)
            p.fill("transparent")
        return p


def _tema_de_icones() -> None:
    import subprocess
    casa = Path.home()
    QIcon.setThemeSearchPaths([str(casa / ".icons"), str(casa / ".local/share/icons"), "/usr/share/icons", "/usr/share/pixmaps",
                               "/var/lib/flatpak/exports/share/icons", str(casa / ".local/share/flatpak/exports/share/icons"), ":/icons"])
    try:
        nome = subprocess.run(["gsettings", "get", "org.cinnamon.desktop.interface", "icon-theme"],
                              capture_output=True, text=True, timeout=3).stdout.strip().strip("'")
    except (OSError, subprocess.SubprocessError):
        nome = ""
    QIcon.setThemeName(nome or "Mint-Y")
    QIcon.setFallbackThemeName("Mint-Y")


class Dados(QObject):
    """Uma thread lê os números; outra faz o que demora (medir disco, limpar). O QML só mostra."""
    mudou = Signal()
    programasMudou = Signal()
    espacoMudou = Signal()
    inicioMudou = Signal()
    abaMudou = Signal()

    def __init__(self, aba: int = 0) -> None:
        super().__init__()
        self._dados: dict = {}
        self._programas: dict = {"abertos": [], "fundo": [], "sistema": []}
        self._historia = {k: deque(maxlen=HISTORIA) for k in ("cpu", "gpu", "baixando", "enviando")}
        self._espaco: dict = {**espaco.guardado(), "limpar": [], "estados": {}, "medindo": []}
        self._inicio: dict = {"meus": [], "pecas": 0, "instalados": [], "erro": ""}
        self._aba = aba
        self._visivel = True
        self._acordar = threading.Event()
        self._fila: queue.Queue = queue.Queue()
        self._monitor = Monitor()
        self._leitor = Programas()
        self._trava_espaco = threading.Lock()
        self._trava = threading.Lock()         # o leitor de programas é um só (a lista e os botões)
        threading.Thread(target=self._ler_sempre, daemon=True).start()
        threading.Thread(target=self._trabalhar, daemon=True).start()
        self._ao_mudar_de_aba()

    # ---- o que se repete ----

    def _ler_sempre(self) -> None:
        volta = 0
        while True:
            self._acordar.wait(1)
            self._acordar.clear()
            if not self._visivel:
                continue
            try:
                aba = ABAS[self._aba]
                if aba in ("desempenho", "programas"):
                    d = self._monitor.ler()
                    self._historia["cpu"].append(d["cpu"]["uso"])
                    self._historia["gpu"].append(d["gpu"]["uso"] if d["gpu"] else 0)
                    self._historia["baixando"].append(d["internet"]["baixando"])
                    self._historia["enviando"].append(d["internet"]["enviando"])
                    d["historia"] = {k: list(v) for k, v in self._historia.items()}
                    if aba == "programas" or volta % 3 == 0:
                        with self._trava:
                            self._programas = self._leitor.ler()
                        self.programasMudou.emit()
                    self._dados = d
                    self.mudou.emit()
                elif aba == "armazenamento" and volta % 2 == 0:
                    self._ver_quem_abriu()
                volta += 1
            except Exception as e:             # um processo estranho não pode parar o monitor
                print("monitor:", repr(e), file=sys.stderr, flush=True)

    def _trabalhar(self) -> None:
        while True:
            fazer = self._fila.get()
            try:
                fazer()
            except Exception as e:
                print("monitor:", repr(e), file=sys.stderr, flush=True)

    def por_visivel(self, sim: bool) -> None:
        if sim != self._visivel:
            self._visivel = sim
            self._acordar.set()

    # ---- abas ----

    def _ao_mudar_de_aba(self) -> None:
        if ABAS[self._aba] == "armazenamento":
            self._fila.put(self._medir_caches)
            for qual in ("ssd", "hd"):
                if time.time() - self._espaco.get(qual, {}).get("quando", 0) > espaco.VALE[qual]:
                    self.medirDisco(qual)
        elif ABAS[self._aba] == "inicio":
            self._fila.put(self._ler_inicio)
        self._acordar.set()

    def _get_aba(self) -> int:
        return self._aba

    def _set_aba(self, n: int) -> None:
        if n != self._aba and 0 <= n < len(ABAS):
            self._aba = n
            self.abaMudou.emit()
            self._ao_mudar_de_aba()

    aba = Property(int, _get_aba, _set_aba, notify=abaMudou)
    dados = Property("QVariantMap", lambda self: self._dados, notify=mudou)
    programas = Property("QVariantMap", lambda self: self._programas, notify=programasMudou)
    espaco = Property("QVariantMap", lambda self: self._espaco, notify=espacoMudou)
    inicio = Property("QVariantMap", lambda self: self._inicio, notify=inicioMudou)

    # ---- programas ----

    def _nos_programas(self, metodo: str, nome: str) -> None:
        def fazer():
            with self._trava:
                getattr(self._leitor, metodo)(nome)
            self._acordar.set()
        threading.Thread(target=fazer, daemon=True).start()     # não espera uma medida de disco terminar

    @Slot(str)
    def fechar(self, nome: str) -> None:
        self._nos_programas("fechar", nome)

    @Slot(str)
    def forcar(self, nome: str) -> None:
        self._nos_programas("forcar", nome)

    # ---- armazenamento ----

    def _no_espaco(self, muda) -> None:
        """`muda(atual)` devolve o que trocar. Com trava: medir e limpar são threads separadas."""
        with self._trava_espaco:
            self._espaco = {**self._espaco, **muda(self._espaco)}
        self.espacoMudou.emit()

    def _medir_caches(self) -> None:
        lista = espaco.medir_caches()
        self._no_espaco(lambda e: {"limpar": lista, "estados": {k: v for k, v in e["estados"].items() if v == "limpando"}})

    def _ver_quem_abriu(self) -> None:
        """Ele fecha o programa e o "Limpar" acende sozinho (e apaga se abrir de novo)."""
        agora = {i["id"]: espaco.esta_aberto(i["id"]) for i in self._espaco["limpar"]}
        mudaram = {i["id"] for i in self._espaco["limpar"] if i["aberto"] != agora[i["id"]]}
        if mudaram:
            self._no_espaco(lambda e: {
                "limpar": [{**i, "aberto": agora.get(i["id"], i["aberto"])} for i in e["limpar"]],
                "estados": {k: v for k, v in e["estados"].items() if k not in mudaram or v in ("limpando", "feito")}})

    @Slot(str)
    def medirDisco(self, qual: str) -> None:
        if qual in self._espaco["medindo"]:
            return
        self._no_espaco(lambda e: {"medindo": [*e["medindo"], qual]})

        def fazer():
            novo = None
            try:
                novo = espaco.medir_ssd() if qual == "ssd" else espaco.medir_hd()
            finally:
                self._no_espaco(lambda e: {"medindo": [q for q in e["medindo"] if q != qual], qual: novo or {}})
            espaco.guardar({k: self._espaco[k] for k in ("ssd", "hd") if self._espaco.get(k)})
        threading.Thread(target=fazer, daemon=True).start()     # o HD demora: não segura o resto

    @Slot(str)
    def limpar(self, ident: str) -> None:
        if self._espaco["estados"].get(ident) == "limpando":
            return
        self._no_espaco(lambda e: {"estados": {**e["estados"], ident: "limpando"}})

        def fazer():
            r = {"ok": False, "gb": 0, "porque": "Não consegui limpar"}
            try:
                r = espaco.limpar(ident)
            finally:
                self._no_espaco(lambda e: {
                    "estados": {**e["estados"], ident: "feito" if r["ok"] else r["porque"]},
                    # A linha fica com o "Pronto" até sair da aba; os números já mudam.
                    "limpar": [{**i, "liberou": r["gb"], "gb": 0} if r["ok"] and i["id"] == ident else i for i in e["limpar"]],
                    "ssd": {**e.get("ssd", {}), **espaco.livre("/")}})
            if r["ok"]:
                self.medirDisco("ssd")
        threading.Thread(target=fazer, daemon=True).start()     # a senha pode ficar esperando ele

    # ---- inicialização ----

    def _ler_inicio(self, erro: str = "") -> None:
        self._inicio = {**inicio.ler(), "instalados": self._inicio["instalados"], "erro": erro}
        self.inicioMudou.emit()

    def _no_inicio(self, funcao, *args) -> None:
        def fazer():
            erro = ""
            try:
                funcao(*args)
            except Exception as e:
                print("monitor:", repr(e), file=sys.stderr, flush=True)
                erro = "Não consegui mudar agora"
            self._ler_inicio(erro)         # mostra o que ficou de verdade no disco
        self._fila.put(fazer)

    @Slot(str, bool)
    def ligarNoInicio(self, ident: str, sim: bool) -> None:
        self._no_inicio(inicio.ligar, ident, sim)

    @Slot(str)
    def adicionarNoInicio(self, ident: str) -> None:
        self._no_inicio(inicio.adicionar, ident)

    @Slot(str)
    def tirarDoInicio(self, ident: str) -> None:
        self._no_inicio(inicio.tirar, ident)

    @Slot()
    def listarInstalados(self) -> None:
        def fazer():
            self._inicio = {**self._inicio, "instalados": inicio.instalados()}
            self.inicioMudou.emit()
        self._fila.put(fazer)


def abrir(retrato: str | None = None, aba: int = 0, tamanho: tuple[int, int] | None = None, espera: float = 3.5, preparar=None) -> int:
    """`retrato`: tira uma foto da janela depois de `espera` s e sai (para conferir sem tela)."""
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("Monitor do Sistema")
    app.setDesktopFileName("monitor-do-sistema")
    _tema_de_icones()
    app.setWindowIcon(QIcon.fromTheme("jarvis-atomo"))

    instancia = Instancia(nome="jarvis-monitor")
    if retrato is None and not instancia.tomar():
        return 0   # já estava aberta: ela vem para a frente

    for fonte in FONTES.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(fonte))

    dados = Dados(aba)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("atomo", atomo_icone.ProvedorDoAtomo())
    engine.addImageProvider("tema", Icones())
    engine.rootContext().setContextProperty("monitor", dados)
    engine.rootContext().setContextProperty("limites", {k: list(v) for k, v in LIMITES.items()})
    engine.load(QUrl.fromLocalFile(str(AQUI / "Monitor.qml")))
    if not engine.rootObjects():
        return 1
    raiz = engine.rootObjects()[0]
    janela = shiboken6.wrapInstance(shiboken6.getCppPointer(raiz)[0], QQuickWindow)
    if tamanho:
        janela.resize(*tamanho)

    def conferir_visivel(*_) -> None:
        dados.por_visivel(janela.isVisible() and janela.visibility() != QWindow.Visibility.Minimized)
    janela.visibilityChanged.connect(conferir_visivel)

    def mostrar() -> None:
        janela.show()
        janela.raise_()
        janela.requestActivate()

    instancia.mostrarPedido.connect(mostrar)
    if retrato:
        def foto() -> None:
            try:
                janela.grabWindow().save(retrato)
            finally:
                app.quit()

        def depois() -> None:
            if preparar:
                preparar(raiz, dados)
            QTimer.singleShot(int(espera * 400), foto)
        QTimer.singleShot(int(espera * 600), depois)
    codigo = app.exec()
    instancia.soltar()
    if retrato:
        os._exit(codigo)       # foto tirada: não espera uma medida de disco terminar
    return codigo
