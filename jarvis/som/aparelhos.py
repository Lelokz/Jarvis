"""Lê e muda o som do PC pelas ferramentas do próprio sistema (pactl, pw-metadata, gsettings).

São os mesmos ajustes da tela do Mint e do ícone do painel: mudou aqui, mudou lá.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

CHEIO = 65536                      # 100% no PulseAudio
EU_MESMO = "nova.som"              # marca os sons desta janela, para ela não se listar
AMBIENTE = {**os.environ, "LC_ALL": "C.UTF-8"}
MAX_AMPLIFICADO = 150              # o mesmo teto do Mint
CHAVE_AVISOS = "restore.stream.Output/Audio.media.role:Notification"
DO_SISTEMA = {"org.PulseAudio.pavucontrol", "org.cinnamon", "org.gnome.VolumeControl", EU_MESMO}
ORDEM = ("caixa", "microfone", "fone", "monitor", "webcam")
FABRICAS = {"GSM": "LG", "SAM": "Samsung", "AOC": "AOC", "DEL": "Dell", "ACR": "Acer", "PHL": "Philips", "AUS": "Asus", "BNQ": "BenQ", "HWP": "HP", "SNY": "Sony"}

_S, _D = "org.cinnamon.sounds", "org.cinnamon.desktop.sound"
# id, nome na tela, onde fica a opção
AVISOS = [("login", "Ligar o PC", _S), ("logout", "Desligar ou sair", _S), ("notification", "Chegou uma notificação", _S),
          ("volume-sound", "Mudar o volume", _D), ("plug", "Conectar um aparelho", _S), ("unplug", "Desconectar um aparelho", _S),
          ("switch", "Trocar de área de trabalho", _S), ("tile", "Encaixar a janela num lado", _S), ("map", "Abrir janela", _S),
          ("close", "Fechar janela", _S), ("minimize", "Minimizar janela", _S), ("maximize", "Maximizar janela", _S),
          ("unmaximize", "Desmaximizar janela", _S)]


def rodar(*args: str) -> str:
    r = subprocess.run(args, capture_output=True, text=True, timeout=8, env=AMBIENTE)
    if r.returncode:
        raise OSError(f"{args[0]} {args[1] if len(args) > 1 else ''}: {r.stderr.strip()[:200]}")
    return r.stdout


# ---- nomes que dá pra entender ----

def monitores() -> list[tuple[str, str]]:
    """[(marca, cabo)] das telas ligadas."""
    saida = []
    for d in sorted(Path("/sys/class/drm").glob("card*-*")):
        try:
            if (d / "status").read_text().strip() != "connected":
                continue
            e = (d / "edid").read_bytes()
        except OSError:
            continue
        n = int.from_bytes(e[8:10], "big") if len(e) > 10 else 0
        sigla = "".join(chr(64 + (n >> k & 31)) for k in (10, 5, 0))
        saida.append((FABRICAS.get(sigla, ""), "HDMI" if "-HDMI" in d.name else "DisplayPort"))
    return saida


def webcams() -> set[str]:
    nomes = set()
    for f in Path("/sys/class/video4linux").glob("*/name"):
        try:
            nomes.add(f.read_text().split(":")[0].strip().lower())
        except OSError:
            continue
    return nomes


def _marca(props: dict, tira: str) -> str:
    n = props.get("alsa.card_name") or props.get("node.description") or ""
    n = " ".join(re.sub(tira, " ", n, flags=re.I).split())
    return n[:1].upper() + n[1:]


def _e_fone(props: dict, porta: str, descricao: str) -> bool:
    tudo = f'{props.get("device.form_factor", "")} {props.get("alsa.card_name", "")} {descricao} {porta}'.lower()
    return bool(re.search(r"head(set|phone)|earbud|earphone|fone", tudo))


def nome_saida(props: dict, porta: str, descricao: str, telas: list) -> tuple[str, str, str]:
    """(nome, explicação, desenho)"""
    if "hdmi" in porta or "hdmi" in props.get("node.name", ""):
        marca, cabo = telas[0] if len(telas) == 1 else ("", "HDMI")
        return f"Monitor {marca}".strip(), f"Pelo cabo {cabo}", "monitor"
    if props.get("device.api", "").startswith("bluez") or "bluez" in props.get("node.name", ""):
        return descricao or "Bluetooth", "Bluetooth", "fone" if _e_fone(props, porta, descricao) else "caixa"
    if props.get("device.bus") == "usb":
        if _e_fone(props, porta, descricao):
            sem_fio = re.search("wireless|2.4g", f"{props.get('alsa.card_name', '')} {descricao}", re.I)
            return "Fone sem fio" if sem_fio else "Fone USB", _marca(props, r"wireless|headset|headphones?") or "USB", "fone"
        return _marca(props, "$^") or "Caixa USB", "USB", "caixa"
    if "headphone" in porta:
        return "Fone", "Na frente do PC", "fone"
    if "speaker" in porta:
        return "Alto-falante", "Do próprio PC", "caixa"
    if porta:
        return "Caixa ou fone", "No cabo de trás do PC", "caixa"
    return descricao or "Saída", "Criada por um programa", "caixa"


def nome_entrada(props: dict, porta: str, descricao: str, cameras: set) -> tuple[str, str, str]:
    cartao = props.get("alsa.card_name", "")
    if cartao and cartao.lower() in cameras:
        return "Webcam", _marca(props, "$^"), "webcam"
    if "bluez" in props.get("node.name", "") or (props.get("device.bus") == "usb" and _e_fone(props, porta, descricao)):
        return "Microfone do fone", _marca(props, r"wireless|headset|headphones?") or "Sem fio", "fone"
    if props.get("device.bus") == "usb":
        return f'Microfone {_marca(props, r"microphone|mic\b|usb|audio")}'.strip(), "USB", "microfone"
    for pedaco, nome, diz in (("front-mic", "Microfone da frente", "No cabo da frente do PC"), ("rear-mic", "Microfone de trás", "No cabo de trás do PC"),
                              ("linein", "Entrada de linha", "No cabo de trás do PC"), ("internal", "Microfone", "Do próprio PC")):
        if pedaco in porta:
            return nome, diz, "microfone"
    if porta:
        return "Microfone", "No cabo do PC", "microfone"
    return descricao or "Microfone", "Criado por um programa", "microfone"


# ---- ler ----

def _volume(x: dict) -> float:
    return max((v["value"] for v in x["volume"].values()), default=0) * 100 / CHEIO


def linhas(aparelhos: list[dict], padrao: str, nomear) -> list[dict]:
    """Uma linha por lugar de encaixar que está em uso (a mesma placa pode ter fone na frente e caixa atrás)."""
    saida = []
    for a in aparelhos:
        props = {"node.name": a["name"], **a["properties"]}
        if a["name"] == "auto_null":
            continue                    # a saída de mentira de quando não há nenhuma
        portas = [p["name"] for p in a.get("ports", ()) if p["availability"] != "not available"]
        ativa = a.get("active_port") or ""
        if a.get("ports") and not portas:
            if a["name"] != padrao:
                continue                # nada encaixado
            portas = [ativa]
        for porta in portas or [""]:
            nome, diz, desenho = nomear(props, porta, a.get("description") or "")
            saida.append({"id": f'{a["name"]}#{porta}', "nome": nome, "diz": diz, "desenho": desenho, "padrao": a["name"] == padrao and porta in ("", ativa),
                          "volume": _volume(a), "mudo": a["mute"], "equilibrio": round(50 + 50 * float(a.get("balance") or 0)),
                          "aparelho": a["name"], "indice": a["index"], "canais": len(a["volume"]), "ativa": porta in ("", ativa)})
    return saida


class Som:
    def __init__(self) -> None:
        self._donos: dict = {}
        self._textos: dict[int, dict] = {}
        self._programas = None
        self._ordem: list[str] = []      # quem apareceu primeiro fica em cima: a linha não pula na mão dele
        self.estado: dict = {"saidas": [], "entradas": [], "tocando": [], "ouvindo": []}

    def ler(self) -> dict:
        # O pactl escreve "(null)" no lugar de todo texto com acento.
        tudo = json.loads(rodar("pactl", "-f", "json", "list").replace('"(null)"', "null"))
        info = json.loads(rodar("pactl", "-f", "json", "info"))
        self._por_nomes(tudo)
        telas, cameras, alvos = monitores(), webcams(), self._alvos()
        fontes = [s for s in tudo["sources"] if s["properties"].get("device.class") != "monitor" and not s["name"].endswith(".monitor")]
        saidas = linhas(tudo["sinks"], info["default_sink_name"], lambda *a: nome_saida(*a, telas))
        entradas = linhas(fontes, info["default_source_name"], lambda *a: nome_entrada(*a, cameras))
        for lista in (saidas, entradas):        # sempre na mesma ordem, não na ordem em que foram ligados
            lista.sort(key=lambda x: (ORDEM.index(x["desenho"]), x["nome"], x["id"]))
        self.estado = {"saidas": saidas, "entradas": entradas,
                       "tocando": self._dos_programas(tudo["sink_inputs"], "sink", saidas, alvos, "t"),
                       "ouvindo": self._dos_programas(tudo["source_outputs"], "source", entradas, alvos, "o")}
        return self.estado

    def _por_nomes(self, tudo: dict) -> None:
        """Os textos com acento que o pactl não soube escrever; o pw-dump sabe. Pergunta uma vez por aparelho."""
        # Os aparelhos com lugar de encaixar ganham nome próprio nosso, nem precisam.
        quem = [x for k in ("sinks", "sources") for x in tudo[k] if not x.get("description") and not x.get("ports")]
        quem += [x for k in ("sink_inputs", "source_outputs") for x in tudo[k] if not x["properties"].get("application.name")]
        faltam = [x for x in quem if x["index"] not in self._textos]
        if faltam:
            try:
                nos = {str(n["id"]): n["info"]["props"] for n in json.loads(rodar("pw-dump")) if (n.get("info") or {}).get("props")}
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                nos = {}
            for x in faltam:
                p = nos.get(str(x["properties"].get("object.id")))
                if p:
                    self._textos[x["index"]] = {k: p.get(k) for k in ("application.name", "node.description", "media.name")}
        for x in quem:
            p = self._textos.get(x["index"], {})
            x["description"] = x.get("description") or p.get("node.description") or ""
            x["properties"].update({k: v for k, v in p.items() if v and not x["properties"].get(k)})

    @staticmethod
    def _alvos() -> dict[str, tuple[str, str]]:
        """{id do som: (tipo, aparelho escolhido só para ele)}"""
        alvos = {}
        for ident, chave, valor in re.findall(r"id:(\d+) key:'(target\.(?:object|node))' value:'([^']*)'", rodar("pw-metadata")):
            if valor not in ("", "-1", "null"):
                alvos[ident] = (chave, valor)
        return alvos

    def _dono(self, props: dict) -> tuple[str, str]:
        if self._programas is None:
            from jarvis.monitor.programas import Programas
            self._programas = Programas()
        pid, binario = int(props.get("application.process.id") or 0), props.get("application.process.binary") or ""
        chave = (pid, binario, props.get("application.name"))
        if chave in self._donos:
            return self._donos[chave]

        def comm(p) -> str:
            try:
                return Path(f"/proc/{p}/comm").read_text().strip() if os.stat(f"/proc/{p}").st_uid == os.getuid() else ""
            except OSError:
                return ""
        # Dentro do flatpak o número é outro: aí procura pelo nome do executável.
        if binario and comm(pid) != binario[:15]:
            pid = next((int(d) for d in os.listdir("/proc") if d.isdigit() and comm(d) == binario[:15]), 0 if not comm(pid) else pid)
        nome, icone = self._programas.de(pid) if pid else ("", "")
        if not nome:
            nome = props.get("application.name") or binario or props.get("media.name") or "Programa"
            icone = props.get("application.icon_name") or binario.lower()
        self._donos[chave] = (nome, icone)
        return nome, icone

    def _dos_programas(self, sons: list[dict], onde: str, lista: list[dict], alvos: dict, letra: str) -> list[dict]:
        """Um programa com vários sons (o Brave tem um por aba) vira uma linha só."""
        grupos: dict[str, dict] = {}
        for s in sons:
            p = s["properties"]
            if p.get("application.id") in DO_SISTEMA or (p.get("media.role") or "").lower() in ("event", "notification"):
                continue
            a = next((x for x in lista if x["indice"] == s[onde] and x["ativa"]), None)
            if letra == "o" and (a is None or s["corked"]):
                continue                 # grava o som do PC, não a voz; ou está parado
            nome, icone = self._dono(p)
            g = grupos.setdefault(nome, {"id": f"{letra}:{nome}", "nome": nome, "icone": icone, "volume": 0, "mudo": True, "pausado": True,
                                         "onde": "", "ondeDesenho": "", "alvo": "", "sons": []})
            g["volume"] = max(g["volume"], min(100, _volume(s)))
            g["mudo"] = g["mudo"] and s["mute"]
            if a and (not g["onde"] or not s["corked"]):
                g["onde"], g["ondeDesenho"] = a["nome"], a["desenho"]
            g["pausado"] = g["pausado"] and s["corked"]
            tipo, valor = alvos.get(str(p.get("object.id")), ("", ""))
            if a and valor:
                g["alvo"] = a["id"]
            g["sons"].append({"indice": s["index"], "objeto": str(p.get("object.id")), "canais": len(s["volume"])})
        for k in grupos:
            if k not in self._ordem:
                self._ordem.append(k)
        return sorted(grupos.values(), key=lambda g: self._ordem.index(g["nome"]))

    # ---- mudar ----

    def _achar(self, ident: str) -> tuple[str, dict]:
        for onde, tipo in (("saidas", "sink"), ("entradas", "source"), ("tocando", "sink-input"), ("ouvindo", "source-output")):
            for x in self.estado[onde]:
                if x["id"] == ident:
                    return tipo, x
        raise KeyError(ident)

    def escolher(self, ident: str) -> None:
        tipo, x = self._achar(ident)
        porta = ident.split("#", 1)[1]
        if porta and not x["ativa"]:
            rodar("pactl", f"set-{tipo}-port", x["aparelho"], porta)
        rodar("pactl", f"set-default-{tipo}", x["aparelho"])

    def volume(self, ident: str, pct: float, equilibrio: float | None = None) -> None:
        tipo, x = self._achar(ident)
        cru = max(0, pct) * CHEIO / 100
        if tipo in ("sink", "source"):
            lado = ((x["equilibrio"] if equilibrio is None else equilibrio) - 50) / 50
            partes = [cru * min(1, 1 - lado), cru * min(1, 1 + lado)] if x["canais"] == 2 else [cru]
            rodar("pactl", f"set-{tipo}-volume", x["aparelho"], *(str(round(v)) for v in partes))
        else:
            for s in x["sons"]:
                rodar("pactl", f"set-{tipo}-volume", str(s["indice"]), str(round(cru)))

    def mudo(self, ident: str, sim: bool) -> None:
        tipo, x = self._achar(ident)
        for quem in [x["aparelho"]] if tipo in ("sink", "source") else [str(s["indice"]) for s in x["sons"]]:
            rodar("pactl", f"set-{tipo}-mute", quem, "1" if sim else "0")

    def mandar(self, ident: str, alvo: str) -> None:
        """Um programa só para outro lugar; "" = volta a seguir o geral."""
        tipo, x = self._achar(ident)
        for s in x["sons"]:
            if alvo:
                rodar("pactl", f"move-{tipo}", str(s["indice"]), self._achar(alvo)[1]["aparelho"])
            else:
                for chave in ("target.node", "target.object"):
                    rodar("pw-metadata", "--", s["objeto"], chave, "-1", "Spa:Id")


# ---- opções e avisos do Mint ----

def amplifica() -> bool:
    return rodar("gsettings", "get", _D, "allow-amplified-volume").strip() == "true"


def por_amplifica(sim: bool) -> None:
    rodar("gsettings", "set", _D, "allow-amplified-volume", "true" if sim else "false")


def avisos() -> list[dict]:
    ligado = dict(re.findall(r"^\S+ (\S+)-enabled (true|false)$", rodar("gsettings", "list-recursively", _S) + rodar("gsettings", "list-recursively", _D), re.M))
    return [{"id": i, "nome": n, "ligado": ligado.get(i) == "true"} for i, n, _ in AVISOS]


def ligar_aviso(ident: str, sim: bool) -> None:
    rodar("gsettings", "set", next(s for i, _, s in AVISOS if i == ident), f"{ident}-enabled", "true" if sim else "false")


def arquivo_do_aviso(ident: str) -> str:
    return rodar("gsettings", "get", next(s for i, _, s in AVISOS if i == ident), f"{ident}-file").strip().strip("'")


def _guardado_avisos() -> dict:
    m = re.search(re.escape(f"key:'{CHAVE_AVISOS}'") + r" value:'(.*?)' type:", rodar("pw-metadata", "-n", "route-settings"))
    return json.loads(m[1]) if m else {"mute": False, "volumes": [1.0, 1.0], "channels": ["FL", "FR"]}


def volume_avisos() -> float:
    d = _guardado_avisos()
    return 0 if d.get("mute") else 100 * max(d.get("volumes") or [1]) ** (1 / 3)


def por_volume_avisos(pct: float) -> None:
    d = _guardado_avisos()
    d["mute"], d["volumes"] = False, [round((max(0, min(100, pct)) / 100) ** 3, 6)] * len(d.get("channels") or [1, 1])
    rodar("pw-metadata", "-n", "route-settings", "0", CHAVE_AVISOS, json.dumps(d), "Spa:String:JSON")
