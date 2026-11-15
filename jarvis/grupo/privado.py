"""O privado da NOVA (14/11/2026, pedido do Léo): com o número próprio dela,
as pessoas conversam e pedem coisas no privado, com as mesmas regras do grupo.

Quem pode: só quem conversou com o Léo desde 1º/01/2026 (o banco da ponte
DELE diz). Quem não está na lista: silêncio (não responde, não gasta o limite).
Quem é quem: pelo número (a agenda dele); sem número (o WhatsApp esconde),
pelo que o Léo disser (ele responde pelo app/voz e fica guardado aqui).

Cada pessoa tem uma pasta no HD (memória, recados, estado e os RESUMOS das
conversas, que o Léo lê na aba Memórias). A conversa inteira não é guardada aqui.
Ela nunca fala dos resumos com ninguém (decisão dele).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path

BASE = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/NOVA - Conversas no privado")
DESDE = "2026-01-01"
MEMORIA = "memoria.md"
RESUMOS = "resumos.md"
ESTADO = "estado.json"
QUEM_E = "quem-e.json"          # jid sem número -> telefone que o Léo disse
# Resumo quando a conversa para por este tempo.
PAROU_S = 10 * 60
# O limite do Claude é do dono: por pessoa, por hora.
MAX_POR_HORA = 30


def e_privado(jid: str) -> bool:
    return jid.endswith(("@s.whatsapp.net", "@lid"))


def _chave(telefone_ou_jid: str) -> str:
    return re.sub(r"[^\w.-]", "_", telefone_ou_jid.split("@")[0])


def pasta(telefone_ou_jid: str) -> Path:
    return BASE / _chave(telefone_ou_jid)


# -- quem é ---------------------------------------------------------------------

def _quem_e() -> dict:
    try:
        return json.loads((BASE / QUEM_E).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_quem_e(jid: str, telefone: str) -> None:
    """O Léo disse quem é (pelo app ou pela voz): fica guardado pra sempre."""
    dados = _quem_e()
    dados[jid.split("@")[0]] = "".join(c for c in telefone if c.isdigit())
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE / QUEM_E).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def telefone(nova, jid: str) -> str:
    """O telefone da pessoa (só dígitos), ou "" se o WhatsApp escondeu e o Léo ainda não disse."""
    usuario, _, servidor = jid.partition("@")
    if servidor == "s.whatsapp.net" and usuario.isdigit():
        return usuario
    pn = nova._nomes()[0].get(usuario, "")
    return pn or _quem_e().get(usuario, "")


class Lista:
    """Quem conversou com o Léo desde 2026 (telefones), relida a cada 10 minutos."""

    def __init__(self, dono) -> None:
        self.dono = dono
        self._cache: tuple[float, set[str]] | None = None

    def telefones(self) -> set[str]:
        if self._cache and time.monotonic() - self._cache[0] < 600:
            return self._cache[1]
        linhas = self.dono._consultar(
            "SELECT DISTINCT chat_jid FROM messages WHERE timestamp >= ? AND "
            "(chat_jid LIKE '%@s.whatsapp.net' OR chat_jid LIKE '%@lid')", (DESDE,))
        saida = {self.dono.pessoa(j) for (j,) in linhas}
        saida = {t for t in saida if t.isdigit()}
        meu = self.dono.meu_jid().split("@")[0]
        if meu:
            saida.add(meu)   # o próprio Léo também fala com ela no privado
        self._cache = (time.monotonic(), saida)
        return saida

    def pode(self, tel: str) -> bool:
        return bool(tel) and tel in self.telefones()


# -- o estado de cada conversa --------------------------------------------------

def estado(chave: str) -> dict:
    try:
        return json.loads((pasta(chave) / ESTADO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_estado(chave: str, **mudou) -> dict:
    e = estado(chave) | mudou
    p = pasta(chave)
    p.mkdir(parents=True, exist_ok=True)
    (p / ESTADO).write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    return e


def escolher_persona(chamados: list[str], chave: str) -> str:
    """Quem chamou pelo nome; senão quem a pessoa usou da última vez; na 1ª vez, a Friday."""
    if chamados:
        return chamados[0]
    return estado(chave).get("persona") or "friday"


def guardar_resumo(chave: str, nome: str, texto: str, quando: dt.datetime | None = None) -> Path:
    p = pasta(chave)
    p.mkdir(parents=True, exist_ok=True)
    arq = p / RESUMOS
    quando = quando or dt.datetime.now()
    novo = not arq.exists()
    with arq.open("a", encoding="utf-8") as f:
        if novo:
            f.write(f"# Resumos: {nome}\n\nAs conversas dessa pessoa com a NOVA no privado (a mais nova embaixo).\n")
        f.write(f"\n## {quando:%d/%m/%Y %H:%M}\n{texto.strip()}\n")
    return arq


# -- quem escreveu sem número (o WhatsApp escondeu): espera o Léo dizer --------------

PENDENTES = "quem-falta.json"


def pendentes() -> dict:
    try:
        return json.loads((BASE / PENDENTES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_pendente(jid: str, perfil: str) -> None:
    dados = pendentes()
    dados[jid] = perfil
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE / PENDENTES).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def resolver_pendente(jid: str, telefone_: str) -> None:
    guardar_quem_e(jid, telefone_)
    dados = pendentes()
    dados.pop(jid, None)
    (BASE / PENDENTES).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
