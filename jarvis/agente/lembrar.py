"""Lembrar das conversas (14/11/2026, pedido do Léo: "lembra daquilo?" e ela dizia que não
lembrava, porque só olhava a memória escrita).

Cada conversa é um arquivo do Claude Code em ~/.claude/projects/<casa>/<id>.jsonl. Aqui elas
viram falas (quando, quem, texto), num índice que só relê o arquivo que mudou, e a busca
devolve os trechos que mais batem com o que ele perguntou, com um pouco de antes e depois.
Só leitura: nunca mexe nos arquivos.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from jarvis.agente.sessoes import CALADO, _sem_cabecalho

PROJETOS = Path.home() / ".claude" / "projects"
# Palavras que não ajudam a achar nada.
_VAZIAS = set("""a o as os um uma uns umas de do da dos das em no na nos nas por pra pro para com sem
que se e eu tu ele ela voce você me te lhe isso isto aquilo aquela aquele essa esse esta este
la lá ai aí ja já nao não sim mais muito pouco foi era ser ter tem tinha ta tá to tô vai vou
sobre qual quais como quando onde porque lembra lembrar lembro falei falou disse conversa
conversamos aquela coisa negocio negócio""".split())


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _palavras(busca: str) -> list[str]:
    return [p for p in re.findall(r"[\w]+", _norm(busca)) if len(p) >= 3 and p not in _VAZIAS]


@dataclass
class Fala:
    quando: float
    quem: str      # "Léo" ou "NOVA"
    texto: str


_cache: dict[Path, tuple[float, str, list[Fala]]] = {}   # arquivo -> (mtime, título, falas)


def _pasta(casa: Path) -> Path:
    return PROJETOS / re.sub(r"[^A-Za-z0-9]", "-", str(casa))


def _quando(e: dict) -> float:
    try:
        return dt.datetime.fromisoformat(str(e.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _ler(arquivo: Path) -> tuple[str, list[Fala]]:
    titulo, falas = "", []
    for linha in arquivo.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            e = json.loads(linha)
        except ValueError:
            continue
        if e.get("type") in ("custom-title", "summary"):
            titulo = str(e.get("customTitle") or e.get("summary") or titulo)
            continue
        if e.get("isSidechain") or e.get("type") not in ("user", "assistant"):
            continue
        conteudo = (e.get("message") or {}).get("content")
        if e["type"] == "user":
            if isinstance(conteudo, list):
                texto = "\n".join(b.get("text", "") for b in conteudo if isinstance(b, dict) and b.get("type") == "text")
            else:
                texto = str(conteudo or "")
            if not texto.strip() or texto.lstrip().startswith(("[sistema", "<")):
                continue
            limpo = _sem_cabecalho(texto)
            if limpo:
                falas.append(Fala(_quando(e), "Léo", limpo))
        elif isinstance(conteudo, list):
            for b in conteudo:
                if isinstance(b, dict) and b.get("type") == "text":
                    t = b.get("text", "").strip()
                    if t and not t.endswith(CALADO):
                        falas.append(Fala(_quando(e), "NOVA", t))
    if not titulo and falas:
        titulo = next((f.texto for f in falas if f.quem == "Léo"), "")[:80]
    return " ".join(titulo.split())[:100], falas


def conversas(casa: Path) -> dict[str, tuple[str, list[Fala]]]:
    """id -> (título, falas), de todas as conversas da casa (o índice só relê o que mudou)."""
    saida = {}
    for arquivo in _pasta(casa).glob("*.jsonl"):
        try:
            mtime = arquivo.stat().st_mtime
        except OSError:
            continue
        guardado = _cache.get(arquivo)
        if guardado is None or guardado[0] != mtime:
            try:
                titulo, falas = _ler(arquivo)
            except OSError:
                continue
            guardado = (mtime, titulo, falas)
            _cache[arquivo] = guardado
        if guardado[2]:
            saida[arquivo.stem] = (guardado[1], guardado[2])
    return saida


def _data(texto: str, fim: bool = False) -> float | None:
    """'13/11', '13/11/2026', '2026-11-13', 'hoje', 'ontem' -> época (início ou fim do dia)."""
    t = _norm(texto.strip())
    hoje = dt.date.today()
    d = None
    if t == "hoje":
        d = hoje
    elif t == "ontem":
        d = hoje - dt.timedelta(days=1)
    elif m := re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t):
        ano = int(m[3]) if m[3] else hoje.year
        d = dt.date(ano + 2000 if ano < 100 else ano, int(m[2]), int(m[1]))
    elif m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t):
        d = dt.date(int(m[1]), int(m[2]), int(m[3]))
    if d is None:
        return None
    return dt.datetime.combine(d, dt.time.max if fim else dt.time.min).timestamp()


def _quando_texto(q: float) -> str:
    return dt.datetime.fromtimestamp(q).strftime("%d/%m/%Y %H:%M") if q else "?"


def procurar(casa: Path, busca: str, desde: str = "", ate: str = "", quantas: int = 6,
             sem: str = "") -> str:
    """Os trechos das conversas antigas que mais batem com `busca` (palavras, sem acento).
    `desde`/`ate`: datas ('13/11', 'ontem'). `sem`: a conversa atual (já está na cabeça dela)."""
    palavras = _palavras(busca)
    ini, fim = _data(desde) if desde else None, _data(ate, fim=True) if ate else None
    achados = []   # (nota, quando, id, índice)
    for ident, (titulo, falas) in conversas(casa).items():
        if ident == sem:
            continue
        t_tit = _norm(titulo)
        for i, f in enumerate(falas):
            if (ini and f.quando < ini) or (fim and f.quando > fim):
                continue
            t = _norm(f.texto)
            if palavras:
                bate = sum(1 for p in palavras if re.search(r"\b" + re.escape(p[:max(4, len(p) - 2)]), t))
                if not bate:
                    continue
                nota = bate / len(palavras) + 0.15 * sum(1 for p in palavras if p in t_tit)
            else:
                nota = 0.01      # só por data: pega o que tiver no dia
            achados.append((nota, f.quando, ident, i))
    if not achados:
        return "Nada nas conversas antigas com isso" + (f" (procurei: {', '.join(palavras)})" if palavras else "") + "."
    achados.sort(key=lambda a: (a[0], a[1]), reverse=True)
    todas = conversas(casa)
    partes, vistos = [], set()
    for nota, quando, ident, i in achados:
        if len(partes) >= quantas:
            break
        if any(ident == v[0] and abs(i - v[1]) <= 3 for v in vistos):
            continue
        vistos.add((ident, i))
        titulo, falas = todas[ident]
        trecho = []
        for f in falas[max(0, i - 2): i + 3]:
            texto = " ".join(f.texto.split())
            trecho.append(f"  {f.quem}: {texto[:400] + ('…' if len(texto) > 400 else '')}")
        partes.append(f"[{_quando_texto(quando)} · conversa \"{titulo}\" · id={ident}]\n" + "\n".join(trecho))
    return "\n\n".join(partes)


def ler(casa: Path, ident: str, perto: str = "", limite: int = 8000) -> str:
    """Uma conversa antiga inteira (ou o pedaço em volta de `perto`)."""
    c = conversas(casa).get(ident)
    if c is None:
        return "Não achei essa conversa."
    titulo, falas = c
    linhas = [f"{_quando_texto(f.quando)} {f.quem}: {' '.join(f.texto.split())}" for f in falas]
    texto = "\n".join(linhas)
    if perto:
        alvo = _norm(perto)
        i = next((k for k, f in enumerate(falas) if alvo in _norm(f.texto)), None)
        if i is not None:
            texto = "\n".join(linhas[max(0, i - 6): i + 10])
    if len(texto) > limite:
        texto = texto[:limite] + "\n…(continua; peça com `perto` o pedaço que quer)"
    return f"Conversa \"{titulo}\":\n{texto}"
