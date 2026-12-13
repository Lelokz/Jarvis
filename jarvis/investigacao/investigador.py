"""O Modo Investigação da NOVA (13/12/2026): uma investigação a fundo, em segundo plano, no Opus.

O pedido chega pela ferramenta `investigar` (do PC, da mensagem ou da ligação dele). Aqui:
abre a pasta da investigação no HD, copia o que ele mandou pra `recebidos/`, e roda um
Claude no Opus (esforço alto) com o método (metodo.md) e o kit (`nova-investiga`). Ele
trabalha sozinho até entregar `relatorio.md`, `relatorio-whats.txt`, `resumo.txt` e
`entregar/`. Aí `entregar(resultado)` leva pro lado certo (o assistente decide: WhatsApp
ou PC). A conversa com ele continua no modelo de sempre (no WhatsApp, Sonnet): o Opus é só
pro trabalho (decisão dele).

Uma investigação por vez; teto de tempo (TETO_S): passou, ele entrega com o que tem.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import threading
import time
import unicodedata
from datetime import date
from pathlib import Path
from typing import Callable

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, HookMatcher,
                              ResultMessage, ToolUseBlock)

PASTA_BASE = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/NOVA - Investigações")
KIT = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/Programas/nova-investigacao")
TMP = "/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/tmp-render"
METODO = Path(__file__).with_name("metodo.md")
OPUS = "claude-opus-5-5"
TETO_S = 45 * 60          # depois disto: entrega com o que tem
TETO_ENTREGA_S = 10 * 60  # pra escrever a entrega depois do teto

# O que a investigação nunca faz no PC dele (fora a pasta dela, só lê e baixa).
_PROIBIDO = re.compile(
    r"(^|[;&|`(]\s*|\s)(sudo|su|shutdown|poweroff|reboot|halt|kill|pkill|killall|crontab|chown|dd|systemctl|"
    r"loginctl|git|xdotool|ydotool|wmctrl|cinnamon-screensaver-command|xdg-screensaver)\b"
    r"|\b(apt|apt-get|dpkg|snap|flatpak|pip|pip3|pipx|npm|pnpm|yarn|cargo|gem)\s+(install|remove|purge|uninstall)\b"
    r"|\|\s*(sudo\s+)?(sh|bash)\b")
_CAMINHO = re.compile(r"(?:^|\s|>|=)(~|/)[^\s;|&>'\"]*")


def nome_da_pasta(assunto: str, hoje: date | None = None) -> str:
    """"Assunto (13-12-2026)": o nome diz o que é (regra dele pra pastas)."""
    limpo = unicodedata.normalize("NFC", assunto or "Investigação")
    limpo = re.sub(r"[/\\:*?\"<>|\n\r\t]+", " ", limpo).strip(" .")
    limpo = re.sub(r"\s+", " ", limpo)[:60].strip() or "Investigação"
    return f"{limpo} ({(hoje or date.today()):%d-%m-%Y})"


def fora_da_pasta(comando: str, pasta: Path) -> bool:
    """O comando apaga/move/escreve num caminho fora da pasta da investigação?"""
    if not re.search(r"(^|[;&|`(]\s*|\s)(rm|rmdir|mv|cp|tee|touch|mkdir|ln|shred|truncate)\s|>", comando):
        return False
    for m in _CAMINHO.finditer(comando):
        bruto = m.group(0).lstrip(" >=")
        alvo = Path(bruto).expanduser()
        if str(alvo).startswith(("/dev/null", "/dev/std", "/proc/self")):
            continue
        if bruto.startswith(("/usr/", "/bin/")) or str(alvo).startswith((str(KIT), str(Path.home() / ".local/bin"))):
            continue     # o programa sendo chamado, não um destino
        try:
            dentro = alvo.resolve().is_relative_to(pasta.resolve()) or alvo.resolve().is_relative_to(Path(TMP))
        except (OSError, ValueError):
            dentro = False
        if not dentro:
            return True
    return False


class Investigador:
    def __init__(self, binario: str, entregar: Callable[[dict], None], usuario: str = "Léo",
                 base: Path = PASTA_BASE) -> None:
        self.binario = binario
        self.entregar = entregar
        self.usuario = usuario
        self.base = base
        self.atual: dict | None = None
        self._trava = threading.Lock()
        self._parar = threading.Event()

    # -- o que as ferramentas chamam ------------------------------------------------

    def comecar(self, pedido: str, assunto: str, arquivos: list[str], origem: str, persona: str) -> str:
        with self._trava:
            if self.atual is not None:
                return (f"Já tem uma investigação rodando ({self.atual['assunto']}, há "
                        f"{int((time.time() - self.atual['inicio']) // 60)} min). Uma por vez: espere ela "
                        "terminar ou pare com investigacao_como_vai acao=parar.")
            pasta = self.base / nome_da_pasta(assunto)
            n = 2
            while pasta.exists():
                pasta = self.base / f"{nome_da_pasta(assunto)} {n}"
                n += 1
            (pasta / "recebidos").mkdir(parents=True)
            (pasta / "entregar").mkdir()
            copiados, faltando = [], []
            for a in arquivos or []:
                origem_arq = Path(str(a)).expanduser()
                if origem_arq.is_file():
                    destino = pasta / "recebidos" / origem_arq.name
                    shutil.copy2(origem_arq, destino)
                    copiados.append(destino.name)
                elif str(a).strip():
                    faltando.append(str(a))
            (pasta / "pedido.txt").write_text(pedido.strip() + "\n")
            self._parar.clear()
            self.atual = {"assunto": assunto or "Investigação", "pedido": pedido, "pasta": pasta,
                          "origem": origem, "persona": persona, "inicio": time.time(),
                          "fazendo": "montando o plano", "passos": 0}
            threading.Thread(target=self._rodar, args=(self.atual, copiados), daemon=True,
                             name="nova-investigacao").start()
        extra = f" Não achei estes arquivos: {', '.join(faltando)}." if faltando else ""
        return (f"Começou (Opus, em segundo plano). Pasta: {pasta}. Recebidos: {', '.join(copiados) or 'nenhum'}."
                f"{extra} Quando terminar, o resultado chega sozinho pra ele; diga isso curto e siga a conversa.")

    def como_vai(self) -> str:
        a = self.atual
        if a is None:
            return "Nenhuma investigação rodando agora."
        minutos = int((time.time() - a["inicio"]) // 60)
        return (f"Investigando '{a['assunto']}' há {minutos} min ({a['passos']} passos). Agora: {a['fazendo']}. "
                f"Pasta: {a['pasta']}.")

    def parar(self) -> str:
        a = self.atual
        if a is None:
            return "Nenhuma investigação rodando."
        self._parar.set()
        return "Parando: ela entrega o que já achou em alguns minutos."

    # -- o trabalho -------------------------------------------------------------------

    def _rodar(self, atual: dict, recebidos: list[str]) -> None:
        resultado = {"ok": False}
        try:
            asyncio.run(self._investigar(atual, recebidos))
            resultado["ok"] = True
        except Exception as e:  # noqa: BLE001 - erro aqui não pode derrubar a NOVA
            self._anotar(atual, f"ERRO: {e.__class__.__name__}: {e}")
            resultado["erro"] = f"{e.__class__.__name__}: {e}"
        finally:
            with self._trava:
                self.atual = None
        pasta: Path = atual["pasta"]
        ler = lambda nome: (pasta / nome).read_text(errors="replace").strip() if (pasta / nome).is_file() else ""
        entregar = sorted(p for p in (pasta / "entregar").iterdir() if p.is_file())[:8] \
            if (pasta / "entregar").is_dir() else []
        resultado.update({
            "assunto": atual["assunto"], "pedido": atual["pedido"], "pasta": str(pasta),
            "origem": atual["origem"], "persona": atual["persona"],
            "minutos": int((time.time() - atual["inicio"]) // 60),
            "resumo": ler("resumo.txt"), "relatorio_whats": ler("relatorio-whats.txt"),
            "relatorio": str(pasta / "relatorio.md") if (pasta / "relatorio.md").is_file() else "",
            "arquivos": [str(p) for p in entregar]})
        if not resultado["resumo"] and not resultado["relatorio_whats"]:
            resultado["ok"] = False
        if resultado["ok"]:
            shutil.rmtree(pasta / "trabalho", ignore_errors=True)   # o rascunho (o HD dele vive cheio)
        try:
            self.entregar(resultado)
        except Exception as e:  # noqa: BLE001
            print(f"  investigação: a entrega falhou ({e.__class__.__name__}: {e})", flush=True)

    def _opcoes(self, pasta: Path) -> ClaudeAgentOptions:
        metodo = METODO.read_text().replace("{usuario}", self.usuario).replace("{pasta}", str(pasta))

        async def guarda(entrada, _id, _ctx):
            ferramenta = str(entrada.get("tool_name") or "")
            dados = entrada.get("tool_input") or {}
            motivo = ""
            if ferramenta.startswith("mcp__"):
                motivo = "Na investigação não tem ferramenta da NOVA (nem tela, nem WhatsApp): só pesquisa."
            elif ferramenta in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                alvo = Path(str(dados.get("file_path") or dados.get("notebook_path") or "")).expanduser()
                if not alvo.resolve().is_relative_to(pasta.resolve()):
                    motivo = f"Escreva só dentro da pasta da investigação ({pasta})."
            elif ferramenta == "Bash":
                comando = str(dados.get("command") or "")
                if _PROIBIDO.search(comando):
                    motivo = "Na investigação você só pesquisa e baixa: nada de sudo, instalar, matar programa, git ou tela."
                elif fora_da_pasta(comando, pasta):
                    motivo = f"Só mexa em arquivo dentro da pasta da investigação ({pasta})."
            if motivo:
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                               "permissionDecisionReason": motivo}}
            return {}

        return ClaudeAgentOptions(
            cli_path=self.binario, cwd=str(pasta), model=OPUS, effort="high",
            setting_sources=[], permission_mode="auto",
            allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch",
                           "Agent", "Task", "TodoWrite"],
            disallowed_tools=["AskUserQuestion"],
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[guarda], timeout=30)]},
            system_prompt={"type": "preset", "preset": "claude_code", "append": metodo},
            env={"TMPDIR": TMP, "PATH": f"{KIT}:{Path.home() / '.local/bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"},
        )

    async def _investigar(self, atual: dict, recebidos: list[str]) -> None:
        pasta: Path = atual["pasta"]
        pedido = (f"Investigação pedida pelo {self.usuario}:\n{atual['pedido']}\n\n"
                  + (f"Arquivos que ele mandou (em recebidos/): {', '.join(recebidos)}\n" if recebidos else "")
                  + "Siga o método do Modo Investigação e faça a entrega completa.")
        async with ClaudeSDKClient(self._opcoes(pasta)) as cliente:
            fila: asyncio.Queue = asyncio.Queue()

            async def leitor():
                # Um leitor só, a sessão inteira: o tempo esgotado não corta o gerador no meio.
                try:
                    async for msg in cliente.receive_messages():
                        await fila.put(msg)
                finally:
                    await fila.put(None)
            tarefa = asyncio.create_task(leitor())
            try:
                await cliente.query(pedido)
                terminou = await self._ler(fila, atual, TETO_S)
                if not terminou:
                    self._anotar(atual, "TETO ou PARAR: pedindo a entrega com o que tem")
                    try:
                        await cliente.interrupt()
                    except Exception:  # noqa: BLE001
                        pass
                    self._parar.clear()
                    await self._ler(fila, atual, 60)      # o fim da rodada interrompida
                    atual["fazendo"] = "escrevendo o relatório"
                    await cliente.query("O tempo da investigação acabou (ou ele pediu pra parar). Pare de buscar "
                                        "e faça AGORA a entrega completa (relatorio.md, relatorio-whats.txt, "
                                        "entregar/, resumo.txt) com o que já achou, dizendo o que ficou sem "
                                        "confirmar.")
                    await self._ler(fila, atual, TETO_ENTREGA_S, paravel=False)
            finally:
                tarefa.cancel()

    async def _ler(self, fila: asyncio.Queue, atual: dict, teto: float, paravel: bool = True) -> bool:
        """Lê até o fim da rodada (ResultMessage). False = estourou o teto ou ele mandou parar."""
        fim = time.monotonic() + teto
        while True:
            restante = fim - time.monotonic()
            if restante <= 0 or (paravel and self._parar.is_set()):
                return False
            try:
                msg = await asyncio.wait_for(fila.get(), timeout=min(restante, 5))
            except asyncio.TimeoutError:
                continue
            if msg is None:
                return True
            if isinstance(msg, AssistantMessage):
                for b in msg.content:
                    if isinstance(b, ToolUseBlock):
                        atual["passos"] += 1
                        entrada = b.input or {}
                        resumo = str(entrada.get("description") or entrada.get("query") or entrada.get("url")
                                     or entrada.get("command") or entrada.get("file_path") or "")[:160]
                        atual["fazendo"] = f"{b.name}: {resumo}"
                        self._anotar(atual, f"{b.name}: {resumo}")
            elif isinstance(msg, ResultMessage):
                uso = getattr(msg, "usage", None) or {}
                self._anotar(atual, f"fim da rodada: {getattr(msg, 'num_turns', '?')} voltas, uso {uso}")
                return True

    @staticmethod
    def _anotar(atual: dict, linha: str) -> None:
        try:
            with open(atual["pasta"] / "registro.txt", "a") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {linha}\n")
        except OSError:
            pass
