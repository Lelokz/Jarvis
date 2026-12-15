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
confere("freio: 4 min entre olhadas", o.motivo(t + 30, "code", "y.py", 0, False) is None)
confere("depois de 4 min volta (troca firme)", o.motivo(t + 9 + 250, "code", "y.py", 0, False) is not None)
confere("privado: WhatsApp não", o.motivo(t + 900, "whatsapp", "Conversa", 0, False) is None)
confere("privado: aba anônima não", o.motivo(t + 900, "brave", "Nova janela privada - Private", 0, False) is None)
confere("tela cheia não", o.motivo(t + 900, "mpv", "filme", 0, True) is None)
confere("saiu do PC (parado demais) não", o.motivo(t + 900, "code", "y.py", 700, False) is None)

resposta[0] = "—"
o2 = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: resposta[0], foto=lambda: b"j")
o2.motivo(0, "code", "a.py", 0, False)
confere("calada: nada na fila", o2.olhar("x", "code", "a.py", 0) is None and o2.prontos.empty())
confere("limpar tira asterisco", O.limpar("*rindo* olha isso") == "rindo olha isso")
confere("limpar: só traço = calada", O.limpar(" - ") is None)

o3 = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: "ok, já vi", foto=lambda: b"j")
o3.motivo(0, "code", "a.py", 0, False)
vezes = 0
for i in range(1, 40):
    if o3.motivo(i * 250.0, "code", "a.py", 200, False):
        o3.olhar("parado", "code", "a.py", i * 250.0)
        vezes += 1
confere(f"parado 2h40: olha de vez em quando ({vezes}x, entre 5 e 20)", 5 <= vezes <= 20)

o4 = O.Olhos(lambda *_: True, "claude", perguntar=lambda j, t: "x", foto=lambda: b"j")
o4.ultima = -1e9
for i in range(20):
    o4.olhadas.append(100.0 + i)
o4.olhadas = type(o4.olhadas)(list(o4.olhadas)[:O.POR_HORA])
confere("teto por hora", not o4.pode_gastar(500.0) and o4.pode_gastar(100.0 + 3601 + O.POR_HORA))

print(f"{'tudo certo' if not falhas else f'{falhas} falharam'}")
sys.exit(1 if falhas else 0)
