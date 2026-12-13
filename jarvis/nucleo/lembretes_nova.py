"""Os lembretes do número da NOVA (14/11/2026, pedido do Léo), pela notificação do app
(e do PC):

- A cada 10 dias: abrir o WhatsApp Business no celular. O WhatsApp desconecta a
  ponte se o celular dono ficar 14 dias sem abrir aquela conta. Só depois de o
  número dela estar pareado.
- Todo dia 10 do mês: a assinatura da NOVA (a recarga do chip) pra pagar.

São avisos de FUNÇÃO (o texto é fixo de propósito: não é a NOVA conversando).
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import time
from pathlib import Path

from jarvis.nucleo import whatsapp_nova

ESTADO = whatsapp_nova.PASTA / "lembretes.json"
NOVIDADES = Path.home() / ".local/share/jarvis/novidades.jsonl"
A_CADA_DIAS = 10
DIA_DE_PAGAR = 10
A_PARTIR_DAS = 9   # nada de aviso de madrugada


def _ler(arquivo: Path) -> dict:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def devidos(agora: dt.datetime, estado: dict, pareada: bool) -> tuple[list[tuple[str, str]], dict]:
    """(avisos a dar [(título, texto)], estado novo)."""
    avisos: list[tuple[str, str]] = []
    estado = dict(estado)
    if agora.hour < A_PARTIR_DAS:
        return avisos, estado
    if pareada:
        ultimo = estado.get("abrir")
        if not ultimo:
            estado["abrir"] = agora.isoformat(timespec="minutes")   # conta a partir do pareamento
        elif agora - dt.datetime.fromisoformat(ultimo) >= dt.timedelta(days=A_CADA_DIAS):
            avisos.append(("WhatsApp da NOVA", "Abre o WhatsApp Business no celular uns segundos. Sem isso, "
                                               "o WhatsApp desconecta o número da NOVA."))
            estado["abrir"] = agora.isoformat(timespec="minutes")
    mes = f"{agora:%Y-%m}"
    if agora.day == DIA_DE_PAGAR and estado.get("pagar") != mes:
        avisos.append(("Assinatura da NOVA", "Hoje é dia 10: tem a assinatura da NOVA (o chip dela) pra pagar."))
        estado["pagar"] = mes
    return avisos, estado


def verificar(agora: dt.datetime | None = None, estado_arq: Path = ESTADO, novidades: Path = NOVIDADES,
              tela: bool = True, mandar=None) -> list[tuple[str, str]]:
    """`mandar` (13/12/2026, fase 4): (texto) -> a mensagem da NOVA no WhatsApp dele."""
    agora = agora or dt.datetime.now()
    pareada = (whatsapp_nova.PASTA / "store" / "whatsapp.db").is_file()
    antes = _ler(estado_arq)
    avisos, depois = devidos(agora, antes, pareada)
    for titulo, texto in avisos:
        if mandar is not None:
            mandar(f"*{titulo}*\n{texto}")
        if tela:
            try:
                subprocess.run(["notify-send", "-a", "NOVA", "-i", "jarvis-atomo", titulo, texto],
                               check=False, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
        novidades.touch(mode=0o600, exist_ok=True)
        with novidades.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": time.time_ns() // 1_000_000, "titulo": titulo, "texto": texto,
                                "tipo": "lembrete"}, ensure_ascii=False) + "\n")
    if depois != antes and estado_arq.parent.is_dir():
        estado_arq.write_text(json.dumps(depois, ensure_ascii=False), encoding="utf-8")
    return avisos
