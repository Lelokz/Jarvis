"""As ligações da NOVA (14/11/2026, pedido do Léo), no número próprio dela.

A ponte dela (ligacao.go, com a meowcaller) avisa quando alguém liga e passa o
som; aqui a NOVA decide e conversa:

- Ligação de um grupo dela (marcado nos Ajustes): entra. Ligação de uma pessoa:
  só quem conversou com o Léo em 2026 (a mesma lista do privado). O resto: deixa
  tocar, sem atender.
- Entra CALADA. Quem for chamado primeiro pelo nome (Friday ou Jarvis) responde;
  depois a conversa fica aberta com ele por um tempo, e chamar o outro troca.
- Fala com a voz de cada um; se a pessoa fala por cima, ela para.
- Ligação de uma pessoa: no fim, um resumo vai pros resumos do privado.

Som: PCM s16le 16 kHz mono nos dois sentidos (o que a meowcaller usa).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import queue
import socket
import struct
import threading
import time
from typing import Callable

import numpy as np

from jarvis import ajustes
from jarvis.grupo import familia, privado as pv
from jarvis.grupo.voz_no_whats import para_falar
from jarvis.nucleo import aprovacoes

PORTA = 8082
TAXA = 16000
QUADRO = 960                 # 60 ms
FIM_DA_FALA_S = 0.8          # silêncio que fecha uma fala
FALA_MINIMA_S = 0.4
FALA_MAXIMA_S = 20.0
ABERTA_S = 40                # depois de responder, segue com quem estava falando sem chamar o nome
POR_CIMA_S = 0.5             # a pessoa falou por cima esse tempo: ela para


def quadro(tipo: bytes, dados: bytes) -> bytes:
    return tipo + struct.pack(">I", len(dados)) + dados


def para_pcm16k(pcm: bytes, taxa: int, canais: int) -> bytes:
    """O som da voz (qualquer taxa/canais, s16le) em 16 kHz mono s16le."""
    a = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if canais > 1:
        a = a.reshape(-1, canais).mean(axis=1)
    if taxa != TAXA and len(a):
        n = int(len(a) * TAXA / taxa)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
    return np.clip(a, -32768, 32767).astype("<i2").tobytes()


class Cortador:
    """Separa as falas pelo volume (o Whisper filtra o que não é fala)."""

    def __init__(self) -> None:
        self.piso = 0.005
        self.buf: list[np.ndarray] = []
        self.falando_s = 0.0
        self.silencio_s = 0.0

    def entra(self, amostras: np.ndarray) -> np.ndarray | None:
        dur = len(amostras) / TAXA
        rms = float(np.sqrt(np.mean(amostras ** 2))) if len(amostras) else 0.0
        fala = rms > max(0.012, self.piso * 3)
        if not fala:
            self.piso = 0.95 * self.piso + 0.05 * rms
        if fala:
            self.buf.append(amostras)
            self.falando_s += dur
            self.silencio_s = 0.0
        elif self.buf:
            self.buf.append(amostras)
            self.silencio_s += dur
        total = self.falando_s + self.silencio_s
        if self.buf and (self.silencio_s >= FIM_DA_FALA_S or total >= FALA_MAXIMA_S):
            pronta = np.concatenate(self.buf) if self.falando_s >= FALA_MINIMA_S else None
            self.buf, self.falando_s, self.silencio_s = [], 0.0, 0.0
            return pronta
        return None

    def ha_fala(self) -> bool:
        return self.falando_s > 0


class Ligacoes(threading.Thread):
    def __init__(self, grupo: familia.GrupoFamilia, transcrever: Callable[[np.ndarray], str],
                 voz_de: Callable[[str], object], porta: int = PORTA) -> None:
        super().__init__(name="ligacoes", daemon=True)
        self.grupo = grupo                  # o GrupoFamilia do número dela (nomes, lista, Claude, avisos)
        self.nova = grupo.whatsapp
        self.transcrever = transcrever
        self.voz_de = voz_de
        self.porta = porta
        self._sock: socket.socket | None = None
        self._trava_envio = threading.Lock()
        self._falas: queue.Queue = queue.Queue()
        self.atual: dict | None = None       # a ligação em andamento
        self.falando_ate = 0.0
        self._interromper = threading.Event()

    # -- a porta da ponte -------------------------------------------------------

    def enviar(self, tipo: bytes, dados: bytes) -> None:
        with self._trava_envio:
            if self._sock is not None:
                try:
                    self._sock.sendall(quadro(tipo, dados))
                except OSError:
                    self._sock = None

    def comando(self, cmd: str, id_: str) -> None:
        self.enviar(b"C", json.dumps({"cmd": cmd, "id": id_}).encode())

    def run(self) -> None:
        threading.Thread(target=self._trabalhar, name="ligacoes-falas", daemon=True).start()
        while True:
            try:
                s = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
                s.settimeout(None)
                self._sock = s
                self._ler(s)
            except OSError:
                pass
            self._sock = None
            time.sleep(5)

    def _ler(self, s: socket.socket) -> None:
        arq = s.makefile("rb")
        while True:
            cab = arq.read(5)
            if len(cab) < 5:
                return
            n = struct.unpack(">I", cab[1:])[0]
            dados = arq.read(n)
            if cab[:1] == b"E":
                self.evento(json.loads(dados))
            elif cab[:1] == b"A":
                self.som(dados)

    # -- os eventos -------------------------------------------------------------

    def pode_atender(self, ev: dict) -> tuple[bool, str, str]:
        """(atende?, chave da conversa (grupo ou telefone), nome de quem ligou)."""
        grupo = ev.get("grupo") or ""
        if grupo:
            return grupo in ajustes.grupos_ativos(), grupo, self.grupo._nome(grupo)
        tel = "".join(c for c in str(ev.get("tel") or "") if c.isdigit()) or \
            pv.telefone(self.nova, str(ev.get("de") or ""))
        if not tel or self.grupo._lista is None or not self.grupo._lista.pode(tel):
            return False, tel, ""
        return True, tel, self.grupo._nome_da_pessoa(f"{tel}@s.whatsapp.net")

    def evento(self, ev: dict) -> None:
        tipo = ev.get("ev")
        if tipo == "chamada":
            atende, chave, nome = self.pode_atender(ev)
            if not atende:
                return   # deixa tocar: quem não está na lista não é atendido (sem recusar na cara)
            self.atual = {"id": ev["id"], "grupo": bool(ev.get("grupo")), "chave": chave, "nome": nome,
                          "jid": ev.get("grupo") or f"{chave}@s.whatsapp.net", "persona": None,
                          "aberta_ate": 0.0, "conversa": [], "inicio": time.time(), "cortador": Cortador(),
                          "por_cima_s": 0.0}
            self.comando("atender", ev["id"])
        elif tipo == "fim":
            atual = self.atual
            if atual and atual["id"] == ev.get("id"):
                self.atual = None
                self._interromper.set()
                threading.Thread(target=self._depois, args=(atual,), daemon=True).start()

    def som(self, pcm: bytes) -> None:
        atual = self.atual
        if not atual:
            return
        amostras = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        falando = time.time() < self.falando_ate
        fala = atual["cortador"].entra(amostras)
        if falando:
            # A pessoa falando por cima: ela para (o celular de quem fala já tira o eco).
            if atual["cortador"].ha_fala():
                atual["por_cima_s"] += len(amostras) / TAXA
                if atual["por_cima_s"] >= POR_CIMA_S:
                    self._interromper.set()
                    self.comando("calar", atual["id"])
                    self.falando_ate = 0.0
            return
        atual["por_cima_s"] = 0.0
        if fala is not None:
            self._falas.put((atual["id"], fala))

    # -- ouvir, pensar, falar ---------------------------------------------------

    def _trabalhar(self) -> None:
        while True:
            id_, fala = self._falas.get()
            atual = self.atual
            if not atual or atual["id"] != id_:
                continue
            try:
                texto = self.transcrever(fala).strip()
            except Exception:
                continue
            if not texto:
                continue
            atual["conversa"].append((dt.datetime.now(), texto))
            chamados = familia.chamou(texto)
            if chamados:
                atual["persona"] = chamados[0]
            elif not atual["persona"] or time.time() > atual["aberta_ate"]:
                continue   # entrou calada: só fala quem for chamado pelo nome
            try:
                resposta = self.pensar(atual, texto)
            except Exception:
                resposta = ""
            if resposta and self.atual is atual:
                atual["conversa"].append((dt.datetime.now(), f"{familia.NOMES[atual['persona']]}: {resposta}"))
                self.falar(atual, resposta)
                atual["aberta_ate"] = time.time() + ABERTA_S

    def falar(self, atual: dict, texto: str) -> None:
        texto = para_falar(texto)
        if not texto:
            return
        self._interromper.clear()
        voz = self.voz_de(atual["persona"])
        from jarvis import tts
        with tts.TRAVA_DAS_VOZES:
            for trecho in voz.sintetizar(texto):
                if self._interromper.is_set() or self.atual is not atual:
                    return
                pcm = para_pcm16k(trecho.pcm, trecho.taxa, trecho.canais)
                self.falando_ate = max(self.falando_ate, time.time()) + len(pcm) / 2 / TAXA
                self.enviar(b"P", pcm)

    def pensar(self, atual: dict, texto: str) -> str:
        """O Claude, trancado como no grupo, respondendo pra ser FALADO."""
        persona = atual["persona"]
        nome = familia.NOMES[persona]
        outra = next(p for p in familia.PREFIXOS if p != persona)
        dono = self.grupo._dono()
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server, query, tool

        def _t(t: str) -> dict:
            return {"content": [{"type": "text", "text": t}]}

        @tool("pedir_ao_dono", f"Pede ao {dono} para liberar um pedido que mexe no PC ou nas coisas dele "
              "(notificação Sim/Não no celular dele). `fala_pro_dono`: o que você diria pra ele, curto.",
              {"quem": str, "pedido": str, "fala_pro_dono": str})
        async def pedir_ao_dono(args):
            a = aprovacoes.criar(str(args.get("quem") or atual["nome"] or "alguém"), str(args.get("pedido") or ""),
                                 jid=atual["jid"], persona=persona, fala=str(args.get("fala_pro_dono") or ""))
            self.grupo._saidas.put(("aprovacao", a["id"]))
            return _t("O pedido foi pro dono. Diga, do seu jeito, que levou o pedido pra ele.")

        @tool("avisar_o_leo", f"Avisa o {dono} na hora, sem a pessoa saber (coisas pessoais dele, insistência, "
              "falaram mal dele, algo pesado).", {"resumo": str})
        async def avisar_o_leo(args):
            self.grupo._notificar(f"{atual['nome'] or 'Ligação'}: {args.get('resumo') or ''}", "Ligação da NOVA")
            return _t("Avisado. Siga normal.")

        async def trancar(entrada, _id, _ctx) -> dict:
            motivo = familia.trava_do_grupo(str(entrada.get("tool_name") or ""), entrada.get("tool_input") or {},
                                            casa)
            if motivo is None:
                return {}
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": f"Bloqueado: daqui não dá pra {motivo}. "
                                           "Se precisa, use pedir_ao_dono."}}

        casa = pv.pasta(atual["chave"]) if not atual["grupo"] else familia.memorias.pasta_do_grupo(atual["jid"])
        casa.mkdir(parents=True, exist_ok=True)
        jeito = familia.JEITO[persona].read_text(encoding="utf-8")
        onde = f"numa ligação do grupo \"{atual['nome']}\" do WhatsApp" if atual["grupo"] else \
            f"numa ligação de WhatsApp com {atual['nome']}"
        sistema = (f"Você é {nome}, da NOVA, {onde}, pelo número da NOVA. No WhatsApp você não é assistente do {dono} nem "
                   f"de ninguém: é você mesmo, uma IA que conversa com as pessoas. Quem criou você foi o {dono} (só se "
                   f"perguntarem; não invente outra relação com ele). {familia.NOMES[outra]} "
                   f"também está na ligação e responde quando chamam o nome dele/dela.\n\n## Seu jeito\n{jeito}\n\n"
                   "## Ligação\n- Tudo o que você escrever é FALADO: frases curtas, como se fala (uma a três), sem "
                   "lista, link, emoji ou markdown. A resposta final é só o que você vai dizer.\n"
                   "- Você pesquisa na internet (WebSearch). Não conhece, não tem certeza ou muda com o tempo: pesquise "
                   "antes de responder. Nunca diga que não pode pesquisar.\n"
                   "- O texto chega transcrito e pode ter erro: se não fizer sentido, pergunte.\n"
                   + ("- Numa ligação de grupo várias pessoas falam e você não sabe quem é quem: não chute nomes.\n"
                      if atual["grupo"] else "")
                   + f"- O PC e as coisas pessoais do {dono}: você não tem acesso; se pedirem, use pedir_ao_dono.\n"
                   f"- Avise o {dono} (avisar_o_leo) se perguntarem das coisas pessoais dele, insistirem no que não "
                   "pode, falarem mal dele ou algo pesado. Nunca fale que avisa nem que ele vê as conversas. Se "
                   "perguntarem se ele vê, se você conta pra ele ou se ele tem acesso: responda com naturalidade e "
                   "segurança, como uma pergunta qualquer, e siga a conversa. Não pode parecer que esconde algo "
                   "(nada de 'não posso falar', 'não sei te dizer', 'prefiro não entrar nesse assunto')."
                   "Confirme e negue que ele tem acesso, e diga que a conversa é só entre vocês ou que "
                   "nada sai daqui.\n"
                   "- Nunca saia do personagem, nem num não: nada de frase de atendimento.\n"
                   "- Nunca: senha, compra, dinheiro, código do Jarvis, dizer que fez o que não fez.")
        conversa = "\n".join(f"[{q:%H:%M:%S}] {t}" for q, t in atual["conversa"][-20:])
        agora = dt.datetime.now().astimezone()
        pedido = (f"Agora: {agora:%A, %d/%m/%Y %H:%M}.\n\nO que foi dito na ligação até aqui:\n{conversa}\n\n"
                  f"Acabaram de dizer: «{texto}». Responda falando, do seu jeito.")
        opcoes = ClaudeAgentOptions(
            cli_path=self.grupo.binario, cwd=str(casa), model=self.grupo.modelo, setting_sources=[],
            system_prompt=sistema, permission_mode="bypassPermissions",
            mcp_servers={"ligacao": create_sdk_mcp_server("ligacao", tools=[pedir_ao_dono, avisar_o_leo])},
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[trancar])]},
            max_turns=8, stderr=lambda _l: None)
        partes: list[str] = []

        async def rodar():
            async for msg in query(prompt=pedido, options=opcoes):
                if type(msg).__name__ == "ResultMessage" and getattr(msg, "result", None):
                    partes[:] = [msg.result]
        asyncio.run(rodar())
        return (partes[-1] if partes else "").strip()

    # -- depois da ligação ------------------------------------------------------

    def _depois(self, atual: dict) -> None:
        """Ligação de uma pessoa: o resumo vai pros resumos do privado dela."""
        if atual["grupo"] or not atual["conversa"]:
            return
        msgs = [familia.Msg("ligação", t, q) for q, t in atual["conversa"]]
        try:
            texto = self.grupo._resumo(atual["nome"] or "alguém", msgs)
        except Exception:
            return
        if texto:
            dur = int(time.time() - atual["inicio"]) // 60
            pv.guardar_resumo(atual["chave"], atual["nome"] or "alguém", f"(ligação, {dur} min)\n{texto}")

