"""Fala antes de fazer (14/11/2026). O Léo: "eu pedi abre o VS Code, ela abre e só
depois fala 'vou abrir o VS Code'". A frase e o clique saem juntos do Claude e a voz
leva uns segundos pra ficar pronta. Agora o porteiro (PreToolUse) espera a voz da
frase COMEÇAR a tocar antes de uma ação que se vê. Ele preferiu lento e certo.

    .venv/bin/python testes/testar_fala_antes.py
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import queue
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis import ajudante as _aj  # noqa: E402
from jarvis.agente import agente as A  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def falso(carregando=lambda: False, vistas=("t1",)):
    return types.SimpleNamespace(saidas=queue.Queue(), voz_carregando=carregando, lado="pc",
                                 _ferramentas_vistas=set(vistas))


def esperar(obj, nome="mcp__jarvis__tela_fazer", ident="t1"):
    t = time.monotonic()
    asyncio.run(A.Agente._esperar_a_voz(obj, nome, ident))
    return time.monotonic() - t


def depois(seg, f):
    threading.Timer(seg, f).start()


def main() -> int:
    _aj.PAUSA.clear()
    print("-- o porteiro espera a voz começar --")
    o = falso()
    checa("sem fala pendente: a ação vai na hora", esperar(o) < 0.1)
    o.saidas.put(Saida("frase", "Vou abrir o VS Code."))
    depois(0.4, lambda: o.saidas.get_nowait())
    d = esperar(o)
    checa("frase na fila: o clique espera ela sair da fila", 0.35 < d < 1.0, round(d, 2))
    estado = {"c": True}
    o = falso(lambda: estado["c"])
    depois(0.5, lambda: estado.update(c=False))
    d = esperar(o)
    checa("voz sendo gerada: espera COMEÇAR a tocar (não terminar)", 0.45 < d < 1.0, round(d, 2))
    o = falso(lambda: True)
    checa("olhar a tela não espera nada", esperar(o, "mcp__jarvis__tela_olhar") < 0.1)
    checa("ler arquivo não espera nada", esperar(o, "Read") < 0.1)
    antigo = A.ESPERA_DA_VOZ_S
    A.ESPERA_DA_VOZ_S = 0.5
    d = esperar(o)
    A.ESPERA_DA_VOZ_S = antigo
    checa("a voz travou: o teto solta a ação (nunca fica presa)", 0.45 < d < 1.0, round(d, 2))
    _aj.PAUSA.set()
    d = esperar(o)
    _aj.PAUSA.clear()
    checa("pausada (❚❚/peraí): não fica esperando", d < 0.1, round(d, 2))
    o = falso(vistas=())
    o.saidas.put(Saida("frase", "Vou clicar."))

    def chegou():
        o._ferramentas_vistas.add("t1")
        o.saidas.get_nowait()
    depois(0.3, chegou)
    d = esperar(o)
    checa("o porteiro chegou antes do texto ser lido: espera o texto e a voz", 0.25 < d < 1.0, round(d, 2))
    checa("o teto é de verdade e generoso (10 s)", A.ESPERA_DA_VOZ_S == 10.0)
    checa("Bash e palco esperam (o Léo vê)", "Bash" not in A.SEM_ESPERA_DA_VOZ
          and "mcp__jarvis__palco" not in A.SEM_ESPERA_DA_VOZ and "mcp__jarvis__whatsapp_mandar" not in A.SEM_ESPERA_DA_VOZ)

    print("-- o corpo diz quando a voz ainda não começou --")
    from testar_ciclo_eventos import Gravador, montar
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, _, _, agente, _ = montar(Path(tempfile.mkdtemp(prefix="fala-antes-")), Gravador())
    checa("o agente recebe o sinal do corpo", agente.voz_carregando == ciclo._voz_carregando)
    checa("parada: nada carregando", ciclo._voz_carregando() is False)
    ciclo._ditas = 1
    checa("frase entregue ao locutor e sem som ainda: carregando", ciclo._voz_carregando() is True)
    ciclo._comecadas = 1
    checa("o som dela começou: libera", ciclo._voz_carregando() is False)
    ciclo._segurada = Saida("falar", "Agora a paleta.")
    checa("fala esperando a brecha do microfone: ainda não começou", ciclo._voz_carregando() is True)
    ciclo._segurada = None
    ciclo._sintetizando = True
    checa("fala inteira sendo gerada: carregando", ciclo._voz_carregando() is True)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
