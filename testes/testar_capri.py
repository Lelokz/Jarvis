"""A Capri, 3ª persona SÓ do Léo (14/12/2026): chamada pelo nome, com a voz dele; outra voz
não troca; no WhatsApp só no privado dele; pros outros quem assina é a Friday. Tudo falso:
nada de WhatsApp, voz ou Claude de verdade.

    ./contido.sh .venv/bin/python testes/testar_capri.py
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import assistente  # noqa: E402
from jarvis import config, memorias, personas  # noqa: E402
from jarvis.agente import agente as A  # noqa: E402
from jarvis.grupo import familia  # noqa: E402
from jarvis.nucleo import memoria_viva  # noqa: E402
from jarvis.quem_fala import Voz  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


LEO = Voz("leo", 0.8, 3.0)
OUTRA = Voz("outra", 0.2, 3.0)


def main() -> int:
    print("-- chamar pelo nome --")
    for frase in ("Capri, abre o jogo", "oi Capri", "Cápri, tudo bem?", "E aí, Capri!", "chama a Capri",
                  "quero falar com a Capri", "cadê a Capri?", "tudo certo, né, Capri?", "Caprí"):
        checa(f"chama: {frase!r}", personas.chamou_capri(frase))
    for frase in ("a Capri é muito legal", "eu vi o anime da Capri ontem", "abre o capricho",
                  "meu signo é capricórnio", "hey Jarvis, abre o Spotify", ""):
        checa(f"não chama: {frase!r}", not personas.chamou_capri(frase))

    print("-- o jeito e as regras dela no cérebro --")
    checa("o arquivo de personalidade existe", (RAIZ / "jarvis/personas/persona_capri.md").is_file())
    checa("a personalidade entra nas instruções", "Persona: capri" in personas.para_instrucoes())
    checa("'capri' não é um modo (é base)", "capri" not in personas.modos())
    regras = (RAIZ / "jarvis/agente/persona.md").read_text()
    checa("as regras: só do Léo, acesso total, memória dela", "### CAPRI" in regras and "Só do {usuario}" in regras
          and "Acesso total" in regras and "{memorias}/capri.md" in regras)
    cfg = config.carregar(RAIZ / "config.toml")
    checa("as frases de função dela no config", cfg.persona_capri is not None and cfg.persona_capri.nome == "Capri")

    print("-- o cabeçalho do pedido --")
    memoria_viva.gravar_depois = lambda *a, **k: None
    ag = A.Agente(cfg.agente, cfg.persona.nome, persona_cfg=cfg.persona)
    mandadas = []
    ag._enviar = lambda m: m
    ag._rodar = lambda m, *a, **k: mandadas.append(m)
    ag.persona = "capri"
    ag.pedir("abre o jogo", "voz", voz=LEO)
    cab = mandadas[-1].splitlines()[0]
    checa("com a voz dele: CAPRI", ", CAPRI" in cab and "FRIDAY" not in cab, cab)
    ag.ocupado = False
    ag.pedir("abre o jogo", "voz", voz=OUTRA)
    cab = mandadas[-1].splitlines()[0]
    checa("com OUTRA voz: quem responde é a FRIDAY", "FRIDAY" in cab and ", CAPRI" not in cab, cab)
    ag.ocupado = False
    ag.pedir("abre o jogo", "digitado", voz=None)
    checa("digitado (é ele): CAPRI", ", CAPRI" in mandadas[-1].splitlines()[0])
    checa("o cursor dela tem estilo próprio (rosa, contorno verde, glitch)", ag._cor_do_cursor() == "capri")

    print("-- a voz do PC: trocar pelo nome --")
    from jarvis.nucleo import tela
    tela.bloqueada = lambda: False   # o teste não pode depender da tela de verdade estar bloqueada
    c = assistente.Ciclo.__new__(assistente.Ciclo)
    trocas = []
    c.trocar_persona = lambda nome: trocas.append(nome)
    c._mudar_estado = lambda e: None
    c.emissor = types.SimpleNamespace(emitir=lambda *a, **k: None)
    c.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
    respondeu = []
    c.agente = types.SimpleNamespace(code=None, responder=lambda *a: respondeu.append(a))
    def fala(texto, voz):   # com uma pergunta pendente o _responder para no passo 1 (nada de Claude)
        c._pergunta = (types.SimpleNamespace(texto="?"), None)
        c._responder(texto, origem="voz", voz=voz)
    fala("Capri, abre o jogo", LEO)
    checa("a voz dele chamou: vira a Capri", trocas == ["capri"], trocas)
    fala("Capri, abre o jogo", OUTRA)
    checa("OUTRA voz chamando a Capri: não troca", trocas == ["capri"], trocas)
    fala("Capri", Voz("curta", 0.0, 0.5))
    checa("fala curta demais (sem dar pra reconhecer): troca", trocas == ["capri", "capri"], trocas)
    fala("a Capri é legal", LEO)
    checa("falar DELA não troca", len(trocas) == 2, trocas)

    c2 = assistente.Ciclo.__new__(assistente.Ciclo)
    c2.cfg = cfg
    c2.persona = "jarvis"
    c2._vozes = {"jarvis": "VOZ-JARVIS", "friday": "VOZ-FRIDAY", "capri": "VOZ-FRIDAY"}
    c2.agente = types.SimpleNamespace(persona="jarvis")
    c2.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
    c2.emitir_cerebro = lambda: None
    assistente.Ciclo.trocar_persona(c2, "capri")
    checa("trocou: persona, agente e a voz da Friday", c2.persona == "capri" and c2.agente.persona == "capri"
          and c2.voz == "VOZ-FRIDAY")
    checa("as frases de função são as dela", assistente.Ciclo.persona_cfg.fget(c2).nome == "Capri")

    print("-- olhos dela (comenta a tela sozinha) e o corpo indo até o clique --")
    c3 = assistente.Ciclo.__new__(assistente.Ciclo)
    c3.persona, c3.estado, c3.jogo, c3.gravando = "capri", assistente.Estado.DORMINDO, None, False
    c3._pergunta = c3._locutor = c3._corpo = None
    c3.em_foco = lambda: False
    c3.agente = types.SimpleNamespace(no_ajudante=True, ocupado=False, nota_ajudante="")
    c3.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
    falou, emitidos = [], []
    c3._falar = lambda texto, **k: falou.append((texto, k.get("acao")))
    c3._mudar_estado = lambda e: None
    c3.emissor = types.SimpleNamespace(emitir=lambda tipo, **k: emitidos.append((tipo, k)))
    from jarvis.nucleo import tela
    bloq = tela.bloqueada
    tela.bloqueada = lambda: False
    try:
        checa("Capri, Modo Voz, dormindo: pode olhar", assistente.Ciclo.capri_pode_olhar(c3, True))
        for nome, mexe, pode in (("jogando", ("jogo", "Hades"), True), ("gravando", ("gravando", True), True),
                                 ("Friday", ("persona", "friday"), False),
                                 ("conversando", ("estado", assistente.Estado.ACORDADO), False)):
            antes_v = getattr(c3, mexe[0])
            setattr(c3, mexe[0], mexe[1])
            checa(f"{nome}: {'olha (ele confia nela)' if pode else 'não olha'}",
                  assistente.Ciclo.capri_pode_olhar(c3) is pode)
            setattr(c3, mexe[0], antes_v)
        c3.em_foco = lambda: True
        checa("modo foco: olha também", assistente.Ciclo.capri_pode_olhar(c3, True))
        c3.em_foco = lambda: False
        c3.agente.no_ajudante = False
        checa("Modo Janela: não olha", not assistente.Ciclo.capri_pode_olhar(c3))
        c3.agente.no_ajudante = True
        checa("comentou: falou e avisou o cérebro", assistente.Ciclo.comentar_capri(c3, "Léo, que bagunça")
              and falou[-1] == ("Léo, que bagunça", "capri:olhou") and "que bagunça" in c3.agente.nota_ajudante)
        c3.estado = assistente.Estado.ACORDADO
        checa("conversa começou: descarta o comentário", not assistente.Ciclo.comentar_capri(c3, "x") and len(falou) == 1)
        c3.estado = assistente.Estado.DORMINDO
    finally:
        tela.bloqueada = bloq
    import time as _t
    dorme = _t.sleep
    _t.sleep = lambda s: None
    try:
        assistente.Ciclo._capri_mira(c3, 300, 400, "clicar")
        checa("clicar: o corpo dela vai até lá (capri_mira)", emitidos[-1] == ("capri_mira", {"x": 300, "y": 400, "acao": "clicar"}))
        c3.persona = "jarvis"
        assistente.Ciclo._capri_mira(c3, 1, 2, "clicar")
        checa("Jarvis: sem capri_mira", len(emitidos) == 1)
    finally:
        _t.sleep = dorme
    from jarvis import ajudante as _aj
    checa("o gancho do ajudante está no ciclo", "_aj.AO_MIRAR = self._capri_mira" in (RAIZ / "assistente.py").read_text())

    print("-- 15/12: dormiu (qualquer motivo, até silêncio) = ela SAI da tela (não fica comentando sozinha) --")
    trocas = []
    for motivo, sai in (("você pediu", True), ("fechou a barra", True), ("botão parar", True),
                        ("8 s sem fala", True)):
        c4 = assistente.Ciclo.__new__(assistente.Ciclo)
        c4.persona = "capri"
        c4.trocar_persona = lambda nome, c=c4: (trocas.append(nome), setattr(c, "persona", nome))
        c4._contabilizar = lambda: None
        c4.ww = c4.vad = types.SimpleNamespace(reiniciar=lambda: None)
        c4._mudar_estado = lambda e: None
        c4.emissor = types.SimpleNamespace(emitir=lambda *a, **k: None)
        c4.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
        c4._anotar = lambda: None
        assistente.Ciclo.dormir(c4, motivo)
        checa(f"dormiu ({motivo}): {'sai da tela' if sai else 'continua (só silêncio)'}",
              (c4.persona == "jarvis") is sai, c4.persona)
        checa(f"  e os olhos {'param' if sai else 'seguem'}",
              (c4.persona == "capri") is not sai)

    print("-- 'Hey Capri' (modelo próprio): acorda a Capri; outra voz vira Friday --")
    c5 = assistente.Ciclo.__new__(assistente.Ciclo)
    c5.cfg = types.SimpleNamespace(friday=types.SimpleNamespace(ligada=True, modelo_wake="hey_friday_comunidade"),
                                   capri=types.SimpleNamespace(ligada=True, modelo_wake="hey_capri"))
    escolhas = []
    c5.trocar_persona = lambda nome: (escolhas.append(nome), setattr(c5, "persona", nome))
    for rotulo, quem in (("hey_capri", "capri"), ("hey_friday_comunidade", "friday"), ("hey_jarvis_v0.1", "jarvis")):
        c5.ww = types.SimpleNamespace(ultimo_rotulo=rotulo, fechar_pendente=lambda: None)
        c5._contabilizar = lambda: None
        c5.despertares = 0
        c5.emissor = types.SimpleNamespace(emitir=lambda *a, **k: None)
        c5.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
        try:
            assistente.Ciclo.acordar(c5, 0.9)
        except Exception:  # noqa: BLE001 - o resto do acordar (áudio, VAD) não importa aqui
            pass
        checa(f"{rotulo} acorda {quem}", escolhas and escolhas[0] == quem, escolhas)
        escolhas.clear()
    fonte_a = (RAIZ / "assistente.py").read_text()
    checa("'Hey Capri' na voz de outra pessoa: quem atende é a Friday",
          'voz.quem == "outra"' in fonte_a and 'self.trocar_persona("friday")' in fonte_a and "_acordou_capri" in fonte_a)

    print("-- 15/12: 'Mas, Capri' não acorda (o Whisper confere o 'ei/hey') --")
    R = assistente.Ciclo._CHAMOU_CAPRI
    for t in ("Ei Capri", "Ei, Capri.", "Hey Capri", "O rei Capri.", "Oi Capri"):
        checa(f"acorda com {t!r}", bool(R.search(t)))
    for t in ("Mas Capri...", "Mascapi", "Must copy.", "Mas, Capri, para", "a Capri", "Capri", "essa é Capri"):
        checa(f"não acorda com {t!r}", not R.search(t))

    print("-- 15/12: 'Mas, Capri' no meio da tarefa: pausa tudo e escuta --")
    import os as _os
    from jarvis import ajudante as _aj2, som as _som
    _os.environ["PULSE_SOURCE"] = _som.SEM_ECO
    feitos = []
    c6 = assistente.Ciclo.__new__(assistente.Ciclo)
    c6.cfg = types.SimpleNamespace(capri=types.SimpleNamespace(ligada=True, modelo_wake="hey_capri"))
    c6.persona, c6._corpo = "capri", None
    c6.agente = types.SimpleNamespace(ocupado=True, interromper=lambda: feitos.append("interrompeu"))
    loc = types.SimpleNamespace(cancelado=False)
    loc.cancelar = lambda: (feitos.append("calou"), setattr(loc, "cancelado", True))
    c6._locutor = loc
    disparos = iter([(False, None), (True, None)])
    c6.ww = types.SimpleNamespace(processar=lambda b: next(disparos), ultimo_rotulo="hey_capri",
                                  reiniciar=lambda: None)
    c6.vad = types.SimpleNamespace(reiniciar=lambda: None, processar=lambda b: feitos.append("vad") or None)
    c6.registrador = types.SimpleNamespace(registrar_estado=lambda *a, **k: None)
    c6.emissor = types.SimpleNamespace(emitir=lambda *a, **k: None)
    c6._descartar_falas = lambda: feitos.append("descartou")
    c6._renovar = lambda r: feitos.append("escutando")
    _aj2.PAUSA.clear()
    assistente.Ciclo._acordado(c6, b"x")
    checa("falando, sem 'Capri': o eco dela não vira fala (VAD fora)", "vad" not in feitos, feitos)
    assistente.Ciclo._acordado(c6, b"x")
    checa("'Mas, Capri': cala a voz", "calou" in feitos, feitos)
    checa("  pausa o cursor", _aj2.PAUSA.is_set())
    checa("  solta a tarefa", "interrompeu" in feitos)
    checa("  e fica escutando, calada (não conta onde parou)", "escutando" in feitos and c6._contar_parada is None)
    _aj2.PAUSA.clear()
    c7 = assistente.Ciclo.__new__(assistente.Ciclo)
    c7.persona = "jarvis"; c7.cfg = c6.cfg
    checa("com o Jarvis não muda nada", assistente.Ciclo._mas_capri(c7, b"x") is False)

    print("-- 15/12: Modo Janela e modo code na prateleira (Modo Voz único) --")
    checa("modo code não entra mais por voz", assistente.MODO_CODE_NA_PRATELEIRA is True)
    fonte_i = (RAIZ / "interface.py").read_text()
    checa("a janela grande não abre (nem pela bandeja)", "JANELA_NA_PRATELEIRA = True" in fonte_i
          and "com_janela=not JANELA_NA_PRATELEIRA" in fonte_i)

    print("-- 15/12: cofre das senhas (só a Capri, só a voz dele, diário) --")
    from jarvis.agente import travas as _tr
    checa("voz de outra pessoa não usa o cofre",
          _tr.precisa_do_leo("Bash", {"command": "cd x && .venv/bin/python -m jarvis.cofre lista"}, RAIZ / "nada.md")
          == "usar as senhas do Léo (o cofre)")
    fonte_ag = (RAIZ / "jarvis/agente/agente.py").read_text()
    checa("Jarvis e Friday não usam o cofre", "O cofre das senhas é só da Capri" in fonte_ag)
    from jarvis import cofre as _cf
    fonte_cf = (RAIZ / "jarvis/cofre.py").read_text()
    checa("a senha nunca é impressa (só vai pra entrada do comando ou pro teclado)",
          "print(senha" not in fonte_cf and "input=senha" in fonte_cf)
    checa("todo uso anota no diário", fonte_cf.count("anotar(") >= 4)

    print("-- 15/12: a Capri não usa barra (só o corpo) --")
    fonte_j = (RAIZ / "jarvis/interface/qml/Janela.qml").read_text()
    checa("a barra nunca abre com a Capri", 'janela.persona !== "capri"' in fonte_j)
    fonte_c = (RAIZ / "jarvis/interface/qml/CapriCompanheira.qml").read_text()
    checa("acordada, ela fica de corpo mesmo com ele usando a tela", "if (trabalhando || acordada) return true" in fonte_c)

    print("-- 16/12: sem trava de verdade, arrastar e não desistir --")
    fonte_a = (RAIZ / "jarvis/agente/agente.py").read_text()
    checa("o Claude dela abre podendo tirar a trava", '"allow-dangerously-skip-permissions"' in fonte_a)
    from jarvis.agente.agente import _ABRE_COISA
    checa("reiniciar a área de trabalho (nemo-desktop) não é 'abrir escondido'", not _ABRE_COISA.search("killall nemo-desktop; nohup nemo-desktop &"))
    checa("abrir pasta pelo nemo continua barrado no Modo Voz", bool(_ABRE_COISA.search("nemo ~/Downloads")))
    fonte_f = (RAIZ / "jarvis/agente/ferramentas.py").read_text()
    checa("o cursor dela sabe arrastar", '\\"arrastar\\":[x1,y1,x2,y2]' in fonte_f and "def arrastar" in (RAIZ / "jarvis/ajudante/cursor.py").read_text())
    fonte_p = (RAIZ / "jarvis/personas/persona_capri.md").read_text()
    checa("a Capri tem a regra de achar outro jeito", "## Não desiste: acha outro jeito" in fonte_p)

    from jarvis.agente.agente import _MUDA_CONFIG
    checa("Modo Voz: mudar configuração por comando é barrado", bool(_MUDA_CONFIG.search("gsettings set org.nemo.desktop desktop-layout 'false'")))
    checa("Modo Voz: só olhar configuração por comando passa", not _MUDA_CONFIG.search("gsettings get org.nemo.desktop desktop-layout"))
    checa("a regra nº 1 (tudo pela tela) está na Capri", "REGRA Nº 1 DELE" in fonte_p)
    from jarvis.agente.agente import _PEDIU_COMANDO, _COFRE_NA_TELA
    from jarvis.nucleo.atalhos import normalizar as _norm
    checa("pedido normal não libera comando escondido", not _PEDIU_COMANDO.search(_norm("arruma minha área de trabalho")))
    checa("'faz por comando' libera", bool(_PEDIU_COMANDO.search(_norm("faz isso por comando"))))
    checa("'usa o terminal' libera", bool(_PEDIU_COMANDO.search(_norm("pode usar o terminal escondido"))))
    checa("digitar a senha no terminal da tela passa", bool(_COFRE_NA_TELA.search(".venv/bin/python -m jarvis.cofre digitar pc --motivo x --enter")))
    checa("sudo escondido pelo cofre não passa sem ele pedir", not _COFRE_NA_TELA.search(".venv/bin/python -m jarvis.cofre sudo --motivo x -- apt update"))

    print("-- 16/12: ele manda ela pra um lugar; mouse dela ligado --")
    checa("a ferramenta capri_lugar existe", '@tool("capri_lugar"' in fonte_f)
    checa("o evento capri_lugar chega na janela", "capri_lugar" in (RAIZ / "jarvis/ponte/protocolo.py").read_text()
          and "capriLugar" in (RAIZ / "jarvis/interface/ponte_qt.py").read_text())
    checa("com lugar pedido ela não passeia sozinha", "!trabalhando && !pedido && t > vontadeEm" in fonte_c)
    cur = (RAIZ / "jarvis/ajudante/cursor.py").read_text(); cof = (RAIZ / "jarvis/cofre.py").read_text()
    checa("o mouse e o teclado só dela existem (desligados até achar por que o dele parou)", "MOUSE_DELA_LIGADO = " in cur and "maos_dela.teclado_dela" in cur)
    digita = cur[cur.index("    def digitar(self"):cur.index("    # ---- o clique EMPRESTADO")]
    checa("digitar nunca troca o mapa do teclado (travava o Cinnamon ~1 s por acento)", "change_keyboard_mapping" not in digita)
    checa("senha do cofre sai pelo cursor dela e nunca pelo copiar e colar", '"segredo": True' in cof and 'None if pedido.get("segredo") else colar' in cur)
    checa("o cursor sobe pra frente no aviso do Linux, não só de tempo em tempo", "SubstructureNotifyMask" in cur)
    from jarvis.ajudante import teclado
    r = teclado.Receitas.__new__(teclado.Receitas)
    r.tabela = {0xfe53: (49, 1), 0x61: (38, 0), 0xe7: (59, 128), 0x20: (65, 0), 0xff0d: (36, 0)}
    checa("ã sai como til e depois a", r.de("ã") == [(49, 1), (38, 0)])
    checa("ç sai pela tecla direta e ~ com espaço", r.de("ç") == [(59, 128)] and r.de("~") == [(49, 1), (65, 0)])
    checa("emoji junto vira um pedaço só pra colar", teclado.pedacos("a🙂👍ã", r) == [("a", [(38, 0)]), ("🙂👍", None), ("ã", [(49, 1), (38, 0)])])

    print("-- WhatsApp: só no privado dele --")
    checa("nos grupos e nos outros ela não existe (fora dos prefixos)", "capri" not in familia.PREFIXOS)
    checa("o nome dela conta como mensagem do bot", familia.de_bot("♑ Capri: oi")
          and familia.persona_do_prefixo("♑ Capri: oi") == "capri")
    checa("'Capri' não é chamado de persona nos grupos", familia.chamou("Capri, oi") == [])
    g = familia.GrupoFamilia.__new__(familia.GrupoFamilia)
    from jarvis.grupo import enviadas
    antes = enviadas.precisa_do_nome
    enviadas.precisa_do_nome = lambda jid, persona: True
    try:
        checa("no privado dele, a resposta sai com o nome dela", g._com_nome("x", "capri", "oi") == "♑ Capri: oi")
    finally:
        enviadas.precisa_do_nome = antes
    fonte = (RAIZ / "jarvis/grupo/familia.py").read_text()
    i = fonte.index("if self.para_o_dono is not None and self.whatsapp.e_o_dono(jid):")
    dono, resto = fonte[i:i + 600], fonte[i:i + 1500]
    checa("o dono (pelo número) chamando 'Capri' vira a Capri", "chamou_capri" in dono and 'persona = "capri"' in dono)
    checa("qualquer outro: nunca a Capri (vira Friday)", 'if persona not in PREFIXOS:\n            persona = "friday"' in resto)

    print("-- pros outros, quem assina é a Friday --")
    from jarvis.agente import ferramentas
    enviados = []

    class Nova:
        ultimo_id = "1"
        def _jids_da_pessoa(self, jid): return [jid]
        def enviar(self, jid, texto, arquivo=None):
            enviados.append(texto)
            return True, ""
    antes = enviadas.precisa_do_nome
    enviadas.precisa_do_nome = lambda jid, persona: True
    anotar, confirmar = enviadas.anotar, enviadas.confirmar
    enviadas.anotar = lambda *a, **k: "k"
    enviadas.confirmar = lambda *a, **k: None
    try:
        ferramentas._pela_nova(Nova(), "555@s.whatsapp.net", "oi", None, "capri")
    finally:
        enviadas.precisa_do_nome, enviadas.anotar, enviadas.confirmar = antes, anotar, confirmar
    checa("mensagem pros outros com a Capri ativa: assina Friday", enviados and enviados[-1].startswith("🌸 Friday:"),
          enviados)
    from jarvis import ligacoes_pra_fora as L
    fonte = Path(L.__file__).read_text()
    checa("ligação (pra ele ou pros outros) sai como Friday", fonte.count('"friday" if persona == "capri"') == 2)

    print("-- a memória dela --")
    checa("aparece na aba Memórias", any(m["id"] == "capri" for m in memorias.listar()))
    checa("e dá pra abrir e editar", memorias._caminho("capri") == memorias.PASTA / "capri.md")

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())
