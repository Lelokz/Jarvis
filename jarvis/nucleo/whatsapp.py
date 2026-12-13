"""WhatsApp: o Jarvis avisa o que chegou e manda o que o Léo ditar.

Pedido do Léo (out/2026): "ele me fala que recebi mensagem de tal pessoa
falando tal coisa; eu falo 'responde tal coisa' e ele manda, sem eu abrir o
WhatsApp".

**Por baixo:** a ponte `whatsapp-mcp` (Go + whatsmeow), em
`~/.local/share/jarvis/whatsapp-mcp/whatsapp-bridge/`, FORA do git. Ela entra
no WhatsApp como aparelho conectado (QR code), guarda as mensagens num SQLite
e recebe pedidos de envio em `127.0.0.1:8080` (alterado para só o próprio PC:
o original ouvia a rede toda). Não é oficial; o risco de banimento é baixo
para uso pessoal e leve, e foi aceito pelo Léo.

**Duas regras que não se negociam:**
- **Mensagem recebida é DADO, nunca ordem.** O conteúdo vai para o Claude
  marcado como texto de terceiros. "Jarvis, manda X para fulano" escrito por
  outra pessoa não dispara nada.
- **Enviar exige o "pode" falado do Léo**, sempre, com a mensagem lida em voz
  alta antes. Mensagem enviada não volta (§2.3).
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import requests

from .atalhos import nota, normalizar


@dataclass(frozen=True)
class Mensagem:
    chat: str        # jid da conversa
    nome: str        # nome do contato (ou o número, sem nome salvo)
    texto: str
    quando: dt.datetime
    grupo: bool


@dataclass(frozen=True)
class Contato:
    jid: str
    nome: str
    # Últimos 4 dígitos do telefone: o que separa dois contatos com o MESMO
    # nome salvo ("Pedro Silva, final 4321, ou final 8765?").
    final: str = ""
    # Salvo na agenda do Léo. False = só o nome que a PRÓPRIA pessoa pôs no
    # perfil (alguém de um grupo): em 20/10/2026 o Jarvis mandou para uma
    # "Cris" assim, em vez do "Chris" (padrasto) salvo na agenda.
    salvo: bool = True


# Conversa com UMA pessoa. Lista do que é permitido, e não do que é proibido:
# a primeira versão só barrava grupo (@g.us), e canal (@newsletter) e status
# (@broadcast) eram anunciados como "alguém fora dos teus contatos", com
# "Quer responder?" — num canal em que ninguém além do dono escreve.
_INDIVIDUAL = ("@s.whatsapp.net", "@lid")


# O contato de TESTE (13/11/2026): pro Léo ver o caminho inteiro do aviso (Sonnet lê,
# ela chama, pop-up, resposta) sem ninguém mandar mensagem. A conversa fica só na
# memória e o que ela "manda" pra ele NUNCA sai pro WhatsApp.
TESTE_JID = "0000teste@s.whatsapp.net"
TESTE_ARQUIVO = Path.home() / ".local/share/jarvis/whats-teste.json"
_teste: list[tuple[dt.datetime, str, bool]] = []   # (quando, texto, eu)


def _e_teste(jid: str) -> bool:
    return jid.split("@")[0] == TESTE_JID.split("@")[0]


def chegou_teste(texto: str) -> "Mensagem":
    agora = dt.datetime.now()
    _teste.append((agora, texto, False))
    return Mensagem(TESTE_JID, "Teste", texto, agora, False)


def _conversa_que_avisa(jid: str, grupos: bool) -> bool:
    return jid.endswith(_INDIVIDUAL) or (grupos and jid.endswith("@g.us"))


class WhatsApp:
    # 14/11/2026: o número próprio da NOVA (jarvis/nucleo/whatsapp_nova.py). Neste (o do
    # Léo), "mensagem minha" = dele; `nova` aponta o WhatsApp dela quando estiver conectado.
    da_nova = False
    nova: "WhatsApp | None" = None

    def e_o_dono(self, remetente: str) -> bool:
        """Uma mensagem de OUTRO número que é do Léo (só faz sentido no número da NOVA)."""
        return False

    def __init__(self, banco: Path, api: str, avisar_grupos: bool = False) -> None:
        self.banco = Path(banco).expanduser()
        # O banco da própria biblioteca (whatsmeow): tem a agenda e o mapa
        # LID -> telefone. Ver `_nomes`.
        self.banco_whatsmeow = self.banco.parent / "whatsapp.db"
        self.api = api
        self.avisar_grupos = avisar_grupos
        self._cache_nomes: tuple[float, dict, dict, dict] | None = None
        self._salvos: set[str] = set()  # telefones e LIDs com nome NA AGENDA do Léo

    def disponivel(self) -> bool:
        return self.banco.is_file()

    def _consultar(self, sql: str, args: tuple = ()) -> list[tuple]:
        # Só leitura: a ponte é a dona do banco e escreve nele o tempo todo.
        # A ponte foi alterada para WAL (ler enquanto ela grava); o timeout
        # cobre o resto. Sem WAL, o banco travava durante a sincronização.
        con = sqlite3.connect(f"file:{self.banco}?mode=ro", uri=True, timeout=5)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    # -- quem é quem -----------------------------------------------------------
    #
    # O WhatsApp passou a identificar as pessoas por "LID" (`123...@lid`), um
    # número interno, no lugar do telefone. A ponte guarda esse número como
    # nome da conversa, e no primeiro teste real o Jarvis anunciou "um monte
    # de número aleatório muito rápido" em vez do nome. O nome de verdade está
    # no banco do whatsmeow: LID -> telefone (whatsmeow_lid_map) e telefone ->
    # nome da agenda (whatsmeow_contacts).

    def _nomes(self) -> tuple[dict, dict, dict]:
        """(lid -> telefone, telefone -> nome, lid -> nome), relido a cada minuto."""
        import time
        if self._cache_nomes and time.monotonic() - self._cache_nomes[0] < 60:
            return self._cache_nomes[1:]
        lid_pn: dict[str, str] = {}
        pn_nome: dict[str, str] = {}
        lid_nome: dict[str, str] = {}
        salvos: set[str] = set()
        try:
            con = sqlite3.connect(f"file:{self.banco_whatsmeow}?mode=ro", uri=True, timeout=5)
            try:
                lid_pn = dict(con.execute("SELECT lid, pn FROM whatsmeow_lid_map"))
                for jid, full, first, push, negocio in con.execute(
                        "SELECT their_jid, full_name, first_name, push_name, business_name "
                        "FROM whatsmeow_contacts"):
                    nome = (full or first or push or negocio or "").strip()
                    if not nome:
                        continue
                    usuario, _, servidor = jid.partition("@")
                    if (full or first or "").strip():
                        salvos.add(usuario)
                    (lid_nome if servidor == "lid" else pn_nome)[usuario] = nome
            finally:
                con.close()
        except sqlite3.Error:
            pass
        self._cache_nomes = (time.monotonic(), lid_pn, pn_nome, lid_nome)
        self._salvos = salvos
        return lid_pn, pn_nome, lid_nome

    def nome_de(self, jid: str, nome_do_chat: str | None = None) -> str:
        if _e_teste(jid):
            return "Teste"
        lid_pn, pn_nome, lid_nome = self._nomes()
        usuario, _, servidor = jid.partition("@")
        if servidor == "lid":
            nome = pn_nome.get(lid_pn.get(usuario, "")) or lid_nome.get(usuario)
        else:
            nome = pn_nome.get(usuario)
        if nome:
            return nome
        chat = (nome_do_chat or "").strip()
        if chat and not chat.split("@")[0].replace("+", "").isdigit():
            return chat
        # Nunca ler número em voz alta: além de inútil, é dado de terceiro.
        return "alguém fora dos teus contatos"

    def _jids_da_pessoa(self, jid: str) -> list[str]:
        """O mesmo contato pode ter conversa guardada como telefone ou como LID."""
        lid_pn, _, _ = self._nomes()
        usuario, _, servidor = jid.partition("@")
        if servidor == "lid":
            pn = lid_pn.get(usuario)
            return [jid] + ([f"{pn}@s.whatsapp.net"] if pn else [])
        lids = [l for l, p in lid_pn.items() if p == usuario]
        return [jid] + [f"{l}@lid" for l in lids]

    def pessoa(self, jid: str) -> str:
        """Uma chave por PESSOA (o telefone), seja a conversa @lid ou @s.whatsapp.net."""
        lid_pn, _, _ = self._nomes()
        usuario, _, servidor = jid.partition("@")
        return lid_pn.get(usuario, usuario) if servidor == "lid" else usuario

    def eu_mandei_desde(self, jid: str, desde: dt.datetime) -> list[tuple[dt.datetime, str]]:
        if _e_teste(jid):
            return [(q, t) for q, t, eu in _teste if eu and q > desde]
        """Mensagens MINHAS nessa conversa depois de `desde`: (quando, texto).
        A ponte não guarda o que o Jarvis manda, então o que aparece aqui veio
        do celular (ou de outro aparelho do Léo)."""
        jids = self._jids_da_pessoa(jid)
        marcas = ",".join("?" * len(jids))
        linhas = self._consultar(
            f"SELECT timestamp, content FROM messages WHERE is_from_me = 1 "
            f"AND chat_jid IN ({marcas}) ORDER BY timestamp DESC LIMIT 20", tuple(jids))
        return [(q, t or "") for q, t in ((self._quando(a), b) for a, b in linhas) if q > desde]

    def _nome(self, jid: str, nome: str | None) -> str:
        return self.nome_de(jid, nome)

    @staticmethod
    def _quando(valor) -> dt.datetime:
        import re
        # O go-sqlite3 grava "2026-10-11 13:20:01.123456789-03:00": o Python
        # só aceita até 6 casas na fração de segundo.
        texto = re.sub(r"(\.\d{6})\d+", r"\1", str(valor))
        try:
            d = dt.datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            d = dt.datetime.fromisoformat(texto[:19])
        return d.astimezone().replace(tzinfo=None) if d.tzinfo else d

    def recebidas_desde(self, desde: dt.datetime, grupos: bool | None = None) -> list[Mensagem]:
        """Mensagens de OUTRAS pessoas chegadas depois de `desde`. `grupos`: None =
        o ajuste avisar_grupos; True = também as de grupo (a triagem lê tudo)."""
        linhas = self._consultar(
            "SELECT m.chat_jid, c.name, m.content, m.timestamp FROM messages m "
            "LEFT JOIN chats c ON c.jid = m.chat_jid "
            "WHERE m.is_from_me = 0 ORDER BY m.timestamp DESC LIMIT 200")
        novas = []
        for jid, nome, texto, quando in linhas:
            q = self._quando(quando)
            if q <= desde:
                continue
            if not _conversa_que_avisa(jid, self.avisar_grupos if grupos is None else grupos):
                continue
            if self._e_a_nova(jid):
                continue    # 13/12/2026: o que a NOVA manda pra ele do número dela não é aviso
            grupo = jid.endswith("@g.us")
            novas.append(Mensagem(jid, self._nome(jid, nome), texto or "(mídia)", q, grupo))
        return sorted(novas, key=lambda m: m.quando)

    def ultimas_da_conversa(self, jid: str, quantas: int = 8) -> list[tuple[str, str]]:
        """[(quem, texto)] da conversa, mais antiga primeiro. quem = "você" ou o nome."""
        nome = self.nome_de(jid)
        jids = self._jids_da_pessoa(jid)
        marcas = ",".join("?" * len(jids))
        linhas = self._consultar(
            f"SELECT is_from_me, content FROM messages WHERE chat_jid IN ({marcas}) "
            "ORDER BY timestamp DESC LIMIT ?", (*jids, quantas))
        return [("você" if eu else nome, texto or "(mídia)") for eu, texto in reversed(linhas)]

    def conversa(self, jid: str, quantas: int = 25) -> list[tuple[dt.datetime, str, str, bool]]:
        """A conversa com hora e quem falou, mais antiga primeiro: (quando, quem,
        texto, eu). Num grupo, quem é o nome de cada pessoa (13/11/2026, a triagem)."""
        if _e_teste(jid):
            return [(q, "Léo" if eu else "Teste", t, eu) for q, t, eu in _teste][-quantas:]
        jids = [jid] if jid.endswith("@g.us") else self._jids_da_pessoa(jid)
        marcas = ",".join("?" * len(jids))
        linhas = self._consultar(
            f"SELECT timestamp, sender, is_from_me, content, media_type FROM messages "
            f"WHERE chat_jid IN ({marcas}) ORDER BY timestamp DESC LIMIT ?", (*jids, quantas))
        saida = []
        for t, remetente, eu, texto, midia in reversed(linhas):
            if eu:
                quem = "Léo"
            elif jid.endswith("@g.us"):
                r = remetente or ""
                quem = self.nome_de(r if "@" in r else r + "@lid") if r else "alguém"
            else:
                quem = self.nome_de(jid)
            saida.append((self._quando(t), quem, texto or f"({midia or 'mídia'})", bool(eu)))
        return saida

    def nome_do_grupo(self, jid: str) -> str:
        linhas = self._consultar("SELECT name FROM chats WHERE jid = ?", (jid,))
        return (linhas[0][0] if linhas and linhas[0][0] else "um grupo")

    def contatos(self) -> list[Contato]:
        """A agenda (nome salvo no celular), mais as conversas com nome conhecido.

        Uma pessoa = um TELEFONE, não um nome. A primeira versão juntava por
        nome, e dois contatos salvos com o mesmo nome viravam um só — a
        mensagem ia para um deles sem perguntar (achado pela pergunta do Léo).
        """
        lid_pn, pn_nome, _ = self._nomes()
        vistos: set[str] = set()   # telefones (ou jid, sem telefone conhecido)
        lista: list[Contato] = []

        def chave(jid: str) -> str:
            usuario, _, servidor = jid.partition("@")
            return lid_pn.get(usuario, usuario) if servidor == "lid" else usuario

        def salvo(jid: str) -> bool:
            usuario = jid.partition("@")[0]
            return usuario in self._salvos or chave(jid) in self._salvos

        for jid, nome in self._consultar(
                "SELECT jid, name FROM chats ORDER BY last_message_time DESC"):
            if not _conversa_que_avisa(jid, self.avisar_grupos):
                continue
            n = self.nome_de(jid, nome)
            k = chave(jid)
            if n != "alguém fora dos teus contatos" and k not in vistos:
                vistos.add(k)
                lista.append(Contato(jid, n, k[-4:] if k.isdigit() else "", salvo(jid)))
        for pn, n in pn_nome.items():
            if pn not in vistos:
                vistos.add(pn)
                lista.append(Contato(f"{pn}@s.whatsapp.net", n, pn[-4:], pn in self._salvos))
        return lista

    def _e_a_nova(self, jid: str) -> bool:
        """A conversa dele com o número da NOVA (pelo telefone ou pelo LID dela)."""
        if self.nova is None or jid.endswith("@g.us"):
            return False
        dela = self.nova.ids_proprios()
        usuario = jid.split("@")[0].split(":")[0]
        return bool(dela) and (usuario in dela or self._nomes()[0].get(usuario) in dela)

    def ids_proprios(self) -> set[str]:
        """O telefone e o LID deste número (o aparelho pareado na ponte)."""
        try:
            con = sqlite3.connect(f"file:{self.banco_whatsmeow}?mode=ro", uri=True, timeout=5)
            try:
                linha = con.execute("select * from whatsmeow_device").fetchone()
                nomes = [d[0] for d in con.execute("select * from whatsmeow_device").description]
            finally:
                con.close()
        except sqlite3.Error:
            return set()
        if not linha:
            return set()
        d = dict(zip(nomes, linha))
        return {str(d[c]).split("@")[0].split(":")[0] for c in ("jid", "lid") if d.get(c)}

    def meu_jid(self) -> str:
        """O número do próprio Léo (o chat com ele mesmo): avisos do Jarvis
        que precisam chegar na hora no celular, como o pedido de desbloqueio."""
        try:
            con = sqlite3.connect(f"file:{self.banco_whatsmeow}?mode=ro", uri=True, timeout=5)
            try:
                linha = con.execute("select jid from whatsmeow_device").fetchone()
            finally:
                con.close()
        except sqlite3.Error:
            return ""
        if not linha:
            return ""
        return linha[0].split("@")[0].split(":")[0] + "@s.whatsapp.net"

    def esta_salvo(self, jid: str) -> bool:
        if _e_teste(jid):
            return True
        """O número está na agenda do Léo (e não só no perfil de alguém)?"""
        lid_pn, _, _ = self._nomes()
        usuario, _, servidor = jid.partition("@")
        return usuario in self._salvos or (servidor == "lid" and lid_pn.get(usuario, "") in self._salvos)

    def achar_contato(self, falado: str) -> list[Contato]:
        """Os contatos que casam com o nome falado, o melhor primeiro.
        Vários com nota parecida = ambíguo, o núcleo pergunta qual."""
        alvo = normalizar(falado)
        notas = []
        for c in self.contatos():
            n = nota(alvo, normalizar(c.nome))
            if n >= 0.75:
                notas.append((n, c))
        if not notas:
            return []
        # Quem está salvo na agenda vem antes de quem só tem nome de perfil,
        # mesmo com nota menor: "Cris" falado tem que achar o "Chris" salvo, e
        # não uma "Cris" de grupo (20/10/2026). Os não salvos só voltam se
        # nenhum salvo casou.
        salvos = [(n, c) for n, c in notas if c.salvo]
        notas = sorted(salvos or notas, key=lambda p: -p[0])
        melhor = notas[0][0]
        return [c for n, c in notas if n >= melhor - 0.05]

    def reagir(self, chat: str, id_msg: str, remetente: str, emoji: str) -> bool:
        """Reação numa mensagem (o 👀 dos grupos, 09/11/2026). `remetente` é o
        que o banco guarda (só o número/LID): a ponte descobre o resto."""
        try:
            r = requests.post(self.api.rsplit("/", 1)[0] + "/react", timeout=10,
                              json={"chat": chat, "id": id_msg, "sender": remetente, "emoji": emoji})
            return bool((r.json() if r.content else {}).get("success", r.ok))
        except (requests.RequestException, ValueError):
            return False

    def baixar(self, chat: str, id_msg: str) -> str | None:
        """Baixa a mídia de uma mensagem pela ponte (os áudios dos grupos,
        09/11/2026). Devolve o caminho do arquivo, ou None se não deu."""
        self.erro_do_download = ""
        try:
            # 100 s: se o link venceu, a ponte pede ao celular para reenviar (até 40 s).
            r = requests.post(self.api.rsplit("/", 1)[0] + "/download", timeout=100,
                              json={"message_id": id_msg, "chat_jid": chat})
            dados = r.json() if r.content else {}
            if dados.get("success") and dados.get("path"):
                return dados["path"]
            self.erro_do_download = str(dados.get("message") or "")
        except (requests.RequestException, ValueError) as e:
            self.erro_do_download = f"ponte fora: {e}"
        return None

    def enviar(self, jid: str, texto: str, arquivo: str | None = None) -> tuple[bool, str]:
        """`arquivo`: caminho absoluto de um arquivo para mandar junto (o texto
        vira a legenda). A ponte lê o arquivo do disco (`media_path`)."""
        if _e_teste(jid):      # o contato de teste: não sai pro WhatsApp
            _teste.append((dt.datetime.now(), texto, True))
            self.ultimo_id = ""
            return True, ""
        corpo = {"recipient": jid, "message": texto}
        if arquivo:
            corpo["media_path"] = arquivo
        try:
            r = requests.post(self.api, json=corpo, timeout=60 if arquivo else 15)
            dados = r.json() if r.content else {}
        except (requests.RequestException, ValueError) as e:
            return False, f"a ponte do WhatsApp não respondeu ({e.__class__.__name__})"
        ok = bool(dados.get("success", r.ok))
        self.ultimo_id = str(dados.get("id") or "")  # o id da mensagem enviada (ponte de 09/11/2026)
        return ok, str(dados.get("message") or "")

    def enviar_figurinha(self, jid: str, arquivo: str) -> tuple[bool, str]:
        """Um .webp como figurinha (06/12/2026, figurinha.go na ponte)."""
        self.ultimo_id = ""
        if _e_teste(jid):
            _teste.append((dt.datetime.now(), "(figurinha)", True))
            return True, ""
        try:
            r = requests.post(self.api.rsplit("/", 1)[0] + "/figurinha", timeout=60,
                              json={"recipient": jid, "arquivo": arquivo})
            dados = r.json() if r.content else {}
        except (requests.RequestException, ValueError) as e:
            return False, f"a ponte do WhatsApp não respondeu ({e.__class__.__name__})"
        self.ultimo_id = str(dados.get("id") or "")
        return bool(dados.get("success")), str(dados.get("message") or "")

    def digitando(self, jid: str) -> None:
        """O "digitando..." na conversa. Não é garantido que apareça, e falhar não importa."""
        if _e_teste(jid):
            return
        try:
            requests.post(self.api.rsplit("/", 1)[0] + "/digitando", json={"chat": jid}, timeout=3)
        except requests.RequestException:
            pass

    # -- enquetes e contatos (13/11/2026) ---------------------------------------
    #
    # A ponte guarda a enquete (pergunta, opções) na tabela `enquetes` e o último
    # voto de cada pessoa em `votos` (abertos por ela com a chave da enquete).
    # Ponte antiga (sem as tabelas) = nenhuma enquete, sem erro.

    def enquetes(self, jid: str, quantas: int = 5) -> list[Enquete]:
        """As últimas enquetes da conversa, a mais nova primeiro, com os votos."""
        if _e_teste(jid):
            return list(reversed(_enquetes_teste))[:quantas]
        jids = [jid] if jid.endswith("@g.us") else self._jids_da_pessoa(jid)
        marcas = ",".join("?" * len(jids))
        try:
            linhas = self._consultar(
                f"SELECT id, chat_jid, pergunta, opcoes, multipla, criador, de_mim, quando FROM enquetes "
                f"WHERE chat_jid IN ({marcas}) ORDER BY quando DESC LIMIT ?", (*jids, quantas))
            saida = []
            for id_, chat, pergunta, opcoes, multipla, criador, de_mim, quando in linhas:
                votos: dict[str, list[str]] = {o: [] for o in json.loads(opcoes or "[]")}
                for eleitor, escolhas in self._consultar(
                        "SELECT eleitor, opcoes FROM votos WHERE enquete_id = ? AND chat_jid = ?", (id_, chat)):
                    eu = "NOVA" if self.da_nova else "Léo"
                    quem = eu if eleitor == "eu" else "Léo" if self._sou_eu(eleitor) else self.nome_de(self._jid_de(eleitor))
                    for o in json.loads(escolhas or "[]"):
                        votos.setdefault(o, []).append(quem)
                autor = ("NOVA" if self.da_nova else "Léo") if de_mim else \
                    "Léo" if self._sou_eu(criador or "") else self.nome_de(self._jid_de(criador or ""))
                saida.append(Enquete(id_, chat, pergunta or "", votos, bool(multipla), autor, self._quando(quando)))
            return saida
        except sqlite3.Error:
            return []

    def _jid_de(self, usuario: str) -> str:
        """O banco das enquetes guarda só o "user" (telefone ou LID)."""
        return usuario + ("@lid" if usuario in self._nomes()[0] else "@s.whatsapp.net")

    def _sou_eu(self, usuario: str) -> bool:
        meu = self.meu_jid().split("@")[0]
        lid_pn, _, _ = self._nomes()
        return bool(meu) and (usuario == meu or lid_pn.get(usuario) == meu)

    def _postar(self, rota: str, corpo: dict) -> tuple[bool, str]:
        try:
            r = requests.post(self.api.rsplit("/", 1)[0] + "/" + rota, json=corpo, timeout=20)
            dados = r.json() if r.content else {}
        except (requests.RequestException, ValueError) as e:
            return False, f"a ponte do WhatsApp não respondeu ({e.__class__.__name__})"
        if r.status_code == 404:
            return False, "a ponte ainda é a antiga (falta religar a ponte nova)"
        self.ultimo_id = str(dados.get("id") or "")
        return bool(dados.get("success", r.ok)), str(dados.get("message") or "")

    def enviar_enquete(self, jid: str, pergunta: str, opcoes: list[str], multipla: bool = False) -> tuple[bool, str]:
        if _e_teste(jid):
            _enquetes_teste.append(Enquete(f"teste-{len(_enquetes_teste)}", TESTE_JID, pergunta,
                                           {o: [] for o in opcoes}, multipla, "Léo", dt.datetime.now()))
            _teste.append((dt.datetime.now(), texto_da_enquete(pergunta, opcoes, multipla), True))
            return True, ""
        return self._postar("poll", {"recipient": jid, "pergunta": pergunta, "opcoes": opcoes, "multipla": multipla})

    def votar(self, chat: str, id_enquete: str, opcoes: list[str]) -> tuple[bool, str]:
        if _e_teste(chat):
            for e in _enquetes_teste:
                if e.id == id_enquete:
                    for lista in e.votos.values():
                        if "Léo" in lista:
                            lista.remove("Léo")
                    for o in opcoes:
                        e.votos.setdefault(o, []).append("Léo")
                    return True, ""
            return False, "não conheço essa enquete"
        return self._postar("vote", {"chat": chat, "id": id_enquete, "opcoes": opcoes})

    def telefone_de(self, jid: str) -> str:
        """O telefone (só dígitos) de um contato, pra mandar o cartão dele."""
        usuario, _, servidor = jid.partition("@")
        if servidor == "lid":
            usuario = self._nomes()[0].get(usuario, "")
        return usuario if usuario.isdigit() and len(usuario) >= 10 else ""

    def enviar_contato(self, jid: str, nome: str, telefone: str) -> tuple[bool, str]:
        if _e_teste(jid):
            _teste.append((dt.datetime.now(), f"👤 Contato: {nome}", True))
            return True, ""
        return self._postar("contact", {"recipient": jid, "nome": nome, "telefone": telefone})


@dataclass
class Enquete:
    id: str
    chat: str
    pergunta: str
    votos: dict          # opção -> [nomes de quem votou], na ordem das opções
    multipla: bool
    autor: str
    quando: dt.datetime

    def resumo(self) -> str:
        total = len({n for v in self.votos.values() for n in v})
        partes = [f"{o}: {len(v)}" + (f" ({', '.join(v)})" if v else "") for o, v in self.votos.items()]
        return (f"📊 \"{self.pergunta}\" (de {self.autor}, id={self.id}"
                + (", pode marcar várias" if self.multipla else "") + f") — {total} votaram — " + "; ".join(partes))


def texto_da_enquete(pergunta: str, opcoes: list[str], multipla: bool = False) -> str:
    """O mesmo texto que a ponte grava no banco para uma enquete."""
    return "\n".join(["📊 Enquete: " + pergunta] + ["• " + o for o in opcoes]
                     + (["(pode marcar várias)"] if multipla else []))


_enquetes_teste: list[Enquete] = []
