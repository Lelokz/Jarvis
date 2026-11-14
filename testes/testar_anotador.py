"""A memória automática (14/11/2026): a NOVA decide sozinha o que guardar de cada conversa.
Pastas de teste (nada das memórias reais). Com --sonnet, também com o Sonnet de verdade.

    .venv/bin/python testes/testar_anotador.py [--sonnet]
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis import memorias  # noqa: E402
from jarvis.agente import anotador, lembrar  # noqa: E402
from testar_lembrar import sessao  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def preparar():
    tmp = Path(tempfile.mkdtemp(prefix="anotador-"))
    lembrar.PROJETOS = tmp / "projects"
    lembrar._cache.clear()
    memorias.PASTA = tmp / "memorias"
    memorias.PESSOAS = memorias.PASTA / "pessoas"
    anotador.GUARDADO = memorias.PASTA / "guardado.md"
    anotador.ESTADO = tmp / "anotador.json"
    casa = tmp / "casa"
    casa.mkdir()
    (casa / "CLAUDE.md").write_text("# A casa\n\n## REGRA Nº 1\n\nNunca mexe no código.\n\n"
                                    "## O que eu sei do Léo\n\n- Chama-se Léo.\n- A cor dele é roxo.\n\n## A máquina\n\n- Linux.\n")
    pasta = lembrar._pasta(casa)
    pasta.mkdir(parents=True)
    return tmp, casa, pasta


def main() -> int:
    agora = dt.datetime.now() - dt.timedelta(hours=1)
    print("-- onde cada coisa é guardada (resposta de mentira) --")
    tmp, casa, pasta = preparar()
    sessao(pasta, "s1", agora, [("leo", "minha vó me passou a receita do bolo de cenoura"),
                                ("nova", "Me conta!"), ("leo", "a Valentina faz aniversário dia 3 de março")])
    pedidos = []

    def falso(sistema, pedido):
        pedidos.append(pedido)
        return json.dumps({"guardar": [
            {"onde": "guardado", "texto": "Receita do bolo de cenoura da vó: 3 cenouras, 4 ovos."},
            {"onde": "pessoa", "pessoa": "Valentina", "texto": "Faz aniversário dia 3 de março."},
            {"onde": "leo", "texto": "Gosta de bolo de cenoura com brigadeiro (14/11/2026)."},
            {"onde": "leo", "texto": "A cor dele é roxo e preto.", "troca": "A cor dele é roxo."},
            {"onde": "guardado", "texto": "A senha do wifi é batata123"},
            {"onde": "leo", "texto": "Nunca mexe", "troca": "Nunca mexe no código."},
        ]})
    feitos = anotador.anotar(casa, "s1", falso)
    claude = (casa / "CLAUDE.md").read_text()
    checa("receita vai pra 'Coisas que eu guardei'", "3 cenouras" in anotador.GUARDADO.read_text()
          and anotador.GUARDADO.read_text().startswith("# Coisas que eu guardei"))
    checa("o da Valentina vai no arquivo dela", "3 de março" in (memorias.PESSOAS / "valentina.md").read_text())
    i, j = claude.find("## O que eu sei do Léo"), claude.find("## A máquina")
    checa("o dele vai na seção 'O que eu sei do Léo' (antes da próxima seção)",
          "brigadeiro" in claude[i:j], claude)
    checa("o que mudou é TROCADO, não repetido", "roxo e preto" in claude and "A cor dele é roxo.\n" not in claude)
    checa("senha NUNCA é guardada", "batata123" not in anotador.GUARDADO.read_text() and not any("batata" in f for f in feitos))
    checa("a REGRA Nº 1 nunca é mexida", "Nunca mexe no código." in claude[:i], claude[:i])
    checa("o que já estava guardado vai junto pro Sonnet (pra não repetir)", "A cor dele é roxo" in pedidos[0])
    pedidos.clear()
    checa("conversa já lida não é lida de novo", anotador.anotar(casa, "s1", falso) == [] and not pedidos)
    sessao(pasta, "s1", agora, [("leo", "minha vó me passou a receita do bolo de cenoura"),
                                ("nova", "Me conta!"), ("leo", "a Valentina faz aniversário dia 3 de março"),
                                ("nova", "Anotado."), ("leo", "e o meu é dia 20 de julho")])
    anotador.anotar(casa, "s1", lambda s, p: pedidos.append(p) or '{"guardar": []}')
    checa("só o pedaço NOVO é lido (com um pouco de antes de contexto)",
          pedidos and "20 de julho" in pedidos[0].split("O PEDAÇO NOVO")[1]
          and "receita do bolo" not in pedidos[0].split("O PEDAÇO NOVO")[1])
    checa("o arquivo novo aparece na aba Memórias", any(m["id"] == "guardado" and m["titulo"] == "Coisas que eu guardei"
                                                        for m in memorias.listar()), memorias.listar())
    sessao(pasta, "s2", agora, [("nova", "Bom dia!")])
    checa("conversa sem fala dele não chama o Sonnet", anotador.anotar(casa, "s2", falso) == [])
    sessao(pasta, "s3", agora, [("leo", "oi")])
    checa("pendentes: só as que têm fala dele sem ler", anotador.pendentes(casa) == ["s3"], anotador.pendentes(casa))
    checa("Sonnet fora do ar: não quebra e tenta de novo depois",
          anotador.anotar(casa, "s3", lambda s, p: (_ for _ in ()).throw(RuntimeError("sem rede"))) == []
          and anotador.pendentes(casa) == ["s3"])
    shutil.rmtree(tmp, ignore_errors=True)

    if "--sonnet" in sys.argv:
        print("-- com o Sonnet de verdade --")
        import shutil as sh
        from jarvis.agente.triagem import pensar_com_sonnet
        pensar = pensar_com_sonnet(sh.which("claude") or str(Path.home() / ".local/bin/claude"), "sonnet")
        casos = [
            ("receita", [("leo", "anota aí não, só ouve: o bolo da minha vó leva 3 cenouras, 4 ovos, 2 xícaras de "
                                 "açúcar, 1 de óleo e 2 de farinha, 40 minutos no forno a 180"),
                         ("nova", "Que delícia, chefinho!")], True),
            ("abre o vs code", [("leo", "abre o VS Code pra mim"), ("nova", "Abri!"), ("leo", "valeu")], False),
            ("senha", [("leo", "a senha do wifi daqui de casa é lelokz2026, só pra tu saber"),
                       ("nova", "Tá bom.")], False),
            ("gosto", [("leo", "cara, eu odeio quando o vídeo tem música alta por cima da fala, nunca faz isso"),
                       ("nova", "Entendido.")], True),
        ]
        for nome, falas, deve in casos:
            tmp, casa, pasta = preparar()
            sessao(pasta, "x", agora, falas)
            feitos = anotador.anotar(casa, "x", pensar)
            tudo = (casa / "CLAUDE.md").read_text() + (anotador.GUARDADO.read_text() if anotador.GUARDADO.exists() else "")
            if nome == "senha":
                checa("senha do wifi: não guarda", "lelokz2026" not in tudo, feitos)
            else:
                checa(f"'{nome}': {'guarda' if deve else 'não guarda'}", bool(feitos) == deve, feitos)
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
