"""Os lembretes do número da NOVA (14/11/2026): a cada 10 dias abrir o WhatsApp Business
(só depois de pareado) e todo dia 10 a assinatura. Em pasta temporária, sem tela.

    .venv/bin/python testes/testar_lembretes_nova.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis.nucleo import lembretes_nova as L, whatsapp_nova  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def main() -> int:
    d = dt.datetime
    print("-- A. abrir o WhatsApp Business --")
    av, e = L.devidos(d(2026, 11, 20, 12), {}, pareada=False)
    checa("sem o número pareado: nada (e nada anotado)", av == [] and "abrir" not in e)
    av, e = L.devidos(d(2026, 11, 20, 12), {}, pareada=True)
    checa("pareou: começa a contar, sem avisar", av == [] and e["abrir"].startswith("2026-11-20"))
    av, e2 = L.devidos(d(2026, 11, 29, 12), e, pareada=True)
    checa("9 dias: ainda não", av == [])
    av, e3 = L.devidos(d(2026, 11, 30, 12), e, pareada=True)
    checa("10 dias: avisa", len(av) == 1 and "WhatsApp Business" in av[0][1], av)
    av, _ = L.devidos(d(2026, 11, 30, 12, 30), e3, pareada=True)
    checa("e não repete no mesmo dia", av == [])

    print("-- P. dia 10: a assinatura --")
    av, e = L.devidos(d(2026, 12, 10, 8), {}, pareada=False)
    checa("de madrugada/cedo: espera as 9h", av == [])
    av, e = L.devidos(d(2026, 12, 10, 9, 5), {}, pareada=False)
    checa("dia 10, 9h: avisa (mesmo sem o número pareado)", len(av) == 1 and "dia 10" in av[0][1], av)
    av, e = L.devidos(d(2026, 12, 10, 15), e, pareada=False)
    checa("uma vez por mês", av == [])
    av, _ = L.devidos(d(2027, 1, 10, 10), e, pareada=False)
    checa("no mês seguinte, de novo", len(av) == 1)
    av, _ = L.devidos(d(2026, 12, 11, 10), {}, pareada=False)
    checa("outro dia: nada", av == [])

    print("-- V. verificar: grava a notificação do app e o estado --")
    tmp = Path(tempfile.mkdtemp(prefix="lembretes-", dir=os.environ.get("TMPDIR")))
    whatsapp_nova.PASTA = tmp / "sem-ponte"
    nov = tmp / "novidades.jsonl"
    avisos = L.verificar(d(2026, 12, 10, 10), estado_arq=tmp / "lembretes.json", novidades=nov, tela=False)
    linhas = [json.loads(l) for l in nov.read_text().splitlines()]
    checa("a notificação vai pro app", len(avisos) == 1 and linhas[0]["titulo"] == "Assinatura da NOVA", linhas)
    checa("o estado fica guardado", json.loads((tmp / "lembretes.json").read_text())["pagar"] == "2026-12")

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
