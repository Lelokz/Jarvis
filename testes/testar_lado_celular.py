"""A janela e o app separados (14/11/2026). O Léo: "o que eu converso no app não é pra aparecer
na janela, o que eu converso na janela não é pra aparecer no app"; e pelo celular ela tem que
continuar mexendo no PC. Com a do PC no meio de algo na tela, a do celular pergunta: esperar
ou parar a do PC (que continua sozinha depois).

Uma ponte de verdade num endereço de teste, com uma "janela" e um "app" ligados juntos.
Nada toca a tela de verdade (o cursor e a foto são de mentira aqui).

    .venv/bin/python testes/testar_lado_celular.py
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import queue
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis import ajudante, eventos  # noqa: E402
from jarvis.agente import ferramentas  # noqa: E402
from jarvis.agente.agente import Saida  # noqa: E402
from jarvis.lado_celular import LadoCelular  # noqa: E402
from jarvis.ponte.servidor import Pedido, Servidor  # noqa: E402
from testar_ponte import SESSAO, Conexao  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


class AgenteFalso:
    def __init__(self):
        self.saidas = queue.Queue()
        self.ocupado = False
        self.pedidos, self.respostas = [], []
        self.casa = Path(tempfile.mkdtemp())
        self.interrompeu = 0

    def pedir(self, texto, origem="voz", contexto="", voz=None):
        self.pedidos.append((texto, origem))
        self.ocupado = True

    def responder(self, saida, falado, voz=None):
        self.respostas.append(falado)

    def interromper(self):
        self.interrompeu += 1

    def nova_conversa(self):
        return not self.ocupado

    def continuar_conversa(self, ident):
        return not self.ocupado


class Trecho:
    taxa = 24000
    pcm = b"\x00\x00" * 10


class VozFalsa:
    def sintetizar(self, texto):
        yield Trecho()


def textos(evs, tipo="jarvis_disse"):
    return [e.get("texto") for e in evs if e.get("ev") == tipo]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="lado-cel-"))
    srv = Servidor(tmp / "s.sock", fila_max=256, sessao=SESSAO)
    srv.iniciar()
    emissor = eventos.Emissor()
    emissor.assinar(srv.receber, quer=srv.quer, nome="ponte")
    janela, app = Conexao(tmp / "s.sock"), Conexao(tmp / "s.sock")
    janela.enviar({"pedir": "ola"})
    app.enviar({"pedir": "ola", "voz": True, "janela": True, "quem": "celular-app"})
    janela.ler(3, timeout=0.6)
    app.ler(3, timeout=0.6)
    ag = AgenteFalso()
    retomou = []
    cel = LadoCelular(ag, emissor, transcritor=None, voz_atual=lambda: VozFalsa(), persona_atual=lambda: "friday",
                      avisar=lambda c, m: None, retomar_o_pc=lambda: retomou.append(1))

    print("-- o que é falado no app fica no app --")
    app.enviar({"pedir": "falar", "texto": "liga o remote control"})
    fim = time.monotonic() + 3
    p = None
    while p is None and time.monotonic() < fim:
        p = srv.proximo_pedido()
        time.sleep(0.05)
    checa("o pedido do app chega marcado como do celular", p is not None and p.lado == "cel", p)
    cel.atender(p)
    checa("vai pra NOVA do celular (não a do PC)", ag.pedidos == [("liga o remote control", "celular")], ag.pedidos)
    ag.saidas.put(Saida("atividade", "jarvis: tela_fazer"))
    ag.saidas.put(Saida("fim", "Pronto, liguei o Remote Control."))
    cel.passo()
    time.sleep(0.6)
    evs_app, evs_jan = app.ler(20, timeout=1.0), janela.ler(20, timeout=0.6)
    checa("o app recebe o que ele disse e a resposta", "liga o remote control" in textos(evs_app, "voce_disse")
          and "Pronto, liguei o Remote Control." in textos(evs_app))
    checa("o app recebe a voz da resposta (só ele)", any(e.get("ev") == "voz" for e in evs_app))
    checa("a janela NÃO recebe nada dessa conversa", not textos(evs_jan) and not textos(evs_jan, "voce_disse")
          and not any(e.get("ev") in ("voz", "atividade") for e in evs_jan), [e.get("ev") for e in evs_jan])

    print("-- o que é falado na janela fica na janela --")
    emissor.emitir("voce_disse", texto="faz uma tabela", origem="texto")
    emissor.emitir("jarvis_disse", texto="Tá na tela.", acao=None, perguntando=False)
    emissor.emitir("estado", estado="falando")
    time.sleep(0.4)
    evs_app, evs_jan = app.ler(20, timeout=0.8), janela.ler(20, timeout=0.8)
    checa("a janela recebe a conversa do PC", "Tá na tela." in textos(evs_jan))
    checa("o app NÃO recebe a conversa do PC nem o estado do PC", not textos(evs_app)
          and not any(e.get("ev") == "estado" for e in evs_app), [e.get("ev") for e in evs_app])
    emissor.emitir("cerebro", persona="friday", modelo="auto", esforco="medium")
    time.sleep(0.3)
    checa("(cérebro chegou no app)", any(e.get("ev") == "cerebro" for e in app.ler(5, timeout=0.6)))
    janela.ler(5, timeout=0.3)

    print("-- quem conecta depois vê só o histórico do seu lado --")
    app2 = Conexao(tmp / "s.sock")
    app2.enviar({"pedir": "ola", "voz": True, "janela": True, "historico": 20})
    hist = next((e for e in app2.ler(6, timeout=1.0) if e.get("ev") == "historico"), {})
    t = [f.get("texto") for f in hist.get("falas", [])]
    checa("o app novo vê a conversa do celular e não a do PC", "Pronto, liguei o Remote Control." in t
          and "Tá na tela." not in t, t)
    jan2 = Conexao(tmp / "s.sock")
    jan2.enviar({"pedir": "ola", "historico": 20})
    hist = next((e for e in jan2.ler(6, timeout=1.0) if e.get("ev") == "historico"), {})
    t = [f.get("texto") for f in hist.get("falas", [])]
    checa("a janela nova vê a do PC e não a do celular", "Tá na tela." in t and "Pronto, liguei o Remote Control." not in t, t)

    print("-- pergunta da NOVA do celular: a resposta vem do app --")
    ag.ocupado = True
    ag.saidas.put(Saida("perguntar", "Espero ela terminar ou paro a dela?", opcoes=["Esperar", "Parar a dela"]))
    cel.passo()
    cel.atender(Pedido("falar", "para a dela", cliente=2, voz=True, lado="cel"))
    checa("o que ele responde no app vira a resposta da pergunta", ag.respostas == ["para a dela"], ag.respostas)

    print("-- a tela do PC entre as duas --")
    feitos, pausou = [], []
    velho_fazer, velho_foto, velho_cor = ajudante.fazer, ajudante.foto, ajudante.cor
    ajudante.fazer = lambda acoes, escala, lado="pc": feitos.append(lado) or ["ok"]
    ajudante.foto = lambda: (b"\xff\xd8", 1.5)
    ajudante.cor = lambda c: None
    try:
        lista = ferramentas._ferramentas_da_tela(None, lambda: ["liga o remote control"], "cel",
                                                 pausar_o_pc=lambda: pausou.append(1), pc_ocupado=lambda: False)
        f = {t.name: t for t in lista}
        checa("a do celular tem a escolha esperar/parar", "tela_do_pc" in f)
        ajudante.USO["pc"] = time.monotonic()       # a do PC acabou de usar a tela
        r = asyncio.run(f["tela_fazer"].handler({"acoes": [{"clicar": [10, 10]}]}))
        checa("a do PC está na tela: a do celular NÃO atropela e manda perguntar",
              r.get("is_error") and "AskUserQuestion" in r["content"][0]["text"] and not feitos, r)
        asyncio.run(f["tela_do_pc"].handler({"escolha": "parar"}))
        checa("'parar a dela': pede pra pausar a do PC", pausou == [1])
        r = asyncio.run(f["tela_fazer"].handler({"acoes": [{"clicar": [10, 10]}]}))
        checa("e aí a do celular usa a tela", feitos == ["cel"], (feitos, r))
        ajudante.PAUSA.set()
        feitos.clear()
        asyncio.run(f["tela_fazer"].handler({"acoes": [{"clicar": [10, 10]}]}))
        checa("a pausa da do PC não trava a do celular", feitos == ["cel"])
        ajudante.PAUSA.clear()
        lista_pc = ferramentas._ferramentas_da_tela(None, lambda: ["abre o vs code"], "pc")
        fp = {t.name: t for t in lista_pc}
        checa("a do PC não tem a escolha (só a do celular pergunta)", "tela_do_pc" not in fp)
        feitos.clear()
        r = asyncio.run(fp["tela_fazer"].handler({"acoes": [{"clicar": [1, 1]}]}))
        checa("a do celular está na tela: a do PC espera", r.get("is_error") and not feitos, r)
        ajudante.USO["cel"] = 0.0
        ajudante.USO["pc"] = 0.0
    finally:
        ajudante.fazer, ajudante.foto, ajudante.cor = velho_fazer, velho_foto, velho_cor

    print("-- pausar e continuar a do PC (no laço) --")
    from testar_ciclo_eventos import Gravador, montar
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, _, _, agente_pc, _ = montar(tmp, Gravador())
    agente_pc.no_ajudante = True
    agente_pc.interrompeu = 0
    agente_pc.interromper = lambda: setattr(agente_pc, "interrompeu", agente_pc.interrompeu + 1)
    agente_pc.ocupado = True
    ciclo.lado_cel = cel
    cel.retomar_o_pc = ciclo.retomar_o_pc
    ciclo.pedidos_de_pausa.append(1)
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.passo_cel()
    checa("o 'parar a dela' pausa a do PC no laço", ajudante.PAUSA.is_set() and agente_pc.interrompeu == 1
          and cel.pausou_o_pc)
    agente_pc.ocupado = False
    ag.saidas.put(Saida("fim", "Feito."))
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.passo_cel()
    checa("a do celular terminou: a do PC continua sozinha", not ajudante.PAUSA.is_set()
          and agente_pc.chamadas[-1:] == ["continua"], agente_pc.chamadas)
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.atender_pedido(Pedido("falar", "oi do app", cliente=2, voz=True, lado="cel"))
    checa("no laço, pedido do app vai pra do celular", ag.pedidos[-1] == ("oi do app", "celular"), ag.pedidos)
    ajudante.PAUSA.clear()

    print("-- a cabeça da NOVA do celular --")
    from jarvis import config
    from jarvis.agente import agente as A
    from jarvis.nucleo import memoria_viva
    memoria_viva.gravar_depois = lambda *a, **k: None
    cfg = config.carregar(RAIZ / "config.toml")
    ac = A.Agente(cfg.agente, cfg.persona.nome, persona_cfg=cfg.persona)
    ac.lado, ac.no_ajudante = "cel", False
    mandadas = []
    ac._enviar = lambda m: m
    ac._rodar = lambda m, *a, **k: mandadas.append(m)
    ac.pedir("me mostra a lista", "celular")
    cab = mandadas[-1].splitlines()[0]
    checa("o cabeçalho diz PELO CELULAR (não Modo Voz nem Janela)", "PELO CELULAR" in cab
          and "MODO VOZ" not in cab and "MODO JANELA" not in cab, cab)
    ac._mostrar("Lista", "- a\n- b")
    s = ac.saidas.get_nowait()
    checa("o que é pra ver vai pro app (mostrar), não pro palco do PC", s.tipo == "mostrar", s.tipo)
    srv.encerrar()
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
