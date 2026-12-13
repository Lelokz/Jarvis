"""Etapa 4 da fase 4 (13/12/2026): o que ia pro app vira mensagem da NOVA no WhatsApp dele.

Limite, backup, lembretes, avisos dos grupos e pedidos dos amigos (sim/não escrito), e a
triagem do número dele ignorando a conversa com a NOVA. Tudo em arquivos temporários: nada
de notificação na tela, nada de mensagem de verdade."""
from __future__ import annotations

import datetime as dt
import json
import os
import queue
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import avisos_whats  # noqa: E402
from jarvis.grupo.familia import Msg  # noqa: E402
from jarvis.lado_whats import LadoWhats  # noqa: E402
from jarvis.liberacao import Liberacao  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def espera(cond, s=3.0):
    fim = time.time() + s
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return False


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="avisos-whats-", dir=os.environ.get("TMPDIR")))

    print("-- A. limite do Claude --")
    est = tmp / "estado.json"
    volta = time.time() + 3600
    checa("abaixo de 90%: nada", avisos_whats.limite({"semana": {"uso": 0.8, "volta_em": volta}}, est) == [])
    r = avisos_whats.limite({"semana": {"uso": 0.93, "volta_em": volta}, "cinco_horas": {"uso": 0.2}}, est)
    checa("passou de 90% na semana: um aviso, com quando renova",
          len(r) == 1 and "93%" in r[0] and "semana" in r[0] and "Renova" in r[0], r)
    checa("de novo na mesma janela: nada", avisos_whats.limite({"semana": {"uso": 0.97, "volta_em": volta}}, est) == [])
    checa("janela nova (renovou): avisa de novo",
          len(avisos_whats.limite({"semana": {"uso": 0.95, "volta_em": volta + 7 * 86400}}, est)) == 1)
    checa("uso vazio ou estranho: nada", avisos_whats.limite({}, est) == [] and
          avisos_whats.limite({"semana": {"uso": None}}, est) == [])

    print("-- B. backup do mês --")
    bk = tmp / "backup.json"
    agora = dt.datetime(2026, 12, 1, 10, 0)
    bk.write_text(json.dumps({"quando": "2026-12-01T03:10", "ok": True, "mes": "Dezembro 2026", "mb": 412.0}))
    checa("de madrugada: espera", avisos_whats.backup(agora.replace(hour=4), est, bk) is None)
    r = avisos_whats.backup(agora, est, bk)
    checa("de manhã: conta o backup feito", r is not None and "Dezembro 2026" in r and "412" in r, r)
    checa("uma vez só", avisos_whats.backup(agora, est, bk) is None)
    bk.write_text(json.dumps({"quando": "2026-12-02T03:10", "ok": False, "erro": "sem internet"}))
    r = avisos_whats.backup(agora.replace(day=2), est, bk)
    checa("falhou: avisa que NÃO foi feito", r is not None and "NÃO" in r and "sem internet" in r, r)
    bk.write_text(json.dumps({"quando": "2026-11-01T03:10", "ok": True, "mes": "Novembro 2026", "mb": 1}))
    checa("backup velho (de antes do aviso existir): não manda", avisos_whats.backup(agora, est, bk) is None)

    print("-- C. lembretes do número da NOVA --")
    from jarvis.nucleo import lembretes_nova
    mandou = []
    lembretes_nova.verificar(dt.datetime(2026, 12, 10, 10, 0), tmp / "lemb.json", tmp / "novidades.jsonl",
                             tela=False, mandar=mandou.append)
    checa("dia 10: a assinatura vai pro WhatsApp", any("Assinatura" in m for m in mandou), mandou)

    print("-- D. avisos dos grupos (_notificar) --")
    from jarvis.grupo import familia
    familia.NOVIDADES = tmp / "novidades-grupo.jsonl"
    familia.subprocess.run = lambda *a, **k: None    # nada de notificação na tela no teste

    class G:
        avisar_o_dono = None
        _saidas = queue.Queue()
    g = G()
    avisos = []
    g.avisar_o_dono = avisos.append
    familia.GrupoFamilia._notificar(g, "Ana: perguntou da prova", "Privado da NOVA")
    checa("o aviso vai pro WhatsApp dele, com o título", avisos == ["*Privado da NOVA*\nAna: perguntou da prova"], avisos)
    checa("e continua no PC/app (até o app sair)", familia.NOVIDADES.exists() and g._saidas.get_nowait()[0] == "notificar")

    print("-- E. avisar e pedidos dos amigos pelo WhatsApp --")
    enviadas = []

    class Zap:
        class dono:
            @staticmethod
            def meu_jid():
                return "5548911112222:3@s.whatsapp.net"

        def digitando(self, *_):
            pass

        def baixar(self, *_):
            return None

    class Grupo:
        whatsapp, _audios, _falar = Zap(), None, None

        def _com_nome(self, j, p, t):
            return t

        def _enviar(self, j, p, t, a=None):
            enviadas.append((j, p, t))
            return True, ""

    class Ag:
        saidas, persona = queue.Queue(), "jarvis"

        def pedir(self, *a, **k):
            self.pediu = True

    lado = LadoWhats(Ag(), Grupo())
    lado.liberacao = Liberacao(lado.mandar_liberacao)
    lado.avisar("*Limite do Claude*\nO limite da semana está em 93%.")
    checa("aviso chega no número dele", espera(lambda: enviadas and enviadas[-1][0] == "5548911112222@s.whatsapp.net"
                                                and "93%" in enviadas[-1][2]), enviadas)
    from jarvis.nucleo import aprovacoes
    aprovacoes.ARQUIVO = tmp / "aprovacoes.json"
    a = aprovacoes.criar("Ana", "abrir a pasta da escola no PC", jid="g@g.us", persona="friday", fala="A Ana quer a pasta.")
    n = len(enviadas)
    lado.aprovacao(a)
    checa("o pedido vai por mensagem, com quem pediu e o pedido",
          espera(lambda: len(enviadas) > n and "Ana" in " ".join(e[2] for e in enviadas[n:])
                 and "sim ou não" in " ".join(e[2] for e in enviadas[n:])), enviadas[n:])
    checa("pela persona que recebeu o pedido", enviadas[-1][1] == "friday", enviadas[-1])
    lado.atender("5548911112222@s.whatsapp.net", "friday", [Msg("Léo", "sim", None, "M1")])
    checa("'sim' escrito aprova", espera(lambda: aprovacoes.pendentes() == []) and
          json.loads(aprovacoes.ARQUIVO.read_text())[0]["estado"] == "aprovado")
    checa("e não vira pedido pra NOVA", not getattr(lado.agente, "pediu", False))
    b = aprovacoes.criar("Bia", "mandar mensagem pro João", persona="jarvis")
    lado.aprovacao(b)
    espera(lambda: lado.liberacao.esperando())
    aprovacoes.responder(b["id"], False)    # ele respondeu pela voz no PC
    checa("respondeu pela voz no PC: a mensagem deixa de valer", espera(lambda: not lado.liberacao.esperando(), 4))
    checa("e um 'sim' depois não muda nada",
          not lado.liberacao.resposta("sim") and json.loads(aprovacoes.ARQUIVO.read_text())[1]["estado"] == "recusado")
    lib = Liberacao(lambda t, p: True)
    checa("sem resposta: None (deixa vencer, não recusa)", lib.perguntar("x", "jarvis", 0.3) is None)

    print("-- F. a triagem dele ignora a conversa com a NOVA --")
    from jarvis.nucleo.whatsapp import WhatsApp

    class Nova:
        def ids_proprios(self):
            return {"5548933334444", "90001"}
    w = WhatsApp.__new__(WhatsApp)
    w.nova = Nova()
    w._nomes = lambda: ({"77777": "5548933334444"}, {}, {})
    checa("pelo telefone dela", w._e_a_nova("5548933334444@s.whatsapp.net"))
    checa("pelo LID dela", w._e_a_nova("90001@lid"))
    checa("pelo LID que o banco dele liga ao telefone dela", w._e_a_nova("77777@lid"))
    checa("outra pessoa: não", not w._e_a_nova("5548955556666@s.whatsapp.net"))
    checa("grupo: não", not w._e_a_nova("5548933334444@g.us"))
    w.nova = None
    checa("sem o número da NOVA: não", not w._e_a_nova("5548933334444@s.whatsapp.net"))

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
