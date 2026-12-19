"""O que enche cada disco, em assuntos que dá pra entender, e o cache que dá pra limpar."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

H = Path.home()
HD = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644")
GIB = 1024 ** 3
GUARDADO = H / ".local/share/jarvis/monitor-espaco.json"
VALE = {"ssd": 3600, "hd": 86400}   # s: medir de novo só depois disso, ou no botão (o HD leva uns 4 minutos)
MAX_PARTES = 12

NOMES = {
    "/usr": "Linux", "/var": "Programas instalados (Flatpak) e registros", "/opt": "Brave, Zoom, Hydra e CurseForge", "/swapfile": "Memória de reserva",
    "/boot": "Partida do PC", ".steam": "Steam", "YourOnlyMoveIsHUSTLE": "Your Only Move Is HUSTLE", "curseforge": "Minecraft (CurseForge)",
    ".minecraft": "Minecraft", "org.vinegarhq.Sober": "Roblox (Sober)", "hydralauncher": "Hydra", "CurseForge": "CurseForge",
    "huggingface": "Modelos que escutam a voz", "BraveSoftware": "Brave", ".claude": "Claude", "Claude": "Claude", "claude": "Claude",
    "Code": "VS Code", ".vscode": "VS Code", ".gemini": "Antigravity", "ms-playwright": "Navegador de testes", ".nvm": "Ferramentas de programar",
    ".gradle": "Ferramentas de programar", ".npm": "Ferramentas de programar", "com.rtosta.zapzap": "WhatsApp (ZapZap)",
    "com.discordapp.Discord": "Discord", "flatpak": "Audacity e OBS", "jarvis": "Vozes e memória", "Jarvis": "Programa da NOVA",
    "Estudio": "Estúdio (vídeos e animações)", "SteamLibrary": "Jogos da Steam",
    "Documents": "Gravações do Replay (Minecraft)", "Gravacoes": "Gravações do OBS", "Edicao": "Edição", "Animacoes": "Animações",
}
GRUPOS_SSD = [
    ("Linux e programas", ["/usr", "/opt", "/var", "/boot", "/etc", "/swapfile"]),
    ("Arquivos dos jogos", [H / ".steam", H / ".local/share/YourOnlyMoveIsHUSTLE", H / "Documents/curseforge", H / ".minecraft",
                            H / ".var/app/org.vinegarhq.Sober", H / ".config/hydralauncher", H / ".config/CurseForge"]),
    ("NOVA", [H / ".local/share/jarvis", H / "Projetos/Jarvis", H / ".cache/huggingface"]),
    ("Vídeos, documentos e escola", [H / "Vídeos", H / "Documentos", H / "Estudos", H / "Downloads", H / "Imagens", H / "Músicas"]),
    ("Navegador, Loft e outros", [H / ".cache/BraveSoftware", H / ".config/BraveSoftware", H / ".claude", H / ".config/Claude",
                                  H / ".local/share/claude", H / "Projetos/Loft", H / ".config/Code", H / ".vscode", H / ".gemini",
                                  H / ".cache/ms-playwright", H / ".nvm", H / ".gradle", H / ".npm", H / ".var/app/com.rtosta.zapzap",
                                  H / ".var/app/com.discordapp.Discord", H / ".local/share/flatpak"]),
]

# id, nome, o que é, pastas (só o CONTEÚDO sai), pedaço do comando que diz que está aberto, senha?
CACHES = [
    ("brave", "Brave", "Cópias de sites. Senhas, histórico e abas ficam", [H / ".cache/BraveSoftware"], "/opt/brave.com/brave/brave", False),
    ("roblox", "Roblox", "Cópias de mapas. A conta fica", [H / ".var/app/org.vinegarhq.Sober/cache/sober/rbx-storage"], "org.vinegarhq.Sober", False),
    ("hydra", "Hydra", "Imagens da loja. Os jogos ficam", [H / ".config/hydralauncher/Cache/Cache_Data"], "/opt/Hydra/", False),
    ("curseforge", "CurseForge", "Imagens da loja. Mods e mundos ficam", [H / ".config/CurseForge/Cache/Cache_Data"], "/opt/CurseForge/", False),
    ("discord", "Discord", "Imagens já vistas. Conta e conversas ficam", [H / ".var/app/com.discordapp.Discord/config/discord/Cache"], "com.discordapp.Discord", False),
    ("zapzap", "WhatsApp (ZapZap)", "Imagens já vistas. As conversas ficam", [H / ".var/app/com.rtosta.zapzap/cache/ZapZap/QtWebEngine"], "com.rtosta.zapzap", False),
    ("erros", "Relatórios de erro", "De travamentos. Pede a senha", [Path("/var/lib/systemd/coredump")], "", True),
    ("pacotes", "Instaladores do Mint", "Já foram usados. Pede a senha", [Path("/var/cache/apt/archives")], "", True),
]
COM_SENHA = {"erros": ["find", "/var/lib/systemd/coredump", "-type", "f", "-delete"], "pacotes": ["apt-get", "clean"]}
MINIMO = 0.05          # GB: cache menor que isso não aparece


def _du(caminhos) -> dict[str, float]:
    """GB de cada caminho, numa passada só, sem atrapalhar quem está usando o disco."""
    existe = [str(c) for c in caminhos if os.path.lexists(c)]
    if not existe:
        return {}
    r = subprocess.run(["nice", "-n", "15", "ionice", "-c3", "du", "-xs", "--block-size=1", *existe], capture_output=True, text=True)
    return {c: int(n) / GIB for n, c in (linha.split("\t", 1) for linha in r.stdout.splitlines())}


def livre(ponto) -> dict:
    st = os.statvfs(ponto)
    usado, sobra = (st.f_blocks - st.f_bfree) * st.f_frsize / GIB, st.f_bavail * st.f_frsize / GIB
    return {"usado": usado, "livre": sobra, "total": usado + sobra}


def _partes(itens: list[tuple[str, float]]) -> list[dict]:
    soma: dict[str, float] = {}
    for nome, gb in itens:
        soma[nome] = soma.get(nome, 0) + gb
    ordem = sorted(((n, g) for n, g in soma.items() if g >= MINIMO), key=lambda x: -x[1])
    partes = [{"nome": n, "gb": g} for n, g in ordem[:MAX_PARTES]]
    resto = sum(soma.values()) - sum(p["gb"] for p in partes)
    if resto >= MINIMO:
        partes.append({"nome": "O resto, em pedaços pequenos", "gb": resto})
    return partes


def _fechar_conta(grupos: list[tuple[str, list]], total: dict, sobra_em: str) -> list[dict]:
    """O que o `du` não alcança (pastas do root) entra no grupo `sobra_em`, para a soma bater com o disco."""
    falta = total["usado"] - sum(gb for _, itens in grupos for _, gb in itens)
    saida = []
    for nome, itens in grupos:
        itens = itens + ([("O resto, em pedaços pequenos", falta)] if nome == sobra_em and falta > 0 else [])
        saida.append({"nome": nome, "gb": sum(g for _, g in itens), "partes": _partes(itens)})
    return sorted((g for g in saida if g["gb"] >= MINIMO), key=lambda g: -g["gb"])


def medir_ssd() -> dict:
    total = livre("/")
    tam = _du(p for _, ps in GRUPOS_SSD for p in ps)
    grupos = [(nome, [(NOMES.get(str(p)) or NOMES.get(Path(p).name) or Path(p).name, tam[str(p)]) for p in ps if str(p) in tam])
              for nome, ps in GRUPOS_SSD]
    return {**total, "grupos": _fechar_conta(grupos, total, "Navegador, Loft e outros"), "quando": time.time()}


def _grupo_hd(p: Path) -> str:
    n = p.name
    if p.parent.name == "Arquivo":
        return "NOVA, vozes e modelos de IA" if n.startswith(("NOVA", "Jarvis", "Friday", "Modelos de IA", "Programas")) else "Outros"
    return {"Jogos": "Jogos", "SteamLibrary": "Jogos", "Estudio": "Vídeos e gravações", "Midia": "Vídeos e gravações",
            "Pasta pessoal (veio do SSD)": "Vídeos, documentos e escola"}.get(n, "Outros")


def medir_hd() -> dict | None:
    if not os.path.ismount(HD):
        return None
    total = livre(HD)
    caminhos = []
    for p in HD.iterdir():      # uma pasta a mais de fundura, para o "clicar e ver dentro"
        abre = p.is_dir() and not p.is_symlink() and p.name in ("Arquivo", "Jogos", "Estudio", "Pasta pessoal (veio do SSD)")
        caminhos += list(p.iterdir()) if abre else [p]
    tam, grupos = _du(caminhos), {}
    for c, gb in tam.items():
        p = Path(c)
        dono = p if p.parent == HD or p.parent.name == "Arquivo" else p.parent
        grupos.setdefault(_grupo_hd(dono), []).append((NOMES.get(p.name, p.name), gb))
    grupos.setdefault("Outros", [])
    return {**total, "grupos": _fechar_conta(list(grupos.items()), total, "Outros"), "quando": time.time()}


# ---- cache ----

def aberto(pedaco: str) -> bool:
    if not pedaco:
        return False
    for d in os.listdir("/proc"):
        if d.isdigit() and int(d) != os.getpid():
            try:
                dono = os.stat(f"/proc/{d}").st_uid == os.getuid()
                if dono and (pedaco.encode() in Path(f"/proc/{d}/cmdline").read_bytes().split(b"\0")[0]
                             or ("." in pedaco and f"app-flatpak-{pedaco}-" in Path(f"/proc/{d}/cgroup").read_text())):
                    return True
            except OSError:
                continue
    return False


def esta_aberto(ident: str) -> bool:
    return aberto(next(c[4] for c in CACHES if c[0] == ident))


def medir_caches() -> list[dict]:
    tam = _du(p for c in CACHES for p in c[3])
    itens = [{"id": i, "nome": n, "diz": d, "senha": s, "gb": sum(tam.get(str(p), 0) for p in ps), "aberto": aberto(quem)}
             for i, n, d, ps, quem, s in CACHES]
    return sorted((x for x in itens if x["gb"] >= MINIMO), key=lambda x: -x["gb"])


def _esvaziar(pasta: Path) -> None:
    """Apaga o que tem dentro; a pasta fica. Nunca segue atalho para fora."""
    if pasta.is_symlink() or not pasta.is_dir():
        return
    for item in pasta.iterdir():
        try:
            shutil.rmtree(item) if item.is_dir() and not item.is_symlink() else item.unlink()
        except OSError:
            continue


def limpar(ident: str) -> dict:
    """{"ok", "gb", "porque"}; com o programa aberto não mexe."""
    _, nome, _, pastas, quem, senha = next(c for c in CACHES if c[0] == ident)
    if aberto(quem):
        return {"ok": False, "gb": 0, "porque": f"Fecha o {nome} primeiro"}
    antes = sum(_du(pastas).values())
    if senha:
        r = subprocess.run(["pkexec", *COM_SENHA[ident]], capture_output=True)
        if r.returncode:
            return {"ok": False, "gb": 0, "porque": "Sem a senha, não apaguei nada"}
    else:
        for p in pastas:
            _esvaziar(p)
    return {"ok": True, "gb": max(0, antes - sum(_du(pastas).values())), "porque": ""}


# ---- guardado: a tela abre na hora com a última medida ----

def guardado() -> dict:
    try:
        return json.loads(GUARDADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar(d: dict) -> None:
    GUARDADO.parent.mkdir(parents=True, exist_ok=True)
    GUARDADO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
