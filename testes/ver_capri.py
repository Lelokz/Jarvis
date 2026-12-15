"""Teste VISUAL da Capri (etapa 5, 14/12/2026): a janela de verdade (interface.py)
numa tela virtual (Xvfb :78), com a ponte de teste e os sentidos FALSOS (as
janelas e o mouse vêm de um arquivo; testes/capri_janelas_falsas.py desenha as
mesmas janelas). Grava um vídeo, tira fotos e confere:

- Capri + Modo Voz: ela aparece sentada na borda da janela ativa (sem barra);
- falando: balão com a legenda; a janela mexe: ela vai junto;
- a ativa vira maximizada: ela teleporta pra beira da barra de tarefas;
- o mouse chega perto: ela acena; ele AGARRA (clique e arrasto de verdade, XTest
  na tela virtual): fica pendurada; solta: cai e pousa;
- a janela onde ela está fecha: ela cai;
- ele digitando: ela sai e a barra (a da Capri, com o busto) abre quando acorda;
- o cursor dela vai clicar (capri_mira): ela aparece perto e aponta;
- trocou pra Friday: ela some; nenhum erro de QML no log.

    ./contido.sh -m 1200M -t 400 .venv/bin/python testes/ver_capri.py [pasta]
Nunca na tela do Léo e sem som.
"""
from __future__ import annotations

import json
import re
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis.ponte.servidor import Servidor  # noqa: E402

TELA = ":78"
ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def mapeadas() -> dict[str, tuple[int, int, int, int]]:
    """As janelas VISÍVEIS da tela virtual: título -> (x, y, w, h)."""
    import re
    r = subprocess.run(["xwininfo", "-display", TELA, "-root", "-tree"], capture_output=True, text=True).stdout
    vis = {}
    for linha in r.splitlines():
        m = re.search(r'(0x[0-9a-f]+) "([^"]*)".*?(\d+)x(\d+)\+-?\d+\+-?\d+\s+\+(-?\d+)\+(-?\d+)', linha)
        if not m:
            continue
        info = subprocess.run(["xwininfo", "-display", TELA, "-id", m[1]], capture_output=True, text=True).stdout
        if "IsViewable" in info:
            vis[m[2]] = (int(m[5]), int(m[6]), int(m[3]), int(m[4]))
    return vis


def foto(caminho: Path) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1920x1080", "-i", TELA,
                    "-frames:v", "1", "-threads", "1", str(caminho)])


