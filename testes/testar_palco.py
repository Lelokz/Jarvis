"""O palco do Modo Ajudante (13/11/2026): a ferramenta manda o QML, espera a
janela responder e devolve o erro pra ela corrigir; o protocolo da resposta;
o `mostrar` virando Nota no ajudante. Sem Claude e sem tela."""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import palco  # noqa: E402
from jarvis.agente import ferramentas  # noqa: E402
from jarvis.ponte.protocolo import ErroDeProtocolo, ler_pedido  # noqa: E402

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
    print("-- a ferramenta --")
    mandados = []

    def janela(resposta):
        def mandar(pedido):
            mandados.append(pedido)
            if pedido["acao"] != "mostrar":
                return ""
            chave = palco.nova_chave()
            if resposta is not None:
                threading.Timer(0.1, palco.chegou, (chave, resposta)).start()
            return chave
        return mandar

    def rodar(resposta, args, prazo=None):
        f = ferramentas._ferramenta_palco(janela(resposta))
        if prazo:
            velho = palco.esperar.__defaults__
            palco.esperar.__defaults__ = (prazo,)
        try:
            return asyncio.run(f.handler(args))
        finally:
            if prazo:
                palco.esperar.__defaults__ = velho

    r = rodar("", {"acao": "mostrar", "id": "c", "onde": "centro", "qml": "Numero { valor: 3 }"})
    checa("deu certo: 'Na tela'", not r.get("is_error") and "Na tela" in r["content"][0]["text"], r)
    r = rodar("linha 1: Coisa is not a type", {"acao": "mostrar", "id": "c", "qml": "Coisa {}"})
    checa("erro de QML volta pra ela", r.get("is_error") and "Coisa is not a type" in r["content"][0]["text"], r)
    r = rodar(None, {"acao": "mostrar", "id": "c", "qml": "Numero {}"}, prazo=0.3)
    checa("janela fechada: avisa e não trava", r.get("is_error") and "não respondeu" in r["content"][0]["text"], r)
    r = rodar("", {"acao": "mostrar", "id": "c", "qml": "  "})
    checa("sem qml é recusado", r.get("is_error"))
    r = rodar("", {"acao": "fechar", "id": "tudo"})
    checa("fechar", mandados[-1] == {"acao": "fechar", "id": "tudo"} and not r.get("is_error"))

    print("-- protocolo --")
    t, d = ler_pedido(json.dumps({"pedir": "palco_resultado", "chave": "abc", "erro": ""}).encode())
    checa("palco_resultado lido", t == "palco_resultado" and d == {"chave": "abc", "erro": ""})
    try:
        ler_pedido(json.dumps({"pedir": "palco_resultado"}).encode())
        checa("sem chave é recusado", False)
    except ErroDeProtocolo:
        checa("sem chave é recusado", True)

    print("-- o mostrar no ajudante --")
    n = palco.nota('Título "com aspas"', "linha 1\nlinha 2")
    checa("Nota com texto escapado", n.startswith("Nota {") and '\\"com aspas\\"' in n and "\\n" in n, n)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
