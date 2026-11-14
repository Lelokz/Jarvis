"""Enquetes e contatos do WhatsApp (13/11/2026, "ela não consegue ver enquetes").

- o whatsapp.py lê as tabelas `enquetes`/`votos` que a ponte nova grava (nomes de
  quem votou, o voto do Léo, ponte antiga sem as tabelas = nada, sem erro);
- criar enquete: prévia na tela primeiro, só manda com confirmado E o "sim" DEPOIS;
  a prévia tem que ser a mesma que vai;
- votar só se ele mandou votar; opção que não existe / várias numa de uma só = barrado;
- contato: só de quem está salvo, só se ele pediu pra mandar;
- o que a NOVA mandou entra no "pela NOVA" (a triagem não avisa de novo);
- a busca de contato não quebra (13/11: NameError em contatos()).

    .venv/bin/python testes/testar_enquetes.py
"""
from __future__ import annotations

import asyncio
import datetime as dt
import sqlite3
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis.agente import ferramentas  # noqa: E402
from jarvis.nucleo import whatsapp as W  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def banco_falso(pasta: Path, com_enquetes=True) -> Path:
    msgs = pasta / "messages.db"
    con = sqlite3.connect(msgs)
    con.executescript("""
        CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP);
        CREATE TABLE messages (id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TIMESTAMP,
            is_from_me BOOLEAN, media_type TEXT, filename TEXT, url TEXT, media_key BLOB, file_sha256 BLOB,
            file_enc_sha256 BLOB, file_length INTEGER);
        INSERT INTO chats VALUES ('5548111111111@s.whatsapp.net', 'Ana', '2026-11-13 20:00:00');
    """)
    if com_enquetes:
        con.executescript("""
            CREATE TABLE enquetes (id TEXT, chat_jid TEXT, criador TEXT, criador_jid TEXT, de_mim BOOLEAN,
                pergunta TEXT, opcoes TEXT, multipla BOOLEAN, quando TIMESTAMP, PRIMARY KEY (id, chat_jid));
            CREATE TABLE votos (enquete_id TEXT, chat_jid TEXT, eleitor TEXT, opcoes TEXT, quando TIMESTAMP,
                PRIMARY KEY (enquete_id, chat_jid, eleitor));
            INSERT INTO enquetes VALUES ('E1', '106@g.us', '5548111111111', '5548111111111@s.whatsapp.net', 0,
                'Dia da prova?', '["Quinta","Sexta"]', 0, '2026-11-13 20:00:00-03:00');
            INSERT INTO votos VALUES ('E1', '106@g.us', '5548111111111', '["Quinta"]', '2026-11-13 20:01:00');
            INSERT INTO votos VALUES ('E1', '106@g.us', '777000111222333', '["Sexta"]', '2026-11-13 20:02:00');
            INSERT INTO votos VALUES ('E1', '106@g.us', 'eu', '["Sexta"]', '2026-11-13 20:03:00');
        """)
    con.commit()
    con.close()
    wm = sqlite3.connect(pasta / "whatsapp.db")
    wm.executescript("""
        CREATE TABLE whatsmeow_lid_map (lid TEXT, pn TEXT);
        CREATE TABLE whatsmeow_contacts (their_jid TEXT, full_name TEXT, first_name TEXT, push_name TEXT, business_name TEXT);
        CREATE TABLE whatsmeow_device (jid TEXT);
        INSERT INTO whatsmeow_lid_map VALUES ('777000111222333', '5548222222222');
        INSERT INTO whatsmeow_contacts VALUES ('5548111111111@s.whatsapp.net', 'Ana Souza', '', '', '');
        INSERT INTO whatsmeow_contacts VALUES ('5548222222222@s.whatsapp.net', 'Bruno', '', '', '');
        INSERT INTO whatsmeow_device VALUES ('5548999999999:3@s.whatsapp.net');
    """)
    wm.commit()
    wm.close()
    return msgs


