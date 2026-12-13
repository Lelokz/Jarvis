"""As ligações do número da NOVA (14/11/2026), com uma ponte de mentira (porta local) e
Whisper/Claude/voz falsos. Nada de WhatsApp de verdade nem som na caixa.

- Quem não está na lista: deixa tocar (nenhum comando).
- Pessoa da lista e grupo marcado: atende.
- Entra calada: fala sem nome não tem resposta; chamou a Friday, a Friday responde
  (com a voz dela, pelo canal de som); depois segue aberta; chamou o Jarvis, troca.
- Falou por cima: ela para.
- Fim da ligação de uma pessoa: resumo nos resumos do privado.

    .venv/bin/python testes/testar_ligacoes_nova.py
"""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia, ligacao as L, privado as pv  # noqa: E402

ok = falhou = 0
G = "111@g.us"
ANA = "5548988887777"
LEO = "5548911112222"


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


class PonteFalsa:
    def __init__(self):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.porta = self.srv.getsockname()[1]
        self.cmds: list[dict] = []
        self.som = 0
        self.conn = None
        threading.Thread(target=self._aceitar, daemon=True).start()

    def _aceitar(self):
        self.conn, _ = self.srv.accept()
        arq = self.conn.makefile("rb")
        while True:
            cab = arq.read(5)
            if len(cab) < 5:
                return
            dados = arq.read(struct.unpack(">I", cab[1:])[0])
            if cab[:1] == b"C":
                self.cmds.append(json.loads(dados))
            elif cab[:1] == b"P":
                self.som += len(dados)

    def manda(self, tipo, dados):
        self.conn.sendall(L.quadro(tipo, dados))

    def evento(self, **ev):
        self.manda(b"E", json.dumps(ev).encode())

    def fala(self, segundos=1.0, silencio=1.0, volume=0.2):
        rng = np.random.default_rng(1)
        voz = (rng.standard_normal(int(L.TAXA * segundos)) * volume).astype(np.float32)
        tudo = np.concatenate([voz, np.zeros(int(L.TAXA * silencio), np.float32)])
        pcm = (tudo * 32767).astype("<i2").tobytes()
        for i in range(0, len(pcm), L.QUADRO * 2):
            self.manda(b"A", pcm[i:i + L.QUADRO * 2])


def espera(cond, s=5.0):
    fim = time.time() + s
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.05)
    return False


class Trecho:
    def __init__(self, pcm, taxa, canais):
        self.pcm, self.taxa, self.canais = pcm, taxa, canais


