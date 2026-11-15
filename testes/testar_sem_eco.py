"""O microfone sem eco (15/11/2026). Sem servidor de som de verdade: o _pulse é falso.

- Sem microfone escolhido nos Ajustes e com o sem eco existindo: a NOVA ouve por ele.
- Microfone escolhido nos Ajustes: vale a escolha dele.
- Sem o sem eco (processo fora): o padrão, como antes.
- A configuração: não vira padrão, sem ajuste de volume, referência = saída padrão.

    .venv/bin/python testes/testar_sem_eco.py
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import som  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


class Aparelho:
    def __init__(self, name):
        self.name = name


def com(fontes):
    class P:
        def sink_list(self):
            return [Aparelho("caixa")]

        def source_list(self):
            return [Aparelho(f) for f in fontes]

    @contextlib.contextmanager
    def falso():
        yield P()
    som._pulse = falso


def main() -> int:
    som.ESCOLHA = Path(tempfile.mkdtemp(prefix="sem-eco-", dir=os.environ.get("TMPDIR"))) / "som.json"
    os.environ.pop("PULSE_SOURCE", None)

    com(["fifine", "nova_sem_eco"])
    som.aplicar()
    checa("sem escolha + sem eco existindo: ouve pelo sem eco", os.environ.get("PULSE_SOURCE") == "nova_sem_eco",
          os.environ.get("PULSE_SOURCE"))
    checa("a escolha guardada não muda (segue 'padrão')", som.escolha()["entrada"] == "")

    som.ESCOLHA.write_text(json.dumps({"saida": "", "entrada": "fifine"}))
    som.aplicar()
    checa("microfone escolhido nos Ajustes: vale a escolha", os.environ.get("PULSE_SOURCE") == "fifine")

    som.ESCOLHA.write_text(json.dumps({"saida": "", "entrada": ""}))
    com(["fifine"])
    som.aplicar()
    checa("sem o sem eco: o padrão, como antes", "PULSE_SOURCE" not in os.environ)

    conf = (RAIZ / "sistema" / "nova-sem-eco.conf").read_text(encoding="utf-8")
    checa("referência = a saída padrão (sem criar outra)", "monitor.mode = true" in conf)
    checa("sem ajuste automático de volume", "webrtc.gain_control = false" in conf)
    checa("não vira o microfone padrão (prioridade 0)", "priority.session = 0" in conf)
    checa("o nome que aparece", 'node.description = "NOVA - microfone sem eco"' in conf)
    sh = (RAIZ / "jarvis.sh").read_text(encoding="utf-8")
    checa("só sobe com a marca (ativado com ele no PC)", 'if [ -f "$SEM_ECO_MARCA" ]' in sh)
    checa("e desliga junto com a NOVA", 'pkill -TERM -f "pipewire -c $SEM_ECO_CONF"' in sh)

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
