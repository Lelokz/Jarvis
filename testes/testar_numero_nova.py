"""O número próprio da NOVA (14/11/2026). Bancos falsos em pasta temporária: nada
do WhatsApp de verdade.

- Antes do chip (sem a ponte dela pareada/logada): tudo igual, emojis de antes.
- Com o número dela: o Léo vem de OUTRO número e é reconhecido; os nomes vêm da
  agenda DELE; o que ela mesma mandou não vira pedido; 🌸/❄️ na frente.
- `pela_nova` na ferramenta de mandar: sem o número dela conectado, não manda.

    .venv/bin/python testes/testar_numero_nova.py
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia  # noqa: E402
from jarvis.nucleo import aprovacoes, whatsapp_nova  # noqa: E402
from jarvis.nucleo.whatsapp import WhatsApp  # noqa: E402

ok = falhou = 0
G = "111@g.us"
LEO, LEO_LID, ANA, ANA_LID = "5548999990000", "90001", "5548988887777", "90002"


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def banco_whatsmeow(caminho: Path, eu: str, contatos: list[tuple], lids: list[tuple]) -> None:
    con = sqlite3.connect(caminho)
    con.execute("CREATE TABLE whatsmeow_device (jid TEXT)")
    con.execute("INSERT INTO whatsmeow_device VALUES (?)", (f"{eu}:12@s.whatsapp.net",))
    con.execute("CREATE TABLE whatsmeow_lid_map (lid TEXT, pn TEXT)")
    con.executemany("INSERT INTO whatsmeow_lid_map VALUES (?,?)", lids)
    con.execute("CREATE TABLE whatsmeow_contacts (their_jid TEXT, full_name TEXT, first_name TEXT, "
                "push_name TEXT, business_name TEXT)")
    con.executemany("INSERT INTO whatsmeow_contacts VALUES (?,?,?,?,?)", contatos)
    con.commit()
    con.close()


def banco_mensagens(caminho: Path) -> sqlite3.Connection:
    con = sqlite3.connect(caminho)
    con.execute("CREATE TABLE messages (id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TEXT, "
                "is_from_me INTEGER, media_type TEXT, filename TEXT, file_length INTEGER)")
    con.execute("CREATE TABLE chats (jid TEXT, name TEXT, last_message_time TEXT)")
    con.execute("INSERT INTO chats VALUES (?,?,?)", (G, "IFA", "1"))
    con.commit()
    return con


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="numero-nova-", dir=os.environ.get("TMPDIR")))
    familia.memorias.GRUPOS = tmp / "grupos"
    ajustes.ARQUIVO = tmp / "ajustes.json"
    ajustes.ARQUIVO.write_text(json.dumps({"grupos": [G], "grupo_ligado": True}))
    aprovacoes.ARQUIVO = tmp / "aprovacoes.json"

    # O WhatsApp do Léo: a agenda dele (a Ana salva) e o LID dele.
    (tmp / "leo").mkdir()
    banco_whatsmeow(tmp / "leo" / "whatsapp.db", LEO,
                    [(f"{ANA}@s.whatsapp.net", "Ana Clara", "Ana", "aninha ✨", "")],
                    [(LEO_LID, LEO), (ANA_LID, ANA)])
    banco_mensagens(tmp / "leo" / "messages.db").close()
    dele = WhatsApp(tmp / "leo" / "messages.db", "http://127.0.0.1:9/api/send")

    print("-- N1. antes do chip: nada muda --")
    checa("sem a ponte pareada, não está logada", not whatsapp_nova.logada(pasta=tmp / "nao-existe"))
    checa("o WhatsApp dele não tem o da NOVA", dele.nova is None and not dele.da_nova)
    g0 = familia.GrupoFamilia(dele, "claude", "sonnet")
    checa("os grupos seguem com os emojis de antes", g0.prefixos == familia.PREFIXOS and not g0.da_nova)

    print("-- N2. o número dela: nomes da agenda DELE e o Léo reconhecido --")
    (tmp / "nova").mkdir()
    banco_whatsmeow(tmp / "nova" / "whatsapp.db", "5548977776666",
                    [(f"{ANA_LID}@lid", "", "", "aninha ✨", "")], [])
    con = banco_mensagens(tmp / "nova" / "messages.db")
    dela = whatsapp_nova.WhatsAppDaNova(dele, tmp / "nova" / "messages.db", "http://127.0.0.1:9/api/send")
    checa("a Ana aparece com o nome salvo NA AGENDA DELE", dela.nome_de(f"{ANA_LID}@lid") == "Ana Clara",
          dela.nome_de(f"{ANA_LID}@lid"))
    checa("o Léo pelo número", dela.e_o_dono(f"{LEO}@s.whatsapp.net"))
    checa("o Léo pelo LID", dela.e_o_dono(f"{LEO_LID}@lid"))
    checa("a Ana não é o Léo", not dela.e_o_dono(f"{ANA_LID}@lid"))
    checa("salvo na agenda dele = salvo", dela.esta_salvo(f"{ANA_LID}@lid"))

    print("-- N3. o grupo no número dela --")
    g = familia.GrupoFamilia(dela, "claude", "sonnet")
    checa("emojis novos: 🌸 Friday / ❄️ Jarvis",
          g.prefixos == {"jarvis": "❄️ Jarvis:", "friday": "🌸 Friday:"} and g.da_nova)
    agora = time.time()

    def chega(id_, quem, texto, eu=0, seg=0):
        con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)",
                    (id_, G, quem, texto, dt.datetime.fromtimestamp(agora + seg).isoformat(), eu, "", "", 0))
        con.commit()
    chega("M1", LEO_LID, "Friday, oi", seg=1)
    chega("M2", ANA_LID, "Jarvis, que horas são?", seg=2)
    chega("M3", "5548977776666", "🌸 Friday: Oi, Léo!", eu=1, seg=3)
    chega("M4", "5548977776666", "foto que eu mandei", eu=1, seg=4)
    chega("M5", ANA_LID, "💜 Friday: copiado de antes", seg=5)
    msgs = {m.id: m for m in g._mensagens(G, 10)}
    checa("o Léo, de outro número, é o Léo (remetente 'eu')",
          msgs["M1"].quem == ajustes.nome_de_quem_usa() or msgs["M1"].quem == "dono", msgs["M1"])
    checa("e conta como dono (não avisa quando ele fala dela)", msgs["M1"].remetente == "eu")
    checa("a Ana com o nome da agenda dele", msgs["M2"].quem == "Ana Clara", msgs["M2"])
    checa("a mensagem dela com 🌸 é da Friday", msgs["M3"].quem == "Friday", msgs["M3"])
    checa("o que o número dela mandou sem emoji é 'NOVA', não o Léo",
          msgs["M4"].quem == "NOVA" and msgs["M4"].remetente == "nova", msgs["M4"])
    checa("os emojis antigos ainda contam como dela", familia.de_bot("💜 Friday: x") and familia.de_bot("🤖 Jarvis: x"))
    checa("e os novos também", familia.de_bot("🌸 Friday: x") and familia.de_bot("❄️ Jarvis: x"))

    print("-- N4. quem ela atende no número dela --")
    atendidos = []

    async def atender_falso(jid, persona, chamadas, seguidas=None, recados_da_hora=None, acontecido=""):
        atendidos.append((persona, [m.id for m in chamadas + (seguidas or [])]))
    g._atender = atender_falso
    g._visto[G] = dt.datetime.fromtimestamp(agora)
    g._volta_do_grupo(G)
    checa("Friday atende o Léo, Jarvis atende a Ana; nada do que ela mandou",
          sorted(atendidos) == [("friday", ["M1"]), ("jarvis", ["M2"])], atendidos)

    print("-- N5. o 👀 no número dela vai com o remetente de verdade --")
    reacoes = []
    dela.reagir = lambda chat, id_msg, rem, emoji: reacoes.append((id_msg, rem)) or True
    g._olhar(G, msgs["M2"])
    g._olhar(G, msgs["M1"])
    checa("na mensagem da Ana e na do Léo, com quem mandou",
          reacoes == [("M2", f"{ANA_LID}"), ("M1", f"{LEO_LID}")], reacoes)

    print("-- N6. mandar: sai pelo número DELA, o dele só com pelo_meu (12/12) --")
    mandou = []
    dele.enviar = lambda jid, t, a=None: mandou.append(("leo", t)) or (True, "")
    dela.enviar = lambda jid, t, a=None: mandou.append(("nova", t)) or (True, "")
    g._mandar(G, "oi", "friday")
    checa("o grupo responde pelo número DELA, com a flor", mandou[-1] == ("nova", "🌸 Friday: oi"), mandou)

    from jarvis.agente import ferramentas as F
    import inspect
    fonte = inspect.getsource(F)
    checa("a ferramenta de mandar tem pelo_meu e quem",
          '"pelo_meu": bool, "quem": str' in fonte)

    class Nova:
        ultimo_id = "ID1"
        def __init__(s): s.saiu = []
        def _jids_da_pessoa(s, j): return [j, "999@lid"]
        def enviar(s, j, t, a=None): s.saiu.append((j, t)); return True, ""
    nv = Nova(); J = "554899999@s.whatsapp.net"
    ok1, _ = F._pela_nova(nv, J, "a prova mudou pra sexta", None, "friday")
    checa("pelo número dela: sai com a flor na frente", ok1 and nv.saiu[-1] == (J, "🌸 Friday: a prova mudou pra sexta"), nv.saiu)
    from jarvis.grupo import enviadas as E
    checa("fica anotado nos dois jids da pessoa (telefone e LID)",
          any(e.get("id") == "ID1" for e in E.todas(J)) and any(e.get("id") == "ID1" for e in E.todas("999@lid")))
    F._pela_nova(nv, J, "e leva o livro", None, "friday")
    checa("logo em seguida, sem repetir o nome", nv.saiu[-1] == (J, "e leva o livro"), nv.saiu)

    print("-- N7. o pedido aprovado volta pelo número dela --")
    a = aprovacoes.criar("Ana Clara", "abrir o Spotify", jid=G, persona="friday")
    aprovacoes.responder(a["id"], True)
    g._uma_volta()
    saida = g.pegar()
    checa("o pedido aprovado manda responder pelo número dela, como Friday",
          saida and saida[0] == "executar" and "quem=friday" in saida[1] and "pelo número DELA" in saida[1], saida)

    con.close()
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