class VozFalsa:
    def __init__(self, nome):
        self.nome = nome
        self.falou: list[str] = []

    def sintetizar(self, texto):
        self.falou.append(texto)
        yield Trecho(np.zeros(24000 * 2, "<i2").tobytes(), 24000, 1)   # 2 s a 24 kHz


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ligacoes-", dir=os.environ.get("TMPDIR")))
    ajustes.ARQUIVO = tmp / "ajustes.json"
    ajustes.ARQUIVO.write_text(json.dumps({"grupos": [G], "grupo_ligado": True}))
    pv.BASE = tmp / "privado"

    class Lista:
        def pode(self, tel):
            return tel in (ANA, LEO)

    class Grupo:   # o pedaço do GrupoFamilia que as ligações usam
        _lista = Lista()
        whatsapp = None
        binario, modelo = "claude", "sonnet"
        _saidas = None

        def _nome(self, jid):
            return "IFA"

        def _nome_da_pessoa(self, jid):
            return "Ana Clara"

        def _dono(self):
            return "Léo"

        def _resumo(self, nome, msgs):
            return f"- {nome} ligou e conversou ({len(msgs)} falas)"

    ponte = PonteFalsa()
    vozes = {"friday": VozFalsa("friday"), "jarvis": VozFalsa("jarvis")}
    ditos = iter([])
    lig = L.Ligacoes(Grupo(), lambda audio: next(ditos, ""), lambda p: vozes[p], porta=ponte.porta)
    pensou = []
    L.Ligacoes.CORTADOR = L.Cortador   # barulho não é voz pro Silero: aqui, o de volume
    lig.preparar = lambda atual: None  # sem abrir Claude de verdade no teste
    lig.pensar = lambda atual, texto, *_: pensou.append((atual["persona"], texto)) or f"resposta de {atual['persona']}"
    lig.start()
    espera(lambda: ponte.conn is not None)
    time.sleep(0.3)

    print("-- A. quem ela atende --")
    ponte.evento(ev="chamada", id="C1", de="999@lid", tel="5548900000000", grupo="")
    time.sleep(0.5)
    checa("fora da lista: deixa tocar (nenhum comando)", ponte.cmds == [] and lig.atual is None, ponte.cmds)
    ponte.evento(ev="chamada", id="C2", de="", tel="", grupo="999@g.us")
    time.sleep(0.5)
    checa("grupo que não é dela: também não", ponte.cmds == [])
    ponte.evento(ev="chamada", id="C3", de="90002@lid", tel=ANA, grupo="")
    checa("a Ana (da lista): atende", espera(lambda: ponte.cmds == [{"cmd": "atender", "id": "C3"}]), ponte.cmds)

    print("-- B. entra calada; quem for chamado responde --")
    ditos = iter(["oi, tudo bem?", "Friday, que horas são?", "e amanhã?", "Jarvis, e a previsão?"])
    lig.transcrever = lambda audio: next(ditos, "")
    ponte.fala()
    time.sleep(1.0)
    checa("fala sem nome: nada", pensou == [] and vozes["friday"].falou == [], pensou)
    ponte.fala()
    checa("chamou a Friday: ela responde, com a voz dela",
          espera(lambda: vozes["friday"].falou == ["resposta de friday"]), (pensou, vozes["friday"].falou))
    checa("e o som vai pra ligação (16 kHz)", espera(lambda: ponte.som >= 2 * 16000 * 2 - 10), ponte.som)
    lig.falando_ate = 0.0   # (a fala falsa de 2 s "acabou")
    ponte.fala()
    checa("sem nome, logo depois: segue com a Friday",
          espera(lambda: pensou[-1:] == [("friday", "e amanhã?")]), pensou)
    lig.falando_ate = 0.0
    ponte.fala()
    checa("chamou o Jarvis: troca", espera(lambda: pensou[-1:] == [("jarvis", "Jarvis, e a previsão?")]), pensou)

    print("-- C. falou por cima: ela para --")
    lig.falando_ate = time.time() + 10
    ponte.fala(segundos=1.0, silencio=0.2)
    checa("manda calar", espera(lambda: {"cmd": "calar", "id": "C3"} in ponte.cmds), ponte.cmds)

    print("-- D. fim: resumo da ligação --")
    ponte.evento(ev="fim", id="C3", motivo="desligou")
    arq = pv.pasta(ANA) / pv.RESUMOS
    checa("resumo nos resumos do privado da Ana",
          espera(lambda: arq.exists() and "ligação" in arq.read_text(encoding="utf-8")),
          arq.read_text(encoding="utf-8") if arq.exists() else "")
    checa("sem ligação em andamento", lig.atual is None)

    print("-- E. grupo marcado: atende --")
    ponte.evento(ev="chamada", id="C4", de="", tel="", grupo=G)
    checa("o grupo dela: atende", espera(lambda: {"cmd": "atender", "id": "C4"} in ponte.cmds), ponte.cmds)

    print("-- F. o som da voz em 16 kHz mono --")
    pcm = (np.ones(48000, "<i2") * 1000).tobytes()        # 1 s, 24 kHz estéreo
    saida = L.para_pcm16k(pcm, 24000, 2)
    checa("1 s de 24 kHz estéreo vira 1 s de 16 kHz mono", len(saida) == 16000 * 2, len(saida))

    print("-- G. a ligação do Léo: quem ele chamar fica até o fim, voz conferida --")
    from jarvis.lado_whats import LigacaoDoDono
    from jarvis.quem_fala import Voz
    ponte.evento(ev="fim", id="C4", motivo="desligou")
    espera(lambda: lig.atual is None)

    class Zap:
        def e_o_dono(self, j):
            return j.startswith(LEO)
    lig.nova = Zap()

    class AgFalso:
        voz, _liberado, _falas = None, True, []
    feitos = []
    vozes_seq = iter([Voz("leo", 0.6, 3.0), Voz("leo", 0.6, 3.0), Voz("outra", 0.1, 3.0)])
    lig.do_dono = LigacaoDoDono(lambda: feitos.append(AgFalso()) or feitos[-1], lambda fala: next(vozes_seq))
    pensou.clear()
    ditos = iter(["oi", "Friday, tudo bem?", "Jarvis, me ajuda", "abre o navegador"])
    lig.transcrever = lambda audio: next(ditos, "")
    ponte.evento(ev="chamada", id="C5", de="", tel=LEO, grupo="")
    checa("o Léo liga: atende", espera(lambda: {"cmd": "atender", "id": "C5"} in ponte.cmds), ponte.cmds)
    checa("e sabe que é o dono", espera(lambda: lig.atual is not None and lig.atual.get("dono")), lig.atual)
    ponte.fala()
    time.sleep(1.0)
    checa("ela não fala primeiro (sem nome: nada)", pensou == [], pensou)
    ponte.fala()
    checa("chamou a Friday: ela", espera(lambda: pensou[-1:] == [("friday", "Friday, tudo bem?")]), pensou)
    lig.falando_ate = 0.0
    ponte.fala()
    checa("chamou o Jarvis: CONTINUA a Friday", espera(lambda: pensou[-1:] == [("friday", "Jarvis, me ajuda")]), pensou)
    lig.falando_ate = 0.0
    ponte.fala()
    checa("sem nome muito depois: ainda a Friday (fica aberta)",
          espera(lambda: pensou[-1:] == [("friday", "abre o navegador")]), pensou)
    ag = lig.atual["agentes"]["friday"]
    checa("a voz da última fala vai pras travas (outra) e o sim de antes cai",
          ag.voz.quem == "outra" and ag._liberado is False and ag._falas == ["abre o navegador"], vars(ag))
    checa("a etiqueta conta de quem é a voz", "OUTRA" in LigacaoDoDono.etiqueta(lig.atual), LigacaoDoDono.etiqueta(lig.atual))
    checa("só um agente (o Jarvis nunca entrou)", list(lig.atual["agentes"]) == ["friday"], list(lig.atual["agentes"]))
    from claude_agent_sdk import ClaudeAgentOptions
    AgFalso._opcoes = lambda self, _m: ClaudeAgentOptions(system_prompt={"type": "preset", "preset": "claude_code", "append": "base"})
    _p = LigacaoDoDono(AgFalso).opcoes({}, "friday").system_prompt["append"]
    checa("ligação dele = Modo Voz: no PC é pelo cursor, nunca por comando",
          "Modo Voz" in _p and "TEU cursor" in _p and "nunca por comando" in _p, _p[-400:])
    ponte.evento(ev="fim", id="C5", motivo="desligou")
    time.sleep(0.5)
    checa("ligação do Léo: sem resumo no privado", not (pv.pasta(LEO) / pv.RESUMOS).exists())

    print("-- H. ela liga pra alguém: fala primeiro, persona fixa, desliga, resultado --")
    espera(lambda: lig.atual is None)
    lig._cerebro = lambda atual, persona: type("C", (), {"abrir": lambda self: None})()   # sem Claude de verdade
    resultados = []
    pensou.clear()
    ponte.cmds.clear()
    r = lig.ligar(ANA + "@s.whatsapp.net", "friday", "pergunta se ela vem amanhã", "Ana Clara",
                  ao_terminar=resultados.append)
    checa("pede pra ponte ligar", r == "ligando" and espera(lambda: any(c.get("cmd") == "ligar" for c in ponte.cmds)),
          (r, ponte.cmds))
    ref = next(c["ref"] for c in ponte.cmds if c.get("cmd") == "ligar")
    checa("e manda o número certo", next(c for c in ponte.cmds if c.get("cmd") == "ligar")["para"].startswith(ANA))
    checa("uma de cada vez", lig.ligar(LEO + "@s.whatsapp.net", "jarvis", "x", "") != "ligando")
    ponte.evento(ev="saindo", id="S1", ref=ref)
    checa("chamando: ligação dela em andamento", espera(lambda: lig.atual is not None and lig.atual.get("saindo")))
    ditos = iter(["alô, quem é?", "Jarvis, fala comigo", "fala pra ele que sim, de tarde"])
    lig.transcrever = lambda audio: next(ditos, "")
    ponte.fala()
    time.sleep(0.8)
    checa("antes de atender: não ouve nada", pensou == [], pensou)
    ponte.evento(ev="atendeu", id="S1", ref=ref)
    checa("atendeu: ELA fala primeiro (o recado)", espera(lambda: pensou[:1] == [("friday", None)]), pensou)
    lig.falando_ate = 0.0
    ponte.fala()
    checa("responde a fala sem precisar do nome", espera(lambda: pensou[-1:] == [("friday", "alô, quem é?")]), pensou)
    lig.falando_ate = 0.0
    ponte.fala()
    checa("chamar o Jarvis não troca (quem ligou foi a Friday)",
          espera(lambda: pensou[-1:] == [("friday", "Jarvis, fala comigo")]), pensou)
    lig.atual["desligar"] = True
    lig.falando_ate = 0.0
    ponte.fala()
    checa("despedida + desligar: manda desligar", espera(lambda: {"cmd": "desligar", "id": "S1"} in ponte.cmds, 6),
          ponte.cmds)
    lig.atual["recado_dado"] = True
    ponte.evento(ev="fim", id="S1", ref=ref, motivo="desligou")
    checa("no fim: o resultado (atendida, recado dado)", espera(lambda: resultados and resultados[0]["atendida"]
                                                               and resultados[0]["recado_dado"]), resultados)

    print("-- I. ninguém atende, ou nem sai --")
    L.TOCAR_S = 0.5
    resultados.clear()
    ponte.cmds.clear()
    lig.ligar(ANA + "@s.whatsapp.net", "jarvis", "recado", "Ana Clara", ao_terminar=resultados.append)
    espera(lambda: any(c.get("cmd") == "ligar" for c in ponte.cmds))
    ref = next(c["ref"] for c in ponte.cmds if c.get("cmd") == "ligar")
    ponte.evento(ev="saindo", id="S2", ref=ref)
    checa("sem atender: ela desliga sozinha", espera(lambda: {"cmd": "desligar", "id": "S2"} in ponte.cmds, 3), ponte.cmds)
    ponte.evento(ev="fim", id="S2", ref=ref, motivo="desligou")
    checa("e o resultado é 'não atendeu'", espera(lambda: resultados and resultados[0]["atendida"] is False), resultados)
    resultados.clear()
    ponte.cmds.clear()
    lig.ligar(ANA + "@s.whatsapp.net", "jarvis", "recado", "Ana Clara", ao_terminar=resultados.append)
    espera(lambda: any(c.get("cmd") == "ligar" for c in ponte.cmds))
    ref = next(c["ref"] for c in ponte.cmds if c.get("cmd") == "ligar")
    ponte.evento(ev="fim", ref=ref, motivo="não deu pra ligar: sem aparelho")
    checa("a ponte nem conseguiu ligar: resultado 'não atendeu'", espera(lambda: resultados and not resultados[0]["atendida"]),
          resultados)
    checa("e libera pra próxima", espera(lambda: not lig._saindo and lig.atual is None))

    print("-- J. pedida durante a ligação dele: sai quando ela acabar --")
    ditos = iter(["Friday, liga pra Ana"])
    lig.transcrever = lambda audio: next(ditos, "")
    lig.do_dono = LigacaoDoDono(lambda: AgFalso(), lambda fala: Voz("leo", 0.6, 3.0))
    ponte.cmds.clear()
    ponte.evento(ev="chamada", id="C6", de="", tel=LEO, grupo="")
    espera(lambda: lig.atual is not None and lig.atual.get("dono"))
    resultados.clear()
    checa("durante a ligação dele: 'depois'",
          lig.ligar(ANA + "@s.whatsapp.net", "friday", "recado", "Ana", ao_terminar=resultados.append) == "depois")
    checa("e ainda não ligou", not any(c.get("cmd") == "ligar" for c in ponte.cmds))
    ponte.evento(ev="fim", id="C6", motivo="desligou")
    checa("ele desligou: agora liga", espera(lambda: any(c.get("cmd") == "ligar" for c in ponte.cmds), 6), ponte.cmds)

    print("-- K. frase repetida e fala depois do desligar não saem --")
    ref = [c for c in ponte.cmds if c.get("cmd") == "ligar"][-1]["ref"]
    ponte.evento(ev="saindo", id="S3", ref=ref)
    espera(lambda: lig.atual is not None and lig.atual.get("saindo"))
    ponte.evento(ev="atendeu", id="S3", ref=ref)
    time.sleep(0.8)
    vozes["friday"].falou.clear()

    def pensar_repete(atual, texto, pf=None):
        pf("Tá combinado!")
        pf("Beijo!")
        atual["desligar"] = True
        pf("Tá combinado!")
        pf("Até sábado!")
        pf("Mais uma coisa.")
        return "Tá combinado! Beijo! Até sábado!"
    lig.pensar = pensar_repete
    ditos = iter(["beleza"])
    lig.transcrever = lambda audio: next(ditos, "")
    lig.falando_ate = 0.0
    ponte.fala()
    checa("fala uma vez cada, e só uma frase depois do desligar",
          espera(lambda: vozes["friday"].falou == ["Tá combinado!", "Beijo!", "Até sábado!"], 6), vozes["friday"].falou)

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
