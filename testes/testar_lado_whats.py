"""O Léo no privado da NOVA = a NOVA completa (jarvis/lado_whats.py, 12/12/2026, fase 4).

Agente e WhatsApp falsos: o que ele manda vira pedido do agente (com foto e áudio), e o que
o agente diz volta pro privado dele (em áudio se ele mandou áudio; pergunta e resposta)."""
from __future__ import annotations

import queue
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.agente.agente import Saida  # noqa: E402
from jarvis.grupo.familia import Msg  # noqa: E402
from jarvis.lado_whats import LadoWhats  # noqa: E402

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


class AgenteFalso:
    def __init__(self):
        self.saidas = queue.Queue()
        self.pedidos, self.respostas, self.persona = [], [], "jarvis"

    def pedir(self, texto, origem="voz", contexto="", voz=None):
        self.pedidos.append((texto, origem, contexto, self.persona))

    def responder(self, saida, falado, voz=None):
        self.respostas.append((saida.texto, falado))


class Zap:
    def __init__(self):
        self.digitou = 0

    def baixar(self, jid, id_msg):
        return f"/hd/fotos/{id_msg}.jpg"

    def digitando(self, jid):
        self.digitou += 1


class GrupoFalso:
    def __init__(self):
        self.whatsapp = Zap()
        self.mandadas, self.audios = [], []
        self._falar = lambda p, t: "/tmp/x.ogg"

    def _com_nome(self, jid, persona, texto):
        return f"[{persona}] {texto}"

    def _enviar(self, jid, persona, texto, arquivo=None):
        self.mandadas.append((jid, texto))
        return True, ""

    def _mandar_audio(self, jid, persona, texto):
        self.audios.append((jid, persona, texto))
        return True


LEO = "5548999990000@s.whatsapp.net"
a, g = AgenteFalso(), GrupoFalso()
lado = LadoWhats(a, g)

print("-- texto: vira pedido da NOVA completa, com a persona --")
lado.atender(LEO, "friday", [Msg("Léo", "Friday, abre o Spotify no PC", None, "M1", "eu")])
checa("pedido com a origem whatsapp e a persona dele", a.pedidos == [("Friday, abre o Spotify no PC", "whatsapp", "", "friday")],
      a.pedidos)
checa("e aparece o digitando", g.whatsapp.digitou >= 1)
a.saidas.put(Saida("fim", "Abri o Spotify no PC."))
checa("a resposta volta pro privado dele, escrita", espera(lambda: g.mandadas == [(LEO, "[friday] Abri o Spotify no PC.")]),
      g.mandadas)

print("-- áudio: a resposta vai em áudio --")
lado.atender(LEO, "jarvis", [Msg("Léo", "(áudio) que horas são", None, "M2", "eu", "audio")])
a.saidas.put(Saida("fim", "São oito da noite."))
checa("respondida em áudio, na voz de quem ele chamou", espera(lambda: g.audios == [(LEO, "jarvis", "São oito da noite.")]),
      g.audios)
a.saidas.put(Saida("mostrar", "| a | b |", titulo="Tabela"))
checa("tabela (mostrar) vai escrita, mesmo depois de áudio", espera(lambda: any("Tabela" in t for _j, t in g.mandadas)),
      g.mandadas)

print("-- foto: vai como anexo pro agente abrir --")
lado.atender(LEO, "friday", [Msg("Léo", "[image ABC123] o que é isso?", None, "F1", "eu", "image")])
checa("a foto baixada vai no contexto e o texto sem o código",
      a.pedidos[-1][0] == "o que é isso?" and "/hd/fotos/F1.jpg" in a.pedidos[-1][2], a.pedidos[-1])

print("-- vídeo (13/12/2026): também baixa, pro Modo Investigação --")
lado.atender(LEO, "friday", [Msg("Léo", "[video XYZ] acha o original desse clipe", None, "V1", "eu", "video")])
checa("o vídeo baixado vai no contexto, o texto sem o código",
      a.pedidos[-1][0] == "acha o original desse clipe" and "V1" in a.pedidos[-1][2], a.pedidos[-1])

print("-- a investigação terminou: relatório e arquivos no privado --")
g.mandadas.clear()
g.arquivos = []
_env = g._enviar
g._enviar = lambda jid, persona, texto, arquivo=None: (g.arquivos.append(arquivo) if arquivo else None) or _env(jid, persona, texto)
lado.investigacao_pronta({"ok": True, "assunto": "Clipe do Doors", "minutos": 12, "persona": "friday",
                          "relatorio_whats": "*Achei:* https://youtu.be/x", "resumo": "Achei.", "pasta": "/hd/inv",
                          "arquivos": ["/hd/inv/entregar/quadro-que-bateu.jpg"]})
checa("o relatório chega escrito", espera(lambda: any("Investigação: Clipe do Doors" in t and "youtu.be" in t
                                                      for _j, t in g.mandadas)), g.mandadas)
checa("e o arquivo junto", espera(lambda: g.arquivos == ["/hd/inv/entregar/quadro-que-bateu.jpg"]), g.arquivos)
checa("ela lembra (pra ele perguntar depois)", espera(lambda: any("/hd/inv" in t for _q, t in lado._avisados)))
g._enviar = _env

print("-- pergunta dela: a próxima mensagem dele é a resposta --")
pergunta = Saida("perguntar", "Esse número não está salvo. Mando mesmo?", opcoes=["Sim", "Não"])
a.saidas.put(pergunta)
checa("a pergunta chega com as opções", espera(lambda: any("Mando mesmo?" in t and "• Sim" in t for _j, t in g.mandadas)),
      g.mandadas)
n = len(a.pedidos)
lado.atender(LEO, "friday", [Msg("Léo", "sim", None, "M3", "eu")])
checa("o 'sim' vira resposta da pergunta, não pedido novo", a.respostas == [(pergunta.texto, "sim")] and len(a.pedidos) == n,
      (a.respostas, a.pedidos[n:]))

print("-- erro e [calado] --")
a.saidas.put(Saida("erro", "limite"))
checa("limite: avisa curto", espera(lambda: any("limite" in t for _j, t in g.mandadas)), g.mandadas)
antes = len(g.mandadas)
a.saidas.put(Saida("fim", "[calado]"))
time.sleep(1.2)
checa("[calado] não manda nada", len(g.mandadas) == antes, g.mandadas[antes:])

print(f"\n{ok} passaram, {falhou} falharam")
sys.exit(1 if falhou else 0)
