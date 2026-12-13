"""Sem o chip da NOVA pareado, nada do número dela aparece pro agente (16/11/2026).

O Léo: tudo do número próprio só entra em ação depois do chip. Antes disso a NOVA
lia as regras do número dela, tentava mandar "pela_nova" e dizia que "a ponte dela"
estava com erro."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.agente import agente as ag, ferramentas as fe  # noqa: E402

ok = falhou = 0


def checa(nome, cond):
    global ok, falhou
    print(f"  {'PASSOU' if cond else 'FALHOU'}  {nome}")
    ok, falhou = ok + bool(cond), falhou + (not cond)


class W:
    nova = None


class A:
    nome = "Jarvis"


for chip in (False, True):
    w = W()
    w.nova = object() if chip else None
    a = A()
    a.whatsapp = w
    txt = ag.Agente._instrucoes(a)
    tem = "com chip" if chip else "sem chip"
    checa(f"{tem}: regras do número da NOVA {'aparecem' if chip else 'somem'}", ("O número da NOVA" in txt) == chip)
    checa(f"{tem}: pelo_meu {'aparece' if chip else 'some'} das regras", ("pelo_meu" in txt) == chip)
    checa(f"{tem}: o resto das regras fica", "## Nunca frase pronta" in txt)
    checa(f"{tem}: quem-é do privado {'existe' if chip else 'não existe'}",
          len(fe._ferramentas_da_pasta(w)) == (3 if chip else 2))

fonte = Path(fe.__file__).read_text()
checa("pelo_meu só entra na ferramenta de mandar com o chip",
      '**({"pelo_meu": bool, "quem": str} if _com_nova else {})' in fonte)
print(f"\n{ok} passaram, {falhou} falharam")
