"""A pasta de cada grupo no HD (14/11/2026, pedido do Léo).

"Friday, cria a pasta do grupo do IFA": uma pasta nova no HD, só daquele grupo. O que
está nela o grupo pode pedir ("manda o trabalho") e o que o grupo manda ("guarda isso")
cai nela. É a ÚNICA porta do grupo pro PC: nada fora dela, nada de outro grupo.

Regras (combinadas com ele):
- qualquer um do grupo cria a pasta (é nova, não mexe em nada dele);
- o Léo põe arquivos pela NOVA do PC (cópia; aqui fica anotado de onde veio);
- o grupo guarda e pega, mas nunca apaga nem substitui (mesmo nome → "nome (2)");
- nada que chega é aberto ou rodado (sem permissão de executar);
- até 1 GB por arquivo e 10 GB por pasta (e o HD nunca fica com menos de 5 GB livres);
- o original mudou depois da cópia: a NOVA do PC pergunta a ele se atualiza; a cópia
  velha só é trocada com o sim dele.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import threading
from pathlib import Path

BASE = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Grupos do WhatsApp")
MAPA = ".pastas.json"          # jid -> nome da pasta (o grupo pode mudar de nome)
META = ".nova.json"            # dentro de cada pasta: de onde veio cada arquivo
LIMITE_ARQUIVO = 1 << 30       # 1 GB
LIMITE_PASTA = 10 << 30        # 10 GB
LIVRE_MINIMO = 5 << 30         # o HD dele nunca fica com menos que isso
_trava = threading.RLock()


class PastaErro(Exception):
    """Um não com motivo (vai pra quem pediu explicar do jeito dela)."""


def _ler(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temp = caminho.with_suffix(".tmp")
    temp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(caminho)


def _nome_limpo(nome: str) -> str:
    nome = re.sub(r"[/\\\x00-\x1f]", " ", nome).strip().lstrip(".").strip()
    return re.sub(r"\s+", " ", nome)[:80] or "Grupo"


def pasta(jid: str) -> Path | None:
    """A pasta do grupo, ou None se ainda não foi criada."""
    with _trava:
        nome = _ler(BASE / MAPA).get(jid)
        if not nome:
            return None
        p = BASE / nome
        return p if p.is_dir() else None


def criar(jid: str, nome_do_grupo: str) -> tuple[Path, bool]:
    """(pasta, já existia)."""
    with _trava:
        existente = pasta(jid)
        if existente is not None:
            return existente, True
        mapa = _ler(BASE / MAPA)
        base = _nome_limpo(nome_do_grupo)
        nome, n = base, 2
        usados = set(mapa.values())
        while nome in usados or (BASE / nome).exists():
            nome, n = f"{base} ({n})", n + 1
        (BASE / nome).mkdir(parents=True)
        mapa[jid] = nome
        _gravar(BASE / MAPA, mapa)
        return BASE / nome, False


def achar_grupo(busca: str) -> list[tuple[str, Path]]:
    """Pelo nome (ou jid): as pastas que batem. Pro PC ("põe na pasta do IFA")."""
    from jarvis.nucleo.atalhos import normalizar
    alvo = normalizar(busca)
    saida = []
    for jid, nome in _ler(BASE / MAPA).items():
        if busca == jid or alvo and alvo in normalizar(nome):
            if (BASE / nome).is_dir():
                saida.append((jid, BASE / nome))
    return saida


def todas() -> list[tuple[str, Path]]:
    return [(j, BASE / n) for j, n in _ler(BASE / MAPA).items() if (BASE / n).is_dir()]


def _arquivos(p: Path) -> list[Path]:
    return sorted((f for f in p.iterdir() if f.is_file() and not f.name.startswith(".")),
                  key=lambda f: f.name.lower())


def uso(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def _cabe(p: Path, tamanho: int) -> None:
    if tamanho > LIMITE_ARQUIVO:
        raise PastaErro(f"o arquivo tem {tamanho / (1 << 30):.1f} GB e o limite é 1 GB por arquivo")
    if uso(p) + tamanho > LIMITE_PASTA:
        raise PastaErro("a pasta do grupo chegou no limite de 10 GB")
    if shutil.disk_usage(BASE).free - tamanho < LIVRE_MINIMO:
        raise PastaErro("o HD do Léo está quase cheio")


def _livre(p: Path, nome: str) -> Path:
    """Nunca substitui: "trabalho.pdf" já existe → "trabalho (2).pdf"."""
    nome = _nome_limpo(Path(nome).name)
    alvo = p / nome
    stem, suf, n = alvo.stem, alvo.suffix, 2
    while alvo.exists():
        alvo, n = p / f"{stem} ({n}){suf}", n + 1
    return alvo


def _sem_executar(f: Path) -> None:
    try:
        os.chmod(f, 0o644)
    except OSError:
        pass


def _agora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def por(jid: str, origem: Path, atualizar: bool = False) -> tuple[Path, bool]:
    """O Léo (pela NOVA do PC) põe um arquivo dele na pasta: (onde ficou, era atualização).
    `atualizar`: troca a cópia antiga que veio desse mesmo original (só com o sim dele)."""
    with _trava:
        p = pasta(jid)
        if p is None:
            raise PastaErro("esse grupo ainda não tem pasta")
        origem = origem.expanduser().resolve()
        if not origem.is_file():
            raise PastaErro(f"não achei o arquivo {origem}")
        meta = _ler(p / META)
        arqs = meta.setdefault("arquivos", {})
        antiga = next((n for n, d in arqs.items() if d.get("origem") == str(origem) and (p / n).is_file()), None)
        tamanho = origem.stat().st_size
        _cabe(p, tamanho - ((p / antiga).stat().st_size if antiga and atualizar else 0))
        alvo = p / antiga if antiga and atualizar else _livre(p, origem.name)
        shutil.copy2(origem, alvo)
        _sem_executar(alvo)
        arqs[alvo.name] = {"origem": str(origem), "mtime_origem": origem.stat().st_mtime,
                           "quem": "Léo", "quando": _agora()}
        _gravar(p / META, meta)
        return alvo, bool(antiga and atualizar)


def guardar(jid: str, baixado: Path, nome: str, quem: str) -> Path:
    """O que alguém do grupo mandou ("guarda isso"): copia do download da ponte pra pasta."""
    with _trava:
        p = pasta(jid)
        if p is None:
            raise PastaErro("esse grupo ainda não tem pasta")
        _cabe(p, baixado.stat().st_size)
        alvo = _livre(p, nome or baixado.name)
        shutil.copyfile(baixado, alvo)
        _sem_executar(alvo)
        meta = _ler(p / META)
        meta.setdefault("arquivos", {})[alvo.name] = {"origem": None, "quem": quem, "quando": _agora()}
        _gravar(p / META, meta)
        return alvo


def _mudou(d: dict) -> bool:
    origem = d.get("origem")
    if not origem:
        return False
    try:
        return Path(origem).stat().st_mtime > float(d.get("mtime_origem") or 0) + 1
    except OSError:
        return False


def listar(jid: str) -> list[dict]:
    """Os arquivos da pasta: nome, tamanho, quando entrou, quem pôs e se o original mudou."""
    p = pasta(jid)
    if p is None:
        return []
    arqs = _ler(p / META).get("arquivos", {})
    saida = []
    for f in _arquivos(p):
        d = arqs.get(f.name, {})
        saida.append({"nome": f.name, "tamanho": f.stat().st_size,
                      "quando": d.get("quando") or dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds"),
                      "quem": d.get("quem") or "?", "original_mudou": _mudou(d)})
    return saida


def para_mandar(jid: str, nome: str) -> Path:
    """O caminho de um arquivo DESTA pasta (nada fora dela)."""
    p = pasta(jid)
    if p is None:
        raise PastaErro("esse grupo ainda não tem pasta")
    nome = Path(nome).name
    if not nome or nome.startswith("."):
        raise PastaErro("esse arquivo não está na pasta do grupo")
    alvo = (p / nome).resolve()
    if alvo.parent != p.resolve() or not alvo.is_file():
        raise PastaErro("esse arquivo não está na pasta do grupo")
    return alvo


def tirar(jid: str, nome: str) -> None:
    """Só o Léo (pela NOVA do PC): vai pra lixeira."""
    import subprocess
    alvo = para_mandar(jid, nome)
    with _trava:
        r = subprocess.run(["gio", "trash", str(alvo)], capture_output=True, timeout=30)
        if r.returncode != 0:
            raise PastaErro("não consegui mandar pra lixeira")
        meta = _ler(alvo.parent / META)
        meta.get("arquivos", {}).pop(alvo.name, None)
        _gravar(alvo.parent / META, meta)


def mudados() -> list[dict]:
    """Cópias cujo original o Léo mexeu depois, e que ela ainda não perguntou (uma vez por mudança)."""
    saida = []
    with _trava:
        for jid, p in todas():
            meta = _ler(p / META)
            for nome, d in meta.get("arquivos", {}).items():
                if (p / nome).is_file() and _mudou(d):
                    atual = Path(d["origem"]).stat().st_mtime
                    if float(d.get("perguntado") or 0) < atual:
                        saida.append({"jid": jid, "pasta": p.name, "nome": nome, "origem": d["origem"],
                                      "mtime": atual})
    return saida


def marcar_perguntado(itens: list[dict]) -> None:
    with _trava:
        for it in itens:
            p = BASE / it["pasta"]
            meta = _ler(p / META)
            d = meta.get("arquivos", {}).get(it["nome"])
            if d is not None:
                d["perguntado"] = it["mtime"]
                _gravar(p / META, meta)