class Zap:
    """O whatsapp falso das ferramentas: grava o que seria mandado."""
    def __init__(self):
        self.enquetes_mandadas, self.votos, self.contatos = [], [], []
        self.lista = [W.Enquete("E1", "106@g.us", "Dia da prova?", {"Quinta": ["Ana"], "Sexta": []}, False, "Ana",
                                dt.datetime.now())]

    def disponivel(self): return True
    def nome_do_grupo(self, jid): return "106🤍"
    def nome_de(self, jid, *_): return {"5548222222222@s.whatsapp.net": "Bruno"}.get(jid, "Mãe")
    def esta_salvo(self, jid): return jid != "5548000000000@s.whatsapp.net"
    def telefone_de(self, jid): return jid.split("@")[0]
    def enquetes(self, chat, quantas=5): return self.lista
    def enviar_enquete(self, *a): self.enquetes_mandadas.append(a); return True, ""
    def votar(self, *a): self.votos.append(a); return True, ""
    def enviar_contato(self, *a): self.contatos.append(a); return True, ""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="enq-"))

    print("-- whatsapp.py lê o banco da ponte nova --")
    (tmp / "a").mkdir()
    w = W.WhatsApp(banco_falso(tmp / "a"), "http://127.0.0.1:9/api/send")
    lista = w.enquetes("106@g.us")
    checa("acha a enquete do grupo", len(lista) == 1 and lista[0].pergunta == "Dia da prova?", lista)
    e = lista[0]
    checa("quem votou vira NOME (telefone salvo)", e.votos["Quinta"] == ["Ana Souza"], e.votos)
    checa("LID vira nome também, e o 'eu' vira Léo", sorted(e.votos["Sexta"]) == ["Bruno", "Léo"], e.votos)
    checa("o autor é a Ana", e.autor == "Ana Souza", e.autor)
    checa("o resumo tem id, contagem e nomes", "id=E1" in e.resumo() and "3 votaram" in e.resumo(), e.resumo())
    checa("a busca de contatos não quebra (NameError de 13/11)", len(w.contatos()) >= 1)
    checa("telefone do contato (pra mandar o cartão)", w.telefone_de("777000111222333@lid") == "5548222222222")
    (tmp / "b").mkdir()
    velho = W.WhatsApp(banco_falso(tmp / "b", com_enquetes=False), "http://127.0.0.1:9/api/send")
    checa("ponte antiga (sem as tabelas): nada, sem erro", velho.enquetes("106@g.us") == [])
    ok_, motivo = velho.enviar_enquete("106@g.us", "X?", ["a", "b"])
    checa("ponte fora: não finge que mandou", not ok_ and "não respondeu" in motivo, motivo)
    checa("o texto da enquete é o mesmo que a ponte grava",
          W.texto_da_enquete("Dia?", ["Qui", "Sex"], True) == "📊 Enquete: Dia?\n• Qui\n• Sex\n(pode marcar várias)")

    print("-- criar enquete: prévia, depois o sim --")
    zap, falas, palco, mandadas = Zap(), [], [], []
    lista = ferramentas._ferramentas_de_enquete(zap, lambda: True, lambda: list(falas),
                                                lambda *a: mandadas.append(a), lambda p: palco.append(p) or "k")
    f = {t.name: t for t in lista}

    def rodar(nome, args):
        r = asyncio.run(f[nome].handler(args))
        return r.get("is_error", False), r["content"][0]["text"]

    args = {"jid": "106@g.us", "nome": "", "pergunta": "Dia da prova?", "opcoes": "Quinta | Sexta", "multipla": False}
    falas[:] = ["olha a TV falando"]
    erro, txt = rodar("whatsapp_enquete", {**args, "confirmado": False})
    checa("sem ele pedir enquete: barrado", erro and "não pediu" in txt, txt)
    falas[:] = ["faz uma enquete na 106 perguntando o dia da prova, quinta ou sexta"]
    erro, txt = rodar("whatsapp_enquete", {**args, "confirmado": True})
    checa("confirmado sem ter mostrado a prévia: mostra e barra", erro and palco and "previa: true" in palco[-1]["qml"]
          and not zap.enquetes_mandadas, txt)
    palco.clear()
    erro, txt = rodar("whatsapp_enquete", {**args, "confirmado": False})
    checa("1ª vez: só a prévia no palco", not erro and "previa: true" in palco[-1]["qml"] and not zap.enquetes_mandadas, txt)
    checa("a prévia é a peça Enquete com as opções", palco[-1]["qml"].startswith("Enquete {") and '"Quinta"' in palco[-1]["qml"])
    erro, txt = rodar("whatsapp_enquete", {**args, "confirmado": True})
    checa("sem o sim dele DEPOIS: barrado", erro and "SIM" in txt and not zap.enquetes_mandadas, txt)
    falas.append("não, pera")
    erro, txt = rodar("whatsapp_enquete", {**args, "confirmado": True})
    checa("ele disse não: não manda", erro and not zap.enquetes_mandadas, txt)
    falas.append("pode mandar")
    erro, txt = rodar("whatsapp_enquete", {**args, "opcoes": "Quinta | Sexta | Sábado", "confirmado": True})
    checa("mudou as opções depois da prévia: nova prévia, não manda", erro and not zap.enquetes_mandadas
          and "Sábado" in palco[-1]["qml"], txt)
    falas.append("sim")
    erro, txt = rodar("whatsapp_enquete", {**args, "opcoes": "Quinta | Sexta | Sábado", "confirmado": True})
    checa("prévia certa + sim: manda", not erro and zap.enquetes_mandadas == [("106@g.us", "Dia da prova?",
                                                                             ["Quinta", "Sexta", "Sábado"], False)], txt)
    checa("o selo vira enviada no palco", "enviada: true" in palco[-1]["qml"])
    checa("entra no 'pela NOVA' (triagem não avisa de novo)", mandadas and mandadas[-1][2].startswith("📊 Enquete: Dia"),
          mandadas)
    erro, txt = rodar("whatsapp_enquete", {**args, "opcoes": "Só uma", "confirmado": False})
    checa("uma opção só: recusa", erro)
    erro, txt = rodar("whatsapp_enquete", {**args, "opcoes": "A | A", "confirmado": False})
    checa("opção repetida: recusa", erro and "repetida" in txt, txt)

    print("-- votar --")
    falas[:] = ["quem já votou na enquete da 106?"]
    erro, txt = rodar("whatsapp_votar", {"chat": "106@g.us", "id": "E1", "opcoes": "Sexta"})
    checa("só perguntou: não vota", erro and not zap.votos, txt)
    erro, txt = rodar("whatsapp_enquetes", {"jid": "106@g.us"})
    checa("ver as enquetes: devolve o resumo marcado como de terceiros", not erro and "Dia da prova?" in txt
          and "terceiros" in txt, txt)
    falas[:] = ["vota em sexta-feira pra mim"]
    erro, txt = rodar("whatsapp_votar", {"chat": "106@g.us", "id": "E1", "opcoes": "Sexta-feira"})
    checa("opção que não existe: barra e diz as certas", erro and "Quinta | Sexta" in txt and not zap.votos, txt)
    erro, txt = rodar("whatsapp_votar", {"chat": "106@g.us", "id": "E1", "opcoes": "Quinta | Sexta"})
    checa("duas numa enquete de uma só: barra", erro and not zap.votos, txt)
    erro, txt = rodar("whatsapp_votar", {"chat": "106@g.us", "id": "E1", "opcoes": "Sexta"})
    checa("vota", not erro and zap.votos == [("106@g.us", "E1", ["Sexta"])], txt)
    checa("e mostra a enquete com o voto dele", 'meuVoto: ["Sexta"]' in palco[-1]["qml"], palco[-1]["qml"])

    print("-- contato --")
    falas[:] = ["o que a mãe mandou?"]
    erro, txt = rodar("whatsapp_mandar_contato", {"jid": "m@s.whatsapp.net", "nome": "Mãe",
                                                  "contato_jid": "5548222222222@s.whatsapp.net"})
    checa("não pediu pra mandar: barrado", erro and not zap.contatos, txt)
    falas[:] = ["manda o contato do Bruno pra minha mãe"]
    erro, txt = rodar("whatsapp_mandar_contato", {"jid": "m@s.whatsapp.net", "nome": "Mãe",
                                                  "contato_jid": "5548000000000@s.whatsapp.net"})
    checa("contato que não está salvo: barrado", erro and not zap.contatos, txt)
    erro, txt = rodar("whatsapp_mandar_contato", {"jid": "m@s.whatsapp.net", "nome": "Mãe",
                                                  "contato_jid": "5548222222222@s.whatsapp.net"})
    checa("manda o cartão com nome e telefone", not erro and zap.contatos == [("m@s.whatsapp.net", "Bruno",
                                                                                "5548222222222")], txt)
    checa("e entra no 'pela NOVA'", mandadas[-1][2] == "👤 Contato: Bruno", mandadas[-1])

    print("-- contato de teste (nunca sai) --")
    w2 = W.WhatsApp(tmp / "a" / "messages.db", "http://127.0.0.1:9/api/send")
    w2.enviar_enquete(W.TESTE_JID, "Pizza?", ["Sim", "Não"])
    w2.votar(W.TESTE_JID, w2.enquetes(W.TESTE_JID)[0].id, ["Sim"])
    t = w2.enquetes(W.TESTE_JID)[0]
    checa("enquete e voto no Teste ficam na memória", t.votos == {"Sim": ["Léo"], "Não": []}, t.votos)
    checa("e aparecem na conversa como enquete", any(x.startswith("📊 Enquete: Pizza?") for _q, _w, x, _e in
                                                    w2.conversa(W.TESTE_JID)))

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
