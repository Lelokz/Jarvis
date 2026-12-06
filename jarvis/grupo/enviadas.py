"""O que o Jarvis e a Friday mandaram em cada conversa (06/12/2026).

O Léo: o nome na frente só quando precisa, não em toda mensagem. Sem o nome,
o que diz que a mensagem é deles (e não do Léo, que usa o mesmo número) é este
registro: o id que o WhatsApp deu. O texto é anotado ANTES de mandar, para o
caso de a ponte mandar e não devolver o id (demorou, caiu).

Também é daqui que sai a parte deles na conversa: a ponte não guarda o que ela
mesma manda.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from jarvis import memorias

ARQUIVO = "enviadas.json"
MAXIMO = 400
# Parada por mais que isto, quem volta a falar diz o nome de novo.
PARADA_S = 30 * 60
# Sem id, a mensagem é reconhecida pelo texto igual, até este tempo de diferença.
PERTO_S = 10 * 60
_trava = threading.RLock()


def _caminho(jid: str) -> Path:
    return memorias.pasta_do_grupo(jid) / ARQUIVO


def todas(jid: str) -> list[dict]:
    try:
        dados = json.loads(_caminho(jid).read_text(encoding="utf-8"))
        return dados if isinstance(dados, list) else []
    except (OSError, ValueError):
        return []


def _gravar(jid: str, lista: list[dict]) -> None:
    c = _caminho(jid)
    c.parent.mkdir(parents=True, exist_ok=True)
    temp = c.with_suffix(".novo")
    temp.write_text(json.dumps(lista[-MAXIMO:], ensure_ascii=False), encoding="utf-8")
    temp.replace(c)


def anotar(jid: str, persona: str, texto: str, tipo: str = "texto") -> str:
    """Antes de mandar. Devolve a chave para `confirmar` ou `desfazer`."""
    chave = str(time.time_ns())
    with _trava:
        _gravar(jid, todas(jid) + [{"chave": chave, "id": "", "persona": persona, "texto": texto,
                                    "tipo": tipo, "quando": time.time()}])
    return chave


def confirmar(jid: str, chave: str, id_msg: str) -> None:
    with _trava:
        lista = todas(jid)
        for e in lista:
            if e.get("chave") == chave:
                e["id"] = id_msg
        _gravar(jid, lista)


def falhou(jid: str, chave: str) -> None:
    """Não saiu (ou não deu para saber): não conta como dita, mas o texto continua
    reconhecido se ela aparecer."""
    with _trava:
        lista = todas(jid)
        for e in lista:
            if e.get("chave") == chave:
                e["falhou"] = True
        _gravar(jid, lista)


def ditas(jid: str) -> list[dict]:
    return [e for e in todas(jid) if not e.get("falhou")]


def precisa_do_nome(jid: str, persona: str, agora: float | None = None) -> bool:
    """O nome vai na frente quando ela entra na conversa, quando troca quem fala e
    quando a conversa ficou parada. Figurinha não diz quem é: não conta."""
    agora = time.time() if agora is None else agora
    faladas = [e for e in ditas(jid) if e.get("tipo") != "figurinha"]
    if not faladas:
        return True
    ultima = faladas[-1]
    return ultima.get("persona") != persona or agora - float(ultima.get("quando") or 0) > PARADA_S


def de_quem(lista: list[dict], id_msg: str, texto: str, quando: float) -> str | None:
    """A persona que mandou esta mensagem do número, ou None (é do Léo)."""
    for e in reversed(lista):
        if id_msg and e.get("id") == id_msg:
            return e.get("persona")
    for e in reversed(lista):
        if not e.get("id") and texto and e.get("texto") == texto \
                and abs(quando - float(e.get("quando") or 0)) < PERTO_S:
            return e.get("persona")
    return None
