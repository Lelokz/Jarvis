"""O Léo está no PC? (14/11/2026: o pedido do grupo é falado pra ele só se ele estiver.)

Pelo tempo sem mexer no mouse e no teclado (a extensão de descanso de tela do X).
Sem o X (ou sem a extensão): "não sei" vira "não está" (a notificação do app avisa igual).
"""
from __future__ import annotations

PARADO_S = 5 * 60


def segundos_parado() -> float | None:
    try:
        from Xlib import display
        from Xlib.ext import screensaver
        d = display.Display()
        try:
            return d.screen().root.screensaver_query_info().idle / 1000.0
        finally:
            d.close()
    except Exception:  # noqa: BLE001
        return None


def no_pc(limite_s: float = PARADO_S) -> bool:
    parado = segundos_parado()
    return parado is not None and parado < limite_s
