"""A conversa contínua do celular (07/12/2026): só a voz do Léo vira mensagem, a voz sai
frase por frase e o app é avisado quando a resposta INTEIRA acabou.

Ponte num endereço de teste, agente e voz de mentira. Nada toca.

    .venv/bin/python testes/testar_conversa_celular.py
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis import eventos  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402
from jarvis.lado_celular import LadoCelular  # noqa: E402
from jarvis.ponte import protocolo  # noqa: E402
from jarvis.ponte.servidor import Servidor  # noqa: E402
from jarvis.quem_fala import Voz  # noqa: E402
from testar_lado_celular import AgenteFalso, Trecho  # noqa: E402
from testar_ponte import SESSAO, Conexao  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    ok, falhou = ok + bool(cond), falhou + (not cond)
    print(f"  {'PASSOU' if cond else 'FALHOU'}  {nome}  {'' if cond else detalhe}", flush=True)


class Agente(AgenteFalso):
    dormir_ao_terminar = False

    def pedir(self, texto, origem="voz", contexto="", voz=None):
        super().pedir(texto, origem, contexto, voz)
        self.contexto, self.voz = contexto, voz


class VozQueAnota:
    ditas: list = []

    def sintetizar(self, texto):
        self.ditas.append(texto)
        yield Trecho()


class Whisper:
    texto, vezes = "que horas são", 0

    def transcrever(self, audio):
        self.vezes += 1
        return type("T", (), {"texto": self.texto})()


class Quem:
    quem_e = "leo"

    def so_o_dono(self, audio, na_conversa=False):
        return Voz(self.quem_e, 0.5, 1.0)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="conversa-cel-"))
    protocolo.pasta_audio = lambda: tmp
    srv = Servidor(tmp / "s.sock", fila_max=256, sessao=SESSAO)
    srv.iniciar()
    emissor = eventos.Emissor()
    emissor.assinar(srv.receber, quer=srv.quer, nome="ponte")
    app, relogio = Conexao(tmp / "s.sock"), Conexao(tmp / "s.sock")
    app.enviar({"pedir": "ola", "voz": True, "janela": True, "fluxo": True})
    relogio.enviar({"pedir": "ola", "voz": True})
    app.ler(5, timeout=0.6), relogio.ler(5, timeout=0.6)
    ag, whisper, quem = Agente(), Whisper(), Quem()
    cel = LadoCelular(ag, emissor, whisper, lambda: VozQueAnota(), lambda: "friday", quem_fala=lambda: quem)

    def mandar(de=app, **mais):
        arq = tmp / f"{time.time_ns()}.pcm"
        arq.write_bytes(b"\x10\x00" * 16000)
        de.enviar({"pedir": "ouvir", "arquivo": str(arq), **mais})
        fim = time.monotonic() + 3
        while time.monotonic() < fim:
            p = srv.proximo_pedido()
            if p is not None:
                cel.atender(p)
                break
            time.sleep(0.02)
        time.sleep(0.3)
        cel.passo()
        return arq

    def ler(de=app):
        time.sleep(0.3)
        return de.ler(40, timeout=0.6)

    print("-- só a voz do Léo --")
    quem.quem_e = "outra"
    arq = mandar(so_dono=True)
    evs = ler()
    checa("outra pessoa: não vira mensagem", not ag.pedidos and not any(e["ev"] == "voce_disse" for e in evs), evs)
    checa("outra pessoa: nem é transcrito, e o áudio é apagado", whisper.vezes == 0 and not arq.exists())
    checa("outra pessoa: o app fica sabendo, sem 'pensando'", [e.get("minha") for e in evs if e["ev"] == "voz"] == [False]
          and not any(e["ev"] == "estado" for e in evs), evs)
    quem.quem_e = "leo"
    mandar(so_dono=True)
    evs = ler()
    checa("o Léo: vira mensagem", ag.pedidos == [("que horas são", "celular")], ag.pedidos)
    checa("o Léo: o app fica sabendo", any(e.get("minha") is True for e in evs))
    checa("o Claude sabe que é a conversa contínua e que é a voz dele", "contínua" in ag.contexto and ag.voz.quem == "leo")

    print("-- frase por frase --")
    VozQueAnota.ditas.clear()
    ag.saidas.put(Saida("parcial", "São três. ", titulo="1"))
    ag.saidas.put(Saida("frase", "São três.", titulo="1", ate=9))
    cel.passo()
    evs = ler()
    checa("a voz sai na 1ª frase, antes de a resposta acabar", any(e.get("pcm") for e in evs), evs)
    checa("o texto vai chegando junto", any(e["ev"] == "escrevendo" and e.get("delta") for e in evs))
    checa("ainda não avisou que acabou", not any(e.get("acabou") for e in evs))
    ag.saidas.put(Saida("frase", "Quer mais algo?", titulo="1", ate=30))
    ag.ocupado = False
    ag.saidas.put(Saida("fim", "São três. Quer mais algo?", resto=""))
    cel.passo()
    evs = ler()
    checa("cada frase é falada uma vez só", VozQueAnota.ditas == ["São três.", "Quer mais algo?"], VozQueAnota.ditas)
    vozes = [e for e in evs if e["ev"] == "voz"]
    checa("o 'acabou' vem depois da última voz", vozes and vozes[-1].get("acabou") is True
          and vozes[-1]["calado"] is False and any(v.get("pcm") for v in vozes[:-1]), vozes)
    checa("a fala inteira entra na conversa uma vez", sum(e["ev"] == "jarvis_disse" for e in evs) == 1)

    print("-- calado, dormir, parar, formatada --")
    mandar(so_dono=True)
    ler()
    ag.ocupado = False
    ag.saidas.put(Saida("fim", ""))
    cel.passo()
    checa("[calado]: avisa sem renovar o tempo", any(e.get("acabou") and e["calado"] for e in ler()))
    ag.dormir_ao_terminar = True
    ag.saidas.put(Saida("fim", "Até."))
    cel.passo()
    checa("pediu pra dormir: a conversa acaba", any(e.get("acabou") and e["dormir"] for e in ler())
          and not ag.dormir_ao_terminar)
    VozQueAnota.ditas.clear()
    ag.saidas.put(Saida("fim", interrompido=True))
    cel.passo()
    evs = ler()
    checa("Parar: silêncio, e volta a ouvir", not VozQueAnota.ditas and any(e.get("acabou") and not e["calado"] for e in evs))
    ag.saidas.put(Saida("fim", "Tem duas.", janela="- a\n- b"))
    cel.passo()
    checa("a resposta com lista chega inteira no app", any(e["ev"] == "mostrar" and "- b" in e["texto"] for e in ler()))
    whisper.texto = ""
    n = len(ag.pedidos)
    mandar(so_dono=True)
    evs = ler()
    checa("suspiro dele: ninguém fala nada, continua ouvindo", len(ag.pedidos) == n
          and not any(e["ev"] == "jarvis_disse" for e in evs) and any(e.get("acabou") for e in evs), evs)

    print("-- o relógio e o segurar-pra-falar seguem iguais --")
    whisper.texto = "oi"
    quem.quem_e = "outra"
    VozQueAnota.ditas.clear()
    relogio.ler(40, timeout=0.4)
    mandar(de=relogio)
    checa("sem a conversa contínua, não confere a voz (como antes)", ag.pedidos[-1] == ("oi", "celular") and ag.voz is None)
    ag.saidas.put(Saida("frase", "Oi.", titulo="1", ate=3))
    ag.ocupado = False
    ag.saidas.put(Saida("fim", "Oi. Tudo bem?", resto="Tudo bem?"))
    cel.passo()
    evs = ler(relogio)
    checa("o relógio recebe a fala inteira de uma vez", VozQueAnota.ditas == ["Oi. Tudo bem?"], VozQueAnota.ditas)
    checa("e nenhum aviso novo", not any("acabou" in e or "minha" in e or e["ev"] == "escrevendo" for e in evs), evs)
    srv.encerrar()
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
