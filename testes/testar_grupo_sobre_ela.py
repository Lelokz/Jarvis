"""Falaram SOBRE a Friday/Jarvis no grupo (13/11/2026): avisar o Léo só quando ele não
está vendo. Aqui só a parte fixa (o próprio Léo nunca vira aviso, e o pedido não diz
mais "que chamam você"); a parte de entender o contexto foi conferida com o modelo de
verdade em 4 cenários (Léo no papo com a Ana / só o Léo / Ana e Bruno sem ele / chamada
de verdade) — 4/4.

    .venv/bin/python testes/testar_grupo_sobre_ela.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from jarvis.grupo import familia as F  # noqa: E402

ok = falhou = 0


def checa(nome, cond):
    global ok, falhou
    ok, falhou = (ok + 1, falhou) if cond else (ok, falhou + 1)
    print(f"  {'PASSOU' if cond else 'FALHOU'}  {nome}")


agora = dt.datetime.now()
leo = F.Msg("Léo", "a Friday tá boa demais", agora, "", "eu")
ana = F.Msg("Ana", "a Friday é engraçada", agora, "", "5548111")
checa("só o Léo falou dela: não avisa", not F.avisar_sobre([leo]))
checa("outra pessoa falou: pode avisar (o contexto decide)", F.avisar_sobre([ana]))
checa("os dois: pode avisar (pela Ana)", F.avisar_sobre([leo, ana]))
fonte = (RAIZ / "jarvis/grupo/familia.py").read_text()
checa("o pedido não diz mais 'que chamam você'", "NOVAS que chamam você" not in fonte and "falando SOBRE" in fonte)
persona = (RAIZ / "jarvis/grupo/persona_grupo.md").read_text()
checa("a regra: só avisa o que ele não está vendo", "conversa em que ele não está" in persona)
checa("o 👀 não sai mais antes de entender (14/11)", "for m in chamadas:\n                self._olhar" not in fonte)
checa("ler/procurar pra entender não conta como 'é comigo'", {"Read", "Grep", "Bash"} <= F.SO_ENTENDENDO)
checa("'estar no papo' = falou nessa conversa AGORA (o 'na dúvida não avise' saiu)",
      "Na dúvida se ele está na conversa" not in persona and "nos últimos minutos" in persona)
print(f"\n{ok} passaram, {falhou} falharam")
sys.exit(1 if falhou else 0)
