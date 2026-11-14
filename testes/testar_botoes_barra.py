"""Parar a NOVA no meio da tarefa (14/11/2026). O Léo pediu o Remote Control, ela narrou
cada clique sem parar e NADA a parava: nem "para"/"peraí"/"espera" (o microfone fica
fechado enquanto ela fala, e não sobrava brecha), nem o ❚❚ e o ✕ da barra (iam pra uma
fila que só era lida quando ela terminava). Só o Parar da janela funcionou.

- entre duas falas no meio da tarefa fica uma brecha de microfone aberto;
- o "para" e o "peraí" jogam fora a fala que esperava a brecha;
- o ❚❚ age na hora (pausa, cala, interrompe, sem "Parei." falado); de novo = continua;
- o ✕ para tudo e ela dorme (com tarefa: logo depois do fim, sem acordar de novo).

    .venv/bin/python testes/testar_botoes_barra.py
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

import assistente  # noqa: E402
from jarvis import ajudante as _aj  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402
from jarvis.ponte.servidor import Pedido  # noqa: E402
from testar_ciclo_eventos import Gravador, montar  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def novo(tmp):
    g = Gravador()
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, _, _, agente, _ = montar(tmp, g)
    agente.no_ajudante = True
    agente.dormir_ao_terminar = False
    agente.interrompeu = 0

    def interromper():
        agente.interrompeu += 1
    agente.interromper = interromper
    _aj.PAUSA.clear()
    return g, ciclo, agente


def ditas(g):
    return [e["texto"] for e in g.eventos if e["ev"] == "jarvis_disse"]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="botoes-"))
    q = contextlib.redirect_stdout(io.StringIO())

    print("-- a brecha entre as falas da tarefa --")
    g, ciclo, agente = novo(tmp)
    agente.ocupado = True
    ciclo._acordar_por_texto() if ciclo.estado is assistente.Estado.DORMINDO else None
    for t in ("Abriu o VS Code.", "Agora a paleta.", "Não achei."):
        agente.saidas.put(Saida("falar", t))
    with q:
        ciclo.atender_agente()
    checa("três falas seguidas: só a primeira sai de uma vez", [d for d in ditas(g) if d in
          ("Abriu o VS Code.", "Agora a paleta.", "Não achei.")] == ["Abriu o VS Code."], ditas(g))
    with q:
        ciclo.atender_agente()
    checa("logo depois, a próxima espera a brecha (microfone aberto)", "Agora a paleta." not in ditas(g)
          and ciclo._segurada is not None)
    checa("a brecha é de verdade (≥ 1 s)", assistente.ESCUTA_ENTRE_FALAS_S >= 1.0)
    ciclo._escuta_ate = 0
    with q:
        ciclo.atender_agente()
    checa("passou a brecha: sai a próxima, na ordem", "Agora a paleta." in ditas(g) and "Não achei." not in ditas(g))

    print("-- 'para' falado na brecha --")
    with q:
        ciclo._responder("para", origem="voz")
    checa("o 'para' interrompe a tarefa", agente.interrompeu == 1, agente.interrompeu)
    checa("e a fala que esperava a brecha não sai mais", ciclo._segurada is None)
    ciclo._escuta_ate = 0
    with q:
        ciclo.atender_agente()
    checa("(nada mais é falado depois do 'para')", "Não achei." not in ditas(g), ditas(g))

    print("-- 'peraí, ...' na brecha --")
    g, ciclo, agente = novo(tmp)
    agente.ocupado = True
    agente.saidas.put(Saida("falar", "Um."))
    agente.saidas.put(Saida("falar", "Dois."))
    with q:
        ciclo.atender_agente()
        ciclo.atender_agente()
        ciclo._responder("peraí, faz pelo menu", origem="voz")
    checa("o 'peraí' também joga fora a fala segurada", ciclo._segurada is None)
    checa("e o resto vira pedido pra ela", "peraí, faz pelo menu" in agente.chamadas, agente.chamadas)

    print("-- ❚❚ da barra --")
    g, ciclo, agente = novo(tmp)
    agente.ocupado = True
    agente.saidas.put(Saida("falar", "Um."))
    agente.saidas.put(Saida("falar", "Dois."))
    with q:
        ciclo.atender_agente()
        ciclo.atender_agente()
    apertou = [True]
    ciclo.pediu_pausar = lambda: apertou.pop() if apertou else False
    with q:
        cortou = ciclo._checar_parar()
    checa("❚❚ no meio da fala: corta a fala na hora", cortou is True)
    checa("pausa (a tela trava) e interrompe a tarefa", _aj.PAUSA.is_set() and agente.interrompeu == 1)
    checa("a fala segurada não sai", ciclo._segurada is None)
    checa("e o fim interrompido fica calado (sem 'Parei.' falado)", ciclo._parou_no_botao is True)
    agente.ocupado = False
    apertou.append(True)
    with q:
        ciclo._checar_parar()
    checa("❚❚ de novo: continua (manda 'continua' pra ela)", not _aj.PAUSA.is_set()
          and agente.chamadas and "continua" in agente.chamadas[-1], agente.chamadas)
    with q:
        ciclo.atender_pedido(Pedido("pausar", "", cliente=1, voz=False))
    checa("o pedido da fila depois do clique já tratado não pausa de novo", not _aj.PAUSA.is_set())

    print("-- 'espera' e depois 'continua', falados --")
    g, ciclo, agente = novo(tmp)
    agente.ocupado = True
    with q:
        ciclo._acordar_por_texto()
        ciclo._responder("espera", origem="voz")
    checa("'espera' pausa e interrompe", _aj.PAUSA.is_set() and agente.interrompeu == 1)
    agente.ocupado = False
    with q:
        ciclo._responder("continua", origem="voz")
    checa("'continua' vai pra ELA (não vira o comando da música)", agente.chamadas[-1:] == ["continua"],
          agente.chamadas)
    with q:
        ciclo._responder("espera", origem="voz")
        ciclo._responder("abre o bloco de notas", origem="voz")
    checa("ordem nova depois da pausa vai pra ela na hora, sem esperar continua", agente.chamadas[-1:] == ["abre o bloco de notas"]
          and not _aj.PAUSA.is_set(), agente.chamadas)

    print("-- ✕ da barra --")
    g, ciclo, agente = novo(tmp)
    with q:
        ciclo._acordar_por_texto()
    agente.ocupado = True
    with q:
        ciclo.atender_pedido(Pedido("fechar_barra", "", cliente=1, voz=False))
    checa("com tarefa: interrompe", agente.interrompeu >= 1, agente.interrompeu)
    checa("e dorme logo depois do fim (não acorda de novo com ele)", agente.dormir_ao_terminar is True)
    agente.ocupado = False
    agente.dormir_ao_terminar = False
    with q:
        ciclo.atender_agente()
        ciclo.atender_pedido(Pedido("fechar_barra", "", cliente=1, voz=False))
    checa("sem tarefa: dorme na hora (a barra fecha)", ciclo.estado is assistente.Estado.DORMINDO, ciclo.estado)

    print("-- a ponte marca o ❚❚ e o ✕ na hora --")
    from jarvis.ponte.servidor import Servidor
    srv = Servidor(tmp / "s.sock", fila_max=16, sessao={"v": 3, "nome": "Jarvis", "log": "/x"})
    srv._botao_pausar.clear()
    checa("a ponte tem o ❚❚ imediato", hasattr(srv, "consumir_pausar") and srv.consumir_pausar() is False)
    srv._botao_pausar.set()
    checa("e consome uma vez só", srv.consumir_pausar() is True and srv.consumir_pausar() is False)
    _aj.PAUSA.clear()
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
