"""O pedido do grupo que espera o sim do Léo (14/11/2026).

- NUNCA vai pro WhatsApp dele (é o mesmo número: não notifica). Só a notificação do
  app NOVA (o app busca /aprovacao sozinho) e, se ele está no PC, ela fala.
- O "não" (ou sem resposta) não é mais frase pronta: quem recebeu o pedido conta, do jeito dela.
- O "sim" vai pra NOVA do PC com a persona certa e a pasta do grupo.

Sem WhatsApp nem Claude de verdade.
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia, pasta  # noqa: E402
from jarvis.nucleo import aprovacoes  # noqa: E402

ok = falhou = 0
G = "111@g.us"


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


class WhatsAppFalso:
    def __init__(self):
        self.mandadas: list[tuple[str, str]] = []

    def meu_jid(self):
        return "5500000000000@s.whatsapp.net"

    def nome_de(self, jid):
        return "IFA"

    def enviar(self, jid, texto, arquivo=None):
        self.mandadas.append((jid, texto))
        return True, ""


def montar():
    w = WhatsAppFalso()
    g = familia.GrupoFamilia(w, "claude", "sonnet", app_desde=lambda: None)
    g._volta_do_grupo = lambda jid: None
    g._jids = lambda: [G]
    g._dono = lambda: "Léo"
    chamadas = []

    async def atender(jid, persona, msgs, seguidas=None, recados_da_hora=None, acontecido=""):
        chamadas.append((jid, persona, acontecido))
    g._atender = atender
    return w, g, chamadas


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-aprov-"))
    aprovacoes.ARQUIVO = tmp / "aprovacoes.json"
    ajustes.ARQUIVO = tmp / "ajustes.json"
    pasta.BASE = tmp / "Grupos do WhatsApp"

    print("-- A1. app fora: o pedido NÃO vai pro WhatsApp dele --")
    w, g, _ = montar()
    a = aprovacoes.criar("Chris", "abre o Spotify", jid=G, persona="friday", fala="O Chris quer o Spotify, libero?")
    for x in (aprovacoes._ler()):
        x["criado"] -= 600
    g._uma_volta()
    checa("nada mandado no WhatsApp, nem depois de minutos", w.mandadas == [], w.mandadas)
    checa("o caminho pelo WhatsApp saiu do código", not hasattr(g, "_aprovacoes_pelo_whatsapp"))

    print("-- A2. a aprovação guarda quem recebeu e a fala que ELA pensou --")
    lida = next(x for x in aprovacoes._ler() if x["id"] == a["id"])
    checa("persona e fala guardadas", lida["persona"] == "friday" and lida["fala"].startswith("O Chris"), lida)
    b = aprovacoes.criar("Ana", "o trabalho", jid=G, validade_s=familia.VALIDADE_DO_ARQUIVO_S)
    checa("pedido de arquivo vale 1 hora", abs(b["expira_em"] - time.time() - 3600) < 5)
    checa("o resto continua 5 minutos", abs(a["expira_em"] - a["criado"] - aprovacoes.VALIDADE_S) < 1)

    print("-- A3. ele disse não: quem recebeu conta, sem frase pronta --")
    aprovacoes._gravar([])
    w, g, chamadas = montar()
    a = aprovacoes.criar("Chris", "abre o Spotify", jid=G, persona="friday")
    aprovacoes.responder(a["id"], False)
    g._uma_volta()
    checa("nenhuma mensagem pronta no grupo", w.mandadas == [], w.mandadas)
    checa("a Friday (quem recebeu) é chamada pra contar",
          len(chamadas) == 1 and chamadas[0][1] == "friday" and "disse que não" in chamadas[0][2], chamadas)
    a = aprovacoes.criar("Bia", "abre o Steam", jid=G, persona="jarvis")
    lista = aprovacoes._ler()
    for x in lista:
        if x["id"] == a["id"]:
            x["expira_em"] = time.time() - 1
    aprovacoes._gravar(lista)
    g._uma_volta()
    checa("venceu: o Jarvis conta que ele não respondeu",
          len(chamadas) == 2 and chamadas[1][1] == "jarvis" and "não respondeu" in chamadas[1][2], chamadas)

    print("-- A4. ele liberou: a NOVA do PC faz, na voz de quem recebeu, com a pasta --")
    aprovacoes._gravar([])
    w, g, chamadas = montar()
    pasta.criar(G, "IFA")
    a = aprovacoes.criar("Ana", "manda o trabalho de história", jid=G, persona="friday")
    aprovacoes.responder(a["id"], True)
    g._uma_volta()
    saida = g._saidas.get_nowait()
    checa("vai pro PC executar", saida[0] == "executar", saida)
    checa("com o prefixo da Friday e o jeito dela", familia.PREFIXOS["friday"] in saida[1] and "Friday" in saida[1],
          saida[1][-300:])
    checa("e a pasta do grupo no pedido", str(pasta.pasta(G)) in saida[1] and "pasta_do_grupo" in saida[1])

    print(f"\n  {ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
