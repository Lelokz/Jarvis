"""Lembrar das conversas (14/11/2026): a NOVA procura nas conversas antigas antes de dizer
que não lembra. Conversas de mentira numa pasta de teste (nada das reais).

    .venv/bin/python testes/testar_lembrar.py
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis.agente import ferramentas, lembrar  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def sessao(pasta: Path, ident: str, quando: dt.datetime, falas: list[tuple[str, str]], titulo=""):
    linhas = []
    if titulo:
        linhas.append({"type": "custom-title", "customTitle": titulo})
    for k, (quem, texto) in enumerate(falas):
        t = (quando + dt.timedelta(minutes=k)).isoformat()
        if quem == "leo":
            linhas.append({"type": "user", "timestamp": t,
                           "message": {"content": f"[voz, sex 13/11, 18:00, voz do Léo, FRIDAY]\n{texto}"}})
        else:
            linhas.append({"type": "assistant", "timestamp": t,
                           "message": {"content": [{"type": "text", "text": texto}]}})
    linhas.append({"type": "user", "timestamp": quando.isoformat(),
                   "message": {"content": [{"type": "tool_result", "content": "saída de ferramenta"}]}})
    (pasta / f"{ident}.jsonl").write_text("\n".join(json.dumps(l, ensure_ascii=False) for l in linhas))


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="lembrar-"))
    lembrar.PROJETOS = tmp / "projects"
    casa = tmp / "casa"
    pasta = lembrar._pasta(casa)
    pasta.mkdir(parents=True)
    hoje = dt.datetime.now().replace(hour=15, minute=0, second=0, microsecond=0)
    ontem = hoje - dt.timedelta(days=1)
    sessao(pasta, "bolo", ontem - dt.timedelta(days=5), [
        ("leo", "minha vó me passou a receita do bolo de cenoura: 3 cenouras, 4 ovos, 2 xícaras de açúcar"),
        ("nova", "Que delícia! Bolo de cenoura com cobertura de chocolate?"),
        ("leo", "isso, com brigadeiro mole por cima"),
    ], titulo="Receita da vó")
    sessao(pasta, "camisa", ontem, [
        ("leo", "a Ana pediu pra tirar o nome dela da camisa da turma"),
        ("nova", "Anotado: a Ana sai da lista da camisa."),
    ])
    sessao(pasta, "atual", hoje, [("leo", "lembra da receita de bolo?")])

    print("-- procurar --")
    r = lembrar.procurar(casa, "receita do bolo", sem="atual")
    checa("acha a receita pela palavra (e diz a conversa e o id)", "3 cenouras" in r and "id=bolo" in r, r[:300])
    checa("traz o que veio depois também (a cobertura)", "brigadeiro" in r)
    checa("não traz a conversa de agora (já está na cabeça dela)", "id=atual" not in r)
    r = lembrar.procurar(casa, "CENOURA", sem="atual")
    checa("sem diferença de maiúscula", "id=bolo" in r)
    r = lembrar.procurar(casa, "açucar", sem="atual")
    checa("sem diferença de acento (açúcar/açucar)", "id=bolo" in r, r[:200])
    r = lembrar.procurar(casa, "", desde="ontem", ate="ontem", sem="atual")
    checa("só pela data: o que teve ontem", "id=camisa" in r and "id=bolo" not in r, r[:300])
    r = lembrar.procurar(casa, "lembra daquilo que eu falei", sem="atual")
    checa("frase vaga sem assunto não inventa achado", "id=" not in r or "Nada" in r, r[:200])
    r = lembrar.procurar(casa, "foguete espacial", sem="atual")
    checa("não achou: diz que não achou", r.startswith("Nada"), r)
    checa("resultado de ferramenta não entra como fala", "saída de ferramenta" not in lembrar.ler(casa, "bolo"))
    r = lembrar.ler(casa, "bolo", perto="brigadeiro")
    checa("ler a conversa em volta de uma palavra", "brigadeiro" in r and "Receita da vó" in r, r[:200])

    print("-- as ferramentas dela --")
    feitas = ferramentas._ferramentas_de_lembrar(casa, lambda: "atual")
    nomes = {t.name: t for t in feitas}
    checa("conversas_antigas e ler_conversa existem", {"conversas_antigas", "ler_conversa"} <= set(nomes))
    r = asyncio.run(nomes["conversas_antigas"].handler({"busca": "camisa da turma", "desde": "", "ate": ""}))
    checa("a ferramenta acha a camisa", "Ana" in r["content"][0]["text"])
    persona = (RAIZ / "jarvis/agente/persona.md").read_text()
    checa("a persona manda procurar antes de dizer que não lembra", "Nunca diga \"não lembro\"" in persona)
    from jarvis.agente import agente as A
    checa("procurar não faz a ação esperar a voz", "mcp__jarvis__conversas_antigas" in A.SEM_ESPERA_DA_VOZ)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
