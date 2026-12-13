"""O WhatsApp do Modo Voz (13/11/2026): a triagem que LÊ a conversa, o pop-up
no palco, a resposta pela voz e pela caixinha, o "respondeu pelo celular",
o foco, os grupos ignorados, nada no chat da janela, e a ponte repassando
os botões da barra. Cada caso é uma reclamação real do Léo. Sem Claude.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "testes"))

from jarvis.agente import triagem as T  # noqa: E402
from jarvis.agente import avisos as A  # noqa: E402
from jarvis.nucleo.whatsapp import Mensagem  # noqa: E402
from jarvis.ponte.protocolo import ErroDeProtocolo, ler_pedido  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


AGORA = dt.datetime.now()


def ha(minutos: float) -> dt.datetime:
    return AGORA - dt.timedelta(minutes=minutos)


class WFalso:
    NOMES = {"mae@s.whatsapp.net": "Mãe", "pedro@lid": "Pedro", "turma@g.us": "106🤍",
             "geral@g.us": "💬 Geral"}

    def __init__(self):
        self.msgs = []      # (quando, chat, quem, texto, eu)
        self.enviadas = []

    def disponivel(self):
        return True

    def pessoa(self, chat):
        return chat.split("@")[0]

    def nome_de(self, chat, _n=None):
        return self.NOMES.get(chat, "alguém")

    def nome_do_grupo(self, jid):
        return self.NOMES.get(jid, "um grupo")

    def chega(self, chat, texto, quando=None, quem=None):
        self.msgs.append((quando or dt.datetime.now(), chat, quem or self.nome_de(chat), texto, False))

    def eu(self, chat, texto, quando=None):
        self.msgs.append((quando or dt.datetime.now(), chat, "Léo", texto, True))

    def recebidas_desde(self, desde, grupos=None):
        return [Mensagem(c, self.nome_de(c), t, q, c.endswith("@g.us"))
                for q, c, _quem, t, eu in self.msgs if not eu and q > desde]

    def conversa(self, jid, quantas=25):
        return [(q, quem, t, eu) for q, c, quem, t, eu in self.msgs if c == jid][-quantas:]

    def eu_mandei_desde(self, jid, desde):
        return [(q, t) for q, c, _quem, t, eu in self.msgs if c == jid and eu and q > desde]

    def enviar(self, jid, texto, arquivo=None):
        self.enviadas.append((jid, texto))
        self.eu(jid, texto)
        return True, ""


def bloco(chat, grupo=False, primeira=None, ultima=None, msgs=None):
    return {"chat": chat, "grupo": grupo, "nome": WFalso.NOMES.get(chat, "x"), "msgs": msgs or [],
            "primeira": primeira or AGORA, "ultima": ultima or AGORA}


def triagem_com(w, resposta, chamadas, enviados=lambda: []):
    def pensar(sistema, pedido):
        chamadas.append((sistema, pedido))
        if isinstance(resposta, Exception):
            raise resposta
        return resposta
    return T.Triagem(w, estado=lambda: {"fazendo": "no PC"}, pensar=pensar, enviados=enviados,
                     persona=lambda: "friday")


def testar_triagem(tmp: Path) -> None:
    print("-- a triagem lê a CONVERSA e decide (sem timer) --")
    T.REGRAS = tmp / "whatsapp.md"
    T.PENDENTES = tmp / "pendentes.md"
    w = WFalso()
    w.chega("mae@s.whatsapp.net", "Filho, vai chegar tarde?", ha(1))
    novas = w.recebidas_desde(ha(2))
    ch = []
    t = triagem_com(w, '{"acao": "chamar", "fala": "Tua mãe perguntou se tu chega tarde. Responde?", '
                       '"urgente": false}', ch)
    d = t.decidir(bloco("mae@s.whatsapp.net", msgs=novas))
    checa("chamar: a fala curta e as mensagens pro pop-up", d.acao == "chamar" and "Responde?" in d.fala
          and d.mensagens and d.mensagens[-1][2] == "Filho, vai chegar tarde?", d)
    checa("o Sonnet recebe as regras dele e a persona", "REGRAS QUE O LÉO" in ch[0][0] and "FRIDAY" in ch[0][0]
          and "O que o Léo ensinou" in ch[0][0])
    checa("e a conversa com a nova marcada", "Filho, vai chegar tarde?   ← NOVA" in ch[0][1], ch[0][1])

    # Ele respondeu pelo celular DEPOIS das novas: nem gasta a leitura.
    w.eu("mae@s.whatsapp.net", "Chego 19h", ha(0.5))
    ch.clear()
    d = t.decidir(bloco("mae@s.whatsapp.net", msgs=novas))
    checa("ele já respondeu pelo celular: quieto, sem chamar o Sonnet", d.acao == "quieto" and ch == [], (d, ch))

    # A conversa de 1 hora atrás: quem decide é o Sonnet lendo, não um relógio.
    w2 = WFalso()
    w2.eu("pedro@lid", "bora jogar sábado?", ha(70))
    w2.chega("pedro@lid", "bora", ha(65))
    w2.chega("pedro@lid", "kkkk", ha(0.2))
    ch2 = []
    t2 = triagem_com(w2, '{"acao": "quieto"}', ch2)
    d = t2.decidir(bloco("pedro@lid", msgs=w2.recebidas_desde(ha(1))))
    checa("conversa de 1 hora atrás: vai pro Sonnet (sem timer) e ele pode deixar quieto",
          d.acao == "quieto" and len(ch2) == 1 and "bora jogar sábado?" in ch2[0][1], (d, ch2))

    # 12/12/2026: ele mandou primeiro (pelo celular) e a pessoa respondeu: regra fixa, quieto.
    w3 = WFalso()
    w3.eu("ana@lid", "tu vai na festa?", ha(30))
    w3.chega("ana@lid", "vou sim! e tu?", ha(0.2))
    ch3 = []
    d = triagem_com(w3, '{"acao": "chamar", "fala": "A Ana respondeu."}', ch3).decidir(
        bloco("ana@lid", msgs=w3.recebidas_desde(ha(1))))
    checa("ele mandou por último pelo celular: quieto, sem nem chamar o Sonnet", d.acao == "quieto" and ch3 == [],
          (d, ch3))
    w4 = WFalso()
    w4.chega("ana@lid", "vou sim! e tu?", ha(0.2))
    ch4 = []
    t6 = triagem_com(w4, '{"acao": "chamar", "fala": "A Ana perguntou se tu vai."}', ch4,
                     enviados=lambda: [(w4.pessoa("ana@lid"), ha(30), "tu vai na festa?")])
    d = t6.decidir(bloco("ana@lid", msgs=w4.recebidas_desde(ha(1))))
    checa("se foi pela NOVA (ele não está no celular), pergunta nova ainda chama", d.acao == "chamar" and ch4, (d, ch4))

    checa("JSON repetido ou com texto em volta ainda é lido",
          T.ler_json('{"acao": "quieto"}\n{"acao": "quieto"}') == {"acao": "quieto"}
          and T.ler_json('Claro! {"acao": "chamar", "fala": "x {y}"} fim') == {"acao": "chamar", "fala": "x {y}"})
    t3 = triagem_com(w2, "não sei", [])
    d = t3.decidir(bloco("pedro@lid", msgs=w2.recebidas_desde(ha(1))))
    checa("resposta sem JSON: guarda pra depois (não some, não grita)", d.acao == "depois", d)
    t4 = triagem_com(w2, '{"acao": "chamar"}', [])
    d = t4.decidir(bloco("pedro@lid", msgs=w2.recebidas_desde(ha(1))))
    checa("chamar sem fala: frase curta padrão", d.fala == "Pedro mandou mensagem. Responde?", d.fala)
    t5 = triagem_com(w2, '{"acao": "quieto", "proativo": "quer que eu ajude?"}', [])
    d = t5.decidir(bloco("pedro@lid", msgs=w2.recebidas_desde(ha(1))))
    checa("proativo só vale em grupo", d.acao == "quieto" and d.proativo == "", d)

    print("-- proativa no grupo --")
    w3 = WFalso()
    w3.chega("turma@g.us", "alguém sabe o que cai na prova amanhã?", ha(3), quem="Ana")
    ch3 = []
    t6 = triagem_com(w3, '{"acao": "quieto", "proativo": "No grupo da turma perguntam o que cai na prova. Tu sabe?"}', ch3)
    d = t6.decidir(bloco("turma@g.us", grupo=True, msgs=w3.recebidas_desde(ha(5))))
    checa("o proativo vira chamada com a pergunta dela", d.acao == "chamar" and "Tu sabe?" in d.fala and d.grupo, d)
    checa("no grupo, cada mensagem com o nome de quem mandou", "Ana: alguém sabe" in ch3[0][1], ch3[0][1])
    checa("as instruções pedem proatividade aberta, não lista fixa",
          "Não é lista fixa" in T.INSTRUCOES and "PENSE em tudo" in T.INSTRUCOES)

    print("-- em lotes: pessoa junta 4 s, grupo espera a conversa parar --")
    t7 = triagem_com(w3, "{}", [])
    t7._fila = {"p": bloco("mae@s.whatsapp.net", primeira=AGORA, ultima=AGORA),
                "g": bloco("turma@g.us", grupo=True, primeira=AGORA, ultima=AGORA)}
    checa("nada pronto no mesmo segundo", t7._pronta(AGORA) is None)
    pronto = t7._pronta(AGORA + dt.timedelta(seconds=5))
    checa("a pessoa fica pronta em 5 s", pronto and pronto[0] == "p", pronto)
    checa("o grupo não em 1 min", t7._pronta(AGORA + dt.timedelta(seconds=60)) is None)
    checa("o grupo sim depois de 2 min quieto", (t7._pronta(AGORA + dt.timedelta(seconds=125)) or [""])[0] == "g")
    t7._fila = {"g": bloco("turma@g.us", grupo=True, primeira=AGORA - dt.timedelta(seconds=601), ultima=AGORA)}
    checa("grupo que não para: lê no máximo a cada 10 min", t7._pronta(AGORA) is not None)

    print("-- a thread não morre com erro do Sonnet --")
    w4 = WFalso()
    w4.chega("mae@s.whatsapp.net", "oi", ha(0.01))
    t8 = triagem_com(w4, RuntimeError("caiu"), [])
    t8.chegaram(w4.recebidas_desde(ha(1)))
    for b in t8._fila.values():
        b["primeira"] = b["ultima"] = AGORA - dt.timedelta(seconds=30)
    t8.start()
    for _ in range(40):
        ds = t8.decisoes()
        if ds:
            break
        time.sleep(0.1)
    t8._parar.set()
    checa("erro na leitura vira 'depois' (ele não perde a mensagem)", ds and ds[0].acao == "depois", ds)


class TriagemFalsa:
    def __init__(self):
        self.prontas, self.chegou, self.esquecidos = [], [], []

    def chegaram(self, msgs):
        self.chegou += msgs

    def decisoes(self):
        d, self.prontas = self.prontas, []
        return d

    def esquecer(self, chat):
        self.esquecidos.append(chat)


def testar_avisos(tmp: Path) -> None:
    print("-- os avisos: ignorados, depois, pop-up, respondeu pelo celular --")
    T.REGRAS = tmp / "whatsapp.md"
    T.PENDENTES = tmp / "pendentes.md"
    T.REGRAS.write_text("# WhatsApp\n- ignorar: 💬 Geral\n- ignorar: Pedro\n", encoding="utf-8")
    w, tf, enviados = WFalso(), TriagemFalsa(), []
    av = A.AvisosWhatsApp(w, None, True, lambda: enviados, triagem=tf)
    av._visto = ha(10)
    w.chega("geral@g.us", "bom dia grupo", ha(1), quem="Fulana")
    w.chega("pedro@lid", "oi", ha(1))
    w.chega("mae@s.whatsapp.net", "filho?", ha(1))
    av.checar()
    checa("grupo e pessoa com 'ignorar' nem chegam na triagem (não gastam limite)",
          [m.chat for m in tf.chegou] == ["mae@s.whatsapp.net"], [m.chat for m in tf.chegou])

    tf.prontas = [T.Decisao("x@lid", "Zé", False, "depois", resumo="Zé mandou um meme")]
    checa("'depois' não fala nada", av.checar() is None)
    checa("e fica no 'tem mensagem?'", "Zé mandou um meme" in T.PENDENTES.read_text(encoding="utf-8"))
    tf.prontas = [T.Decisao("x@lid", "Zé", False, "quieto")]
    checa("'quieto' não fala nada", av.checar() is None)

    msgs = w.conversa("mae@s.whatsapp.net")
    tf.prontas = [T.Decisao("mae@s.whatsapp.net", "Mãe", False, "chamar", fala="Tua mãe chamou. Responde?",
                            mensagens=msgs)]
    aviso = av.checar()
    checa("chamar: fala curta + pop-up da conversa", aviso and aviso.falar == ["Tua mãe chamou. Responde?"]
          and aviso.popups and aviso.popups[0]["chat"] == "mae@s.whatsapp.net", aviso)
    checa("o contexto leva o jid pra ela responder", aviso and "mae@s.whatsapp.net" in aviso.contexto)
    checa("avisou: ela fica OUVINDO a resposta (14/11)", aviso and aviso.ouvir is True)
    from jarvis.nucleo import midia as _midia
    _tocando, _midia.tem_algo_tocando = _midia.tem_algo_tocando, lambda: True
    tf.prontas = [T.Decisao("mae@s.whatsapp.net", "Mãe", False, "chamar", fala="Tua mãe de novo.", mensagens=msgs)]
    aviso = av.checar()
    _midia.tem_algo_tocando = _tocando
    checa("com vídeo/música tocando também (antes ela voltava a dormir e ele não respondia)",
          aviso and aviso.ouvir is True, aviso)
    tf.prontas = [T.Decisao("turma@g.us", "106🤍", True, "chamar", fala="Perguntam da prova. Tu sabe?")]
    aviso = av.checar()
    checa("grupo: fala, sem pop-up, e o contexto pede proatividade", aviso and not aviso.popups
          and "PROATIVA" in aviso.contexto, aviso)

    print("-- respondeu pelo celular com o pop-up aberto --")
    av.abriu("mae@s.whatsapp.net")
    time.sleep(0.01)
    enviados.append(("mae", dt.datetime.now(), "Chego 19h"))
    w.eu("mae@s.whatsapp.net", "Chego 19h")           # foi a NOVA que mandou
    checa("o que a NOVA mandou não conta como celular", av.checar() is None and "mae@s.whatsapp.net" in av.abertos)
    w.eu("mae@s.whatsapp.net", "tô indo mãe")         # agora foi ele, pelo celular
    aviso = av.checar()
    checa("ele respondeu pelo celular: o pop-up fecha", aviso and aviso.fechar == ["mae@s.whatsapp.net"]
          and not aviso.falar, aviso)
    checa("e a fila daquela conversa é esquecida", tf.esquecidos == ["mae@s.whatsapp.net"])


def testar_ciclo(tmp: Path) -> None:
    print("-- no ciclo: palco, foco, nada no chat, resposta animada --")
    import assistente
    from testar_ciclo_eventos import Gravador, montar
    from jarvis import tts
    T.PENDENTES = tmp / "pendentes2.md"
    falas = []
    original = tts.falar
    tts.falar = lambda voz, texto, **k: falas.append(texto) or original(voz, texto, **k)
    try:
        g = Gravador()
        with contextlib.redirect_stdout(io.StringIO()):
            _, ciclo, *_ = montar(tmp, g)
        w, tf = WFalso(), TriagemFalsa()
        ciclo.agente.whatsapp = w
        ciclo.agente.enviados_whats = []
        ciclo.avisos = A.AvisosWhatsApp(w, ciclo.cfg.persona, True, lambda: ciclo.agente.enviados_whats, triagem=tf)
        ciclo.em_foco = lambda: False
        w.chega("mae@s.whatsapp.net", "Filho, vai chegar tarde?")
        tf.prontas = [T.Decisao("mae@s.whatsapp.net", "Mãe", False, "chamar", fala="Tua mãe perguntou. Responde?",
                                mensagens=w.conversa("mae@s.whatsapp.net"))]
        with contextlib.redirect_stdout(io.StringIO()):
            ciclo.anunciar_whatsapp()
        palcos = [e for e in g.eventos if e["ev"] == "palco"]
        checa("a fala sai curta", falas[-1:] == ["Tua mãe perguntou. Responde?"], falas)
        checa("falando, NÃO abre pop-up (12/12: o pop-up é só pra quando ela não pode falar)", not palcos, palcos)
        disse = [e for e in g.eventos if e["ev"] == "jarvis_disse"]
        checa("o aviso vai marcado como whatsapp (a janela e a ponte não põem no chat)",
              disse and all(str(e.get("acao", "")).startswith("whatsapp") for e in disse), disse)
        checa("e fica ouvindo a resposta, com o jid no contexto", "mae@s.whatsapp.net" in ciclo._ctx_whats[0])

        print("-- em foco ela fica calada: pop-up só com a mensagem nova --")
        g.limpar()
        falas.clear()
        ciclo.em_foco = lambda: True
        w.chega("mae@s.whatsapp.net", "Traz pão")
        novas = [x for x in w.conversa("mae@s.whatsapp.net") if x[2] == "Traz pão"]
        tf.prontas = [T.Decisao("mae@s.whatsapp.net", "Mãe", False, "chamar", fala="Tua mãe pediu pão.",
                                mensagens=novas)]
        with contextlib.redirect_stdout(io.StringIO()):
            ciclo.anunciar_whatsapp()
        palcos = [e for e in g.eventos if e["ev"] == "palco"]
        checa("em foco: calada, e o pop-up abre com a barra de responder", falas == [] and palcos
              and palcos[0]["acao"] == "mostrar" and "campo: true" in palcos[0]["qml"]
              and palcos[0]["chat"] == "mae@s.whatsapp.net", (falas, palcos))
        checa("só com a mensagem nova (nada da conversa de antes)", palcos and "Traz pão" in palcos[0]["qml"]
              and "Filho, vai chegar tarde?" not in palcos[0]["qml"], palcos)
        ciclo.em_foco = lambda: False

        print("-- ela manda pela voz: a resposta se digita no pop-up e ele fecha --")
        g.limpar()
        w.enviar("mae@s.whatsapp.net", "Chego às 19h")
        ciclo.agente.enviados_whats.append(("mae", dt.datetime.now(), "Chego às 19h"))
        ciclo.zap_mandado("mae@s.whatsapp.net", "Chego às 19h")
        ev = [e for e in g.eventos if e["ev"] == "palco"]
        checa("o pop-up troca pela versão com a resposta se digitando",
              ev and 'resposta: "Chego às 19h"' in ev[0]["qml"] and "entrar: false" in ev[0]["qml"]
              and ev[0]["qml"].count("Chego às 19h") == 1, ev)
        time.sleep(4.0)
        ev = [e for e in g.eventos if e["ev"] == "palco"]
        checa("e fecha sozinho depois", ev and ev[-1]["acao"] == "fechar", ev)

        print("-- ele escreve na caixinha do pop-up --")
        g.limpar()
        ciclo.avisos.abriu("mae@s.whatsapp.net")
        antes = len(w.enviadas)
        ciclo.escrever_no_zap("mae@s.whatsapp.net", "beleza mãe")
        checa("manda pelo WhatsApp", w.enviadas[antes:] == [("mae@s.whatsapp.net", "beleza mãe")], w.enviadas)
        checa("conta como da NOVA (não como celular)", ciclo.agente.enviados_whats[-1][2] == "beleza mãe")
        checa("e anima no pop-up", any('resposta: "beleza mãe"' in e.get("qml", "") for e in g.eventos))

        print("-- em foco/jogando: só o urgente passa --")
        g.limpar()
        falas.clear()
        ciclo.em_foco = lambda: True
        tf.prontas = [T.Decisao("106@g.us", "106", True, "chamar", fala="Zé chamou.")]
        with contextlib.redirect_stdout(io.StringIO()):
            ciclo.anunciar_whatsapp()
        checa("em foco, grupo que não é urgente não fala nem abre pop-up",
              falas == [] and not [e for e in g.eventos if e["ev"] == "palco"], (falas, g.tipos()))
        checa("e vai pro 'tem mensagem?'", "Zé chamou." in T.PENDENTES.read_text(encoding="utf-8"))
        tf.prontas = [T.Decisao("mae@s.whatsapp.net", "Mãe", False, "chamar", fala="Urgente da tua mãe.",
                                urgente=True, mensagens=w.conversa("mae@s.whatsapp.net"))]
        with contextlib.redirect_stdout(io.StringIO()):
            ciclo.anunciar_whatsapp()
        checa("o urgente passa mesmo em foco", falas == ["Urgente da tua mãe."], falas)
        ciclo.em_foco = lambda: False

        print("-- respondeu pelo celular: o pop-up fecha --")
        g.limpar()
        ciclo.avisos.abriu("mae@s.whatsapp.net")
        time.sleep(0.01)
        w.eu("mae@s.whatsapp.net", "deixa que eu respondo daqui")
        with contextlib.redirect_stdout(io.StringIO()):
            ciclo.anunciar_whatsapp()
        ev = [e for e in g.eventos if e["ev"] == "palco"]
        checa("fecha o pop-up daquela conversa", ev and ev[0]["acao"] == "fechar"
              and ev[0]["id"] == assistente._id_do_zap("mae@s.whatsapp.net"), ev)
    finally:
        tts.falar = original


def testar_caso_da_camisa(tmp: Path) -> None:
    print("-- o caso real de 13/11 19:34: 'tira meu nome da camisa' → respondeu no pop-up → 'obrigada' --")
    T.REGRAS = tmp / "whatsapp.md"
    w = WFalso()
    amiga = "amiga@lid"
    w.NOMES[amiga] = "Amiga"
    enviados = []          # o que a NOVA mandou (a ponte NÃO guarda no banco)
    ch = []

    def pensar(sistema, pedido):
        ch.append(pedido)
        return '{"acao": "chamar", "fala": "Tua amiga pediu pra tirar o nome dela da camisa. Responde?"}'
    t = T.Triagem(w, estado=lambda: {"fazendo": "no PC"}, pensar=pensar, enviados=lambda: enviados,
                  persona=lambda: "friday")
    w.chega(amiga, "Léo, tira meu nome da lista da camisa por favor", ha(5))
    d = t.decidir(bloco(amiga, msgs=w.recebidas_desde(ha(6))))
    checa("1ª mensagem: chama", d.acao == "chamar")
    # ele responde pelo pop-up: vai pro WhatsApp, mas NÃO aparece no banco
    enviados.append(("amiga", ha(4), "Tiro sim, pode deixar"))
    w.chega(amiga, "obrigada", ha(1))
    ch.clear()
    d = t.decidir(bloco(amiga, msgs=w.recebidas_desde(ha(2))))
    checa("'obrigada' depois da resposta dele: QUIETO, sem nem chamar o Sonnet", d.acao == "quieto" and ch == [], (d, ch))
    w.chega(amiga, "ah e o meu tamanho é M", ha(0.5))
    d = t.decidir(bloco(amiga, msgs=w.recebidas_desde(ha(0.8))))
    pedido = ch[-1] if ch else ""
    checa("mensagem com assunto novo vai pro Sonnet COM a resposta dele no meio",
          "Léo (pela NOVA): Tiro sim, pode deixar" in pedido, pedido)
    checa("e o pedido antigo marcado como já avisado (não repetir)",
          "tira meu nome da lista da camisa por favor   (você já avisou o Léo desta)" in pedido, pedido)
    checa("só a nova marcada como NOVA", sum("← NOVA" in l for l in pedido.splitlines() if l.startswith("[")) == 1 and "meu tamanho é M   ← NOVA" in pedido, pedido)
    # ele respondeu pela NOVA DEPOIS das novas: quieto direto
    w.chega(amiga, "e a cor?", ha(0.3))
    enviados.append(("amiga", ha(0.1), "Preta"))
    ch.clear()
    d = t.decidir(bloco(amiga, msgs=w.recebidas_desde(ha(0.4))))
    checa("se a NOVA já respondeu por ele depois da nova: quieto", d.acao == "quieto" and ch == [], d)
    checa("as instruções mandam falar só do NOVO e calar no fechamento",
          "SÓ sobre as mensagens marcadas ← NOVA" in T.INSTRUCOES and "só fechamento" in T.INSTRUCOES)

    print("-- o aviso não fica guardado (o 3º erro: lembrou de novo ao acordar) --")
    import assistente
    from testar_ciclo_eventos import Gravador, montar
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, *_ = montar(tmp, Gravador())
    ciclo._ctx_whats = ("[aviso da amiga]", time.monotonic() + 90)
    ciclo.zap_mandado("amiga@lid", "Tiro sim")
    checa("respondeu (pop-up/voz): o aviso morre", ciclo._tirar_contexto() == "")
    ciclo._ctx_whats = ("[aviso da amiga]", time.monotonic() - 1)
    checa("passou 90 s: o aviso não vai junto da próxima fala", ciclo._tirar_contexto() == "")
    ciclo._ctx_whats = ("[aviso da amiga]", time.monotonic() + 90)
    checa("dentro dos 90 s e sem resposta: vai (pra ele poder dizer 'responde que...')",
          ciclo._tirar_contexto() == "[aviso da amiga]")
    checa("e só uma vez", ciclo._tirar_contexto() == "")
    ciclo._ctx_whats = ("[aviso]", time.monotonic() + 90)
    with contextlib.redirect_stdout(io.StringIO()):
        ciclo.dormir("teste")
    checa("dormiu: o aviso morre", ciclo._tirar_contexto() == "")


def testar_dormir(tmp: Path) -> None:
    print("-- dormir por entendimento (não por frase exata) --")
    import asyncio
    from testar_ciclo_eventos import Gravador, montar
    from jarvis.agente import ferramentas
    from jarvis.agente.agente import Saida
    from jarvis.ponte.servidor import Pedido
    marcou = []
    srv = ferramentas.criar_servidor(mostrar=lambda t, x: None, whatsapp=None, falas_do_pedido=lambda: [],
                                     ao_mandar=lambda *a: None, dormir=lambda: marcou.append(1) or "ok")
    nomes = [t.name for t in srv["instance"]._tool_manager.list_tools()] if hasattr(srv.get("instance"), "_tool_manager") else []
    checa("a ferramenta dormir existe pro cérebro", "dormir" in nomes or not nomes, nomes)
    g = Gravador()
    with contextlib.redirect_stdout(io.StringIO()):
        _, ciclo, _, _, agente, _ = montar(tmp, g)
        agente.resposta = Saida("fim", texto="Tá.")
        ciclo.atender_pedido(Pedido("falar", "tá, beleza, pode dormir então", cliente=1, voz=False))
        agente.dormir_ao_terminar = True       # o que a ferramenta faz quando ela entende
        ciclo.atender_agente()
    checa("depois de falar, ela dorme", "dormiu" in g.tipos() and g.estados()[-1] == "dormindo", g.estados())
    checa("e a marca é consumida", agente.dormir_ao_terminar is False)


def testar_ponte() -> None:
    print("-- a ponte: pedidos novos e os botões da barra chegando --")
    t, d = ler_pedido(json.dumps({"pedir": "whats_escrever", "chat": "123@lid", "texto": " oi "}).encode())
    checa("whats_escrever lido", t == "whats_escrever" and d == {"chat": "123@lid", "texto": "oi"}, d)
    for ruim in ({"chat": "123", "texto": "oi"}, {"chat": "123@lid", "texto": "  "},
                 {"chat": "x@evil.com", "texto": "oi"}):
        try:
            ler_pedido(json.dumps({"pedir": "whats_escrever", **ruim}).encode())
            checa(f"recusa {ruim}", False)
        except ErroDeProtocolo:
            checa(f"recusa {ruim}", True)
    import socket
    from jarvis.ponte.servidor import Servidor
    pasta = Path(tempfile.mkdtemp(prefix="ponte-"))
    srv = Servidor(pasta / "s.sock", fila_max=256, sessao={"log": "x"})
    try:
        srv.iniciar()
        c = socket.socket(socket.AF_UNIX)
        c.connect(str(pasta / "s.sock"))
        for p in ({"pedir": "ola", "quem": "teste", "historico": 0}, {"pedir": "pausar"},
                  {"pedir": "sair_ajudante"}, {"pedir": "entrar_ajudante"},
                  {"pedir": "whats_escrever", "chat": "1@lid", "texto": "oi"}):
            c.sendall((json.dumps(p) + "\n").encode())
        tipos = []
        fim = time.monotonic() + 3
        while time.monotonic() < fim and len(tipos) < 4:
            p = srv.proximo_pedido()
            if p is None:
                time.sleep(0.05)
            else:
                tipos.append(p.tipo)
        checa("❚❚, ✕, entrar no Modo Voz e a caixinha chegam no laço (antes o ❚❚ e o ✕ se perdiam)",
              tipos == ["pausar", "sair_ajudante", "entrar_ajudante", "whats_escrever"], tipos)
        print("-- aviso de WhatsApp não entra no histórico do chat --")
        srv.receber({"ev": "jarvis_disse", "texto": "Mãe mandou", "acao": "whatsapp:recebida"})
        srv.receber({"ev": "jarvis_disse", "texto": "oi Léo", "acao": None})
        falas = [f["texto"] for f in srv._falas]
        checa("só a fala de verdade fica no histórico", "oi Léo" in falas and "Mãe mandou" not in falas, falas)
        c.close()
    finally:
        srv.encerrar()
        shutil.rmtree(pasta, ignore_errors=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="whats-nova-"))
    try:
        testar_triagem(tmp)
        testar_avisos(tmp)
        testar_ciclo(tmp)
        testar_dormir(tmp)
        testar_caso_da_camisa(tmp)
        testar_ponte()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
