"""Tarefas com hora marcada (16/12/2026): marcar, acordar antes, fazer calada, a hora exata,
o relatório, e quem pode marcar. Sem Claude, sem microfone, sem som e sem tocar na tela."""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import io
import sys
import tempfile
import time
import types
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

import testar_ciclo_eventos as tc  # noqa: E402
from jarvis import ajudante  # noqa: E402
from jarvis.agente import ferramentas, travas  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402
from jarvis.nucleo import recados, tarefas, tela  # noqa: E402

checa = tc.checa
D = dt.datetime
AGORA = D(2026, 12, 16, 23, 0)      # quarta


def erro(f, *a, **k) -> str:
    try:
        f(*a, **k)
    except ValueError as e:
        return str(e)
    return ""


def arquivo(tmp: Path) -> None:
    print("-- marcar --")
    a = tmp / "recados.md"
    r = tarefas.agendar(a, "2026-12-17 04:04", "mandar um oi pro Fulano no Loft", "capri", agora=AGORA)
    checa("confirma a hora e quanto falta", "17/12" in r and "04:04" in r and "5 h 04" in r, r)
    checa("a linha fica no jeito dos recados", a.read_text() == "- 2026-12-17 04:04 | (Capri) [tarefa] mandar um oi pro Fulano no Loft\n", a.read_text())
    r = tarefas.agendar(a, "22:30", "x", agora=AGORA)
    checa("só a hora = a próxima vez", "17/12" in r and "22:30" in r, r)
    checa("hora passada é recusada", "já passou" in erro(tarefas.agendar, a, "2026-12-16 04:04", "x", agora=AGORA))
    checa("hora torta é recusada", bool(erro(tarefas.agendar, a, "4 e pouco", "x", agora=AGORA)))
    checa("data que não existe é recusada", "não existe" in erro(tarefas.agendar, a, "2026-02-31 04:04", "x", agora=AGORA))
    checa("repetida igual é recusada", bool(erro(tarefas.agendar, a, "22:30", "x", agora=AGORA)))
    checa("repetir todo dia", "todo dia" in tarefas.agendar(a, "07:00", "abrir as notícias", "friday", "todo dia", True, agora=AGORA))
    checa("repetir em dias", bool(tarefas.agendar(a, "18:00", "y", repetir="seg qua", agora=AGORA)))
    checa("repetir torto é recusado", bool(erro(tarefas.agendar, a, "18:00", "y", repetir="de vez em quando", agora=AGORA)))

    print("-- ver, recado comum e desmarcar --")
    with a.open("a") as f:
        f.write("- 2020-01-01 10:00 | tomar água\n")
    l = {r["texto"]: r for r in recados.listar(a)}
    checa("a lista mostra o pedido limpo, com quem faz", l["abrir as notícias"]["tipo"] == "tarefa" and l["abrir as notícias"]["quem"] == "Friday", l)
    checa("recado comum continua recado", l["tomar água"]["tipo"] == "recado")
    checa("o relógio dos recados só pega o recado", [("tomar água" in v, "tarefa]" in v) for v in recados.vencidos(a)] == [(True, False)])
    checa("e deixa as tarefas no arquivo", a.read_text().count("[tarefa") == 4, a.read_text())
    checa("a `ver` mostra tudo com id", l["y"]["id"] in tarefas.ver(a, tmp / "f.json"))
    checa("desmarcar pelo id", recados.apagar(a, l["y"]["id"]) and "| (Jarvis) [tarefa] y" not in a.read_text())

    print("-- chegando a hora --")
    checa("5 min antes, nada", tarefas.chegando(a, D(2026, 12, 17, 3, 59)) == [])
    c = tarefas.chegando(a, D(2026, 12, 17, 4, 1, 1))
    checa("3 min antes, vem (uma vez só)", [t["persona"] for t in c] == ["capri"] and not c[0]["perdida"], c)
    checa("e sai do arquivo", tarefas.chegando(a, D(2026, 12, 17, 4, 1, 2)) == [] and "04:04" not in a.read_text())
    c = tarefas.chegando(a, D(2026, 12, 17, 6, 57, 30))
    checa("a que repete vem antes da hora, com voz", len(c) == 1 and c[0]["com_voz"] and c[0]["persona"] == "friday", c)
    checa("uma vez por dia", tarefas.chegando(a, D(2026, 12, 17, 7, 0, 5)) == [])
    c = tarefas.chegando(a, D(2026, 12, 18, 6, 58))
    checa("e volta no outro dia", [t["tarefa"] for t in c if not t["perdida"]] == ["abrir as notícias"], c)
    checa("NOVA desligada na hora: vem como perdida", [t["tarefa"] for t in c if t["perdida"]] == ["x"], c)
    c = tarefas.chegando(a, D(2026, 12, 19, 9, 0))
    checa("a que repete também conta que perdeu", len(c) == 1 and c[0]["perdida"], c)
    checa("e não fica contando de novo", tarefas.chegando(a, D(2026, 12, 19, 9, 1)) == [])
    tarefas.agendar(a, "08:00", "z", repetir="todo dia", agora=D(2026, 12, 19, 10, 0))
    checa("marcada às 10h pras 8h: a de hoje não é \"perdida\"", tarefas.chegando(a, D(2026, 12, 19, 10, 1)) == [])


