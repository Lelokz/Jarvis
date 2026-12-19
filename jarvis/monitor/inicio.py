"""O que liga junto com o PC (~/.config/autostart por cima de /etc/xdg/autostart)."""

from __future__ import annotations

import configparser
import subprocess
from pathlib import Path

DO_SISTEMA = Path("/etc/xdg/autostart")
DELE = Path.home() / ".config/autostart"
MARCA = "X-NOVA-Adicionado"      # foi o Léo que pôs, pela janela

# O que ele reconhece: id → (nome, o que faz). O resto é peça do Mint e fica de fora.
CONHECIDOS = {
    "jarvis": ("NOVA", "A tua assistente, na bandeja"),
    "mintupdate": ("Atualizações do Mint", "Avisa quando tem atualização"),
    "mintreport": ("Avisos do sistema", "Mostra quando algo deu erro no Mint"),
    "mintwelcome": ("Boas-vindas do Mint", "Aquela janela de primeira vez"),
    "touchegg": ("Gestos", "Só serve para touchpad"),
    "org.gnome.Evolution-alarm-notify": ("Lembretes do calendário", "Avisa dos eventos do Calendário"),
    "sticky": ("Notas", "Os bloquinhos na área de trabalho"),
    "warpinator-autostart": ("Warpinator", "Passa arquivo entre PCs na mesma rede"),
    "blueman": ("Bluetooth", "Controle de aparelhos Bluetooth"),
    "print-applet": ("Impressora", "Mostra a fila de impressão"),
    "orca-autostart": ("Leitor de tela", "Lê a tela em voz alta"),
    "onboard-autostart": ("Teclado virtual", "Teclado na tela, para usar com o mouse"),
}


def _ler(arquivo: Path):
    c = configparser.RawConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    try:
        c.read(arquivo, encoding="utf-8")
        return c, c["Desktop Entry"]
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return None, None


def _sim(e, chave: str, padrao: str) -> bool:
    return e.get(chave, padrao).strip().lower() == "true"


def _gsettings(e) -> list[str] | None:
    """Alguns (leitor de tela) só ligam se uma opção do Mint estiver ligada."""
    partes = e.get("AutostartCondition", "").split()
    return partes[1:3] if len(partes) == 3 and partes[0] == "GSettings" else None


def ler() -> dict:
    meus, pecas = [], 0
    arquivos = {f.stem: f for pasta in (DO_SISTEMA, DELE) for f in sorted(pasta.glob("*.desktop"))}
    for ident, f in arquivos.items():
        _, e = _ler(f)
        if e is None:
            continue
        so, menos = e.get("OnlyShowIn", "").lower(), e.get("NotShowIn", "").lower()
        if (so and "cinnamon" not in so) or "cinnamon" in menos:
            continue
        if ident not in CONHECIDOS and not (DELE / f.name).exists():
            pecas += 1
            continue
        ligado = not _sim(e, "Hidden", "false") and _sim(e, "X-GNOME-Autostart-enabled", "true")
        cond = _gsettings(e)
        if ligado and cond:
            ligado = subprocess.run(["gsettings", "get", *cond], capture_output=True, text=True).stdout.strip() == "true"
        nome, diz = CONHECIDOS.get(ident, (e.get("Name[pt_BR]", e.get("Name", ident)), e.get("Comment[pt_BR]", e.get("Comment", ""))))
        meus.append({"id": ident, "nome": nome, "diz": diz or "Adicionado por ti", "ligado": ligado, "meu": MARCA in e,
                     "icone": "jarvis-atomo" if ident == "jarvis" else e.get("Icon", "")})
    meus.sort(key=lambda a: a["nome"].lower())
    return {"meus": meus, "pecas": pecas}


def ligar(ident: str, sim: bool) -> None:
    """Nunca mexe em /etc: o que é do Mint ganha uma cópia na pasta dele com a opção trocada."""
    meu, original = DELE / f"{ident}.desktop", DO_SISTEMA / f"{ident}.desktop"
    c, e = _ler(meu if meu.exists() else original)
    if e is None:
        raise FileNotFoundError(ident)
    cond = _gsettings(e)
    if cond:
        subprocess.run(["gsettings", "set", *cond, "true" if sim else "false"], check=True)
        if not sim:
            return
    e["X-GNOME-Autostart-enabled"] = "true" if sim else "false"
    if sim:
        c.remove_option("Desktop Entry", "Hidden")
    DELE.mkdir(parents=True, exist_ok=True)
    novo = meu.with_suffix(".novo")
    with open(novo, "w", encoding="utf-8") as f:
        c.write(f, space_around_delimiters=False)
    novo.replace(meu)


def instalados() -> list[dict]:
    """Os programas do menu, para escolher um."""
    from jarvis.monitor.programas import PASTAS
    ja, saida = {p["id"] for p in ler()["meus"]}, {}
    for pasta in PASTAS:
        for f in pasta.glob("*.desktop") if pasta.is_dir() else ():
            _, e = _ler(f)
            so = (e or {}).get("OnlyShowIn", "")
            if e is None or _sim(e, "NoDisplay", "false") or _sim(e, "Hidden", "false") or (so and "cinnamon" not in so.lower()) \
                    or f.stem.startswith(("cinnamon-", "mint")) or f.stem in ja or not e.get("Exec"):
                saida.pop(f.stem, None)
                continue
            saida[f.stem] = {"id": f.stem, "nome": e.get("Name[pt_BR]", e.get("Name", f.stem)), "icone": e.get("Icon", ""), "arquivo": str(f)}
    return sorted(saida.values(), key=lambda a: a["nome"].lower())


def adicionar(ident: str) -> None:
    app = next(a for a in instalados() if a["id"] == ident)
    c, e = _ler(Path(app["arquivo"]))
    for secao in c.sections():
        if secao != "Desktop Entry":
            c.remove_section(secao)
    c.remove_option("Desktop Entry", "Actions")
    c["Desktop Entry"][MARCA] = "true"
    c["Desktop Entry"]["X-GNOME-Autostart-enabled"] = "true"
    DELE.mkdir(parents=True, exist_ok=True)
    with open(DELE / f"{ident}.desktop", "w", encoding="utf-8") as f:
        c.write(f, space_around_delimiters=False)


def tirar(ident: str) -> None:
    """Só o que ele mesmo adicionou."""
    f = DELE / f"{ident}.desktop"
    _, e = _ler(f)
    if e is not None and MARCA in e:
        f.unlink()
