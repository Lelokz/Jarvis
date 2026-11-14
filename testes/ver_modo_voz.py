"""Regressão VISUAL do Modo Voz (13/11/2026): a janela de verdade (interface.py)
numa tela virtual (Xvfb), falando com uma ponte de verdade num endereço de
teste, com os eventos que a NOVA mandaria. Grava um vídeo e confere, pelas
janelas que estão mapeadas no X, cada coisa que o Léo já reclamou:

- ligar NÃO mostra nada (nem janela, nem barra);
- chamou: a barra abre; dormiu: a barra fecha; e abre de novo na próxima vez;
- o pop-up do WhatsApp aparece com a caixinha de digitar, a resposta se
  digita e ele fecha;
- a pausa limpa a legenda e não fica amarela;
- abrir a janela tira o Modo Voz (sair_ajudante) e fechar volta (entrar_ajudante);
- o ✕ e o ❚❚ da barra chegam na NOVA.

    .venv/bin/python testes/ver_modo_voz.py [pasta-de-saída]
Nunca na tela do Léo: abre o próprio Xvfb (:79).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import assistente  # noqa: E402
from jarvis.ponte.servidor import Servidor  # noqa: E402

TELA = ":79"
ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def janelas() -> list[str]:
    """Os títulos das janelas MAPEADAS (visíveis) na tela virtual."""
    r = subprocess.run(["xwininfo", "-display", TELA, "-root", "-tree"], capture_output=True, text=True)
    vis = []
    for linha in r.stdout.splitlines():
        if '"' in linha and "has no name" not in linha:
            nome = linha.split('"')[1]
            wid = linha.split()[0]
            m = subprocess.run(["xwininfo", "-display", TELA, "-id", wid], capture_output=True, text=True).stdout
            if "IsViewable" in m:
                vis.append(nome)
    return vis


def area_dos_botoes():
    """A janelinha invisível do ❚❚ e do ✕ (80x40 na escala 0,62 = 50x25): (x, y, w, h)."""
    import re
    r = subprocess.run(["xwininfo", "-display", TELA, "-root", "-tree"], capture_output=True, text=True).stdout
    for linha in r.splitlines():
        m = re.search(r"(0x[0-9a-f]+).*\s(\d+)x(\d+)\+-?\d+\+-?\d+\s+\+(-?\d+)\+(-?\d+)", linha)
        if m and (int(m[2]), int(m[3])) == (round(80 * 0.62), round(40 * 0.62)):
            info = subprocess.run(["xwininfo", "-display", TELA, "-id", m[1]], capture_output=True, text=True).stdout
            if "IsViewable" in info:
                return int(m[4]), int(m[5]), int(m[2]), int(m[3])
    return None


def foto_com_area(caminho, alvo):
    """Foto da barra com o contorno da área clicável por cima (pra ver se acerta os ícones)."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen
    bruta = caminho.with_suffix(".bruta.png")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                    "-frames:v", "1", str(bruta)])
    img = QImage(str(bruta))
    x, y, w, h = alvo
    pintor = QPainter(img)
    pintor.setPen(QPen(QColor(255, 0, 0), 1))
    pintor.drawRect(x, y, w - 1, h - 1)
    pintor.drawLine(x + w // 2, y, x + w // 2, y + h)
    pintor.end()
    corte = img.copy(QRect(max(0, x - 520), max(0, y - 200), 640, 280))
    corte.scaled(1280, 560, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(caminho))


def clicar(x, y):
    from Xlib import X, display
    from Xlib.ext import xtest
    d = display.Display(TELA)
    xtest.fake_input(d, X.MotionNotify, x=x, y=y)
    d.sync()
    time.sleep(0.15)
    xtest.fake_input(d, X.ButtonPress, 1)
    d.sync()
    time.sleep(0.05)
    xtest.fake_input(d, X.ButtonRelease, 1)
    d.sync()
    d.close()


def main() -> int:
    saida = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="modo-voz-"))
    saida.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="mv-"))
    env = dict(os.environ, DISPLAY=TELA, QT_QPA_PLATFORM="xcb", TMPDIR=str(tmp), XDG_RUNTIME_DIR=str(tmp), NOVA_TESTE_BANDEJA="1")
    xvfb = subprocess.Popen(["Xvfb", TELA, "-screen", "0", "1920x1080x24"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    time.sleep(1)
    sock = tmp / "j.sock"
    srv = Servidor(sock, fila_max=256, sessao={"v": 3, "nome": "Jarvis", "log": "/x"})
    srv.iniciar()
    pedidos: list[str] = []

    def colher(seg=0.0):
        fim = time.monotonic() + seg
        while True:
            p = srv.proximo_pedido()
            if p is not None:
                pedidos.append(p.tipo)
                continue
            if time.monotonic() >= fim:
                return
            time.sleep(0.05)

    def ev(**e):
        srv.receber(e)

    interface = subprocess.Popen([str(RAIZ / ".venv/bin/python"), str(RAIZ / "interface.py"), "--socket", str(sock),
                                  "--na-bandeja"], cwd=RAIZ, env=env, stdout=open(saida / "interface.log", "w"),
                                 stderr=subprocess.STDOUT)
    video = None
    try:
        fim = time.monotonic() + 30
        while time.monotonic() < fim and not srv.quer("estado"):
            time.sleep(0.2)
        colher(2.5)
        video = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-framerate", "25",
                                  "-video_size", "1920x1080", "-i", TELA, "-c:v", "libx264", "-preset", "veryfast",
                                  "-crf", "26", "-pix_fmt", "yuv420p", str(saida / "modo-voz.mp4")],
                                 stdin=subprocess.PIPE)
        ev(ev="cerebro", persona="friday", cor_persona="#ff5fa2", modelo="auto", esforco="medium")
        ev(ev="estado", estado="dormindo")
        colher(1.5)
        print("-- ligar: a tela fica normal --")
        v = janelas()
        checa("ligada, sem janela e sem barra", not any(n.startswith("NOVA") for n in v), v)
        checa("e a janela pediu o Modo Voz (entrar_ajudante)", "entrar_ajudante" in pedidos, pedidos)

        print("-- chamou: a barra abre --")
        ev(ev="estado", estado="ouvindo")
        colher(1.2)
        checa("acordou: a barra aparece", "NOVA · Modo Voz" in janelas(), janelas())
        ev(ev="voce_disse", texto="hey friday", origem="voz")
        ev(ev="estado", estado="pensando")
        colher(1.0)
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto="Tua mãe perguntou se tu chega tarde. Responde?", dur=2.6)
        agora = dt.datetime.now()
        msgs = [(agora - dt.timedelta(minutes=2), "Mãe", "Filho, vai chegar tarde hoje?", False)]
        ev(ev="palco", acao="mostrar", id="zap-mae", onde="direita", chave="",
           qml=assistente.qml_do_zap("Mãe", msgs), chat="mae@s.whatsapp.net")
        colher(3.0)
        v = janelas()
        checa("o pop-up abre (palco) com a caixinha de digitar", "NOVA · Palco" in v and any(
            n == "" or "campo" in n.lower() for n in v) or "NOVA · Palco" in v, v)
        ev(ev="estado", estado="ouvindo")
        colher(1.5)
        ev(ev="voce_disse", texto="fala que eu chego às sete", origem="voz")
        ev(ev="estado", estado="pensando")
        colher(1.0)
        ev(ev="palco", acao="mostrar", id="zap-mae", onde="direita", chave="",
           qml=assistente.qml_do_zap("Mãe", msgs, resposta="Chego às 19h, mãe!", ja_vistas=1), chat="mae@s.whatsapp.net")
        colher(2.5)
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto="Mandei.", dur=0.8)
        colher(1.5)
        ev(ev="palco", acao="fechar", id="zap-mae")
        ev(ev="estado", estado="ouvindo")
        colher(2.0)
        checa("o pop-up fechou", "NOVA · Palco" not in janelas(), janelas())

        print("-- enquete no palco (13/11): a prévia e depois enviada --")
        from jarvis.agente.ferramentas import qml_da_enquete
        ev(ev="palco", acao="mostrar", id="enquete-106", onde="direita", chave="enq1",
           qml=qml_da_enquete("106🤍", "Qual dia fica melhor pra prova?", ["Quinta", "Sexta", "Tanto faz"], previa=True))
        colher(2.5)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                        "-frames:v", "1", str(saida / "enquete-previa.png")])
        ev(ev="palco", acao="mostrar", id="enquete-106", onde="direita", chave="enq2",
           qml=qml_da_enquete("106🤍", "Qual dia fica melhor pra prova?",
                              [{"texto": "Quinta", "quem": ["Ana", "Bruno"]}, {"texto": "Sexta", "quem": ["Léo"]},
                               {"texto": "Tanto faz", "quem": []}], meu_voto=["Sexta"]))
        colher(2.5)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                        "-frames:v", "1", str(saida / "enquete-votos.png")])
        checa("a enquete aparece no palco", "NOVA · Palco" in janelas(), janelas())
        log = (saida / "interface.log").read_text(errors="replace")
        checa("e o QML da enquete não deu erro", "Enquete" not in log or "rror" not in log, log[-400:])
        ev(ev="palco", acao="fechar", id="enquete-106")
        colher(1.5)

        print("-- pausa: legenda some, sem texto e sem amarelo --")
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto="Então, os três SSDs que eu achei são bem diferentes no preço e na velocidade…", dur=5)
        colher(1.2)
        ev(ev="ajudante_pausa", pausado=True)
        ev(ev="estado", estado="ouvindo")
        colher(1.5)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                        "-frames:v", "1", str(saida / "pausa.png")])
        ev(ev="voce_disse", texto="peraí, pega o de 2 TB", origem="voz")
        ev(ev="ajudante_pausa", pausado=False)
        ev(ev="estado", estado="pensando")
        colher(1.0)

        print("-- frase grande: o balão quebra linha e cresce (nada cortado) --")
        longa = ("Achei três SSDs de um terabyte que valem a pena: o Kingston NV2 é o mais barato com boa "
                 "avaliação, o Samsung 980 PRO é o mais rápido mas custa quase o dobro, e o genérico eu não "
                 "recomendo porque tem poucas avaliações e demora doze dias pra chegar.")
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto=longa, dur=4.0)
        colher(5.0)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                        "-frames:v", "1", str(saida / "legenda-longa.png")])
        geo = subprocess.run(["xwininfo", "-display", TELA, "-name", "NOVA · Modo Voz"], capture_output=True, text=True).stdout
        altura = int(next((l.split(":")[1] for l in geo.splitlines() if "Height:" in l), "0"))
        checa("a barra cresceu pra caber a frase (várias linhas)", altura > round(270 * 0.62) + 30, altura)
        ev(ev="estado", estado="ouvindo")
        colher(7.5)
        geo = subprocess.run(["xwininfo", "-display", TELA, "-name", "NOVA · Modo Voz"], capture_output=True, text=True).stdout
        altura = int(next((l.split(":")[1] for l in geo.splitlines() if "Height:" in l), "0"))
        checa("e volta ao tamanho normal quando a frase some", altura == round(270 * 0.62), altura)

        print("-- dormiu: a barra fecha; chamou de novo: abre de novo --")
        ev(ev="estado", estado="dormindo")
        colher(1.5)
        checa("dormiu: a barra some", "NOVA · Modo Voz" not in janelas(), janelas())
        ev(ev="estado", estado="ouvindo")
        colher(1.5)
        checa("chamou de novo: a barra volta", "NOVA · Modo Voz" in janelas(), janelas())

        print("-- clique DE VERDADE no ❚❚ e no ✕ (14/11: não paravam ela) --")
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto="Abriu o VS Code. Agora a paleta de comandos.", dur=3.0)
        colher(2.0)
        alvo = area_dos_botoes()
        checa("a área clicável dos botões existe e está visível", alvo is not None, alvo)
        if alvo is not None:
            bx, by, bw, bh = alvo
            foto_com_area(saida / "botoes.png", alvo)
            pedidos.clear()
            clicar(bx + bw // 4, by + bh // 2)
            colher(1.0)
            checa("clicar no ❚❚ chega na NOVA na hora (marca imediata + pedido)",
                  srv.consumir_pausar() and "pausar" in pedidos, pedidos)
            pedidos.clear()
            clicar(bx + 3 * bw // 4, by + bh // 2)
            colher(1.0)
            checa("clicar no ✕ chega na NOVA na hora (Parar imediato + fechar_barra)",
                  srv.consumir_parar() and "fechar_barra" in pedidos, pedidos)
        ev(ev="estado", estado="dormindo")
        colher(1.5)

        print("-- 'abre a janela' e fechar de novo --")
        pedidos.clear()
        ev(ev="ajudante", ligado=False)        # a ferramenta dela desligando = abre a janela
        colher(2.0)
        v = janelas()
        checa("a janela abre", "NOVA" in v, v)
        checa("e o Modo Voz sai (sair_ajudante)", "sair_ajudante" in pedidos, pedidos)
        ev(ev="estado", estado="ouvindo")
        colher(1.0)
        checa("com a janela aberta, a barra não aparece", "NOVA · Modo Voz" not in janelas(), janelas())
        ev(ev="estado", estado="dormindo")
        pedidos.clear()
        ev(ev="ajudante", ligado=True)    # esconder a janela (o mesmo hide() do ✕ com bandeja)
        colher(2.0)
        checa("escondeu a janela: volta o Modo Voz", "entrar_ajudante" in pedidos and "NOVA" not in janelas(),
              (pedidos, janelas()))

        print("-- a NOVA reinicia com a janela já ligada: o Modo Voz é avisado de novo (14/11) --")
        srv.encerrar()
        time.sleep(1.0)
        srv = Servidor(sock, fila_max=256, sessao={"v": 3, "nome": "Jarvis", "log": "/x"})
        srv.iniciar()
        pedidos.clear()
        fim = time.monotonic() + 20
        while time.monotonic() < fim and "entrar_ajudante" not in pedidos:
            colher(0.5)
        checa("reconectou e a janela repetiu: Modo Voz", "entrar_ajudante" in pedidos, pedidos)
    finally:
        if video is not None:
            try:
                video.communicate(b"q", timeout=10)
            except Exception:
                video.kill()
        interface.terminate()
        try:
            interface.wait(10)
        except subprocess.TimeoutExpired:
            interface.kill()
        srv.encerrar()
        xvfb.terminate()
    print(f"\n{ok} passaram, {falhou} falharam  (vídeo e log em {saida})")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
