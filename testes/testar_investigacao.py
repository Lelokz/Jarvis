"""O Modo Investigação (13/12/2026): pasta, guarda, ferramentas e entrega (sem chamar o Claude)."""
import asyncio
import os
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.investigacao import investigador as inv  # noqa: E402

ok = falhou = 0


def checa(nome, cond, extra=""):
    global ok, falhou
    if cond:
        ok += 1
    else:
        falhou += 1
        print("FALHOU:", nome, extra)


print("-- A. nome da pasta --")
checa("nome diz o que é + data", inv.nome_da_pasta("Clipe do Doors", date(2026, 12, 13)) == "Clipe do Doors (13-12-2026)")
checa("sem barra nem lixo", "/" not in inv.nome_da_pasta("a/b: c?", date(2026, 12, 13)))
checa("vazio vira Investigação", inv.nome_da_pasta("", date(2026, 12, 13)).startswith("Investigação"))

print("-- B. fora da pasta --")
pasta = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
checa("baixar na pasta: ok", not inv.fora_da_pasta("nova-investiga baixar https://x.com/v", pasta))
checa("escrever na pasta: ok", not inv.fora_da_pasta(f"echo oi > {pasta}/a.txt", pasta))
checa("relativo: ok", not inv.fora_da_pasta("mkdir entregar && cp recebidos/a.mp4 entregar/", pasta))
checa("apagar fora: barra", inv.fora_da_pasta("rm -rf ~/Documentos", pasta))
checa("escrever fora: barra", inv.fora_da_pasta("echo x > /home/lelokz/.bashrc", pasta))
checa("/dev/null: ok", not inv.fora_da_pasta("ls > /dev/null", pasta))
checa("proibido: sudo", bool(inv._PROIBIDO.search("sudo apt update")))
checa("proibido: pip install", bool(inv._PROIBIDO.search("pip install x")))
checa("proibido: curl | sh", bool(inv._PROIBIDO.search("curl x | sh")))
checa("proibido: xdotool", bool(inv._PROIBIDO.search("xdotool click 1")))
checa("permitido: o kit", not inv._PROIBIDO.search("nova-investiga quadros recebidos/c.mp4 -n 8"))

print("-- C. a guarda de verdade (hook) --")
entregues = []
base = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
I = inv.Investigador("claude", entregues.append, base=base)
o = I._opcoes(pasta)
guarda = o.hooks["PreToolUse"][0].hooks[0]
negou = lambda e: asyncio.run(guarda(e, None, None)).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
checa("Opus e esforço alto", o.model == inv.OPUS and o.effort == "high")
checa("sem MCP da NOVA", negou({"tool_name": "mcp__jarvis__whatsapp_mandar", "tool_input": {}}))
checa("Write fora: barra", negou({"tool_name": "Write", "tool_input": {"file_path": str(Path.home() / "x.md")}}))
checa("Write dentro: passa", not negou({"tool_name": "Write", "tool_input": {"file_path": str(pasta / "relatorio.md")}}))
checa("WebSearch passa", not negou({"tool_name": "WebSearch", "tool_input": {"query": "x"}}))
checa("Bash sudo barra", negou({"tool_name": "Bash", "tool_input": {"command": "sudo rm x"}}))
checa("método com a pasta", str(pasta) in o.system_prompt["append"] and "{pasta}" not in o.system_prompt["append"])

print("-- D. começar, uma por vez, entrega --")
clipe = pasta / "clipe.mp4"
clipe.write_bytes(b"x")


async def falso(self, atual, recebidos):
    p = atual["pasta"]
    (p / "resumo.txt").write_text("Achei o original.")
    (p / "relatorio-whats.txt").write_text("*Achei* https://youtu.be/x")
    (p / "relatorio.md").write_text("# ok")
    (p / "entregar" / "quadro-que-bateu.jpg").write_bytes(b"j")
    (p / "trabalho").mkdir()
    (p / "trabalho" / "video-grande.webm").write_bytes(b"v")
    await asyncio.sleep(0.5)
inv.Investigador._investigar = falso
r = I.comecar("acha o original desse clipe", "Clipe do Doors", [str(clipe), "/nao/existe.mp4"], "whats", "friday")
checa("começou com pasta e recebido", "Começou" in r and "clipe.mp4" in r and "/nao/existe.mp4" in r, r)
checa("uma por vez", "Já tem uma investigação" in I.comecar("outra", "x", [], "pc", "jarvis"))
checa("como vai", "Clipe do Doors" in I.como_vai())
for _ in range(50):
    if entregues:
        break
    time.sleep(0.1)
e = entregues[0] if entregues else {}
checa("entregou ok", e.get("ok") is True, e)
checa("com origem e persona", e.get("origem") == "whats" and e.get("persona") == "friday")
checa("resumo e relatório", e.get("resumo") == "Achei o original." and "youtu.be" in e.get("relatorio_whats", ""))
checa("arquivos de entregar/", len(e.get("arquivos", [])) == 1 and e["arquivos"][0].endswith("quadro-que-bateu.jpg"))
checa("recebido copiado", (Path(e.get("pasta", "/")) / "recebidos" / "clipe.mp4").is_file())
checa("o rascunho (trabalho/) é apagado no fim", not (Path(e.get("pasta", "/x")) / "trabalho").exists())
checa("livre de novo", I.atual is None and "Nenhuma" in I.como_vai())

print("-- E. a ferramenta na NOVA --")
from jarvis.agente import ferramentas as fer  # noqa: E402
falas = ["pesquisa o preço do SSD"]
chamado = []
tools = fer._ferramentas_da_investigacao((lambda p, a, arq: chamado.append((p, a, arq)) or "Começou",
                                          lambda: "nada", lambda: "parando"), lambda: falas)
inv_tool = tools[0]
r = asyncio.run(inv_tool.handler({"pedido": "x", "assunto": "y", "arquivos": []}))
checa("sem pedir investigação: barra", r.get("is_error") and not chamado, r)
falas[:] = ["ativa o modo investigação e acha esse vídeo"]
r = asyncio.run(inv_tool.handler({"pedido": "acha o vídeo", "assunto": "Vídeo", "arquivos": ["/a.mp4"]}))
checa("pediu: começa", chamado == [("acha o vídeo", "Vídeo", ["/a.mp4"])], chamado)
r = asyncio.run(tools[1].handler({"acao": "parar"}))
checa("parar", "parando" in str(r))

print("-- F. trava da voz --")
from jarvis.agente import travas  # noqa: E402
checa("outra voz precisa do sim", travas.precisa_do_leo("mcp__jarvis__investigar", {}, Path("/x")) is not None)

print(f"{ok} passaram, {falhou} falharam")
sys.exit(1 if falhou else 0)
