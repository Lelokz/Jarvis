"""O Modo Ajudante da NOVA (12/11/2026): ela vê a tela e mexe com o cursor DELA.

Os olhos escolhidos pelo Léo (teste às cegas, "Jeito 2"): uma foto da tela e
VÁRIAS ações por olhada. As mãos são o cursor.py (a janela transparente onde
a setinha dela anda e clica), que sobe sozinho na primeira vez.
"""
from __future__ import annotations

import io
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from jarvis.ajudante.cursor import SOCKET

import threading

# A pausa do Modo Ajudante (etapa 4, refeita 13/11): "pausa" para o cursor no passo
# em que está e interrompe a tarefa, pra ele poder falar; a tela fica proibida até
# o "continua", que manda ela seguir dali.
PAUSA = threading.Event()

# 14/11/2026: duas NOVAs (a do PC e a do celular), um cursor só. Quem usou a tela por
# último e quando: se a outra está no meio de uma tarefa na tela, ela não atropela.
USO: dict[str, float] = {"pc": 0.0, "cel": 0.0}
TELA_EM_USO_S = 20.0


def usei(lado: str) -> None:
    import time
    USO[lado] = time.monotonic()


def outro_usando(lado: str) -> bool:
    """A outra NOVA mexeu na tela agora há pouco (está no meio de uma tarefa)?"""
    import time
    outro = "cel" if lado == "pc" else "pc"
    return time.monotonic() - USO.get(outro, 0.0) < TELA_EM_USO_S

# A Capri (14/12/2026): antes de cada clique/apontar, o corpo dela vai pra perto do alvo
# (o assistente liga isto: vira o evento "capri_mira" pra companheira).
AO_MIRAR = None

LARGURA_FOTO = 1280          # a foto que o cérebro vê (a tela de verdade é maior)
RAIZ = Path(__file__).resolve().parents[2]


def _conversar(pedido: dict, espera: float = 20.0) -> dict:
    if "digitar" in pedido:      # 16/12: digita no ritmo de gente; texto longo demora mais que 20 s
        espera = max(espera, 15 + len(pedido["digitar"]) * 0.12)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(espera)
        s.connect(str(SOCKET))
        s.sendall((json.dumps(pedido) + "\n").encode())
        return json.loads(s.makefile("rb").readline() or b"{}")


def no_ar() -> bool:
    try:
        return _conversar({"ping": True}, 2).get("ok") is True
    except OSError:
        return False


def garantir() -> None:
    """Sobe o cursor se ele não estiver no ar (processo separado, fica até a NOVA desligar)."""
    if no_ar():
        return
    log = open(RAIZ / "logs" / "cursor-ajudante.log", "ab")
    subprocess.Popen([sys.executable, "-m", "jarvis.ajudante.cursor"], cwd=str(RAIZ), stdout=log, stderr=log,
                     start_new_session=True)
    fim = time.monotonic() + 15
    while time.monotonic() < fim:
        if no_ar():
            return
        time.sleep(0.3)
    raise RuntimeError("o cursor da NOVA não subiu (logs/cursor-ajudante.log)")


def pedir(pedido: dict) -> dict:
    garantir()
    return _conversar(pedido)


