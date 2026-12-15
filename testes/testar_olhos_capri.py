"""As regras dos olhos da Capri (jarvis/capri/olhos.py), sem X e sem gastar limite.

    .venv/bin/python testes/testar_olhos_capri.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.capri import olhos as O  # noqa: E402

falhas = 0


def confere(nome: str, ok: bool) -> None:
    global falhas
    print(("  PASSOU  " if ok else "  FALHOU  ") + nome)
    falhas += not ok


perguntas: list[str] = []
resposta = ["Trinta abas de novo, Léo? Fecha isso aí."]
o = O.Olhos(lambda *_: True, "claude", perguntar=lambda jpeg, t: (perguntas.append(t), resposta[0])[1],
            foto=lambda: b"jpeg")

t = 1000.0
confere("primeiro programa não conta como troca", o.motivo(t, "code", "x.py", 0, False) is None)
confere("troca recente ainda não", o.motivo(t + 2, "brave", "YouTube", 0, False) is None)
m = o.motivo(t + 9, "brave", "YouTube", 0, False)
confere("troca firme: olha", m is not None and "brave" in m)
fala = o.olhar(m, "brave", "YouTube", t + 9)
confere("fala vai pra fila", fala == resposta[0] and o.prontos.get_nowait() == fala)
confere("o pedido leva programa e título", "brave" in perguntas[-1] and "YouTube" in perguntas[-1])
confere("SEM freio: trocou de novo 10 s depois, olha de novo",
        o.motivo(t + 12, "code", "y.py", 0, False) is None and o.motivo(t + 19, "code", "y.py", 0, False) is not None)
o.olhar("x", "code", "y.py", t + 19)
confere("mesmo programa, arquivo novo firme: olha", o.motivo(t + 20, "code", "z.py", 0, False) is None
        and "outra coisa" in (o.motivo(t + 31, "code", "z.py", 0, False) or ""))
o.olhar("x", "code", "z.py", t + 31)
confere("tempo do vídeo / '●' mudando no título não conta",
        o.motivo(t + 60, "code", "● z.py", 0, False) is None)
for nome, prog, tit, cheia in (("WhatsApp", "whatsapp", "Conversa", False), ("aba anônima", "brave", "Nova janela - Private", False),
                               ("tela cheia (jogo/vídeo)", "mpv", "filme", True), ("senha", "bitwarden", "Cofre", False)):
    oo = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: "x", foto=lambda: b"j")
    oo.motivo(0, "code", "a.py", 0, False)
    oo.motivo(1, prog, tit, 0, cheia)
    confere(f"{nome}: olha também (ele confia nela)", oo.motivo(9, prog, tit, 0, cheia) is not None)
confere("saiu do PC (parado > 10 min, ela já sumiu) não", o.motivo(t + 900, "code", "y.py", 700, False) is None)

resposta[0] = "—"
o2 = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: resposta[0], foto=lambda: b"j")
o2.motivo(0, "code", "a.py", 0, False)
confere("calada: nada na fila", o2.olhar("x", "code", "a.py", 0) is None and o2.prontos.empty())
confere("limpar tira asterisco", O.limpar("*rindo* olha isso") == "rindo olha isso")
confere("limpar: só traço = calada", O.limpar(" - ") is None)

o3 = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: "ok, já vi", foto=lambda: b"j")
o3.motivo(0, "code", "a.py", 0, False)
vezes = 0
for i in range(1, 600):          # 50 min parado, de 5 em 5 s
    if o3.motivo(i * 5.0, "code", "a.py", 120, False):
        o3.olhar("parado", "code", "a.py", i * 5.0)
        vezes += 1
confere(f"parado 50 min: olha a cada 2 a 5 min ({vezes}x)", 9 <= vezes <= 26)

print(f"{'tudo certo' if not falhas else f'{falhas} falharam'}")
sys.exit(1 if falhas else 0)