def main() -> int:
    saida = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="capri-"))
    saida.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="cp-"))
    falsos = tmp / "sentidos.json"
    estado_s = {"janelas": [], "mouse": [1700, 900], "semTecla": 999, "semMexer": 30, "semNada": 30}

    def sentir(**mudou):
        estado_s.update(mudou)
        falsos.write_text(json.dumps(estado_s))

    def onde():
        """O último lugar dela (a companheira escreve no log a cada chegada/pouso)."""
        linhas = [l for l in (saida / "interface.log").read_text(errors="replace").splitlines() if "capri: " in l]
        if not linhas:
            return None
        m = re.search(r"capri: (lugar|pousou) (\{.*\}) em (-?\d+),(-?\d+)", linhas[-1])
        return (json.loads(m[2]), int(m[3]), int(m[4])) if m else None

    def apoiada(o, janelas):
        """Nunca no ar: em cima da borda de uma janela (sentada ou de pé) ou de pé no chão (1040)."""
        if o is None:
            return False
        l, x, y = o
        if l["jan"] == 0:
            return l["modo"] == "empe" and y == 1040 and 40 <= x <= 1880
        j = next((j for j in estado_s["janelas"] if j["id"] == l["jan"]), None)
        if j is None or y != j["y"] or not (j["x"] <= x <= j["x"] + j["w"] and 40 <= x <= 1880):
            return False
        # a borda tem que estar À VISTA: nenhuma janela por cima naquele ponto (a lista vai de baixo pra cima)
        lista = estado_s["janelas"]
        em = [k for k in lista if k["x"] <= x < k["x"] + k["w"] and k["y"] <= y + 4 < k["y"] + k["h"]]
        return bool(em) and em[-1]["id"] == j["id"]

    jan_codigo = {"id": 11, "x": 320, "y": 330, "w": 980, "h": 600, "ativa": True, "maximizada": False, "cheia": False,
                  "programa": "code", "titulo": "capri.py — VS Code"}
    jan_brave = {"id": 12, "x": 0, "y": 0, "w": 1920, "h": 1040, "ativa": False, "maximizada": True, "cheia": False,
                 "programa": "Brave-browser", "titulo": "YouTube — Brave"}
    jan_pasta = {"id": 13, "x": 1180, "y": 640, "w": 640, "h": 360, "ativa": False, "maximizada": False, "cheia": False,
                 "programa": "nemo", "titulo": "Downloads"}
    sentir(janelas=[dict(jan_brave), dict(jan_pasta), dict(jan_codigo)])

    env = dict(os.environ, DISPLAY=TELA, QT_QPA_PLATFORM="xcb", TMPDIR=str(tmp), XDG_RUNTIME_DIR=str(tmp),
               NOVA_TESTE_BANDEJA="1", JARVIS_SENTIDOS_FALSOS=str(falsos))
    xvfb = subprocess.Popen(["Xvfb", TELA, "-screen", "0", "1920x1080x24"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    time.sleep(1)
    # Um gerenciador com composição (xrender): sem ele, o transparente sai PRETO na foto.
    gerente = subprocess.Popen(["metacity", "--compositor=xrender", "--sm-disable"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    palco = subprocess.Popen([str(RAIZ / ".venv/bin/python"), str(RAIZ / "testes/capri_janelas_falsas.py"), str(falsos)],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

    def falar(texto, dur):
        ev(ev="estado", estado="falando")
        ev(ev="fala_trecho", texto=texto, dur=dur)
        fim = time.monotonic() + dur
        i = 0
        while time.monotonic() < fim:
            ev(ev="fala_nivel", v=round(0.35 + 0.6 * abs(__import__("math").sin(i * 0.9)), 2))
            i += 1
            colher(0.1)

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
                                  "-crf", "24", "-threads", "2", "-pix_fmt", "yuv420p", str(saida / "capri.mp4")], stdin=subprocess.PIPE)
        print("-- Jarvis: nada da Capri --")
        ev(ev="cerebro", persona="jarvis", cor_persona="", modelo="auto", esforco="medium")
        ev(ev="estado", estado="dormindo")
        colher(1.5)
        checa("com o Jarvis, a Capri não aparece", "NOVA · Capri (pegar)" not in mapeadas(), list(mapeadas()))

        print("-- chamou a Capri: ela aparece sentada na borda da janela ativa --")
        ev(ev="cerebro", persona="capri", cor_persona="", modelo="auto", esforco="medium")
        ev(ev="estado", estado="ouvindo")
        fim_espera = time.monotonic() + 8  # PC carregado: espera ela entrar de verdade
        while time.monotonic() < fim_espera and "NOVA · Capri (pegar)" not in mapeadas():
            colher(0.3)
        colher(0.5)
        v = mapeadas()
        checa("a Capri está na tela", "NOVA · Capri (pegar)" in v, list(v))
        checa("e a barra NÃO abre (ela fala pelo balão)", "NOVA · Modo Voz" not in v, list(v))
        p = v.get("NOVA · Capri (pegar)")
        if p is None:
            print(subprocess.run(["xwininfo", "-display", TELA, "-root", "-tree"], capture_output=True, text=True).stdout[:3000])
        o = onde()
        checa("ela escolheu um lugar apoiado (borda de janela ou chão, nunca no ar)",
              apoiada(o, [jan_codigo, jan_pasta]), o)
        foto(saida / "01-sentada-na-janela.png")
        ev(ev="voce_disse", texto="capri, o que tu acha desse código?", origem="voz")
        ev(ev="estado", estado="pensando")
        colher(1.2)
        foto(saida / "02-pensando.png")
        falar("Sinceramente? Tá parecendo espaguete. Mas espaguete que funciona, então tá valendo.", 4.0)
        foto(saida / "03-falando.png")
        ev(ev="estado", estado="dormindo")
        colher(1.0)

        print("-- a janela anda: se ela está nela, vai junto --")
        o = onde()
        na_codigo = o is not None and o[0]["jan"] == 11
        p0 = mapeadas().get("NOVA · Capri (pegar)")
        for i in range(12):
            jan_codigo["x"] = 320 + i * 20; jan_codigo["y"] = 330 - i * 5
            sentir(janelas=[dict(jan_brave), dict(jan_pasta), dict(jan_codigo)])
            colher(0.08)
        colher(1.0)
        p = mapeadas().get("NOVA · Capri (pegar)")
        if na_codigo:
            checa("estava na janela: foi junto (andou o mesmo que ela)",
                  p is not None and p0 is not None and abs((p[0] - p0[0]) - 220) < 30 and abs((p[1] - p0[1]) + 55) < 30, (p0, p))
        else:
            checa("não estava nessa janela: continuou apoiada", apoiada(onde(), [jan_codigo, jan_pasta]), onde())
        foto(saida / "04-janela-andou.png")

        print("-- o mouse dele chega perto: ela acena --")
        cab = (p[0] + p[2] // 2, p[1] + 40) if p else (1500, 300)
        sentir(mouse=[cab[0] - 90, cab[1] + 30], semMexer=0.1)
        colher(1.6)
        foto(saida / "05-acenando-pro-mouse.png")
        sentir(mouse=[1700, 900])

        print("-- ele agarra e arrasta (de verdade, XTest na tela virtual) --")
        from Xlib import X, display
        from Xlib.ext import xtest
        d = display.Display(TELA)
        p = mapeadas().get("NOVA · Capri (pegar)")
        if p:
            gx, gy = p[0] + p[2] // 2, p[1] + p[3] // 3
            xtest.fake_input(d, X.MotionNotify, x=gx, y=gy); d.sync(); time.sleep(0.2)
            xtest.fake_input(d, X.ButtonPress, 1); d.sync(); time.sleep(0.1)
            for i in range(30):
                xtest.fake_input(d, X.MotionNotify, x=gx - i * 18, y=gy - i * 4 + int(30 * __import__("math").sin(i / 3)))
                d.sync(); time.sleep(0.03)
            colher(0.2)
            v = mapeadas()
            foto(saida / "06-agarrada.png")
            checa("agarrada: o pegador vira a tela inteira (segura)", v.get("NOVA · Capri (pegar)", (0, 0, 0, 0))[2] == 1920,
                  v.get("NOVA · Capri (pegar)"))
            for i in range(8):
                xtest.fake_input(d, X.MotionNotify, x=gx - 540 - i * 30, y=gy - 120); d.sync(); time.sleep(0.016)
            xtest.fake_input(d, X.ButtonRelease, 1); d.sync()
            colher(0.25)
            foto(saida / "07-caindo.png")
            colher(1.5)
            foto(saida / "08-pousou.png")
            p2 = mapeadas().get("NOVA · Capri (pegar)")
            checa("soltou: caiu e pousou (o pegador voltou pro tamanho dela)", p2 is not None and p2[2] < 200, p2)
        else:
            checa("achou o pegador pra agarrar", False, mapeadas())
        colher(3.5)
        foto(saida / "09-voltou-pra-janela.png")

        print("-- 15/12: arrasto BRUSCO (rajadas sem pausa, como no PC carregado): nunca cai pra sempre --")
        p = mapeadas().get("NOVA · Capri (pegar)")
        if p:
            gx, gy = p[0] + p[2] // 2, p[1] + p[3] // 3
            xtest.fake_input(d, X.MotionNotify, x=gx, y=gy); d.sync(); time.sleep(0.2)
            xtest.fake_input(d, X.ButtonPress, 1); d.sync(); time.sleep(0.1)
            for i in range(400):  # sem pausa nenhuma: vários movimentos no mesmo milissegundo
                xtest.fake_input(d, X.MotionNotify, x=200 + (i * 97) % 1500, y=100 + (i * 53) % 700)
            d.sync(); time.sleep(0.4)
            xtest.fake_input(d, X.ButtonRelease, 1); d.sync()
            colher(4.5)
            foto(saida / "09b-depois-do-arrasto-brusco.png")
            o = onde()
            checa("arrasto brusco: terminou apoiada (sem cair pra sempre)", apoiada(o, [jan_codigo, jan_pasta]), o)
            p2 = mapeadas().get("NOVA · Capri (pegar)")
            checa("arrasto brusco: o pegador voltou pro tamanho dela", p2 is not None and p2[2] < 200, p2)
        colher(1.0)

        print("-- a ativa vira a maximizada: ela vai pra beira da barra de tarefas --")
        jan_codigo["ativa"] = False; jan_brave["ativa"] = True
        sentir(janelas=[dict(jan_pasta), dict(jan_codigo), dict(jan_brave)])
        colher(1.7)
        foto(saida / "10-teleporte.png")
        colher(1.2)
        foto(saida / "11-na-barra-de-tarefas.png")
        p = mapeadas().get("NOVA · Capri (pegar)")
        o = onde()
        checa("continua apoiada (sentada só em janela; no chão, de pé)", apoiada(o, [jan_codigo, jan_pasta]), o)
        if o and o[0]["jan"] == 0:
            checa("no chão: de pé com o corpo todo à vista (acima da barra de tarefas)",
                  p is not None and 560 < p[1] and p[1] + p[3] < 1040, p)

        print("-- janela encostada na direita da tela: pernas nunca pra fora da tela --")
        jan_beira = {"id": 77, "x": 940, "y": 420, "w": 980, "h": 520, "ativa": True, "maximizada": False,
                     "cheia": False, "programa": "code", "titulo": "beira.py — VS Code"}
        jan_brave["ativa"] = False
        sentir(janelas=[dict(jan_pasta), dict(jan_codigo), dict(jan_brave), dict(jan_beira)])
        colher(3.0)
        foto(saida / "11b-janela-na-beira.png")
        o = onde()
        checa("apoiada e longe da beira da tela", apoiada(o, [jan_codigo, jan_pasta, jan_beira]), o)
        if o and o[0]["modo"] == "sentada" and o[1] > 1700:
            checa("sentada perto da beira direita: olha pra dentro", o[0].get("lado") == "esq", o)
        sentir(janelas=[dict(jan_pasta), dict(jan_codigo), dict(jan_brave)])
        colher(2.0)

        print("-- a janela onde ela está fecha: ela cai --")
        jan_brave["ativa"] = False; jan_pasta["ativa"] = True
        sentir(janelas=[dict(jan_brave), dict(jan_codigo), dict(jan_pasta)])
        colher(3.0)
        foto(saida / "12-na-pasta.png")
        o = onde()
        dela = o[0]["jan"] if o else 0
        print(f"     ela está em: {o}")
        sentir(janelas=[dict(j) for j in (jan_brave, jan_codigo, jan_pasta) if j["id"] != dela])
        colher(0.3)
        foto(saida / "13-janela-fechou-caindo.png")
        colher(1.5)
        foto(saida / "14-pousou-depois-de-cair.png")
        if dela:
            o = onde()
            checa("a janela dela fechou: caiu e ficou apoiada", o is not None and apoiada(o, [jan_codigo, jan_pasta])
                  and o[0]["jan"] != dela, o)
        sentir(janelas=[dict(jan_brave), dict(jan_codigo), dict(jan_pasta)])

        print("-- ele começa a digitar: ela sai; chamou: a barra da Capri abre --")
        sentir(semTecla=0.1)
        for _ in range(12):
            sentir(semTecla=0.1); colher(0.25)
        colher(1.0)
        checa("digitando: a companheira sai", "NOVA · Capri (pegar)" not in mapeadas(), list(mapeadas()))
        ev(ev="estado", estado="ouvindo")
        colher(1.6)
        checa("chamou digitando: abre a BARRA", "NOVA · Modo Voz" in mapeadas(), list(mapeadas()))
        foto(saida / "15-barra-ouvindo.png")
        ev(ev="voce_disse", texto="capri, fecha isso", origem="voz")
        ev(ev="estado", estado="pensando")
        colher(1.5)
        foto(saida / "16-barra-pensando.png")
        falar("Fechei. E para de abrir trinta abas, Léo.", 2.6)
        foto(saida / "17-barra-falando.png")
        ev(ev="estado", estado="dormindo")
        colher(1.5)

        print("-- o cursor dela vai clicar: ela aparece perto e aponta --")
        ev(ev="estado", estado="pensando")
        ev(ev="capri_mira", x=1500, y=820, acao="clicar")
        colher(1.4)
        foto(saida / "18-apontando-pro-clique.png")
        checa("trabalhando: ela aparece mesmo com ele digitando antes", "NOVA · Capri (pegar)" in mapeadas(), list(mapeadas()))
        o = onde()
        checa("foi pra perto do alvo do clique, apoiada", o is not None and apoiada(o, [jan_codigo, jan_pasta])
              and abs(o[1] - 1500) < 400 and abs(o[2] - 820) < 450, o)
        ev(ev="estado", estado="dormindo")
        sentir(semTecla=999)
        colher(2.0)

        print("-- trocou pra Friday: a Capri some --")
        ev(ev="cerebro", persona="friday", cor_persona="#ff5fa2", modelo="auto", esforco="medium")
        colher(1.5)
        checa("Friday: sem Capri na tela", "NOVA · Capri" not in mapeadas(), list(mapeadas()))
        log = (saida / "interface.log").read_text(errors="replace")
        erros = [l for l in log.splitlines() if any(k in l for k in ("Error", "rror:", "TypeError", "ReferenceError", "Cannot", "Unable"))]
        checa("nenhum erro de QML no log", not erros, "\n".join(erros[:12]))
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
        palco.terminate()
        gerente.terminate()
        srv.encerrar()
        xvfb.terminate()
    print(f"\n{ok} passaram, {falhou} falharam  (vídeo, fotos e log em {saida})")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
