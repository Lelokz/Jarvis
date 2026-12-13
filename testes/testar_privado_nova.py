"""O privado do número da NOVA (14/11/2026). Bancos falsos e Claude falso, em pasta
temporária: nada do WhatsApp de verdade, nada no HD de verdade.

- Só quem conversou com o Léo desde 2026 é atendido; o resto, silêncio.
- Sem número (WhatsApp escondeu): avisa o Léo uma vez e espera ele dizer quem é.
- 1ª vez: a Friday se apresenta (escrito na hora, nunca texto pronto).
- Quem chamou pelo nome responde; sem nome, quem a pessoa usou da última vez.
- As regras do privado: sigilo, avisar o Léo, sem as ferramentas da pasta.
- A conversa parou: resumo no resumos.md da pessoa.

    .venv/bin/python testes/testar_privado_nova.py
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
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia, privado as pv  # noqa: E402
from jarvis.nucleo import aprovacoes, whatsapp_nova  # noqa: E402
from jarvis.nucleo.whatsapp import WhatsApp  # noqa: E402
from testar_numero_nova import banco_mensagens, banco_whatsmeow  # noqa: E402

ok = falhou = 0
LEO, NOVA = "5548999990000", "5548977776666"
ANA, BIA, ANA_LID, X_LID = "5548988887777", "5548911112222", "90002", "90009"


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="privado-nova-", dir=os.environ.get("TMPDIR")))
    ajustes.ARQUIVO = tmp / "ajustes.json"
    ajustes.ARQUIVO.write_text(json.dumps({"grupos": [], "grupo_ligado": True}))
    aprovacoes.ARQUIVO = tmp / "aprovacoes.json"
    pv.BASE = tmp / "privado"
    familia.NOVIDADES = tmp / "novidades.jsonl"
    # Nada na tela dele: o aviso do PC (notify-send) vira nada no teste.
    familia.subprocess = type("SemTela", (), {"run": staticmethod(lambda *a, **k: None),
                                              "TimeoutExpired": Exception})

    # O WhatsApp do Léo: falou com a Ana em 2026; com a Bia só em 2025.
    (tmp / "leo").mkdir()
    banco_whatsmeow(tmp / "leo" / "whatsapp.db", LEO,
                    [(f"{ANA}@s.whatsapp.net", "Ana Clara", "Ana", "", ""),
                     (f"{BIA}@s.whatsapp.net", "Bia", "Bia", "", "")], [(ANA_LID, ANA)])
    con_leo = banco_mensagens(tmp / "leo" / "messages.db")
    for i, (chat, quando) in enumerate([(f"{ANA_LID}@lid", "2026-03-01 10:00:00-03:00"),
                                        (f"{BIA}@s.whatsapp.net", "2025-12-20 10:00:00-03:00")]):
        con_leo.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"L{i}", chat, chat.split("@")[0], "oi", quando, 0, "", "", 0))
    con_leo.commit()
    dele = WhatsApp(tmp / "leo" / "messages.db", "http://127.0.0.1:9/api/send")

    (tmp / "nova").mkdir()
    banco_whatsmeow(tmp / "nova" / "whatsapp.db", NOVA, [(f"{X_LID}@lid", "", "", "zé do perfil", "")], [])
    con = banco_mensagens(tmp / "nova" / "messages.db")
    dela = whatsapp_nova.WhatsAppDaNova(dele, tmp / "nova" / "messages.db", "http://127.0.0.1:9/api/send")

    print("-- L. quem pode --")
    lista = pv.Lista(dele)
    checa("a Ana (conversou em 2026, pelo LID) pode", lista.pode(ANA), lista.telefones())
    checa("a Bia (só em 2025) não", not lista.pode(BIA))
    checa("o próprio Léo pode", lista.pode(LEO))

    g = familia.GrupoFamilia(dela, "claude", "sonnet")
    atendidos = []

    async def atender_falso(jid, persona, chamadas, seguidas=None, recados_da_hora=None, acontecido=""):
        atendidos.append((jid, persona, [m.texto for m in chamadas + (seguidas or [])]))
    real = g._atender
    g._atender = atender_falso
    agora = time.time()
    n = [0]

    def chega(chat, quem, texto, seg):
        n[0] += 1
        con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"P{n[0]}", chat, quem, texto, dt.datetime.fromtimestamp(agora + seg).isoformat(), 0, "", "", 0))
        con.commit()

    print("-- P1. a Ana escreve pela 1ª vez: a Friday atende --")
    chega(f"{ANA_LID}@lid", ANA_LID, "oii", 1)
    g._voltas_do_privado()
    checa("atendida pela Friday", atendidos == [(f"{ANA_LID}@lid", "friday", ["oii"])], atendidos)
    e = pv.estado(ANA)
    checa("fica marcada como apresentada, com o nome dela", e.get("apresentada") and e.get("nome") == "Ana Clara", e)

    print("-- P2. chamou o Jarvis; depois sem nome: segue o Jarvis --")
    chega(f"{ANA_LID}@lid", ANA_LID, "Jarvis, que horas são?", 2)
    g._voltas_do_privado()
    chega(f"{ANA_LID}@lid", ANA_LID, "e amanhã?", 3)
    g._voltas_do_privado()
    checa("Jarvis e depois Jarvis de novo", [a[1] for a in atendidos[1:]] == ["jarvis", "jarvis"], atendidos)

    print("-- P3. a Bia (não falou com o Léo em 2026): silêncio --")
    chega(f"{BIA}@s.whatsapp.net", BIA, "oi nova", 4)
    antes = len(atendidos)
    g._voltas_do_privado()
    checa("ninguém responde", len(atendidos) == antes, atendidos[antes:])

    print("-- P3b. o próprio Léo escreve pra ela: vai pra NOVA completa (12/12, fase 4) --")
    pro_dono = []
    g.para_o_dono = lambda jid, persona, msgs: pro_dono.append((jid, persona, [m.texto for m in msgs]))
    antes = len(atendidos)
    chega(f"{LEO}@s.whatsapp.net", LEO, "Friday, manda pro Pedro que eu chego 19h", 4.5)
    g._voltas_do_privado()
    checa("vai pra NOVA completa, não pra persona do privado",
          pro_dono == [(f"{LEO}@s.whatsapp.net", "friday", ["Friday, manda pro Pedro que eu chego 19h"])]
          and len(atendidos) == antes, (pro_dono, atendidos[antes:]))
    chega(f"{ANA_LID}@lid", ANA_LID, "e aí?", 4.6)
    g._voltas_do_privado()
    checa("a Ana continua com a persona do privado", len(pro_dono) == 1 and len(atendidos) == antes + 1,
          (pro_dono, atendidos[antes:]))
    atendidos.pop()
    g.para_o_dono = None

    print("-- P4. sem número: avisa o Léo uma vez e espera --")
    chega(f"{X_LID}@lid", X_LID, "oi", 5)
    g._voltas_do_privado()
    chega(f"{X_LID}@lid", X_LID, "alô?", 6)
    g._voltas_do_privado()
    avisos = [json.loads(l) for l in familia.NOVIDADES.read_text().splitlines()] if familia.NOVIDADES.exists() else []
    checa("um aviso só, com o nome de perfil", len(avisos) == 1 and "zé do perfil" in avisos[0]["texto"], avisos)
    checa("e ninguém responde ainda", len(atendidos) == antes)
    checa("fica esperando ele dizer quem é", pv.pendentes() == {f"{X_LID}@lid": "zé do perfil"})
    pv.resolver_pendente(f"{X_LID}@lid", ANA)   # ele disse: é a Ana (de outro aparelho)
    checa("ele disse quem é: guardado", pv.telefone(dela, f"{X_LID}@lid") == ANA and pv.pendentes() == {})

    print("-- P5. as regras que ela recebe no privado --")
    vistos = {}
    import claude_agent_sdk

    async def query_falso(prompt, options):
        vistos["prompt"], vistos["sistema"] = prompt, options.system_prompt
        vistos["ferramentas"] = options.mcp_servers["grupo"]
        if False:
            yield None
    antigo = claude_agent_sdk.query
    claude_agent_sdk.query = query_falso
    try:
        pv.guardar_estado("5548933334444", jid="5548933334444@s.whatsapp.net")   # nunca apresentada
        msg = familia.Msg("Carla", "oi", dt.datetime.now())
        asyncio.run(real("5548933334444@s.whatsapp.net", "friday", [msg]))
        s = vistos.get("sistema", "")
        checa("as regras do privado (não as do grupo)", "no privado do WhatsApp" in s and "num grupo" not in s[:200])
        checa("1ª vez: se apresenta do jeito dela, sem texto pronto", "PRIMEIRA vez" in s and "nunca um texto pronto" in s)
        checa("sigilo: a regra do Léo (ele não tem acesso, fica entre vocês)", "ele não tem acesso" in s and "só entre vocês" in s)
        checa("avisar o Léo: fala mal dele entra", "falam mal dele" in s)
        checa("o pedido fala desta conversa", "desta conversa" in vistos.get("prompt", ""))
        asyncio.run(real(f"{ANA_LID}@lid", "jarvis", [msg]))
        checa("já apresentada: sem apresentação", "PRIMEIRA vez" not in vistos.get("sistema", ""))
    finally:
        claude_agent_sdk.query = antigo

    print("-- P6. a conversa parou: resumo pra ele --")
    g._resumo = lambda nome, msgs: f"- {nome} perguntou as horas ({len(msgs)} mensagens)"
    pv.guardar_estado(ANA, ultima=time.time() - pv.PAROU_S - 5)
    g._resumir_parados()
    arq = pv.pasta(ANA) / pv.RESUMOS
    texto = arq.read_text(encoding="utf-8") if arq.exists() else ""
    checa("resumos.md da Ana com o resumo", "# Resumos: Ana Clara" in texto and "perguntou as horas" in texto, texto)
    g._resumir_parados()
    checa("não resume a mesma conversa duas vezes", arq.read_text(encoding="utf-8").count("perguntou as horas") == 1)

    print("-- M. na aba Memórias (janela e app) --")
    from jarvis import memorias
    itens = [m for m in memorias.listar() if m["tipo"] == "privado"]
    checa("aparece um item da Ana, com o título do arquivo",
          len(itens) == 1 and itens[0]["titulo"] == "Resumos: Ana Clara" and itens[0]["id"] == f"privado:{ANA}", itens)
    lido = memorias.ler(f"privado:{ANA}")
    checa("abre e mostra os resumos", "perguntou as horas" in lido.get("texto", ""), lido)
    checa("nome esquisito não sai da pasta", memorias._caminho("privado:../x") is None)

    con.close()
    con_leo.close()
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
