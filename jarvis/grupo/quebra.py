"""Nada de textão (06/12/2026, o Lucas e o Léo): uma resposta grande sai em até
quatro mensagens, uma embaixo da outra, com um tempinho entre elas."""

from __future__ import annotations

import re

MAX_MENSAGENS = 4
GRANDE = 220      # uma mensagem maior que isto, sem ser lista, é quebrada
_ITEM = re.compile(r"^\s*([-•*]\s|\d+\s*[.)ºª-]\s)", re.M)
_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[^\s\d])")


def e_lista(texto: str) -> bool:
    """Lista, receita, passo a passo: fica numa mensagem só."""
    return len(_ITEM.findall(texto)) >= 2


def _partir(texto: str) -> list[str]:
    if len(texto) <= GRANDE or e_lista(texto):
        return [texto]
    pedacos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    if len(pedacos) == 1:
        pedacos = [p.strip() for p in _FRASE.split(texto) if p.strip()]
        return _juntar(pedacos, max(2, min(MAX_MENSAGENS, -(-len(texto) // GRANDE))), " ")
    return [q for p in pedacos for q in _partir(p)]


def _juntar(pedacos: list[str], quantas: int, cola: str) -> list[str]:
    """Junta vizinhos (sempre o par mais curto) até sobrar `quantas`."""
    pedacos = list(pedacos)
    while len(pedacos) > quantas:
        i = min(range(len(pedacos) - 1), key=lambda k: len(pedacos[k]) + len(pedacos[k + 1]))
        pedacos[i:i + 2] = [pedacos[i] + cola + pedacos[i + 1]]
    return pedacos


def mensagens(partes: list[str] | str) -> list[str]:
    partes = [partes] if isinstance(partes, str) else partes
    limpas = [str(p).strip() for p in partes if str(p or "").strip()]
    return _juntar([q for p in limpas for q in _partir(p)], MAX_MENSAGENS, "\n")


def espera(texto: str) -> float:
    """Quanto esperar antes de mandar este pedaço (como quem digita): 1 a 4 s."""
    return max(1.0, min(4.0, len(texto) / 40))
