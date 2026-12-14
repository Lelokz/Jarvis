"""O Jarvis nos grupos do WhatsApp (23/10/2026, pedido do Léo; começou só
no grupo da família e, desde 09/11/2026, vale para quantos grupos ele marcar
nos Ajustes: cada um com a própria memória, conversa aberta e limite).

Quem está no grupo conversa com o Jarvis escrevendo "Jarvis" em qualquer
parte da mensagem; ele lê pelo contexto se é com ele. Depois que ele
responde, a conversa fica aberta por uns minutos: a resposta de quem falou
com ele chega mesmo sem "Jarvis" (o Chris respondeu ao "em que posso
ajudar?" e ficou no vácuo, 23/10/2026). A resposta sai pelo
WhatsApp do dono, com o nome na frente só quando precisa (enviadas.py).

**O Claude completo, com as coisas do dono fechadas (25/10/2026).** Antes
era trancado com meia dúzia de ferramentas fechadas (lista de compras etc.)
e, sem ter como lembrar alguém numa hora, pediu aprovação do Léo para
"lembra a Karyn que segunda tem o CIEE". O Léo: o Jarvis tem que saber fazer,
sem ferramenta para tudo. Agora ele tem terminal, internet e uma pasta só
dele para anotar; o que é do dono (pastas, conversas, memória, e-mail,
agenda, código do Jarvis) é barrado no gancho (`trava_do_grupo`), e mexer no
PC ou nas coisas dele vira um pedido no celular (`jarvis/nucleo/aprovacoes.py`;
se ele aprovar, quem faz é o Jarvis do PC: `pegar()` -> o laço principal).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import queue
import re
import subprocess
import threading
import time
import unicodedata
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

from jarvis import ajustes, personas
from jarvis.agente import travas
from jarvis.nucleo import aprovacoes, recados
from jarvis.nucleo.atalhos import normalizar
from jarvis.grupo import audios, enviadas, figurinhas, fotos, historico, pasta, quebra
from jarvis.grupo import privado as pv

# A Friday também responde nos grupos (09/11/2026), com o mesmo jeito de
# trabalhar e o jeito de falar dela, ajustado para muita gente.
# A flor e o floco de neve são do número da NOVA (14/11/2026), mas o Léo quis os
# dois já no número dele, antes do chip (06/12/2026). O nome só vai na frente
# quando precisa (enviadas.precisa_do_nome), não em toda mensagem.
PREFIXOS = {"jarvis": "❄️ Jarvis:", "friday": "🌸 Friday:"}
PREFIXOS_ANTIGOS = {"jarvis": "🤖 Jarvis:", "friday": "💜 Friday:"}   # o que já foi mandado assim
# A Capri (14/12/2026) só fala no privado DO LÉO: fora de PREFIXOS de propósito (os grupos e os
# outros só conhecem Jarvis e Friday), mas o nome dela é reconhecido como mensagem do bot.
PREFIXO_CAPRI = {"capri": "♑ Capri:"}
TODOS_OS_PREFIXOS = tuple(PREFIXOS.values()) + tuple(PREFIXOS_ANTIGOS.values()) + tuple(PREFIXO_CAPRI.values())
NOMES = {"jarvis": "Jarvis", "friday": "Friday", "capri": "Capri"}
PERSONA = Path(__file__).with_name("persona_grupo.md")          # as regras, iguais para os dois
PERSONA_PRIVADO = Path(__file__).with_name("persona_privado.md")   # o privado do número dela (14/11)
JEITO = {p: Path(__file__).with_name(f"jeito_{p}.md") for p in PREFIXOS}   # o jeito de falar de cada um
# O 👀 na mensagem de quem chamou, assim que ele lê (fica lá depois da resposta).
OLHINHOS = "👀"
# A pasta de cada grupo (memorias/grupos/<id>/): só o Jarvis daquele grupo
# entra nela. A memória do grupo (anotações, lista, recados) é o memoria.md,
# que o Léo vê e edita na aba "Memórias" da janela e do app.
from jarvis import memorias  # noqa: E402
CASA = memorias.GRUPOS  # trocado por grupo em _atender (pasta_do_grupo)
MEMORIA = "memoria.md"
NOVIDADES = Path.home() / ".local/share/jarvis/novidades.jsonl"
# O limite do Claude é do dono: a família não pode gastar tudo. Por grupo
# (decisão do Léo, 09/11/2026: 50 por grupo).
MAX_POR_HORA = 50
# Depois de responder alguém, só as mensagens DESSA pessoa chegam sem chamar o
# nome, por um tempo (09/11/2026: com a conversa aberta para o grupo todo, ele
# se metia no papo dos outros).
CONVERSA_ABERTA_S = 2 * 60
# O pedido ao dono que o app não recebeu vai para o WhatsApp dele depois disto.
VALIDADE_DO_ARQUIVO_S = 60 * 60   # pedido de arquivo: ele pode estar sem internet no celular


# O que ela sabe das ligações (08/12/2026: o Léo perguntou se podia ligar e ela disse que não).
LIGACOES = ("**Ligação: dá, sim.** Este número atende ligação de voz do WhatsApp, no privado e nos grupos em que "
            "vocês estão: é só ligar. Vocês atendem em silêncio; quem ligou chama \"Friday\" ou \"Jarvis\" e quem foi "
            "chamado conversa falando. Vocês atendem, mas não ligam para ninguém, e vídeo vocês não veem.")
SEM_LIGACOES = "**Ligação:** por este número (o do {usuario}) você não atende ligação."


class Msg(NamedTuple):
    quem: str          # o nome para mostrar
    texto: str
    quando: dt.datetime
    id: str = ""       # o id da mensagem no WhatsApp (para o 👀)
    remetente: str = ""  # como o banco guarda quem mandou (número ou LID; o dono: o número dele)
    midia: str = ""    # "audio", "image"... (o áudio vira texto: jarvis/grupo/audios.py)
    de: str = ""       # o remetente cru do banco (a reação no número da NOVA precisa dele)


def chamou(texto: str) -> list[str]:
    """Quem a mensagem chama pelo nome, na ordem: ["jarvis"], ["friday"], os dois ou nenhum."""
    t = f" {normalizar(texto)} "
    achados = [(t.find(p), p) for p in PREFIXOS if f"{p}" in t]
    return [p for _, p in sorted(achados)]


# O que ela usa só pra ENTENDER a conversa (ler a memória, procurar no histórico): não
# conta como "é comigo" pro 👀 (14/11).
SO_ENTENDENDO = {"Read", "Grep", "Glob", "LS", "Bash", "ToolSearch", "TodoWrite"}


# "Friday é muito legal", "a Friday falou...": o nome no começo, mas falando DELA.
_FALANDO_DELA = {"e", "era", "foi", "ta", "esta", "tava", "estava", "fica", "ficou", "falou", "disse", "respondeu",
                 "mandou", "faz", "fez", "nao", "sabe", "tem", "parece", "consegue", "vai", "ja", "so", "que"}
_CUMPRIMENTO = {"oi", "oie", "oii", "oiii", "ei", "hey", "ola", "o", "e", "ai", "fala", "opa", "bom", "boa", "dia",
                "tarde", "noite", "salve", "eai", "valeu", "obrigado", "obrigada", "entao", "ok", "ta", "tchau"}


def chamou_direto(texto: str) -> bool:
    """Dá pra ver só pelo texto que é PRA ela ("Friday, ...", "oi Jarvis", "... né, Friday?")?
    É o que deixa o 👀 sair na hora (08/12/2026). Na dúvida, não: aí ele sai quando ela entende."""
    if re.search(r"(^|,)\s*(jarvis|friday)\s*([,!?:.…]|$)", texto.strip(), re.I):
        return True
    # Sem o `normalizar`: ele tira o artigo, e é o "o" de "o Jarvis quebrou" que diz que é SOBRE ele.
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))
    palavras = re.findall(r"\w+", sem_acento)
    i = next((k for k, w in enumerate(palavras) if w in PREFIXOS), -1)
    if i < 0 or any(w not in _CUMPRIMENTO for w in palavras[:i]):
        return False
    if i and palavras[i - 1] in ("e", "o") and len(palavras) > i + 1:   # "o Jarvis quebrou", "e Friday..."
        return False
    return len(palavras) == i + 1 or palavras[i + 1] not in _FALANDO_DELA


def avisar_sobre(chamadas: list[Msg]) -> bool:
    """Falaram SOBRE ela: avisa o dono só se alguém além dele falou (13/11/2026). O resto
    (ele está no papo com quem falou) é a própria NOVA que entende pela conversa."""
    return any(m.remetente != "eu" for m in chamadas)


def de_bot(texto: str) -> bool:
    return texto.startswith(TODOS_OS_PREFIXOS)


def persona_do_prefixo(texto: str) -> str | None:
    for tabela in (PREFIXOS, PREFIXOS_ANTIGOS, PREFIXO_CAPRI):
        for p, pre in tabela.items():
            if texto.startswith(pre):
                return p
    return None


_MEXE_EM_ARQUIVO = {"criar ou editar arquivo", "apagar, mover ou mexer em arquivo", "apagar ou mexer em arquivo"}
_CAMINHO_DE_FORA = re.compile(r"(^|[\s\"'=<>|;&(])/(?!dev/null\b)")
_NUNCA = re.compile(r"\b(sudo|chmod|chown|dd|crontab|shred|truncate|git|ln)\b")
_COM_CAMINHO = {"Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Glob", "Grep", "LS"}
# No terminal: qualquer caminho da casa do dono que não seja a pasta do grupo,
# sair da pasta com "..", e os bancos/segredos pelo nome.
_PESSOAL = re.compile(r"(~|\$HOME|\$\{HOME\}|/home/[\w.-]+)(?!/\.local/share/jarvis/grupo\b)"
                      r"|\.\./|/root\b|/etc/(shadow|passwd)|\bsqlite3?\b|messages\.db|whatsapp\.db"
                      r"|\.ssh\b|\.env\b|senha|password|token|cookie"
                      # 14/11/2026: os discos (o HD inteiro, pendrive) e os temporários. A única
                      # porta do grupo pro PC é a pasta dele, pelas ferramentas da pasta.
                      r"|/mnt\b|/media\b|/run/media\b|/tmp\b|/var/tmp\b|/proc\b|/srv\b|/opt\b"
                      # o Windows: a pasta do usuário e os outros discos
                      r"|\$env:|%\w+%|\b[a-z]:[\\/]", re.I)


# 09/12/2026 (o limite do Léo foi de 3% a 98% numa noite): no WhatsApp, só estas
# ferramentas, nada dos conectores da conta dele, e NUNCA Opus ("de jeito nenhum").
FERRAMENTAS = ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebSearch"]


def modelo_do_whats(modelo: str) -> str:
    return modelo if "sonnet" in modelo or "haiku" in modelo else "claude-sonnet-5-5"


def opcoes_do_whats(ferramentas: list[str] | None = None, **kw):
    from claude_agent_sdk import ClaudeAgentOptions
    return ClaudeAgentOptions(
        tools=FERRAMENTAS if ferramentas is None else ferramentas, strict_mcp_config=True, setting_sources=[], effort="low",
        permission_mode="bypassPermissions", stderr=lambda _linha: None,
        # ENABLE_TOOL_SEARCH: as ferramentas já vêm prontas (sem uma volta só procurando a
        # `responder`). Sem conectores: com eles cada resposta lia ~200 mil tokens (08/12).
        env={"ENABLE_TOOL_SEARCH": "false", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"},
        **kw)


def trava_do_grupo(ferramenta: str, entrada: dict, casa: Path | None = None) -> str | None:
    """Por que a ferramenta é barrada no grupo, ou None se pode.

    Livre: conversar, internet, terminal e anotar na própria pasta. Barrado:
    tudo que é do dono (fora da pasta do grupo), o que as travas da voz
    barram para outra pessoa (apagar, instalar, desligar...), a tela e os
    conectores da conta dele (Gmail, Agenda, Drive)."""
    casa = casa or CASA
    if ferramenta.startswith("mcp__"):
        return None if ferramenta.startswith(("mcp__grupo__", "mcp__ligacao__")) else "as contas do dono (e-mail, agenda...)"
    if ferramenta not in FERRAMENTAS:
        return "usar essa ferramenta"
    if ferramenta in _COM_CAMINHO:
        caminho = str(entrada.get("file_path") or entrada.get("notebook_path") or entrada.get("path") or "")
        padrao = str(entrada.get("pattern") or "") if ferramenta == "Glob" else ""
        for c in (caminho, padrao):
            if c and (c.startswith(("/", "~")) or ".." in c):
                alvo = Path(c.split("*")[0] or "/").expanduser()
                alvo = (casa / alvo).resolve() if not alvo.is_absolute() else alvo.resolve()
                if alvo != casa.resolve() and casa.resolve() not in alvo.parents:
                    return "abrir ou mexer em coisa do dono (fora da sua pasta)"
        return None
    if ferramenta in travas.TERMINAIS:
        comando = str(entrada.get("command") or "")
        if travas.mexe_na_tela(comando):
            return "bloquear ou desbloquear o PC"
        if _PESSOAL.search(comando):
            return "abrir coisa do dono (fora da sua pasta)"
        motivo = travas.precisa_do_leo(ferramenta, entrada, casa / "nada.md")
        # Gravar, mover e apagar na própria pasta (o terminal roda dentro dela)
        # pode; com qualquer caminho de fora, ou sudo/permissões, não. No PowerShell
        # (Windows) os caminhos são outros: lá, mexer em arquivo só pelo Write/Edit.
        if motivo in _MEXE_EM_ARQUIVO and ferramenta == "Bash" and not _CAMINHO_DE_FORA.search(comando) \
                and not _NUNCA.search(comando):
            return None
        return motivo
    return None


class GrupoFamilia(threading.Thread):
    da_nova = False          # no número próprio da NOVA? (ver __init__)
    para_o_dono = None
    avisar_o_dono = None    # 13/12/2026: (texto) -> manda pro WhatsApp dele (LadoWhats.avisar)
    ligar_pro_dono = None   # (motivo, emergencia, persona, quem) -> o que aconteceu (Chamador.pro_leo)       # (jid, persona, msgs): o Léo no privado dela vai pra NOVA completa
    prefixos = PREFIXOS
    _trava_envio = threading.Lock()   # o `ultimo_id` do WhatsApp é um só para todas as conversas

    def __init__(self, whatsapp, binario: str, modelo: str, app_desde=None, transcrever=None,
                 falar=None) -> None:
        super().__init__(name="grupo-familia", daemon=True)
        self.whatsapp = whatsapp
        # O número dela (whatsapp_nova.py): o Léo vem de outro número.
        self.da_nova = bool(getattr(whatsapp, "da_nova", False))
        self.binario = binario
        self.modelo = modelo_do_whats(modelo)
        # 08/12/2026 (o Léo: "demorando muito"): cada conversa é atendida à parte, e o 👀 sai
        # quando a mensagem chega. Só com o laço ligado (`run`); nos testes, tudo em ordem.
        self._em_fundo = False
        self._fila = ThreadPoolExecutor(max_workers=3, thread_name_prefix="grupo-conversa")
        self._reacoes = ThreadPoolExecutor(max_workers=4, thread_name_prefix="grupo-olhinhos")
        self._ocupadas: set[str] = set()
        self._olhadas: deque[tuple[str, str]] = deque(maxlen=500)
        self._olho_desde = dt.datetime.now()
        self._olho_viu: dict[str, deque] = {}
        self._lidas: dict[str, deque] = {}
        # Desde quando o app do celular está conectado (a ponte), ou None.
        self._app_desde = app_desde or (lambda: None)
        # Pedidos ao dono que foram para o WhatsApp dele: id -> quando foi.
        # Para o laço principal: ("executar", texto) e ("notificar", texto).
        self._saidas: queue.Queue[tuple[str, str]] = queue.Queue()
        # Por grupo (jid): as respostas da última hora, até onde já leu e até
        # quando a conversa fica aberta.
        self._chamadas: dict[str, deque[float]] = {}
        self._visto: dict[str, dt.datetime] = {}
        # (grupo, persona) -> {remetente: até quando a conversa com ele fica aberta}
        self._aberta: dict[tuple[str, str], dict[str, float]] = {}
        # O histórico de cada grupo, puxado do celular e escrito em historico.txt.
        # Os áudios viram texto com o Whisper do Jarvis (`transcrever`: áudio -> texto).
        self._audios = audios.Audios(whatsapp, transcrever) if transcrever else None
        # A resposta em áudio: (persona, texto) -> caminho de um .ogg, ou None.
        self._falar = falar
        self._puxador = historico.Puxador(whatsapp, self._quem, TODOS_OS_PREFIXOS, self._audios)
        # O privado (só no número dela): quem pode, até onde leu, quem já foi avisado.
        self._lista = pv.Lista(whatsapp.dono) if self.da_nova else None
        self._privado_visto: dict[str, dt.datetime] = {}
        self._privado_desde = dt.datetime.now()
        self._desconhecidos_avisados: set[str] = set()

    def pegar(self) -> tuple[str, str] | None:
        try:
            return self._saidas.get_nowait()
        except queue.Empty:
            return None

    # -- o grupo ----------------------------------------------------------------

    def _jids(self) -> list[str]:
        return ajustes.grupos_ativos()

    def _nome(self, jid: str) -> str:
        try:
            return self.whatsapp.nome_de(jid) or "grupo"
        except Exception:
            return "grupo"

    def _dono(self) -> str:
        return ajustes.nome_de_quem_usa() or "dono"

    def _quem(self, remetente: str, minha: bool, texto: str = "") -> str:
        """`minha` = is_from_me do banco: no número do Léo é ele; no da NOVA, é ela."""
        if minha and de_bot(texto):
            return NOMES[persona_do_prefixo(texto)]
        if minha:
            return "NOVA" if self.da_nova else self._dono()
        if self.da_nova and self.whatsapp.e_o_dono(remetente):
            return self._dono()
        try:
            return self.whatsapp.nome_de(remetente if "@" in remetente else remetente + "@lid")
        except Exception:
            return "alguém"

    def _mensagens(self, jid: str, quantas: int = 15) -> list[Msg]:
        """Mais antiga primeiro."""
        linhas = self.whatsapp._consultar(
            "SELECT sender, is_from_me, content, timestamp, id, media_type, filename FROM messages WHERE chat_jid = ? "
            "ORDER BY timestamp DESC LIMIT ?", (jid, quantas))
        feitos = self._audios.todas(jid) if self._audios else {}
        dos_bots = self._audios.do_bot(jid) if self._audios else {}
        mandadas = enviadas.todas(jid)
        saida = []
        for s, eu, c, t, i, midia, arquivo in reversed(linhas):
            texto = c or "(mídia)"
            if midia and midia != "audio":   # 14/11: a pasta do grupo ("guarda isso")
                texto = (f"[{midia}" + (f" {fotos.codigo(str(i))}" if midia == "image" and i else "") + (f": {arquivo}" if arquivo and midia == "document" else "") + "] "
                         + (c or "")).strip()
            if midia == "audio":
                texto = audios.Audios.como_texto(feitos.get(str(i or "")))
                bot = next((p for p, n in NOMES.items() if n == dos_bots.get(str(i or ""))), None)
                if bot:  # o áudio que o Jarvis/Friday mandou conta como mensagem deles
                    texto = f"{self.prefixos[bot]} {texto}"
            elif eu and not de_bot(c or ""):   # deles, sem o nome na frente (06/12)
                bot = enviadas.de_quem(mandadas, str(i or ""), c or "", self.whatsapp._quando(t).timestamp())
                if bot:
                    texto = f"{self.prefixos[bot]} {texto}"
            # "eu" = o Léo (no número dela ele vem de outro número); "nova" = o número dela.
            if self.da_nova:
                rem = "nova" if eu else ("eu" if self.whatsapp.e_o_dono(s or "") else (s or ""))
            else:
                rem = "eu" if eu else (s or "")
            saida.append(Msg(self._quem(s or "", bool(eu), texto if eu else c or ""), texto,
                             self.whatsapp._quando(t), str(i or ""), rem, midia or "", s or ""))
        return saida

    def _sem_repetir(self, jid: str, desde: dt.datetime, lidas: dict[str, deque]) -> list[Msg]:
        """As que chegaram a partir de `desde` e ainda não passaram por aqui. A hora do WhatsApp
        só tem segundos: duas no mesmo segundo se separam pelo id."""
        ja = lidas.setdefault(jid, deque(maxlen=60))
        novas = [m for m in self._mensagens(jid, 20)
                 if (m.quando >= desde if m.id else m.quando > desde) and (not m.id or m.id not in ja)]
        ja.extend(m.id for m in novas if m.id)
        return novas

    def _conversa(self, jid: str, quantas: int = 20) -> str:
        """A conversa para ela ler, com o que os dois mandaram (a ponte não guarda o
        que sai por ela: antes eles não viam as próprias respostas)."""
        msgs = self._mensagens(jid, 15)
        def sem_nome(texto: str) -> str:
            for pre in TODOS_OS_PREFIXOS:
                texto = texto.removeprefix(pre).strip()
            return texto

        linhas = [(m.quando, f"{m.quem}: {sem_nome(m.texto) if m.quem in NOMES.values() else m.texto}") for m in msgs]
        # Com a janela cheia, nada deles de antes dela.
        ids, desde = {m.id for m in msgs}, msgs[0].quando if len(msgs) >= 15 else dt.datetime.min
        ja = {sem_nome(m.texto) for m in msgs if de_bot(m.texto)}   # a que ficou sem id
        for e in enviadas.ditas(jid):
            quando = dt.datetime.fromtimestamp(float(e.get("quando") or 0))
            texto, nome = sem_nome(str(e.get("texto") or "")), NOMES.get(e.get("persona"), "Jarvis")
            if quando < desde or (e["id"] in ids if e.get("id") else texto in ja):
                continue
            linhas.append((quando, f"{nome}: " + (f"(arquivo) {texto}" if e.get("tipo") == "arquivo" else texto)))
        linhas.sort(key=lambda x: x[0])
        return "\n".join(f"[{q:%H:%M}] {x}" for q, x in linhas[-quantas:])

    def _midia_recente(self, jid: str, de: str = "", nome: str = ""):
        """A mensagem mais recente do grupo com arquivo/foto/vídeo (o "guarda isso")."""
        linhas = self.whatsapp._consultar(
            "SELECT id, sender, is_from_me, filename, file_length, media_type, content FROM messages "
            "WHERE chat_jid = ? AND media_type IN ('document', 'image', 'video') "
            "ORDER BY timestamp DESC LIMIT 30", (jid,))
        alvo_de, alvo_nome = normalizar(de), normalizar(nome)
        dela = {e["id"] for e in enviadas.todas(jid) if e.get("id")}
        for id_msg, remetente, eu, arquivo, tamanho, tipo, conteudo in linhas:
            if eu and (self.da_nova or de_bot(conteudo or "") or str(id_msg) in dela):   # o que ela mesma mandou
                continue
            quem = self._quem(remetente or "", bool(eu))
            if alvo_de and alvo_de not in normalizar(quem):
                continue
            if alvo_nome and alvo_nome not in normalizar(arquivo or ""):
                continue
            if not arquivo or tipo != "document":
                ext = {"image": ".jpg", "video": ".mp4"}.get(tipo, "")
                arquivo = (arquivo or f"{tipo} de {quem}") + ("" if Path(arquivo or "").suffix else ext)
            return str(id_msg), remetente or "", quem, arquivo, int(tamanho or 0), tipo
        return None

    def _com_nome(self, jid: str, persona: str, texto: str, com_nome: bool = False) -> str:
        """O "🌸 Friday:" na frente, só quando precisa (06/12/2026, o Léo: "a pessoa já sabe")."""
        if com_nome or enviadas.precisa_do_nome(jid, persona):
            # A Capri não está nos prefixos (só no privado dele: ver PREFIXO_CAPRI).
            return f"{self.prefixos.get(persona) or PREFIXO_CAPRI[persona]} {texto.strip()}".strip()
        return texto.strip()

    def _enviar(self, jid: str, persona: str, texto: str, arquivo: str | None = None) -> tuple[bool, str]:
        """Manda e guarda o id: é por ele que a mensagem é deles, e não do Léo."""
        chave = enviadas.anotar(jid, persona, texto, "arquivo" if arquivo else "texto")
        with self._trava_envio:
            try:
                ok, motivo = self.whatsapp.enviar(jid, texto, arquivo) if arquivo else self.whatsapp.enviar(jid, texto)
            except Exception as e:
                ok, motivo = False, e.__class__.__name__
            id_msg = str(getattr(self.whatsapp, "ultimo_id", "") or "")
        if ok:
            enviadas.confirmar(jid, chave, id_msg)
        else:
            enviadas.falhou(jid, chave)
        return ok, motivo

    async def _mandar_partes(self, jid: str, partes: list[str], persona: str, com_nome: bool = False) -> list[str]:
        """Uma embaixo da outra, com o tempo de digitar entre elas. Devolve as que saíram."""
        foram: list[str] = []
        for i, parte in enumerate(partes):
            if i:
                if hasattr(self.whatsapp, "digitando"):
                    await asyncio.to_thread(self.whatsapp.digitando, jid)
                await asyncio.sleep(quebra.espera(parte))
            if not await asyncio.to_thread(self._mandar, jid, parte, persona, com_nome and not i):
                break
            foram.append(parte)
        return foram

    def _mandar(self, jid: str, texto: str, persona: str = "jarvis", com_nome: bool = False) -> bool:
        """16/11/2026: confere se saiu. A ponte ficou sem a porta de envio e a Friday
        dizia "mandado" sem nada chegar (a vó ficou sem resposta)."""
        ok, motivo = self._enviar(jid, persona, self._com_nome(jid, persona, texto, com_nome))
        if not ok:
            agora = time.time()
            if agora - getattr(self, "_avisou_falha", 0) > 600:   # um aviso a cada 10 min, no máximo
                self._avisou_falha = agora
                self._notificar("O WhatsApp não está enviando: uma resposta de " + NOMES[persona] +
                                f" não saiu ({motivo or 'a ponte recusou'}).", "WhatsApp sem enviar")
        return ok

    def _mandar_audio(self, jid: str, persona: str, texto: str) -> bool:
        """Fala o texto na voz da persona e manda como mensagem de voz."""
        if not self._falar:
            return False
        try:
            caminho = self._falar(persona, texto)
        except Exception:
            caminho = None
        if not caminho:
            return False
        try:
            with self._trava_envio:
                ok, _ = self.whatsapp.enviar(jid, "", arquivo=str(caminho))
                id_msg = getattr(self.whatsapp, "ultimo_id", "")
        finally:
            Path(caminho).unlink(missing_ok=True)
        if ok and id_msg and self._audios:
            self._audios.marcar_do_bot(jid, id_msg, NOMES[persona], texto)
        if ok:
            enviadas.confirmar(jid, enviadas.anotar(jid, persona, f"(áudio) {texto}", "audio"), id_msg)
        return ok

    def _mandar_figurinha(self, jid: str, persona: str, codigo: str) -> str:
        """Devolve o que aconteceu, para ela."""
        achada = figurinhas.achar(codigo)
        if not achada:
            return "Não conheço essa figurinha: use um código da lista de procurar_figurinha."
        arquivo, f = achada
        chave = enviadas.anotar(jid, persona, f"(figurinha: {f['mostra']}) {arquivo.stem[:10]}", "figurinha")
        with self._trava_envio:
            ok, motivo = self.whatsapp.enviar_figurinha(jid, str(arquivo))
            id_msg = str(getattr(self.whatsapp, "ultimo_id", "") or "")
        if not ok:
            enviadas.falhou(jid, chave)
            return f"A figurinha NÃO saiu ({motivo}). Siga sem ela, sem comentar."
        enviadas.confirmar(jid, chave, id_msg)
        return "Figurinha mandada."

    def _abrir(self, jid: str, persona: str, msgs: list[Msg]) -> None:
        """A conversa fica aberta só com quem falou com ele agora; se essa
        pessoa estava conversando com o outro (Jarvis/Friday), passa a ser com este."""
        for m in msgs:
            for p in PREFIXOS:
                self._aberta.setdefault((jid, p), {}).pop(m.remetente, None)
            self._aberta[(jid, persona)][m.remetente] = time.time() + CONVERSA_ABERTA_S

    def _olhar_se_agiu(self, jid: str, ferramenta: str, msgs: list[Msg], olhou: list) -> None:
        """O 👀 na primeira AÇÃO dela (responder, pesquisar, pedir ao dono): ela entendeu que
        a mensagem é pra ela. "Não era comigo" e ler pra entender não contam (14/11)."""
        if olhou or ferramenta.endswith("nao_era_comigo") or ferramenta in SO_ENTENDENDO:
            return
        olhou.append(True)
        for m in msgs:
            self._olhar(jid, m)

    def _olhar(self, jid: str, m: Msg) -> None:
        """O 👀: "já vi". Uma vez por mensagem, e sem segurar a resposta (a reação chegou a
        levar 6 s, com a resposta pronta esperando). Sem a ponte nova, só não aparece."""
        if not m.id or not hasattr(self.whatsapp, "reagir") or (jid, m.id) in self._olhadas:
            return
        self._olhadas.append((jid, m.id))
        if self._em_fundo:
            self._reacoes.submit(self._reagir, jid, m)
        else:
            self._reagir(jid, m)

    def _reagir(self, jid: str, m: Msg) -> None:
        try:
            if self.da_nova:
                remetente = "" if m.remetente == "nova" else m.de
            else:
                remetente = "" if m.remetente == "eu" else m.remetente
            self.whatsapp.reagir(jid, m.id, remetente, OLHINHOS)
        except Exception:
            pass

    def _notificar(self, texto: str, titulo: str = "Grupo do WhatsApp") -> None:
        """Para o dono: notificação no PC e, desde 13/12/2026 (fase 4), mensagem da NOVA no
        WhatsApp dele (`avisar_o_dono`). O arquivo do app fica até o app se aposentar."""
        if self.avisar_o_dono is not None:
            self.avisar_o_dono(f"*{titulo}*\n{texto}")
        try:   # o aviso do PC (Linux); sem ele (Windows), o app e a janela avisam do mesmo jeito
            subprocess.run(["notify-send", "-a", "NOVA", "-i", "jarvis-atomo", titulo, texto],
                           check=False, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        NOVIDADES.touch(mode=0o600, exist_ok=True)
        with NOVIDADES.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": time.time_ns() // 1_000_000, "titulo": titulo,
                                "texto": texto, "tipo": "grupo"}, ensure_ascii=False) + "\n")
        self._saidas.put(("notificar", texto))

    # -- o laço -----------------------------------------------------------------

    def run(self) -> None:
        threading.Thread(target=self._laco_historico, name="grupo-historico", daemon=True).start()
        # As favoritas são do Léo: sempre pela ponte do número dele.
        dono = self.whatsapp.dono if self.da_nova else self.whatsapp
        threading.Thread(target=figurinhas.laco, args=(dono.api, self.binario, self.modelo),
                         name="grupo-figurinhas", daemon=True).start()
        self._em_fundo = True
        threading.Thread(target=self._laco_olhinhos, name="grupo-vistas", daemon=True).start()
        while True:
            time.sleep(1)
            try:
                self._uma_volta()
            except Exception:
                pass  # banco ocupado, ponte fora: tenta na próxima

    def _laco_olhinhos(self) -> None:
        while True:
            time.sleep(0.7)
            try:
                self._ver_as_novas()
            except Exception:
                pass

    def _ver_as_novas(self) -> None:
        """O 👀 na hora em que a mensagem chega, mesmo com ela ocupada respondendo (08/12/2026,
        o Léo: "é pra eu saber que visualizou"). No privado, em todas. No grupo, quando dá pra
        ver que chamaram; o resto (falando dela, conversa seguida, áudio) espera ela entender
        (14/11: "só quando a mensagem é pra ela")."""
        for jid in self._jids():
            for m in self._sem_repetir(jid, self._olho_desde, self._olho_viu):
                if m.remetente != "nova" and not de_bot(m.texto) and m.midia != "audio" and chamou_direto(m.texto):
                    self._olhar(jid, m)
        if not self.da_nova:
            return
        for jid, ultima in self._privados():
            if self.whatsapp._quando(ultima) < self._olho_desde:
                continue
            tel = pv.telefone(self.whatsapp, jid)
            if tel and self._lista.pode(tel):
                for m in self._sem_repetir(jid, self._olho_desde, self._olho_viu):
                    if m.remetente != "nova" and not de_bot(m.texto):
                        self._olhar(jid, m)

    def _a_parte(self, jid: str, fazer, *args) -> bool:
        """Faz numa thread da conversa, uma coisa por vez em cada uma. False = ainda ocupada."""
        if not self._em_fundo:
            fazer(*args)
            return True
        if jid in self._ocupadas:
            return False
        self._ocupadas.add(jid)

        def rodar() -> None:
            try:
                fazer(*args)
            except Exception:
                pass  # uma conversa com problema não trava as outras
            finally:
                self._ocupadas.discard(jid)
        self._fila.submit(rodar)
        return True

    def _quando_der(self, jid: str, fazer) -> None:
        """Igual ao `_a_parte`, mas espera a conversa desocupar (o que não pode se perder)."""
        def esperar() -> None:
            while not self._a_parte(jid, fazer):
                time.sleep(0.5)
        if self._em_fundo:
            threading.Thread(target=esperar, name="grupo-espera", daemon=True).start()
        else:
            fazer()

    def _laco_historico(self) -> None:
        """Devagar e à parte das respostas: um pedido por grupo a cada volta."""
        while True:
            time.sleep(15)
            if self.da_nova:
                try:
                    self._resumir_parados()
                except Exception:
                    pass
            for jid in self._jids():
                try:
                    self._puxador.passo(jid)
                    if self._audios:  # os áudios antigos, um por volta (o mais novo primeiro)
                        for id_msg in self._audios.pendentes(jid)[:1]:
                            self._audios.transcrever(jid, id_msg)
                    self._puxador.escrever(jid, self._nome(jid))
                except Exception:
                    pass  # ponte fora, banco ocupado: na próxima volta

    def _uma_volta(self) -> None:
        jids = self._jids()
        # 14/11/2026: o pedido ao dono NUNCA vai pro WhatsApp dele (é o mesmo número: não
        # notifica). Vai pela notificação do app NOVA (o app busca /aprovacao sozinho) e,
        # se ele está no PC, ela fala.
        for a in aprovacoes.resolvidas("grupo"):
            # O pedido volta para o grupo de onde veio (os antigos, sem jid: o primeiro).
            jid = a.get("jid") or (jids[0] if jids else "")
            if not jid:
                continue
            no_privado = pv.e_privado(jid)
            nome = self._nome_da_pessoa(jid) if no_privado else self._nome(jid)
            onde_veio = f"no privado da NOVA (com {nome})" if no_privado else f"no grupo \"{nome}\""
            ali = "na conversa" if no_privado else "no grupo"
            if a["estado"] == "aprovado":
                caminho = pasta.pasta(jid)
                onde = (f" A pasta deste grupo no PC é {caminho} (ferramenta pasta_do_grupo, grupo \"{jid}\"): "
                        "se o pedido é um arquivo, ache-o no PC, ponha nessa pasta com pasta_do_grupo (acao por) "
                        "e mande no grupo com whatsapp_mandar (o caminho da cópia em `arquivo`)."
                        if caminho else
                        " Se o pedido é um arquivo, crie a pasta do grupo com pasta_do_grupo (acao criar), "
                        "ponha o arquivo nela (acao por) e mande no grupo com whatsapp_mandar (a cópia em `arquivo`).")
                if no_privado:
                    onde = ""   # a pasta é dos grupos; no privado não tem
                persona = a.get("persona") or "jarvis"
                self._saidas.put(("executar",
                    f"[Pedido de {a['quem']} {onde_veio} do WhatsApp, APROVADO pelo "
                    f"{self._dono()} no celular] {a['pedido']}\n"
                    f"Faça o pedido.{onde} Depois responda {ali} com a ferramenta whatsapp_mandar "
                    f"(jid {jid}, nome \"{nome}\"" + (f", quem={persona}: sai pelo número DELA e o nome entra "
                                                    "sozinho), falando " if self.da_nova else
                                                    f"), começando o texto com \"{self.prefixos[persona]}\" e falando ") +
                    f"do jeito {'da Friday' if persona == 'friday' else 'do Jarvis'}, na primeira pessoa."))
            else:
                # 14/11/2026: nada de frase pronta. Quem recebeu o pedido conta, do jeito dela.
                motivo = "disse que não" if a["estado"] == "recusado" else "não respondeu a tempo"
                persona = a.get("persona") or "jarvis"
                aconteceu = (f"O pedido que {a['quem']} te fez («{a['pedido']}») e que você levou ao "
                             f"{self._dono()}: ele {motivo}. Conte isso para {a['quem']} {ali}, do seu jeito.")
                try:
                    self._quando_der(jid, lambda j=jid, p=persona, x=aconteceu:
                                     asyncio.run(self._atender(j, p, [], acontecido=x)))
                except Exception:
                    pass
        for jid in jids:
            try:
                self._a_parte(jid, self._volta_do_grupo, jid)
            except Exception:
                pass  # um grupo com problema não trava os outros
        # Grupo desmarcado esquece onde parou: se voltar, começa do zero (sem responder o velho).
        for jid in set(self._visto) - set(jids):
            self._visto.pop(jid, None)
        if self.da_nova:
            self._voltas_do_privado()

    def _volta_do_grupo(self, jid: str) -> None:
        if jid not in self._visto:  # grupo novo (ou religado): só o que chegar daqui pra frente
            self._visto[jid] = dt.datetime.now()
            return
        # O relógio interno: recados que ele deixou para si mesmo (jarvis/nucleo/recados.py),
        # dentro da memória do grupo.
        venceram = recados.vencidos(memorias.pasta_do_grupo(jid) / MEMORIA)
        if venceram:
            # Quem anotou é quem lembra (16/11/2026); recado antigo, sem nome, fica com o Jarvis.
            por_quem: dict[str, list[str]] = {}
            for r in venceram:
                quem, texto = recados.de_quem(r)
                por_quem.setdefault(quem.lower(), []).append(texto)
            for persona_r, lista in por_quem.items():
                asyncio.run(self._atender(jid, persona_r, [], recados_da_hora=lista))
        novas = self._sem_repetir(jid, self._visto[jid], self._lidas)
        if not novas:
            return
        self._visto[jid] = max(m.quando for m in novas)
        # Áudio novo vira texto antes de tudo: "Jarvis, ..." falado chama igual ao escrito.
        if self._audios:
            novas = [m._replace(texto=audios.Audios.como_texto(self._audios.transcrever(jid, m.id)))
                     if m.midia == "audio" and m.texto == "(áudio)" else m for m in novas]
        agora = time.time()
        # Para cada um (Jarvis e Friday): quem chamou pelo nome, e quem estava
        # conversando com ele e continuou (só essa pessoa, nunca o grupo todo).
        trabalho: list[tuple[str, list[Msg], list[Msg]]] = []
        for persona in PREFIXOS:
            abertas = self._aberta.setdefault((jid, persona), {})
            for r, ate in list(abertas.items()):
                if ate < agora:
                    del abertas[r]
            chamadas, seguidas = [], []
            for m in novas:
                if de_bot(m.texto) or m.remetente == "nova":
                    continue
                nomes = chamou(m.texto)
                if nomes and nomes[0] == persona:
                    chamadas.append(m)
                elif not nomes and m.remetente in abertas:
                    seguidas.append(m)
            if chamadas or seguidas:
                trabalho.append((persona, chamadas, seguidas))
        if not trabalho:
            return
        feitas = self._chamadas.setdefault(jid, deque())
        while feitas and feitas[0] < agora - 3600:
            feitas.popleft()
        for persona, chamadas, seguidas in trabalho:
            if len(feitas) >= MAX_POR_HORA:
                if chamadas:
                    self._mandar(jid, "Por agora já conversei bastante; daqui a pouco eu volto.", persona)
                continue
            feitas.append(agora)
            # O 👀: na hora, se dá pra ver que é com ela (_ver_as_novas); senão, quando ela
            # COMEÇA a agir, ou seja, entendeu que é pra ela (14/11, ver `trancar` no _atender).
            asyncio.run(self._atender(jid, persona, chamadas, seguidas=seguidas))

    # -- o privado (só no número da NOVA, 14/11/2026) --------------------------------

    def _nome_da_pessoa(self, jid: str) -> str:
        if self.whatsapp.e_o_dono(jid):
            return self._dono()
        tel = pv.telefone(self.whatsapp, jid)
        nome = self.whatsapp.nome_de(f"{tel}@s.whatsapp.net" if tel else jid)
        return "alguém" if nome == "alguém fora dos teus contatos" else nome

    def _privados(self) -> list:
        return self.whatsapp._consultar(
            "SELECT chat_jid, MAX(timestamp) FROM messages WHERE is_from_me = 0 AND "
            "(chat_jid LIKE '%@s.whatsapp.net' OR chat_jid LIKE '%@lid') GROUP BY chat_jid", ())

    def _voltas_do_privado(self) -> None:
        # conversa -> [chegou mensagem?, a memória dela (os recados com hora marcada)]
        passos: dict[str, list] = {}
        for jid, ultima in self._privados():
            if self.whatsapp._quando(ultima) >= self._privado_visto.get(jid, self._privado_desde):
                passos[jid] = [True, None]
        for arq in (pv.BASE.glob(f"*/{MEMORIA}") if pv.BASE.is_dir() else []):
            jid = pv.estado(arq.parent.name).get("jid", "")
            if jid:
                passos.setdefault(jid, [False, None])[1] = arq
        for jid, (chegou, arq) in passos.items():
            try:
                self._a_parte(jid, self._passo_do_privado, jid, chegou, arq)
            except Exception:
                pass  # uma conversa com problema não trava as outras

    def _passo_do_privado(self, jid: str, chegou: bool, arq: Path | None) -> None:
        try:
            if chegou:
                self._volta_do_privado(jid)
        finally:
            venceram = recados.vencidos(arq) if arq else []
            if venceram:
                asyncio.run(self._atender(jid, pv.estado(arq.parent.name).get("persona") or "friday", [],
                                          recados_da_hora=venceram))

    def _volta_do_privado(self, jid: str) -> None:
        desde = self._privado_visto.get(jid, self._privado_desde)
        novas = self._sem_repetir(jid, desde, self._lidas)
        if novas:
            self._privado_visto[jid] = max(m.quando for m in novas)
        novas = [m for m in novas if m.remetente != "nova" and not de_bot(m.texto)]
        if not novas:
            return
        tel = pv.telefone(self.whatsapp, jid)
        if not tel:
            # O WhatsApp escondeu o número: o Léo diz quem é (uma vez por pessoa).
            if jid not in self._desconhecidos_avisados:
                self._desconhecidos_avisados.add(jid)
                perfil = self.whatsapp._nomes()[2].get(jid.split("@")[0], "") or "sem nome no perfil"
                pv.guardar_pendente(jid, perfil)
                self._notificar(f"Alguém com o perfil \"{perfil}\" escreveu pra NOVA no privado e eu não sei "
                                "quem é. Me diz quem é (pela voz ou no app) que eu guardo.", "Privado da NOVA")
            return
        if not self._lista.pode(tel):
            return   # não conversou com o Léo em 2026: silêncio, sem gastar o limite
        chave = tel
        if self._audios:
            novas = [m._replace(texto=audios.Audios.como_texto(self._audios.transcrever(jid, m.id)))
                     if m.midia == "audio" and m.texto == "(áudio)" else m for m in novas]
        persona = pv.escolher_persona(chamou(" ".join(m.texto for m in novas)), chave)
        # 12/12/2026 (fase 4): o próprio Léo, conferido pelo NÚMERO: a NOVA completa (lado_whats.py).
        if self.para_o_dono is not None and self.whatsapp.e_o_dono(jid):
            # A Capri (14/12/2026): só aqui, no privado dele, chamada pelo nome; fica até ele
            # chamar o Jarvis ou a Friday.
            if personas.chamou_capri(" ".join(m.texto for m in novas)):
                persona = "capri"
            self.para_o_dono(jid, persona, novas)
            pv.guardar_estado(chave, jid=jid, nome=self._dono(), persona=persona, apresentada=True,
                              ultima=time.time())
            return
        if persona not in PREFIXOS:
            persona = "friday"   # a Capri só existe no privado do Léo
        agora = time.time()
        feitas = self._chamadas.setdefault(jid, deque())
        while feitas and feitas[0] < agora - 3600:
            feitas.popleft()
        if len(feitas) >= pv.MAX_POR_HORA:
            return
        feitas.append(agora)
        asyncio.run(self._atender(jid, persona, novas))
        pv.guardar_estado(chave, jid=jid, nome=self._nome_da_pessoa(jid), persona=persona,
                          apresentada=True, ultima=agora)

    def _resumir_parados(self) -> None:
        """A conversa parou (10 min): um resumo do que foi conversado vai pro resumos.md
        (o Léo lê na aba Memórias). A conversa inteira não fica guardada lá."""
        if not pv.BASE.is_dir():
            return
        for arq in pv.BASE.glob(f"*/{pv.ESTADO}"):
            e = pv.estado(arq.parent.name)
            ultima, feito = float(e.get("ultima") or 0), float(e.get("resumido_ate") or 0)
            if not e.get("jid") or ultima <= feito or time.time() - ultima < pv.PAROU_S:
                continue
            desde = dt.datetime.fromtimestamp(feito) if feito else dt.datetime.fromtimestamp(ultima - 6 * 3600)
            msgs = [m for m in self._mensagens(e["jid"], 200) if m.quando > desde]
            if msgs:
                texto = self._resumo(e.get("nome") or "alguém", msgs)
                if texto:
                    pv.guardar_resumo(arq.parent.name, e.get("nome") or "alguém", texto)
            pv.guardar_estado(arq.parent.name, resumido_ate=ultima)

    def _resumo(self, nome: str, msgs: list[Msg]) -> str:
        from claude_agent_sdk import query
        conversa = "\n".join(f"[{m.quando:%H:%M}] {m.quem}: {m.texto}" for m in msgs)
        pedido = (f"Conversa de {nome} com a NOVA (Jarvis/Friday) no privado do WhatsApp:\n\n{conversa}\n\n"
                  f"Escreva um RESUMO curto para o {self._dono()} (o dono da NOVA): de 1 a 5 itens com \"-\", "
                  "o que a pessoa conversou e pediu, o que foi feito, e qualquer coisa que ele precise "
                  "saber (perguntas sobre ele, algo pesado ou estranho). Sem copiar as mensagens. "
                  "Responda só com os itens.")
        opcoes = opcoes_do_whats([], cli_path=self.binario, model=self.modelo, max_turns=1)
        partes: list[str] = []

        async def rodar():
            async for msg in query(prompt=pedido, options=opcoes):
                for bloco in getattr(msg, "content", []) or []:
                    if getattr(bloco, "text", None):
                        partes.append(bloco.text)
        asyncio.run(rodar())
        return "\n".join(partes).strip()

    # -- o Claude, trancado --------------------------------------------------------

    async def _atender(self, jid: str, persona: str, *args, **kwargs) -> None:
        """Responde e, no fim, marca com o nome dela/dele os recados que anotou agora
        (16/11/2026: a Friday anotava e na hora quem lembrava era o Jarvis)."""
        try:
            arq = (pv.pasta(pv.telefone(self.whatsapp, jid) or jid) if pv.e_privado(jid)
                   else memorias.pasta_do_grupo(jid)) / MEMORIA
        except Exception:
            arq = None
        antes = recados.linhas(arq) if arq else set()
        try:
            await self._atender_e_responder(jid, persona, *args, **kwargs)
        finally:
            if arq:
                recados.marcar_quem(arq, antes, NOMES[persona])

    async def _atender_e_responder(self, jid: str, persona: str, chamadas: list[Msg], seguidas: list[Msg] | None = None,
                       recados_da_hora: list[str] | None = None, acontecido: str = "") -> None:
        seguidas = seguidas or []
        nome = NOMES[persona]
        no_privado = pv.e_privado(jid)   # o privado do número dela (14/11)
        lugar = "na conversa" if no_privado else "no grupo"
        from claude_agent_sdk import (ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server, query,
                                      tool)

        def _t(texto: str) -> dict:
            return {"content": [{"type": "text", "text": texto}]}

        mandadas: list[str] = []

        nao_saiu = ("NÃO saiu: o WhatsApp deste PC não conseguiu enviar (o dono já foi avisado). "
                    "Não diga a ninguém que mandou.")
        # O lembrete chega do nada: o nome vai na frente da primeira mensagem.
        lembrete = bool(recados_da_hora)

        @tool("responder", f"Manda a sua resposta {lugar}. `mensagens`: cada item é uma mensagem do WhatsApp, e "
              "elas saem uma embaixo da outra, com um tempinho entre elas. Quase sempre é uma só; resposta grande, "
              "de 2 a 4, cada uma com uma ideia. Lista, receita ou passo a passo vai inteiro num item só. "
              "O seu nome entra sozinho quando precisa.",
              {"type": "object", "properties": {"mensagens": {"type": "array", "items": {"type": "string"}}},
               "required": ["mensagens"]})
        async def responder(args):
            partes = args.get("mensagens") or args.get("texto") or []
            if isinstance(partes, str) and partes.lstrip().startswith("["):
                try:
                    partes = json.loads(partes)
                except ValueError:
                    pass
            partes = quebra.mensagens(partes)
            if not partes:
                return _t("Nada foi mandado: `mensagens` veio vazio.")
            foram = await self._mandar_partes(jid, partes, persona, lembrete and not mandadas)
            if not foram:
                return _t(nao_saiu)
            mandadas.extend(foram)
            self._abrir(jid, persona, chamadas + seguidas)
            if len(foram) < len(partes):
                return _t(f"Só {len(foram)} de {len(partes)} mensagens saíram; daí o WhatsApp parou de enviar "
                          "(o dono já foi avisado).")
            return _t(f"Mandado {lugar}.")

        @tool("procurar_figurinha", "Procura uma figurinha de WhatsApp que combine com o momento. `busca`: a "
              "emoção, a situação e o que poderia aparecer nela, em várias palavras soltas (assim acha mais). "
              "Devolve uma lista com código, o que aparece, a emoção e quando combina.", {"busca": str})
        async def procurar_figurinha(args):
            usadas = {str(e.get("texto") or "")[-10:] for e in enviadas.ditas(jid) if e.get("tipo") == "figurinha"}
            recentes = {n for n in figurinhas.catalogo() if n[:10] in usadas}
            achadas = figurinhas.procurar(str(args.get("busca") or ""), recentes)
            if not achadas:
                return _t("Nenhuma combina. Tente outras palavras uma vez, ou siga sem figurinha.")
            return _t("\n".join(figurinhas.linha(n, f) for n, f in achadas))

        @tool("mandar_figurinha", f"Manda {lugar} a figurinha com este código (da lista de procurar_figurinha). Só "
              "se ela combina de verdade; senão, não mande nenhuma.", {"codigo": str})
        async def mandar_figurinha(args):
            r = await asyncio.to_thread(self._mandar_figurinha, jid, persona, str(args.get("codigo") or ""))
            if r == "Figurinha mandada.":
                self._abrir(jid, persona, chamadas + seguidas)
            return _t(r)

        @tool("responder_em_audio", "Responde com um ÁUDIO na sua voz (para quem mandou áudio). "
              "`falado`: o que você diz, como fala (sem link, lista ou emoji). `escrito`: opcional, "
              "o que não dá para ouvir (link, lista, número) vai logo depois numa mensagem escrita; "
              "senão deixe vazio.", {"falado": str, "escrito": str})
        async def responder_em_audio(args):
            falado = str(args.get("falado") or "").strip()
            escrito = str(args.get("escrito") or "").strip()
            foi = await asyncio.to_thread(self._mandar_audio, jid, persona, falado) if falado else False
            saiu = foi
            if not foi and falado:  # sem voz (caiu, ponte fora): vai escrito mesmo
                partes = quebra.mensagens(falado)
                saiu = len(await self._mandar_partes(jid, partes, persona, lembrete and not mandadas)) == len(partes)
            if escrito:
                partes = quebra.mensagens(escrito)
                saiu = len(await self._mandar_partes(jid, partes, persona)) == len(partes) and saiu
            if not saiu:
                return _t(nao_saiu)
            mandadas.append(falado + ("\n" + escrito if escrito else ""))
            self._abrir(jid, persona, chamadas + seguidas)
            return _t(f"Áudio mandado {lugar}." if foi else "A voz falhou: foi por escrito.")

        @tool("ver_foto", "Mostra para você uma foto desta conversa. `codigo`: o que aparece em [image CÓDIGO]; vazio = "
              "a mais recente.", {"codigo": str})
        async def ver_foto(args):
            id_foto = await asyncio.to_thread(fotos.achar, self.whatsapp, jid, str(args.get("codigo") or ""))
            if not id_foto:
                return _t("Não achei essa foto nesta conversa. Confira o código.")
            dados = await asyncio.to_thread(fotos.ver, self.whatsapp, jid, id_foto)
            if not dados:
                return _t("Essa foto não abriu agora (não deu pra baixar do WhatsApp). Peça para mandarem de novo.")
            return {"content": [{"type": "image", "data": dados, "mimeType": "image/jpeg"}]}

        @tool("nao_era_comigo", f"A mensagem só falava SOBRE {'o' if persona == 'jarvis' else 'a'} {nome}: "
              "avisa o dono, sem responder no grupo.", {"quem": str, "resumo": str})
        async def nao_era_comigo(args):
            # 13/11/2026 (pedido do Léo): ele mesmo falando dela não vira aviso pra ele.
            if not avisar_sobre(chamadas):
                return _t(f"Quem falou de {nome} foi o próprio {self._dono()}: não precisa avisar. Fique quieta.")
            self._notificar(f"{args.get('quem') or 'Alguém'} falou de {nome} no grupo: {args.get('resumo') or ''}",
                            self._nome(jid))
            return _t("O dono foi avisado.")

        @tool("pedir_ao_dono", "Pede ao dono para liberar um pedido que mexe no PC ou nas coisas dele (ou um "
              "arquivo dele que não está na pasta do grupo, ou está velho). Chega como mensagem no WhatsApp "
              "dele (ele responde sim ou não) e, se ele estiver no PC, você fala com ele lá. Se ele liberar, a NOVA do "
              "PC faz. `fala_pro_dono`: o que VOCÊ diria pra ele no PC, do seu jeito, curto (quem pediu e o quê). "
              "`arquivo`: true se o pedido é um arquivo pra pasta do grupo.",
              {"quem": str, "pedido": str, "fala_pro_dono": str, "arquivo": bool})
        async def pedir_ao_dono(args):
            de_arquivo = bool(args.get("arquivo"))
            a = aprovacoes.criar(str(args.get("quem") or "alguém"), str(args.get("pedido") or ""), jid=jid,
                                 persona=persona, fala=str(args.get("fala_pro_dono") or ""),
                                 validade_s=VALIDADE_DO_ARQUIVO_S if de_arquivo else aprovacoes.VALIDADE_S)
            self._saidas.put(("aprovacao", a["id"]))
            prazo = "1 hora" if de_arquivo else "5 minutos"
            return _t(f"O pedido foi pro {self._dono()} (vale por {prazo}). Se ele liberar, a NOVA do PC faz; "
                      "se ele disser não ou não responder, você fica sabendo e conta. Diga no grupo, do seu "
                      "jeito e na primeira pessoa, o que vai acontecer.")

        # -- a pasta do grupo no HD (14/11/2026) ----------------------------------

        @tool("pasta_do_grupo", "A pasta DESTE grupo no PC do dono (no HD, só deste grupo). acao \"ver\": o que "
              "tem nela; acao \"criar\": cria (qualquer um do grupo pode pedir; se já existe, diz).",
              {"acao": str})
        async def pasta_do_grupo(args):
            acao = str(args.get("acao") or "ver").strip().lower()
            if acao == "criar":
                p, ja = pasta.criar(jid, self._nome(jid))
                return _t("A pasta deste grupo JÁ existia; segue a mesma." if ja else "Pasta do grupo criada.")
            if pasta.pasta(jid) is None:
                return _t("Este grupo ainda não tem pasta (dá pra criar com acao criar).")
            itens = pasta.listar(jid)
            if not itens:
                return _t("A pasta do grupo existe e está vazia.")
            linhas = []
            for it in itens:
                mb = it["tamanho"] / (1 << 20)
                linhas.append(f"- {it['nome']} ({mb:.1f} MB, entrou {it['quando'][:16].replace('T', ' ')}, "
                              f"por {it['quem']})" + (" — o dono MEXEU NO ORIGINAL depois desta cópia: esta "
                                                      "pode estar velha" if it["original_mudou"] else ""))
            return _t("Na pasta do grupo:\n" + "\n".join(linhas))

        @tool("mandar_da_pasta", "Manda no grupo um arquivo que está na pasta DESTE grupo (só dela). `texto`: "
              "a legenda, do seu jeito (pode ficar vazio).", {"arquivo": str, "texto": str})
        async def mandar_da_pasta(args):
            try:
                caminho = pasta.para_mandar(jid, str(args.get("arquivo") or ""))
            except pasta.PastaErro as e:
                return _t(f"Não deu: {e}. Veja a lista com pasta_do_grupo.")
            legenda = str(args.get("texto") or "").strip()
            ok, erro = await asyncio.to_thread(self._enviar, jid, persona,
                                               self._com_nome(jid, persona, legenda), str(caminho))
            if not ok:
                return _t(f"A ponte do WhatsApp não mandou ({erro}).")
            mandadas.append(f"[arquivo {caminho.name}] {legenda}")
            self._abrir(jid, persona, chamadas + seguidas)
            return _t("Arquivo mandado no grupo.")

        @tool("guardar_na_pasta", "Guarda na pasta DESTE grupo um arquivo que alguém MANDOU no grupo (a mensagem "
              "mais recente com arquivo/foto/vídeo; `de`: de quem, se precisar; `nome`: parte do nome do "
              "arquivo, se precisar). Nunca substitui nada (mesmo nome vira \"(2)\"). Até 1 GB por arquivo, 10 GB "
              "por pasta.", {"de": str, "nome": str})
        async def guardar_na_pasta(args):
            if pasta.pasta(jid) is None:
                return _t("Este grupo ainda não tem pasta (crie com pasta_do_grupo, acao criar, se fizer sentido).")
            msg = self._midia_recente(jid, str(args.get("de") or ""), str(args.get("nome") or ""))
            if msg is None:
                return _t("Não achei arquivo, foto ou vídeo recente no grupo com isso.")
            id_msg, remetente, quem, arquivo, tamanho, tipo = msg
            if tamanho and tamanho > pasta.LIMITE_ARQUIVO:
                return _t("Esse arquivo passa de 1 GB, o limite por arquivo.")
            baixado = await asyncio.to_thread(self.whatsapp.baixar, jid, id_msg)
            if not baixado:
                return _t("Não consegui baixar o arquivo do WhatsApp agora.")
            nome_final = arquivo or Path(baixado).name
            try:
                salvo = await asyncio.to_thread(pasta.guardar, jid, Path(baixado), nome_final, quem)
            except pasta.PastaErro as e:
                return _t(f"Não deu pra guardar: {e}.")
            return _t(f"Guardado na pasta do grupo como \"{salvo.name}\".")

        @tool("avisar_o_leo", f"Avisa o {self._dono()} NA HORA (mensagem no WhatsApp dele), sem a pessoa "
              "saber: perguntaram/insistiram nas coisas pessoais dele, insistiram no que você não pode, "
              "falaram mal dele, ou algo pesado/estranho. `resumo`: o que aconteceu, curto.", {"resumo": str})
        async def avisar_o_leo(args):
            self._notificar(f"{self._nome_da_pessoa(jid)}: {args.get('resumo') or ''}", "Privado da NOVA")
            return _t("Avisado. Siga a conversa normal, sem contar que avisou.")

        quem_fala = self._nome_da_pessoa(jid) if no_privado else self._nome(jid)

        # 13/12/2026 (fase 4, etapa 5): o recado de alguém pro Léo, e o "preciso dele AGORA".
        @tool("recado_pro_leo", f"Passa pro {self._dono()} um recado que pediram pra chegar a ele (\"fala pro "
              "Léo que...\", \"avisa ele que...\"). Chega como mensagem no WhatsApp dele; se ele responder, a "
              "resposta volta pra quem mandou. `quem`: quem mandou; `recado`: o que disseram, fiel.",
              {"quem": str, "recado": str})
        async def recado_pro_leo(args):
            recado = str(args.get("recado") or "").strip()
            if not recado or self.avisar_o_dono is None:
                return _t("Não deu pra mandar agora.")
            de = str(args.get("quem") or "").strip() or quem_fala or "alguém"
            onde = "" if no_privado else f" (no grupo {self._nome(jid)})"
            self.avisar_o_dono(f"*Recado de {de}*{onde}\n{recado}")
            return _t("Chegou pra ele. Diga, do seu jeito, que o recado foi passado.")

        @tool("ligar_pro_leo", f"SÓ URGENTE: alguém da família precisa do {self._dono()} AGORA e não dá pra "
              "esperar uma mensagem. `emergencia`=true só se for de vida ou morte (alguém em perigo, algo que "
              "precisa dele naquele exato momento). Ele recebe a mensagem na hora; a ligação só sai se o "
              "horário dele permitir (aula e noite: só emergência).", {"quem": str, "motivo": str, "emergencia": bool})
        async def ligar_pro_leo(args):
            if self.ligar_pro_dono is None:
                return _t("Não dá pra ligar daqui agora. Use recado_pro_leo.")
            r = await asyncio.to_thread(self.ligar_pro_dono, str(args.get("motivo") or ""),
                                        bool(args.get("emergencia")), persona,
                                        str(args.get("quem") or "").strip() or quem_fala or "")
            return _t(r + " Diga, do seu jeito, o que vai acontecer (sem frase pronta).")

        if no_privado:
            ferramentas = [responder, responder_em_audio, procurar_figurinha, mandar_figurinha, pedir_ao_dono,
                           avisar_o_leo, ver_foto, recado_pro_leo, ligar_pro_leo]
        else:
            ferramentas = [responder, responder_em_audio, procurar_figurinha, mandar_figurinha, nao_era_comigo,
                           pedir_ao_dono, pasta_do_grupo, mandar_da_pasta, guardar_na_pasta, ver_foto,
                           recado_pro_leo, ligar_pro_leo]
        servidor = create_sdk_mcp_server("grupo", tools=ferramentas)

        chave = (pv.telefone(self.whatsapp, jid) or jid) if no_privado else ""
        casa = pv.pasta(chave) if no_privado else memorias.pasta_do_grupo(jid)

        olhou: list[bool] = []

        async def trancar(entrada, _id, _ctx) -> dict:
            # O 👀 (14/11, o Léo: "só quando a mensagem é pra ela, contexto"): na primeira
            # ação dela que não é o "não era comigo". Só falando DELA = sem olhinhos.
            self._olhar_se_agiu(jid, str(entrada.get("tool_name") or ""), chamadas + seguidas, olhou)
            motivo = trava_do_grupo(str(entrada.get("tool_name") or ""), entrada.get("tool_input") or {}, casa)
            if motivo is None:
                return {}
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": f"Bloqueado: daqui do grupo não dá pra {motivo}. Se a pessoa "
                                            "precisa disso, use pedir_ao_dono; senão, resolva de outro jeito. "
                                            "Pro grupo, explique do seu jeito, sem sair do personagem."}}

        casa.mkdir(parents=True, exist_ok=True)
        nome_grupo = self._nome_da_pessoa(jid) if no_privado else self._nome(jid)
        outra = next(p for p in PREFIXOS if p != persona)
        primeira = ""
        if no_privado and not pv.estado(chave).get("apresentada"):
            primeira = (f"## É a PRIMEIRA vez que {nome_grupo} fala com a NOVA\n\nApresente-se nesta resposta, "
                        f"do seu jeito e com as suas palavras (nunca um texto pronto): cumprimente pelo nome, diga "
                        f"que aqui é a NOVA (sem se dizer assistente de ninguém), que dá pra chamar você ou "
                        f"{NOMES[outra]} pelo "
                        "nome, e que você está ali se a pessoa quiser conversar. Junto com isso, responda o que "
                        "ela mandou.")
        base = PERSONA_PRIVADO if no_privado else PERSONA
        instrucoes = base.read_text(encoding="utf-8").replace("{jeito}", JEITO[persona].read_text(encoding="utf-8")) \
            .replace("{figurinha_de_cada}", ("Você adora: em bom dia e boa noite, carinho, comemoração, risada, susto e fofoca, procure uma "
                     "sempre que a sua última resposta não teve.") if persona == "friday"
                     else ("Você usa pouco, e por isso tem graça: uma que funcione como tirada, "
                     "quando a situação pede.")) \
            .replace("{nome}", nome).replace("{outra}", NOMES[outra]).replace("{usuario}", self._dono()) \
            .replace("{grupo}", nome_grupo).replace("{pessoa}", nome_grupo).replace("{primeira}", primeira) \
            .replace("{casa}", str(casa)).replace("{recados}", recados.como_usar(MEMORIA)) \
            .replace("{ligacoes}", LIGACOES if self.da_nova else SEM_LIGACOES).replace("{usuario}", self._dono())
        opcoes = opcoes_do_whats(
            cli_path=self.binario, cwd=str(casa), model=self.modelo,
            system_prompt=instrucoes,
            mcp_servers={"grupo": servidor},
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[trancar])]},
            max_turns=20,
        )
        conversa = self._conversa(jid)
        agora = dt.datetime.now().astimezone()
        if acontecido:
            pedido = (f"Agora: {agora:%A, %d/%m/%Y %H:%M} (fuso UTC{agora:%z}).\n\n"
                      "As últimas mensagens do grupo, para contexto:\n" + conversa +
                      f"\n\nACONTECEU: {acontecido}\nMande com `responder` (ou `responder_em_audio`, se a "
                      "pessoa falou com você por áudio).")
            async for _ in query(prompt=pedido, options=opcoes):
                pass
            return
        if recados_da_hora:
            pedido = (f"Agora: {agora:%A, %d/%m/%Y %H:%M} (fuso UTC{agora:%z}).\n\n"
                      "As últimas mensagens do grupo, para contexto:\n" + conversa +
                      "\n\nCHEGOU A HORA destes recados que VOCÊ deixou para si mesmo; faça o que anotou "
                      "(normalmente, mandar no grupo com `responder`):\n" +
                      "\n".join(f"- {r}" for r in recados_da_hora))
            async for _ in query(prompt=pedido, options=opcoes):
                pass
            if not mandadas:
                # Texto solto não vai para o WhatsApp: se ele só escrever (sem o
                # `responder`), o recado, já fora da lista, se perderia calado.
                # (O do CIEE, 26/10/2026, saiu certo às 8h00; isto é só a garantia.)
                async for _ in query(prompt=pedido + "\n\nATENÇÃO: numa tentativa anterior você respondeu "
                                     "só com texto e NADA chegou no grupo. Só o que passa pela ferramenta "
                                     "`responder` chega. Mande agora o recado com `responder`.", options=opcoes):
                    pass
            if not mandadas:
                self._notificar("Não consegui entregar no grupo o recado: " + "; ".join(recados_da_hora), nome_grupo)
            return
        pedido = (f"Agora: {agora:%A, %d/%m/%Y %H:%M} (fuso UTC{agora:%z}).\n\n"
                  "As últimas mensagens do grupo, para contexto:\n" + conversa)
        if no_privado:
            pedido = pedido.replace("As últimas mensagens do grupo", "As últimas mensagens desta conversa")
            pedido += (f"\n\nAs NOVAS de {nome_grupo} (é com você: responda com `responder`, ou "
                       "`responder_em_audio` se veio áudio):\n" + "\n".join(f"- {m.texto}" for m in chamadas + seguidas))
            async for _ in query(prompt=pedido, options=opcoes):
                pass
            return
        if chamadas:
            # 13/11/2026: antes dizia "que chamam você", e ela respondia no grupo até quando
            # só estavam falando DELA (a Ana e o Bruno comentando, sem pedir nada).
            pedido += (f"\n\nAs NOVAS que têm o seu nome ({nome}). Para cada uma, entenda primeiro: é um "
                       "PEDIDO pra você (aí responda, cada pessoa recebe a resposta dela) ou só estão "
                       f"falando SOBRE {nome} (aí NÃO responda no grupo; siga a regra do aviso ao "
                       f"{self._dono()}):\n" + "\n".join(f"- {m.quem}: {m.texto}" for m in chamadas))
        if seguidas:
            pedido += ("\n\nNOVAS de quem estava conversando com você, sem chamar o seu nome. Pode ser a "
                       "continuação da conversa com você, ou já outro assunto com o grupo. Só responda se "
                       "for claramente com você; na dúvida, fique quieto (não chame ferramenta nenhuma):\n"
                       + "\n".join(f"- {m.quem}: {m.texto}" for m in seguidas))
        async for _ in query(prompt=pedido, options=opcoes):
            pass
