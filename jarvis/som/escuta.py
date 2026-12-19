"""A barrinha da voz e o "ouvir como tu fica". Nada vai para o disco."""

from __future__ import annotations

import array
import math
import subprocess
import threading
import time

from jarvis.som.aparelhos import AMBIENTE, EU_MESMO

TAXA, PEDACO = 16000, 800          # 50 ms por leitura
PISO = -54                         # dB: o vazio da barrinha
GRAVA = 5                          # s
MARCA = ("--property=application.id=" + EU_MESMO, "--client-name=Som")


def altura(pedaco: bytes) -> float:
    """0 a 1, do jeito que o ouvido sente."""
    a = array.array("h", pedaco[:len(pedaco) // 2 * 2])
    pico = max(max(a), -min(a)) if a else 0
    return 0.0 if pico < 2 else max(0.0, min(1.0, 1 - 20 * math.log10(pico / 32768) / PISO))


class Ouvido:
    """Ouve um microfone enquanto a aba está na tela e chama `avisar(nivel, falando)`."""

    def __init__(self, avisar) -> None:
        self._avisar, self._quem, self._p = avisar, None, None

    def ouvir(self, aparelho: str | None) -> None:
        if aparelho == self._quem and (self._p is None or self._p.poll() is None):
            return
        velho, self._quem, self._p = self._p, aparelho, None
        if velho:
            velho.terminate()
        if aparelho:
            self._p = subprocess.Popen(["parec", "-d", aparelho, "--format=s16le", f"--rate={TAXA}", "--channels=1", "--latency-msec=50", *MARCA],
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=AMBIENTE)
            threading.Thread(target=self._medir, args=(self._p,), daemon=True).start()
        else:
            self._avisar(0.0, False)

    def _medir(self, p) -> None:
        nivel, fundo, falou = 0.0, 0.5, 0.0
        while True:
            pedaco = p.stdout.read(PEDACO * 2)
            if not pedaco or p is not self._p:
                break
            agora = altura(pedaco)
            fundo = min(agora, fundo) if agora < fundo else fundo + (agora - fundo) * 0.005    # o chiado de sempre do microfone
            nivel = max(agora, nivel * 0.82)                # sobe na hora, desce macio
            if agora > fundo + 0.18:
                falou = time.monotonic()
            self._avisar(nivel, time.monotonic() - falou < 0.8)
        p.wait()


def gravar(aparelho: str) -> bytes:
    p = subprocess.Popen(["parec", "-d", aparelho, "--format=s16le", "--rate=48000", "--channels=1", "--latency-msec=50", *MARCA],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=AMBIENTE)
    try:
        return p.stdout.read(48000 * 2 * GRAVA)
    finally:
        p.terminate()
        p.wait()


def tocar(som: bytes, canais: int = 1) -> None:
    subprocess.run(["pacat", "--format=s16le", "--rate=48000", f"--channels={canais}", *MARCA], input=som, stderr=subprocess.DEVNULL, env=AMBIENTE)


def so_de_um_lado(arquivo: str, lado: str) -> bytes:
    qual = "c0=c0|c1=0*c0" if lado == "esquerda" else "c0=0*c0|c1=c0"
    return subprocess.run(["ffmpeg", "-v", "error", "-i", arquivo, "-af", f"aformat=channel_layouts=mono,pan=stereo|{qual}", "-ar", "48000", "-f", "s16le", "-"],
                          capture_output=True, check=True).stdout
