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
            return tel == ANA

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

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
