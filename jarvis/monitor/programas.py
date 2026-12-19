"""Os programas abertos e os em segundo plano, um por linha (o Brave são 14 processos, uma linha só).

Cada processo pertence ao programa que abriu ele, subindo pelos pais. Tem janela =
aberto; sem janela = segundo plano. O que é do Linux vira uma linha só, sem botão.
"""

from __future__ import annotations

import configparser
import os
import re
import signal
import subprocess
import time
from pathlib import Path

PAGINA = os.sysconf("SC_PAGE_SIZE")
GIB = 1024 ** 3
CASA = Path.home()
EU = os.getuid()
PROJETO = Path(__file__).resolve().parents[2]
ESPERA_FECHAR = 6      # s: passou disso, a linha oferece o "Forçar"
VALE_PSS = 8           # s que a memória medida de um processo continua valendo

PASTAS = (Path("/usr/share/applications"), Path("/var/lib/flatpak/exports/share/applications"),
          CASA / ".local/share/flatpak/exports/share/applications", CASA / ".local/share/applications")

SISTEMA = "Linux e Mint"
# Abrem os outros programas, mas não são donos deles.
LANCADORES = {"systemd", "cinnamon", "cinnamon-sessio", "cinnamon-launch", "lightdm", "dbus-daemon", "init",
              "nemo-desktop", "csd-media-keys", "xdg-desktop-por", "flatpak-session"}
# Programas com nome próprio que o .desktop não dá: começo do processo → (nome, ícone).
APELIDOS = {
    "brave": ("Brave", "brave-browser"), "code": ("Visual Studio Code", "vscode"),
    "gnome-terminal-": ("Terminal", "org.gnome.Terminal"), "steam": ("Steam", "steam"), "steamwebhelper": ("Steam", "steam"),
    "nemo": ("Arquivos", "folder"), "mintUpdate": ("Atualizações do Mint", "mintupdate"), "mintreport-tray": ("Avisos do sistema", "mintreport"),
    "sticky": ("Notas", "sticky"), "evolution-alarm": ("Lembretes do calendário", "org.gnome.Evolution-alarm-notify"),
    "warpinator": ("Warpinator", "org.x.Warpinator"),
    "agy": ("Antigravity", "antigravity"), "ollama": ("Ollama", "janela-do-ollama"), "whatsapp-bridge": ("NOVA", "jarvis-atomo"),
}
# Serviços de outro usuário (root) que o Léo reconhece: aparecem, mas sem botão (pedem senha).
SERVICOS = {"hamachid": ("Hamachi", "haguichi"), "ollama": ("Ollama", "janela-do-ollama"), "teamviewerd": ("TeamViewer", "teamviewer"),
            "dockerd": ("Docker", "docker"), "touchegg": ("Gestos do touchpad", "input-touchpad")}
# Têm .desktop, mas são peças do Mint.
PECAS = {"cinnamon", "cinnamon-killer-daemon", "csd-", "ibus", "xdg-", "at-spi", "gvfs", "evolution-source", "evolution-calen",
         "evolution-addre", "nvidia-settings", "pulseaudio", "pipewire", "wireplumber", "nm-applet", "polkit"}
NAO_E_PROGRAMA = {"env", "sh", "bash", "flatpak", "pkexec", "python", "python3", "cinnamon-settings", "cinnamon-dbus-command",
                  "steam", "gtk-launch", "xdg-open", "nohup", "java"}
JOGO_STEAM = re.compile(r"steamapps/common/([^/\"]+)/")
NAO_E_JOGO = re.compile(r"^(Proton|SteamLinuxRuntime|Steamworks)")


def _desktops() -> tuple[dict, dict]:
    por_exe, por_id = {}, {}
    for pasta in PASTAS:
        for f in pasta.glob("*.desktop") if pasta.is_dir() else ():
            c = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                c.read(f, encoding="utf-8")
                e = c["Desktop Entry"]
            except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
                continue
            app = (e.get("Name[pt_BR]", e.get("Name", f.stem)), e.get("Icon", ""))
            por_id[f.stem] = app
            exe = os.path.basename((e.get("Exec", "").replace('"', "").split() or [""])[0])
            if exe and exe not in NAO_E_PROGRAMA and e.get("NoDisplay", "").lower() != "true":
                por_exe.setdefault(exe, app)
    return por_exe, por_id


