"""Os dois modos da NOVA (14/11/2026, o Léo bravo: "eu falei 2 vezes"). MODO VOZ é o
normal (barra + palco + ela mexendo na tela); MODO JANELA só quando ele pede. Ela começava
achando que estava no modo antigo (o aviso da janela se perdia na subida): dizia "vou ligar
o modo ajudante" e "vou pôr na janela", com a janela fora da tela.

    .venv/bin/python testes/testar_modos.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import config  # noqa: E402
from jarvis.agente import agente as A, ferramentas  # noqa: E402
from jarvis.nucleo import memoria_viva  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def main() -> int:
    print("-- ela começa no Modo Voz e cada pedido diz o modo --")
    cfg = config.carregar(RAIZ / "config.toml")
    memoria_viva.gravar_depois = lambda *a, **k: None
    ag = A.Agente(cfg.agente, cfg.persona.nome, persona_cfg=cfg.persona)
    checa("ligou: Modo Voz, sem precisar de aviso nenhum", ag.no_ajudante is True)
    mandadas = []
    ag._enviar = lambda m: m
    ag._rodar = lambda m, *a, **k: mandadas.append(m)
    ag.pedir("faz uma tabela com os SSDs", "voz")
    cab = mandadas[-1].splitlines()[0]
    checa("o cabeçalho diz MODO VOZ e que não há nada pra ligar", "MODO VOZ" in cab and "nada pra ligar" in cab, cab)
    checa("e que o que é pra ver vai pro palco (a janela não está na tela)", "palco" in cab and "NÃO está na tela" in cab)
    ag.ocupado = False
    ag.no_ajudante = False
    ag.pedir("e agora?", "voz")
    cab = mandadas[-1].splitlines()[0]
    checa("janela aberta: o cabeçalho diz MODO JANELA", "MODO JANELA" in cab and "MODO VOZ (" not in cab, cab)

    print("-- a ferramenta: trocar_modo voz/janela (nada de 'modo ajudante') --")
    chamou = []
    fonte = (RAIZ / "jarvis/agente/ferramentas.py").read_text()
    checa("existe trocar_modo e não existe mais modo_ajudante", '@tool("trocar_modo"' in fonte
          and '@tool("modo_ajudante"' not in fonte and '@tool("modo_janela"' not in fonte)
    checa("a descrição diz que o Modo Voz é o normal e não se liga", "NUNCA chame isto pra mexer na tela" in fonte)
    import jarvis.agente.ferramentas as F
    feitas = []
    orig = F.create_sdk_mcp_server
    F.create_sdk_mcp_server = lambda nome, tools: feitas.extend(tools) or {"nome": nome}
    F.criar_servidor(mostrar=lambda t, x: None, whatsapp=None, falas_do_pedido=lambda: [],
                     ao_mandar=lambda *a: None, ajudante=lambda ligar: chamou.append(ligar))
    F.create_sdk_mcp_server = orig
    tm = next((t for t in feitas if t.name == "trocar_modo"), None)
    checa("a ferramenta trocar_modo está no servidor", tm is not None, [t.name for t in feitas])
    if tm is not None:
        chamou.clear()
        asyncio.run(tm.handler({"modo": "janela"}))
        asyncio.run(tm.handler({"modo": "voz"}))
        r = asyncio.run(tm.handler({"modo": "ajudante"}))
        checa("janela = abre a janela; voz = volta pra barra", chamou == [False, True], chamou)
        checa("outro nome de modo é recusado", r.get("is_error") is True)

    print("-- o que ela lê não fala mais em 'modo ajudante' nem em 'pôr na janela' --")
    persona = (RAIZ / "jarvis/agente/persona.md").read_text()
    checa("a persona não tem 'modo_ajudante'/'Modo Ajudante'", "modo_ajudante" not in persona
          and "modo ajudante" not in persona.lower(), [l for l in persona.splitlines() if "ajudante" in l.lower()])
    checa("e explica os dois modos", "## Os dois modos" in persona)
    casa = Path.home() / ".local/share/jarvis/casa/CLAUDE.md"
    if casa.exists():
        t = casa.read_text()
        checa("a memória dela não manda abrir por xdg-open/mpv nem pôr lista na janela",
              "Brave (`xdg-open <url>`)" not in t and "lista comprida vai na janela" not in t
              and "ytdl://ytsearch1" not in t)

    print("-- a janela repete o modo quando a ponte (re)conecta --")
    qml = (RAIZ / "jarvis/interface/qml/Janela.qml").read_text()
    checa("onConexaoMudou manda entrar/sair de novo", "function onConexaoMudou(ok)" in qml
          and "if (janela.modoAjudante) ponte.entrarAjudante()" in qml)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
