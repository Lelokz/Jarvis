"""O sim do Léo por escrito no WhatsApp (jarvis/liberacao.py, 13/12/2026, fase 4).

Escrito do número dele: direto. Voz dele (PC, áudio, ligação): direto. Outra voz: a NOVA
escreve pra ele e só faz com o sim por escrito; o sim vale pro resto do pedido. Desbloquear
sem app. Nunca Opus na NOVA do WhatsApp. Nada aqui chama o Claude nem manda mensagem."""
from __future__ import annotations

import asyncio
import os
import queue
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import config  # noqa: E402
from jarvis.agente.agente import Agente  # noqa: E402
from jarvis.grupo.familia import Msg  # noqa: E402
from jarvis.lado_whats import LadoWhats, LigacaoDoDono  # noqa: E402
from jarvis.liberacao import Liberacao  # noqa: E402
from jarvis.quem_fala import Voz  # noqa: E402

ok = falhou = 0
LEO = Voz("leo", 0.6, 3.0)
OUTRA = Voz("outra", 0.1, 3.0)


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


def em_fundo(f, *a):
    r = {}
    t = threading.Thread(target=lambda: r.setdefault("v", f(*a)), daemon=True)
    t.start()
    return t, r


def main() -> int:
    print("-- A. o pedido e a resposta --")
    mandadas = []
    lib = Liberacao(lambda t, p: mandadas.append((t, p)) or True)
    checa("sem pedido esperando: 'sim' não é consumido", lib.resposta("sim") is False)
    t, r = em_fundo(lib.pedir, "Posso apagar?", "friday", 5)
    espera(lib.esperando)
    checa("a pergunta vai pro WhatsApp, com a persona", mandadas == [("Posso apagar?", "friday")], mandadas)
    checa("texto que não é sim/não não resolve", lib.resposta("peraí, o quê?") is False and lib.esperando())
    checa("'pode sim' resolve", lib.resposta("pode sim"))
    t.join(2)
    checa("e libera", r.get("v") is True, r)
    t, r = em_fundo(lib.pedir, "De novo?", "jarvis", 5)
    espera(lib.esperando)
    lib.resposta("não")
    t.join(2)
    checa("'não': não libera", r.get("v") is False, r)
    checa("sem resposta a tempo: não libera", lib.pedir("E agora?", "jarvis", 0.2) is False)
    checa("não conseguiu mandar: não libera", Liberacao(lambda t, p: False).pedir("x", "jarvis", 5) is False)

    print("-- B. o privado dele: escrito, áudio e o sim --")

    class AgFalso:
        def __init__(self):
            self.saidas, self.pedidos, self.persona = queue.Queue(), [], "jarvis"

        def pedir(self, texto, origem="voz", contexto="", voz=None):
            self.pedidos.append((texto, voz))

        def responder(self, saida, falado, voz=None):
            pass

    class Zap:
        def baixar(self, *_):
            return None

        def digitando(self, *_):
            pass

        class dono:
            @staticmethod
            def meu_jid():
                return "5548911112222:7@s.whatsapp.net"

    class Audios:
        reconhecer = staticmethod(lambda a: LEO)
        vozes = {"A1": LEO, "A2": OUTRA}

    class Grupo:
        whatsapp, _audios, _falar = Zap(), Audios(), None
        enviadas = []

        def _com_nome(self, j, p, t):
            return t

        def _enviar(self, j, p, t, a=None):
            self.enviadas.append((j, p, t))
            return True, ""

    ag, g = AgFalso(), Grupo()
    lado = LadoWhats(ag, g)
    lado.liberacao = lib
    J = "5548911112222@s.whatsapp.net"
    lado.atender(J, "friday", [Msg("Léo", "apaga a pasta X", None, "M1")])
    checa("escrito: pedido com voz None (vale como ele)", ag.pedidos[-1] == ("apaga a pasta X", None), ag.pedidos)
    lado.atender(J, "friday", [Msg("Léo", "abre o navegador", None, "A1", midia="audio")])
    checa("áudio com a voz dele: voz leo", ag.pedidos[-1][1] == LEO, ag.pedidos[-1])
    lado.atender(J, "friday", [Msg("Léo", "abre o navegador", None, "A2", midia="audio")])
    checa("áudio de outra voz: voz outra", ag.pedidos[-1][1] == OUTRA, ag.pedidos[-1])
    lado.atender(J, "friday", [Msg("Léo", "oi", None, "A9", midia="audio")])
    checa("áudio sem nota: conta como outra", ag.pedidos[-1][1].quem == "outra", ag.pedidos[-1])
    lado.atender(J, "friday", [Msg("Léo", "olha", None, "A2", midia="audio"), Msg("Léo", "faz isso", None, "M2")])
    checa("áudio + escrito: vale o escrito (None)", ag.pedidos[-1][1] is None, ag.pedidos[-1])
    n = len(ag.pedidos)
    t, r = em_fundo(lib.pedir, "Posso?", "friday", 5)
    espera(lib.esperando)
    lado.atender(J, "friday", [Msg("Léo", "sim", None, "A1", midia="audio")])
    checa("'sim' em áudio não vale como sim escrito", lib.esperando(), r)
    lado.atender(J, "friday", [Msg("Léo", "sim", None, "M3")])
    t.join(2)
    checa("'sim' escrito libera e não vira pedido", r.get("v") is True and len(ag.pedidos) == n + 1, (r, ag.pedidos[n:]))
    lado2 = LadoWhats(AgFalso(), g)
    checa("sem conversa ainda: a pergunta vai pro número dele",
          lado2.mandar_liberacao("Posso?", "jarvis") and g.enviadas[-1][0] == J, g.enviadas[-1:])

    print("-- C. as travas do agente --")
    tmp = Path(tempfile.mkdtemp(prefix="liberacao-", dir=os.environ.get("TMPDIR"))) / "casa"
    tmp.mkdir()
    cfg = config.carregar()
    a = Agente(replace(cfg.agente, modelo="claude-sonnet-5-5", modelo_rapido="", casa=str(tmp)),
               cfg.persona.nome, persona_cfg=cfg.persona)
    a.lado, a.no_ajudante, a.pelo_whats = "cel", False, True
    perguntas = []
    respostas = iter([True, False, True])
    a.liberar_por_whats = lambda texto, p: perguntas.append(texto) or next(respostas)
    trancado = {"tool_name": "Bash", "tool_input": {"command": "rm -rf ~/Documentos/x"}}

    def trava(entrada):
        return asyncio.run(a._trava_da_voz(entrada, None, None))

    import jarvis.agente.agente as mod
    mod.memoria_viva.gravar_depois = lambda *x, **k: None   # nada na memória viva dele
    a._rodar = lambda c: c.close()     # o pedir não manda nada pro Claude
    a.pedir("apaga a pasta x", "whatsapp", voz=LEO)
    checa("voz dele: passa sem perguntar", trava(trancado) == {} and perguntas == [], perguntas)
    a.ocupado = False
    a.pedir("apaga a pasta x", "whatsapp", voz=OUTRA)
    checa("outra voz + sim: passa", trava(trancado) == {} and len(perguntas) == 1, perguntas)
    checa("a pergunta conta o pedido", "apaga a pasta x" in perguntas[0], perguntas[0])
    checa("no mesmo pedido, o sim vale de novo (sem perguntar)", trava(trancado) == {} and len(perguntas) == 1)
    a.ocupado = False
    a.pedir("apaga a pasta y", "whatsapp", voz=OUTRA)
    r = trava(trancado)
    checa("pedido novo + não: barra", r.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
          and len(perguntas) == 2, r)
    a.ocupado = False
    a.pedir("oi", "whatsapp", voz=None)
    checa("escrito (voz None): passa sem perguntar", trava(trancado) == {} and len(perguntas) == 2)

    print("-- C2. mensagem/áudio = por dentro; ligação = pela tela --")
    a.ocupado = False
    a.pedir("abre uma guia", "whatsapp", voz=LEO)
    negou = lambda r: r.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
    abrir = {"tool_name": "Bash", "tool_input": {"command": "xdg-open https://youtube.com"}}
    cursor = {"tool_name": "mcp__jarvis__tela_fazer", "tool_input": {}}
    olhar = {"tool_name": "mcp__jarvis__tela_olhar", "tool_input": {}}
    checa("pelo WhatsApp: abrir por comando PASSA", not negou(trava(abrir)), trava(abrir))
    checa("pelo WhatsApp: o cursor na tela é barrado", negou(trava(cursor)), trava(cursor))
    checa("pelo WhatsApp: olhar a tela pode", not negou(trava(olhar)))
    a.na_ligacao = True
    checa("na ligação: abrir por comando é barrado (é pela tela)", negou(trava(abrir)), trava(abrir))
    checa("na ligação: o cursor pode", not negou(trava(cursor)), trava(cursor))
    a.na_ligacao = False

    print("-- D. desbloquear sem o app --")
    from jarvis.nucleo import tela
    antes = (tela.bloqueada, tela.desbloquear)
    tela.bloqueada, tela.desbloquear = (lambda: True), (lambda: True)
    try:
        checa("com o WhatsApp: desbloqueia direto (as travas já conferiram)",
              a._pedir_desbloqueio() == "Desbloqueado." and a.saidas.empty())
        a.liberar_por_whats = None
        a._pedir_desbloqueio()
        checa("sem o WhatsApp: o jeito antigo (app)", not a.saidas.empty() and a.saidas.get().tipo == "desbloqueio")
    finally:
        tela.bloqueada, tela.desbloquear = antes

    print("-- E. nunca Opus no WhatsApp --")
    for escolha in ("opus", "auto", "local", "sonnet", "haiku"):
        a.cerebro["modelo"] = escolha
        m = a._modelo_desejado()
        checa(f"escolhido '{escolha}' na janela: {m}", "opus" not in m and "gemma" not in m.lower())

    print("-- F. a voz dos áudios --")
    from jarvis.grupo import audios
    au = audios.Audios(None, lambda s: "")
    au._voz("X1", np.zeros(16000, np.float32))
    checa("sem reconhecimento: nada guardado", au.vozes == {})
    au.reconhecer = lambda s: Voz("leo", 0.5, len(s) / 16000)
    au._voz("X1", np.zeros(16000 * 90, np.float32))
    checa("com reconhecimento: guarda (no máximo 60 s de áudio)", au.vozes["X1"].segundos == 60.0, au.vozes)

    print("-- G. as opções da ligação dele --")
    lig = LigacaoDoDono(lambda: Agente(replace(cfg.agente, modelo="claude-sonnet-5-5", modelo_rapido="",
                                                   casa=str(tmp)), cfg.persona.nome, persona_cfg=cfg.persona))
    atual = {}
    o = lig.opcoes(atual, "friday")
    checa("Sonnet", o.model == "claude-sonnet-5-5", o.model)
    checa("esforço baixo (resposta rápida)", o.effort == "low", o.effort)
    checa("sem AskUserQuestion", "AskUserQuestion" in (o.disallowed_tools or []))
    checa("as travas da voz continuam", bool(o.hooks.get("PreToolUse")))
    checa("as ferramentas da NOVA (servidor jarvis)", "jarvis" in o.mcp_servers)
    checa("o jeito de ligação no fim das instruções", "ligação de WhatsApp" in o.system_prompt["append"])
    checa("agente marcado como da ligação", atual["agentes"]["friday"].na_ligacao is True)

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
