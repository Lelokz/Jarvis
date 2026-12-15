"""Os sentidos da Capri pra companheira (QML): janelas, mouse e teclado, lidos
numa thread (jarvis/capri/sentidos.py) e entregues como propriedades.

No QML: `sentidos.janelas` (lista, de baixo pra cima), `sentidos.mouseX/Y`,
`sentidos.semTecla` (segundos sem tecla nem clique), `sentidos.semMexer`
(segundos sem mexer o mouse), `sentidos.semNada` (segundos sem nada).

Teste (sem X de verdade): JARVIS_SENTIDOS_FALSOS=arquivo.json, relido a cada
leitura: {"janelas": [...], "mouse": [x, y], "semTecla": 99, ...}.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot


class SentidosQt(QObject):
    janelasMudaram = Signal()
    entradaMudou = Signal()
    _novasJanelas = Signal("QVariant")
    _novaEntrada = Signal("QVariant")

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._janelas: list = []
        self._ent = {"x": 0, "y": 0, "botoes": 0, "semTecla": 999.0, "semMexer": 999.0, "semNada": 999.0}
        self._ligado = False
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._novasJanelas.connect(self._receberJanelas)
        self._novaEntrada.connect(self._receberEntrada)

    # ---- o que o QML lê -------------------------------------------------
    @Property("QVariant", notify=janelasMudaram)
    def janelas(self):
        return self._janelas

    @Property(int, notify=entradaMudou)
    def mouseX(self):
        return int(self._ent["x"])

    @Property(int, notify=entradaMudou)
    def mouseY(self):
        return int(self._ent["y"])

    @Property(int, notify=entradaMudou)
    def botoes(self):
        return int(self._ent["botoes"])

    @Property(float, notify=entradaMudou)
    def semTecla(self):
        return float(self._ent["semTecla"])

    @Property(float, notify=entradaMudou)
    def semMexer(self):
        return float(self._ent["semMexer"])

    @Property(float, notify=entradaMudou)
    def semNada(self):
        return float(self._ent["semNada"])

    # ---- ligar só enquanto a Capri está na tela (fora disso, nada roda) ----
    @Slot(bool)
    def ligar(self, sim: bool) -> None:
        self._ligado = bool(sim)
        if sim:
            self._acordar.set()
            if self._thread is None:
                self._thread = threading.Thread(target=self._laco, name="sentidos-capri", daemon=True)
                self._thread.start()

    def encerrar(self) -> None:
        self._parar.set()
        self._acordar.set()

    def _receberJanelas(self, lista) -> None:
        self._janelas = lista
        self.janelasMudaram.emit()

    def _receberEntrada(self, ent) -> None:
        self._ent = ent
        self.entradaMudou.emit()

    # ---- a thread ---------------------------------------------------------
    def _laco(self) -> None:
        falsos = os.environ.get("JARVIS_SENTIDOS_FALSOS")
        if falsos:
            return self._laco_falso(Path(falsos))
        from jarvis.capri import sentidos
        try:
            olho = sentidos.Olho()
        except Exception as e:  # noqa: BLE001 - sem X: ela fica sem sentidos, não cai
            print(f"  sentidos da Capri: sem X ({e})", flush=True)
            return
        entrada = sentidos.Entrada(olho)
        eu = os.getpid()
        antes_j, antes_e, n = None, None, 0
        while not self._parar.is_set():
            if not self._ligado:
                self._acordar.wait(1.0)
                self._acordar.clear()
                continue
            agora = time.monotonic()
            entrada.ler()
            e = {"x": entrada.mouse[0], "y": entrada.mouse[1], "botoes": entrada.botoes,
                 "semTecla": round(agora - entrada.ultima_tecla, 2) if entrada.ultima_tecla else 999.0,
                 "semMexer": round(agora - entrada.ultimo_movimento, 2) if entrada.ultimo_movimento else 999.0,
                 "semNada": round(agora - entrada.ultima_entrada, 2) if entrada.ultima_entrada else 999.0}
            if e != antes_e:
                antes_e = e
                self._novaEntrada.emit(e)
            if n % 5 == 0:     # janelas 5x por segundo (5 ms cada), mouse 25x
                try:
                    js = [j.como_dict() for j in olho.janelas(ignorar_pid=eu)]
                except Exception:  # noqa: BLE001
                    js = antes_j or []
                if js != antes_j:
                    antes_j = js
                    self._novasJanelas.emit(js)
            n += 1
            time.sleep(0.04)
        olho.fechar()

    def _laco_falso(self, arq: Path) -> None:
        antes = None
        while not self._parar.is_set():
            try:
                d = json.loads(arq.read_text())
            except (OSError, ValueError):
                d = {}
            if d != antes:
                antes = d
                self._novasJanelas.emit(list(d.get("janelas") or []))
                m = d.get("mouse") or [0, 0]
                self._novaEntrada.emit({"x": m[0], "y": m[1], "botoes": int(d.get("botoes", 0)),
                                        "semTecla": float(d.get("semTecla", 999)),
                                        "semMexer": float(d.get("semMexer", 999)),
                                        "semNada": float(d.get("semNada", 999))})
            time.sleep(0.05)