def hora_exata() -> None:
    print("-- a hora exata --")
    alvo = dt.datetime.now().replace(microsecond=0) + dt.timedelta(seconds=3)
    r = ajudante.esperar_ate(f"{alvo:%H:%M:%S}")
    passou = (dt.datetime.now() - alvo).total_seconds()
    checa("solta logo DEPOIS da hora, nunca antes", r["ok"] and 0.2 < passou < 0.8, (r, passou))
    t = time.monotonic()
    checa("hora que já passou: segue direto", ajudante.esperar_ate(f"{alvo:%H:%M:%S}")["ok"] and time.monotonic() - t < 0.1)
    longe = dt.datetime.now() + dt.timedelta(hours=2)
    checa("longe demais: recusa e ensina a marcar", "agendar" in ajudante.esperar_ate(f"{longe:%H:%M}").get("erro", ""))
    checa("hora torta: recusa", not ajudante.esperar_ate("já já")["ok"])
    ajudante.PAUSA.set()
    daqui = dt.datetime.now() + dt.timedelta(seconds=30)
    checa("\"peraí\" solta a espera", not ajudante.esperar_ate(f"{daqui:%H:%M:%S}")["ok"])
    ajudante.PAUSA.clear()


def corpo(tmp: Path) -> None:
    tela_de_mentira = {"bloqueada": True, "log": []}
    tela.bloqueada = lambda: tela_de_mentira["bloqueada"]
    tela.desbloquear = lambda: (tela_de_mentira.update(bloqueada=False), tela_de_mentira["log"].append("abre"))[0] is None
    tela.bloquear = lambda: (tela_de_mentira.update(bloqueada=True), tela_de_mentira["log"].append("fecha"))[0]
    som = []
    tarefas.Executor._som = lambda self, ligar: som.append(ligar)

    def novo(nome):
        casa = tmp / nome
        casa.mkdir()
        g = tc.Gravador()
        _, ciclo, vad, stt, ag, reg = tc.montar(tmp, g)
        ag.casa = casa
        ag.respondidas = []
        ag.responder = lambda s, r: ag.respondidas.append(r)
        ag.pedir = lambda texto, origem="voz", contexto="", voz=None: (setattr(ag, "ocupado", True), ag.mandados.append((texto, origem, contexto)))
        ag.mandados, ag.ocupado = [], False
        ciclo.tarefas = tarefas.Executor(ciclo, casa)
        ciclo.faladas = []
        original = ciclo.voz.falar if hasattr(ciclo.voz, "falar") else None
        if original:
            ciclo.voz.falar = lambda *a, **k: (ciclo.faladas.append(a), original(*a, **k))[1]
        return casa, g, ciclo, ag, reg

    def marcar(casa, segundos, tarefa="mandar um oi", **k):
        q = dt.datetime.now() + dt.timedelta(seconds=segundos)
        tarefas.agendar(casa / recados.NOME, f"{q:%Y-%m-%d %H:%M}", tarefa, "capri", **k)

    def roda(ciclo):
        ciclo.tarefas._proximo = 0
        ciclo.tarefas.passo()

    def sai(ciclo, ag, *saidas):
        for s in saidas:
            ag.saidas.put(s)
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in saidas:
                ciclo._escuta_ate = 0
                ciclo.atender_agente()

    print("-- de madrugada, PC bloqueado --")
    casa, g, ciclo, ag, reg = novo("a")
    marcar(casa, 120)
    roda(ciclo)
    checa("ela acorda como Capri e recebe o pedido DELE", ciclo.persona == "capri" and ag.mandados and ag.mandados[0][0] == "mandar um oi", ag.mandados)
    ctx = ag.mandados[0][2] if ag.mandados else ""
    checa("com a hora e o jeito de acertar o segundo", "esperar_ate" in ctx and "NÃO está aí" in ctx and "bloqueado" in ctx, ctx[:200])
    checa("desbloqueou, calou o som e continua dormindo pro microfone", tela_de_mentira["log"] == ["abre"] and som[-1] is False and ciclo.dormindo)
    checa("pra ela, ele continua longe", ciclo.longe())
    sai(ciclo, ag, Saida("falar", "vou abrir"))
    checa("fala no meio sai só escrita", not ciclo.faladas and ciclo.dormindo, ciclo.faladas)
    sai(ciclo, ag, Saida("perguntar", "Qual dos dois?"))
    checa("pergunta é respondida sozinha, sem falar", ag.respondidas == [tarefas.SEM_ELE] and not ciclo.faladas, ag.respondidas)
    checa("não aceita alerta no meio", ciclo.alertar("algo") is False if hasattr(ciclo, "alertar") else True)
    ag.ocupado = False
    sai(ciclo, ag, Saida("fim", "Mandei o oi às 04:04 e conferi."))
    checa("no fim: sem voz, dormindo, PC bloqueado de novo, som de volta",
          not ciclo.faladas and ciclo.dormindo and tela_de_mentira["log"] == ["abre", "fecha"] and som[-1] is True and not ciclo.calada,
          (ciclo.faladas, tela_de_mentira, som))
    checa("a Capri sai da tela", ciclo.persona == "jarvis")

    print("-- de manhã --")
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo._ir_pro_claude("bom dia", "voz", None, None, None)
    checa("o relatório vai junto da 1ª conversa", "Mandei o oi às 04:04" in ag.mandados[-1][2], ag.mandados[-1])
    ag.ocupado = False
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo._ir_pro_claude("e aí", "voz", None, None, None)
    checa("e uma vez só", "Mandei o oi" not in ag.mandados[-1][2])

    print("-- ele aparece no meio --")
    tela_de_mentira.update(bloqueada=True, log=[])
    casa, g, ciclo, ag, reg = novo("b")
    marcar(casa, 120)
    roda(ciclo)
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.tarefas.ele_chegou()      # "hey Capri": ainda não se sabe quem é
        checa("chamaram: volta a voz e o som", not ciclo.calada and som[-1] is True)
        ciclo._responder("abre o navegador", origem="voz", voz=types.SimpleNamespace(quem="outra", nota=0.1))
        checa("outra voz: nem chega nela, e ela volta a ficar quieta", len(ag.mandados) == 1 and ciclo.calada and ciclo.dormindo, ag.mandados)
        checa("e o PC ainda bloqueia no fim", ciclo.tarefas.bloquear_no_fim)
        ciclo._responder("oi, sou eu", origem="texto")
    checa("ele mesmo: com voz", not ciclo.calada and len(ag.mandados) == 2)
    ag.ocupado = False
    sai(ciclo, ag, Saida("fim", "Pronto."))
    checa("e o PC não bloqueia na cara dele", tela_de_mentira["log"] == ["abre"], tela_de_mentira)

    print("-- no meio de outra coisa, e travada --")
    tela_de_mentira.update(bloqueada=False, log=[])
    casa, g, ciclo, ag, reg = novo("c")
    marcar(casa, 120)
    ag.ocupado = True
    roda(ciclo)
    checa("ocupada com ele: espera", not ag.mandados)
    ag.ocupado = False
    roda(ciclo)
    checa("ficou livre: faz", len(ag.mandados) == 1)
    parou = []
    ag.interromper = lambda: parou.append(1)
    ciclo.tarefas.atual["quando"] -= dt.timedelta(minutes=20)
    roda(ciclo); roda(ciclo)
    checa("15 min depois da hora, para (uma vez)", parou == [1], parou)
    ag.ocupado = False
    s = Saida("fim", "cheguei a abrir")
    s.interrompido = True
    sai(ciclo, ag, s)
    f = tarefas._ler(casa / "tarefas-feitas.json")
    checa("e o relatório conta que não deu", f and not f[-1]["ok"] and "15 minutos" in f[-1]["relato"], f)
    checa("PC que estava aberto continua aberto", tela_de_mentira["log"] == [])

    print("-- com voz --")
    casa, g, ciclo, ag, reg = novo("d")
    marcar(casa, 120, com_voz=True)
    roda(ciclo)
    checa("não fica calada", not ciclo.calada and len(ag.mandados) == 1)

    print("-- as ferramentas e quem pode --")
    fs = {t.name: t.handler for t in ferramentas._ferramentas_de_agendar(casa, lambda: "capri")}
    r = asyncio.run(fs["agendar"]({"quando": "04:04", "tarefa": "mandar um oi", "repetir": "", "com_voz": False}))
    checa("agendar marca com a persona de quem ouviu", "(Capri) [tarefa] mandar um oi" in (casa / recados.NOME).read_text(), r)
    r = asyncio.run(fs["agendados"]({}))
    ident = recados.listar(casa / recados.NOME)[0]["id"]
    checa("agendados mostra", ident in r["content"][0]["text"], r)
    checa("desmarcar tira", not asyncio.run(fs["desmarcar"]({"id": ident})).get("is_error") and recados.listar(casa / recados.NOME) == [])
    checa("agendar torto volta como erro", asyncio.run(fs["agendar"]({"quando": "cedo", "tarefa": "x"})).get("is_error"))
    mem = casa / "CLAUDE.md"
    checa("outra voz não marca nem desmarca", travas.precisa_do_leo("mcp__jarvis__agendar", {}, mem) and travas.precisa_do_leo("mcp__jarvis__desmarcar", {}, mem))
    w = {"file_path": str(casa / "recados.md"), "content": "- 2026-12-17 04:04 | (Capri) [tarefa] x"}
    checa("nem escrevendo direto no arquivo", travas.precisa_do_leo("Write", w, mem) is not None)
    checa("recado comum de outra voz continua podendo", travas.precisa_do_leo("Write", w | {"content": "- 2026-12-17 04:04 | x"}, mem) is None)


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        arquivo(Path(t))
        hora_exata()
        corpo(Path(t))
    print(f"\n{tc.ok} passaram, {tc.falhou} falharam")
    return 1 if tc.falhou else 0


if __name__ == "__main__":
    sys.exit(main())
