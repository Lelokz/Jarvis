"""Janelas de mentira pro teste da Capri (testes/ver_capri.py): desenha, na tela
virtual, as mesmas janelas do arquivo dos sentidos falsos (relido 10x por
segundo), pra foto mostrar onde ela senta, cai e pousa.

É UMA janela só, do tipo "área de trabalho" (fica embaixo de tudo, inclusive da
barra da NOVA, como as janelas de verdade ficam embaixo da barra).

    python testes/capri_janelas_falsas.py sentidos.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter
from PySide6.QtWidgets import QApplication, QWidget


class Mesa(QWidget):
    def __init__(self, arq: Path) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnBottomHint)
        self.arq = arq
        self.lista: list = []
        self.setGeometry(0, 0, 1920, 1080)

    def ler(self) -> None:
        try:
            d = json.loads(self.arq.read_text())
        except (OSError, ValueError):
            return
        lista = d.get("janelas") or []
        if lista != self.lista:
            self.lista = lista
            self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        g = QLinearGradient(0, 0, 0, 1080)
        g.setColorAt(0, QColor("#24324a")); g.setColorAt(1, QColor("#141a26"))
        p.fillRect(self.rect(), g)
        for j in self.lista:          # de baixo pra cima
            clara = j.get("programa", "").lower().startswith("brave")
            x, y, w, h = j["x"], j["y"], j["w"], j["h"]
            p.fillRect(x, y, w, h, QColor("#f4f5f7") if clara else QColor("#1f2430"))
            p.fillRect(x, y, w, 34, QColor("#dfe2e8") if clara else QColor("#2d3342"))
            p.setPen(QColor("#333") if clara else QColor("#c8cdd8"))
            p.setFont(QFont("Inter", 10))
            p.drawText(x + 14, y + 22, j.get("titulo", ""))
            for i, cor in enumerate(("#ff5f57", "#febc2e", "#28c840")):
                p.setBrush(QColor(cor)); p.setPen(Qt.NoPen)
                p.drawEllipse(x + w - 80 + i * 22, y + 11, 12, 12)
            p.setBrush(QColor("#d5d9e0") if clara else QColor("#3a4152"))
            for i in range(min(14, (h - 70) // 34)):
                p.drawRoundedRect(x + 30, y + 60 + i * 34, 200 + (i * 173) % max(60, w - 300), 14, 7, 7)
        p.end()


class Painel(QWidget):
    """A barra de tarefas: uma janela "dock" com reserva de espaço (strut), como a do
    Cinnamon. Assim a área livre da tela (Screen.desktopAvailableHeight) acaba em 1040."""
    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint)
        self.setGeometry(0, 1040, 1920, 40)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101318"))
        p.end()


def main() -> int:
    app = QApplication(sys.argv)
    mesa = Mesa(Path(sys.argv[1]))
    mesa.show()
    QTimer.singleShot(300, lambda: subprocess.run(
        ["xprop", "-id", str(int(mesa.winId())), "-f", "_NET_WM_WINDOW_TYPE", "32a",
         "-set", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DESKTOP"]))
    QTimer.singleShot(400, lambda: mesa.setGeometry(0, 0, 1920, 1080))
    painel = Painel()
    painel.show()
    wid = str(int(painel.winId()))
    QTimer.singleShot(300, lambda: (
        subprocess.run(["xprop", "-id", wid, "-f", "_NET_WM_WINDOW_TYPE", "32a",
                        "-set", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DOCK"]),
        subprocess.run(["xprop", "-id", wid, "-f", "_NET_WM_STRUT_PARTIAL", "32c",
                        "-set", "_NET_WM_STRUT_PARTIAL", "0,0,0,40,0,0,0,0,0,0,0,1919"]),
        subprocess.run(["xprop", "-id", wid, "-f", "_NET_WM_STRUT", "32c",
                        "-set", "_NET_WM_STRUT", "0,0,0,40"])))
    QTimer.singleShot(450, lambda: painel.setGeometry(0, 1040, 1920, 40))
    relogio = QTimer()
    relogio.timeout.connect(mesa.ler)
    relogio.start(100)
    mesa.ler()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
