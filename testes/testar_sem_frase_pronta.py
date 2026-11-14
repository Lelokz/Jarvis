"""Nada de frase pronta na voz (14/11/2026, o Léo: "nunca mais frase automática; só as das
funções"). "Dorme", "para" e "peraí" não respondem mais "Tá bom."/"Parei."/"Pausei.":
vão pro Claude, que responde do jeito dela. Parar e pausar continuam NA HORA.

    .venv/bin/python testes/testar_sem_frase_pronta.py
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from testar_ciclo_eventos import Gravador, montar  # noqa: E402
from jarvis import ajudante as _aj  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402

ok = falhou = 0
PRONTAS = ("Tá bom.", "Tá bom!", "Parei.", "Parei!", "Pausei.")


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def novo():
    g = Gravador()
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, _, _, agente, _ = montar(Path(tempfile.mkdtemp(prefix="sem-pronta-")), g)
    agente.contextos = []
    agente.interrompido = 0
    original = agente.pedir

    def pedir(texto, origem="voz", contexto="", voz=None):
        agente.contextos.append(contexto)
        agente.ocupado = True
        original(texto, origem, contexto, voz)
    agente.pedir = pedir
    agente.interromper = lambda: setattr(agente, "interrompido", agente.interrompido + 1)
    agente.dormir_ao_terminar = False
    agente.no_ajudante = False
    ciclo.dormir = lambda motivo="": ciclo.__dict__.setdefault("dormiu", []).append(motivo)
    return g, ciclo, agente


def ditos(g):
    return [e["texto"] for e in g.eventos if e["ev"] == "jarvis_disse"]


def chega(ciclo, agente, saida):
    agente.saidas.put(saida)
    if saida.tipo == "fim":
        agente.ocupado = False
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.atender_agente()


def main() -> int:
    _aj.PAUSA.clear()
    print("-- D1. 'dorme' parada: vai pro Claude, ela responde e dorme --")
    g, ciclo, agente = novo()
    ciclo._responder("dorme", origem="texto")
    checa("nenhum 'Tá bom' pronto", not any(d in PRONTAS for d in ditos(g)), ditos(g))
    checa("o pedido foi pro Claude com a nota de dormir",
          agente.chamadas == ["dorme"] and "DORMIR" in agente.contextos[-1], agente.contextos)
    checa("marcada pra dormir quando a resposta acabar", agente.dormir_ao_terminar is True)

    print("-- D2. 'dorme' no meio de uma tarefa: entra na tarefa (termina e dorme) --")
    g, ciclo, agente = novo()
    agente.ocupado = True
    ciclo._responder("pode dormir", origem="texto")
    checa("entra na tarefa, sem frase pronta e sem dormir já",
          agente.chamadas == ["pode dormir"] and not ditos(g) and not ciclo.__dict__.get("dormiu"), ditos(g))
    checa("a nota diz pra terminar e depois dormir", "termina e depois dorme" in agente.contextos[-1])

    print("-- D3. o Claude falhou depois do 'dorme': avisa (função) e dorme mesmo assim --")
    g, ciclo, agente = novo()
    ciclo._responder("dorme", origem="texto")
    chega(ciclo, agente, Saida("erro", texto="offline"))
    checa("dormiu", ciclo.__dict__.get("dormiu") == ["você pediu"], ciclo.__dict__.get("dormiu"))

    print("-- P1. 'para' no meio da tarefa: para NA HORA e ela mesma conta --")
    g, ciclo, agente = novo()
    agente.ocupado = True
    ciclo._responder("para", origem="texto")
    checa("interrompeu na hora", agente.interrompido == 1)
    chega(ciclo, agente, Saida("fim", texto="", interrompido=True))
    checa("nenhum 'Parei' pronto", not any(d in PRONTAS for d in ditos(g)), ditos(g))
    checa("pediu pro Claude contar o que parou (sem retomar)",
          len(agente.contextos) == 1 and "PARAR" in agente.contextos[0] and "NÃO retome" in agente.contextos[0],
          agente.contextos)
    chega(ciclo, agente, Saida("fim", texto="Parei de mexer na planilha, beleza."))
    checa("e a fala DELA sai", ditos(g)[-1:] == ["Parei de mexer na planilha, beleza."], ditos(g))

    print("-- P2. 'peraí' no meio da tarefa: pausa NA HORA e ela mesma diz que espera --")
    g, ciclo, agente = novo()
    agente.ocupado = True
    ciclo._responder("peraí", origem="texto")
    checa("pausou e interrompeu na hora", _aj.PAUSA.is_set() and agente.interrompido == 1)
    checa("sem 'Pausei' pronto", not any(d in PRONTAS for d in ditos(g)), ditos(g))
    chega(ciclo, agente, Saida("fim", texto="", interrompido=True))
    checa("pediu pro Claude dizer que está esperando",
          agente.contextos and "PAUSOU" in agente.contextos[-1] and "NÃO continue" in agente.contextos[-1],
          agente.contextos)
    _aj.PAUSA.clear()

    print("-- P3. os botões continuam calados --")
    g, ciclo, agente = novo()
    agente.ocupado = True
    ciclo._parar_tudo()
    chega(ciclo, agente, Saida("fim", texto="", interrompido=True))
    checa("botão Parar: nada falado e nada pedido ao Claude",
          agente.contextos == [] and not [e for e in g.eventos if e["ev"] == "voz"], agente.contextos)

    print("-- C1. o app: parar pelo botão não fala 'Parei' --")
    from jarvis import lado_celular
    fonte = Path(lado_celular.__file__).read_text()
    checa("o lado do celular não usa mais o 'parei' pronto", "persona_cfg, \"parei\"" not in fonte)

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