def _icones_steam() -> dict[str, str]:
    """Pasta do jogo → ícone, pelos manifestos da Steam."""
    saida = {}
    bibliotecas = [CASA / ".steam/debian-installation/steamapps", *Path("/mnt").glob("*/SteamLibrary/steamapps")]
    for b in bibliotecas:
        for f in b.glob("appmanifest_*.acf"):
            try:
                m = re.search(r'"installdir"\s+"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if m:
                saida[m[1]] = "steam_icon_" + f.stem.split("_")[1]
    return saida


class Janelas:
    """As janelas da tela e de qual processo é cada uma (o X diz o pid certo até dos flatpaks)."""

    def __init__(self) -> None:
        self.d = None
        try:
            from Xlib import display
            self.d = display.Display()
            self.raiz = self.d.screen().root
        except Exception:      # sem tela: tudo aparece como segundo plano
            self.d = None

    def ler(self) -> dict[int, list[tuple[int, str]]]:
        """{pid: [(janela, classe)]}"""
        if self.d is None:
            return {}
        from Xlib import X, error
        from Xlib.ext import res
        a = self.d.get_atom
        saida: dict[int, list] = {}
        try:
            lista = self.raiz.get_full_property(a("_NET_CLIENT_LIST"), X.AnyPropertyType)
        except Exception:
            return {}
        fora = {a("_NET_WM_WINDOW_TYPE_DESKTOP"), a("_NET_WM_WINDOW_TYPE_DOCK")}
        for w in (lista.value if lista else ()):
            try:
                j = self.d.create_resource_object("window", w)
                tipo = j.get_full_property(a("_NET_WM_WINDOW_TYPE"), X.AnyPropertyType)
                if tipo and fora & set(tipo.value):
                    continue
                classe = (j.get_wm_class() or ("", ""))[1]
                r = self.d.res_query_client_ids([{"client": w, "mask": res.LocalClientPIDMask}])
                pid = next((i.value[0] for i in r.ids if i.value), 0)
            except (error.XError, AttributeError, IndexError):
                continue       # fechou no meio da leitura
            if pid:
                saida.setdefault(pid, []).append((w, classe))
        return saida

    def fechar(self, janelas: list[int]) -> None:
        """O mesmo que clicar no X de cada janela."""
        if self.d is None:
            return
        from Xlib import X
        from Xlib.protocol import event
        for w in janelas:
            ev = event.ClientMessage(window=self.d.create_resource_object("window", w),
                                     client_type=self.d.get_atom("_NET_CLOSE_WINDOW"), data=(32, [X.CurrentTime, 2, 0, 0, 0]))
            self.raiz.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        self.d.flush()


def _matar(pid: int, inicio: int, sinal: int) -> None:
    """Só se ainda é o mesmo processo (o Linux reaproveita os números)."""
    try:
        if _estat(pid)[2] == inicio and pid != os.getpid():
            os.kill(pid, sinal)
    except (OSError, ValueError, IndexError):
        pass


def _estat(pid: int) -> tuple[str, int, int, int]:
    """(nome, pai, quando começou, tempo de processador)"""
    s = Path(f"/proc/{pid}/stat").read_text()
    fim = s.rindex(")")
    c = s[fim + 2:].split()
    return s[s.index("(") + 1:fim], int(c[1]), int(c[19]), int(c[11]) + int(c[12])


class Programas:
    def __init__(self) -> None:
        self.por_exe, self.por_id = _desktops()
        self.icones_steam = _icones_steam()
        self.janelas = Janelas()
        self._fixo: dict[tuple, dict] = {}    # o que não muda num processo
        self._cpu: dict[tuple, int] = {}
        self._total = 0
        self._mem: dict[tuple, tuple] = {}
        self._grupos: dict[str, dict] = {}
        self._fechando: dict[str, dict] = {}

    # ---- ler ----

    def _processos(self) -> dict[int, dict]:
        agora, saida = time.monotonic(), {}
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            pid = int(d)
            try:
                comm, pai, inicio, cpu = _estat(pid)
                chave = (pid, inicio)
                f = self._fixo.get(chave)
                if f is None or f["comm"] != comm:     # o nome muda quando o processo vira outro programa
                    cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
                    uid = os.stat(f"/proc/{pid}").st_uid
                    f = self._fixo[chave] = {"comm": comm, "cmd": cmd, "uid": uid, "chave": chave,
                                             "cg": Path(f"/proc/{pid}/cgroup").read_text() if uid == EU else ""}
                if not f["cmd"]:
                    continue                            # peça do próprio kernel
                residente, compartilhado = (int(x) * PAGINA for x in Path(f"/proc/{pid}/statm").read_text().split()[1:3])
                saida[pid] = {**f, "pid": pid, "pai": pai, "cpu": cpu, "mem": self._memoria(pid, chave, residente, compartilhado, f["uid"], agora)}
            except (OSError, ValueError, IndexError):
                continue
        vivos = {x["chave"] for x in saida.values()}
        for guardado in (self._fixo, self._mem):
            for k in [k for k in guardado if k not in vivos and k not in self._cpu]:
                del guardado[k]
        return saida

    def _memoria(self, pid, chave, residente, compartilhado, uid, agora) -> int:
        """PSS: a memória dividida entre processos conta uma vez só. Medir é caro, então vale uns segundos."""
        so_dele = max(0, residente - compartilhado)
        if uid != EU or residente < 12 * 1024 ** 2:
            return so_dele
        antes = self._mem.get(chave)
        if antes and agora - antes[0] < VALE_PSS and abs(residente - antes[1]) < 0.1 * residente:
            return antes[2]
        try:
            m = re.search(r"^Pss:\s+(\d+)", Path(f"/proc/{pid}/smaps_rollup").read_text(), re.M)
            valor = int(m[1]) * 1024 if m else so_dele
        except OSError:
            valor = so_dele
        self._mem[chave] = (agora, residente, valor)
        return valor

    def _dono(self, pid: int, p: dict, janelas: dict, feito: dict) -> tuple[str, str]:
        """(nome, ícone) do programa; ("", "") = é do Linux."""
        if pid in feito:
            return feito[pid]
        feito[pid] = ("", "")        # corta volta infinita
        x = p[pid]
        exe = os.path.basename(x["cmd"].split()[0])
        r = self._por_ele_mesmo(x, exe)
        if r is None:
            pai = p.get(x["pai"])
            if pai and pai["uid"] == x["uid"] and pai["comm"] not in LANCADORES:
                r = self._dono(x["pai"], p, janelas, feito)
                r = r if r[0] else None
        if r is None and pid in janelas and x["uid"] == EU:    # ninguém conhece, mas tem janela
            classe = janelas[pid][0][1] or x["comm"]
            r = self.por_id.get(classe) or (classe, classe.lower())
        feito[pid] = r or ("", "")
        return feito[pid]

    def de(self, pid: int) -> tuple[str, str]:
        """(nome, ícone) do programa dono de um processo só, sem ler o PC inteiro."""
        p, um = {}, pid
        while um > 1 and um not in p:
            try:
                comm, pai, _, _ = _estat(um)
                uid = os.stat(f"/proc/{um}").st_uid
                p[um] = {"comm": comm, "pai": pai, "uid": uid, "cmd": Path(f"/proc/{um}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip() or comm,
                         "cg": Path(f"/proc/{um}/cgroup").read_text() if uid == EU else ""}
            except (OSError, ValueError, IndexError):
                break
            um = pai
        return self._dono(pid, p, {}, {}) if pid in p else ("", "")

    def _por_ele_mesmo(self, x: dict, exe: str) -> tuple[str, str] | None:
        cmd, comm = x["cmd"], x["comm"]
        if x["uid"] != EU:
            return SERVICOS.get(comm) or ("", "")
        m = re.search(r"app-flatpak-(.+?)-\d+\.scope", x["cg"])
        if m:
            ident = m[1].replace("\\x2d", "-")
            return self.por_id.get(ident) or (ident.split(".")[-1], ident)
        jogos = [j for j in JOGO_STEAM.findall(cmd.replace("\\", "/")) if j in self.icones_steam and not NAO_E_JOGO.match(j)]
        if jogos:
            return jogos[-1], self.icones_steam[jogos[-1]]
        if exe.startswith("java") and re.search(r"net\.minecraft|KnotClient|cpw\.mods|\.minecraft|curseforge/minecraft", cmd):
            return "Minecraft", "minecraft-launcher"
        if exe.startswith("python"):
            if "jarvis.monitor --janela" in cmd:
                return "Monitor do Sistema", "jarvis-atomo"
            if "jarvis.youtube" in cmd:
                return "Painel do Canal", "jarvis-atomo"
            if "Janela do Ollama" in cmd:
                return "Ollama", "janela-do-ollama"
            if re.search(r"assistente\.py|servidor_(friday|voz|rvc)\.py|interface\.py|porta_remota\.py|-m jarvis\.", cmd):
                return "NOVA", "jarvis-atomo"
        if any(comm.startswith(c) or exe.startswith(c) for c in PECAS):
            return None
        return APELIDOS.get(exe) or APELIDOS.get(comm) or self.por_exe.get(exe)

    def ler(self) -> dict:
        total = sum(int(v) for v in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9])
        p, janelas, feito, grupos = self._processos(), self.janelas.ler(), {}, {}
        passou, primeira, novo = max(1, total - self._total), not self._total, {}
        for pid, x in p.items():
            nome, icone = self._dono(pid, p, janelas, feito)
            g = grupos.setdefault(nome or SISTEMA, {"nome": nome or SISTEMA, "icone": icone or "linuxmint-logo", "mem": 0.0, "cpu": 0.0,
                                                    "n": 0, "sistema": not nome, "servico": False, "pids": set(), "janelas": []})
            g["mem"] += x["mem"] / GIB
            g["n"] += 1
            g["pids"].add(x["chave"])
            g["servico"] = g["servico"] or (bool(nome) and x["uid"] != EU)
            g["janelas"] += [w for w, _ in janelas.get(pid, ())]
            if not primeira:
                g["cpu"] += 100 * max(0, x["cpu"] - self._cpu.get(x["chave"], x["cpu"])) / passou
            novo[x["chave"]] = x["cpu"]
        self._cpu, self._total, self._grupos = novo, total, grupos
        self._conferir_fechando()
        limpo = [{k: v for k, v in g.items() if k not in ("pids", "janelas")} | {"aberto": bool(g["janelas"]), "estado": self._estado(g["nome"])}
                 for g in grupos.values()]
        limpo.sort(key=lambda g: -g["mem"])
        return {"abertos": [g for g in limpo if g["aberto"] and not g["sistema"]],
                "fundo": [g for g in limpo if not g["aberto"] and not g["sistema"]],
                "sistema": [g for g in limpo if g["sistema"]]}

    # ---- fechar ----

    def _estado(self, nome: str) -> str:
        f = self._fechando.get(nome)
        return "" if f is None else "travado" if time.monotonic() > f["ate"] else "fechando"

    def _conferir_fechando(self) -> None:
        for nome, f in list(self._fechando.items()):
            g = self._grupos.get(nome)
            # Fechou: as janelas sumiram (pode seguir em segundo plano) ou os processos de então morreram.
            if g is None or (f["janelas"] and not g["janelas"]) or not (f["pids"] & g["pids"]):
                del self._fechando[nome]

    def fechar(self, nome: str) -> bool:
        g = self._grupos.get(nome)
        if not g or g["sistema"] or g["servico"]:
            return False
        self._fechando[nome] = {"ate": time.monotonic() + ESPERA_FECHAR, "janelas": bool(g["janelas"]), "pids": set(g["pids"])}
        if g["janelas"]:
            self.janelas.fechar(g["janelas"])
        elif nome == "NOVA":
            self._fechando[nome]["ate"] += 15      # ela se despede dos programas dela antes
            subprocess.Popen([str(PROJETO / "jarvis.sh"), "--desligar"], cwd=PROJETO, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            for pid, inicio in g["pids"]:
                _matar(pid, inicio, signal.SIGTERM)
        return True

    def forcar(self, nome: str) -> bool:
        g = self._grupos.get(nome)
        if not g or g["sistema"] or g["servico"]:
            return False
        for pid, inicio in g["pids"]:
            _matar(pid, inicio, signal.SIGKILL)
        self._fechando[nome] = {"ate": time.monotonic() + ESPERA_FECHAR, "janelas": False, "pids": set(g["pids"])}
        return True
