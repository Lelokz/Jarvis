"""A tela de bloqueio do PC: saber se está bloqueada, bloquear e desbloquear.

Desbloquear não precisa da senha: a sessão é do próprio usuário, e o Linux
deixa ele mesmo destravar. Até 12/12/2026 só pelo `desbloqueio.py`, depois do
Sim no app (23/10/2026: a voz pode ser imitada ou gravada). Desde 13/12/2026
(fase 4, decisão do Léo): mensagem escrita do número dele ou a voz reconhecida
como dele desbloqueiam direto; outra voz, só com o sim dele por escrito no
WhatsApp (jarvis/liberacao.py).

No Windows: bloquear e saber se está bloqueada, sim; desbloquear, não (lá só
com a senha, o Windows não deixa programa nenhum destravar).
"""

from __future__ import annotations

import os
import shutil
import subprocess

WINDOWS = os.name == "nt"


def _rodar(*comando: str) -> str:
    try:
        r = subprocess.run(comando, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _sessao() -> str:
    """O id da sessão gráfica (logind) do usuário."""
    if os.environ.get("XDG_SESSION_ID"):
        return os.environ["XDG_SESSION_ID"]
    usuario = os.environ.get("USER", "")
    for linha in _rodar("loginctl", "list-sessions", "--no-legend").splitlines():
        partes = linha.split()
        if len(partes) >= 3 and partes[2] == usuario:
            tipo = _rodar("loginctl", "show-session", partes[0], "-p", "Type", "--value")
            if tipo in ("x11", "wayland"):
                return partes[0]
    return ""


def _bloqueada_windows() -> bool:
    # Com a tela bloqueada, a área de trabalho de entrada é a do Windows (a da senha):
    # quem não é ela não consegue trocar para lá.
    import ctypes
    u = ctypes.windll.user32
    mesa = u.OpenInputDesktop(0, False, 0x0100)   # DESKTOP_SWITCHDESKTOP
    if not mesa:
        return True
    livre = u.SwitchDesktop(mesa)
    u.CloseDesktop(mesa)
    return not livre


def bloqueada() -> bool:
    if WINDOWS:
        return _bloqueada_windows()
    for destino, caminho in (("org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver"),
                             ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver")):
        saida = _rodar("gdbus", "call", "--session", "--dest", destino, "--object-path", caminho,
                       "--method", f"{destino}.GetActive")
        if saida:
            return "true" in saida
    sessao = _sessao()
    return bool(sessao) and _rodar("loginctl", "show-session", sessao, "-p", "LockedHint",
                                   "--value") == "yes"


def bloquear() -> None:
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return
    if shutil.which("cinnamon-screensaver-command"):
        subprocess.run(["cinnamon-screensaver-command", "--lock"], timeout=10, check=False)
    else:
        subprocess.run(["loginctl", "lock-session", _sessao()], timeout=10, check=False)


def desbloquear() -> bool:
    """Só depois das travas (ver o topo). True se destravou."""
    if WINDOWS:
        return False
    sessao = _sessao()
    if sessao:
        subprocess.run(["loginctl", "unlock-session", sessao], timeout=10, check=False)
    if shutil.which("cinnamon-screensaver-command") and bloqueada():
        subprocess.run(["cinnamon-screensaver-command", "--deactivate"], timeout=10, check=False)
    return not bloqueada()