def foto() -> tuple[bytes, float]:
    """A tela agora, em JPEG com LARGURA_FOTO de largura. Devolve (jpeg, escala), onde
    escala converte o ponto da foto pro ponto da tela de verdade."""
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage
    from Xlib import X, display
    d = display.Display()
    raiz = d.screen().root
    g = raiz.get_geometry()
    bruto = raiz.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
    img = QImage(bruto.data, g.width, g.height, QImage.Format_RGB32)
    escala = g.width / LARGURA_FOTO
    menor = img.scaled(LARGURA_FOTO, round(g.height / escala), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    buf = QBuffer(); buf.open(QIODevice.WriteOnly)
    menor.save(buf, "JPEG", 80)
    d.close()
    return bytes(buf.data()), escala


def esperar_ate(hora: str, lado: str = "pc") -> dict:
    """Segura até dar a hora do relógio (16/12/2026, tarefa marcada pras 4:04 em ponto). A
    ação seguinte sai um instante DEPOIS de virar, nunca antes."""
    import datetime as dt
    import re
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", hora)
    if not m or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3] or 0) > 59:
        return {"ok": False, "erro": "esperar_ate é HH:MM ou HH:MM:SS"}
    agora = dt.datetime.now()
    alvo = agora.replace(hour=int(m[1]), minute=int(m[2]), second=int(m[3] or 0), microsecond=0)
    if (alvo - agora).total_seconds() < -12 * 3600:      # 23:59 esperando 00:01
        alvo += dt.timedelta(days=1)
    elif (alvo - agora).total_seconds() > 12 * 3600:
        alvo -= dt.timedelta(days=1)
    falta = (alvo - agora).total_seconds()
    if falta > 600:
        return {"ok": False, "erro": f"faltam {falta / 60:.0f} min: só espero até 10 min (pra mais longe, use agendar)"}
    while (falta := (alvo - dt.datetime.now()).total_seconds() + 0.4) > 0:
        if PAUSA.is_set() and lado == "pc":
            return {"ok": False, "erro": "o Léo disse 'peraí' na espera: pare aqui"}
        usei(lado)
        time.sleep(min(0.2, falta))
    return {"ok": True}


def fazer(acoes: list[dict], escala: float, lado: str = "pc") -> list[str]:
    """Várias ações seguidas, com as coordenadas da FOTO. Devolve um resumo do que fez.
    A PAUSA (❚❚, peraí) é da NOVA do PC; a do celular segue (14/11)."""
    feito = []
    for a in acoes:
        if PAUSA.is_set() and lado == "pc":       # "pausa": para aqui (13/11; antes ficava esperando e travava a tarefa)
            feito.append("O Léo disse 'peraí' aqui: o resto não foi feito. Pare e fique quieta; a próxima fala dele manda.")
            break
        if "clicar" in a or "clicar_duplo" in a or "clicar_direito" in a or "clicar_meio" in a or "apontar" in a:
            chave = next(k for k in ("clicar", "clicar_duplo", "clicar_direito", "clicar_meio", "apontar") if k in a)
            x, y = (round(v * escala) for v in a[chave])
            if AO_MIRAR is not None and lado == "pc":
                try:
                    AO_MIRAR(x, y, chave)
                except Exception:  # noqa: BLE001 - o corpo dela nunca atrapalha a tarefa
                    pass
            if chave == "apontar":
                r = pedir({"apontar": [x, y]})
            else:
                r = pedir({"clicar": [x, y], "duplo": chave == "clicar_duplo",
                           "botao": 3 if chave == "clicar_direito" else 2 if chave == "clicar_meio" else 1})
        elif "arrastar" in a:
            x1, y1, x2, y2 = (round(v * escala) for v in a["arrastar"])
            if AO_MIRAR is not None and lado == "pc":
                try:
                    AO_MIRAR(x1, y1, "arrastar")
                except Exception:  # noqa: BLE001
                    pass
            r = pedir({"arrastar": [x1, y1, x2, y2]})
        elif "digitar" in a:
            r = pedir({"digitar": str(a["digitar"])})
        elif "tecla" in a:
            r = pedir({"tecla": str(a["tecla"])})
        elif "rolar" in a:
            r = pedir({"rolar": int(a["rolar"])})
        elif "rolar_lado" in a:
            r = pedir({"rolar": int(a["rolar_lado"]), "lado": True})
        elif "esperar_ate" in a:
            r = esperar_ate(str(a["esperar_ate"]), lado)
        elif "esperar" in a:
            time.sleep(min(3.0, float(a["esperar"])))
            r = {"ok": True}
        else:
            r = {"ok": False, "erro": f"ação desconhecida: {a}"}
        feito.append(f"{json.dumps(a, ensure_ascii=False)} -> {'ok' if r.get('ok') else r.get('erro')}")
        if not r.get("ok"):
            break
        if "esperar_ate" not in a:       # depois da espera, a ação sai na hora
            time.sleep(0.25)
        else:
            feito[-1] += f" (agora {time.strftime('%H:%M:%S')})"
    return feito


def cor(hexa: str) -> None:
    pedir({"cor": hexa})
