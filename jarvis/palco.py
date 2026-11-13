"""O palco do Modo Ajudante (13/11/2026): a ponte entre a ferramenta `palco`
do cérebro e a janela, que é quem desenha (jarvis/interface/qml/Palco.qml).

A ferramenta manda o QML e ESPERA a janela dizer se deu certo: o erro de QML
volta pro Claude corrigir sozinho, sem o Léo ver nada quebrado.
"""
from __future__ import annotations

import json
import threading
import uuid

_esperando: dict[str, list] = {}
_trava = threading.Lock()


def nova_chave() -> str:
    chave = uuid.uuid4().hex[:12]
    with _trava:
        _esperando[chave] = [threading.Event(), ""]
    return chave


def esperar(chave: str, prazo: float = 5.0) -> str | None:
    """None = a janela não respondeu; "" = deu certo; senão, o erro."""
    with _trava:
        item = _esperando.get(chave)
    if item is None:
        return None
    ok = item[0].wait(prazo)
    with _trava:
        _esperando.pop(chave, None)
    return item[1] if ok else None


def chegou(chave: str, erro: str) -> None:
    with _trava:
        item = _esperando.get(chave)
    if item is not None:
        item[1] = erro or ""
        item[0].set()


def qml_texto(texto: str) -> str:
    """Um texto qualquer como literal de string do QML (as aspas do JSON servem)."""
    return json.dumps(texto, ensure_ascii=False)


def nota(titulo: str, texto: str) -> str:
    """O `mostrar` de sempre, virado peça do palco (no ajudante a janela está escondida)."""
    return f"Nota {{ titulo: {qml_texto(titulo)}; texto: {qml_texto(texto)}; largura: 620 }}"
