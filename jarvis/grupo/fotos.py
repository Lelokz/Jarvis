"""As fotos do WhatsApp, para o Jarvis e a Friday verem (08/12/2026).

A foto é baixada pela ponte só quando um dos dois pede (`ver_foto`), diminuída
e apagada do disco na hora: nada fica guardado.
"""

from __future__ import annotations

import base64
import subprocess
from pathlib import Path

# O Pillow é o do sistema (a venv da NOVA não tem), como nas figurinhas.
_DIMINUIR = r'''
import io, sys
from PIL import Image, ImageOps
im = ImageOps.exif_transpose(Image.open(sys.argv[1])).convert("RGB"); im.thumbnail((1568, 1568))
s = io.BytesIO(); im.save(s, "JPEG", quality=85); sys.stdout.buffer.write(s.getvalue())
'''


def codigo(id_msg: str) -> str:
    """O código curto que aparece na conversa: "[image A1B2C3]"."""
    return id_msg[-6:]


def achar(whatsapp, jid: str, cod: str) -> str | None:
    """O id da foto com este código NESTA conversa (sem código, a mais recente)."""
    ids = [str(i) for (i,) in whatsapp._consultar(
        "SELECT id FROM messages WHERE chat_jid = ? AND media_type = 'image' ORDER BY timestamp DESC LIMIT 60", (jid,))]
    cod = cod.strip().strip("[]").removeprefix("image").strip()
    return next((i for i in ids if not cod or codigo(i) == cod), None)


def ver(whatsapp, jid: str, id_msg: str) -> str | None:
    """A foto em base64 (JPEG), ou None se não deu para baixar ou abrir."""
    caminho = whatsapp.baixar(jid, id_msg)
    if not caminho:
        return None
    try:
        r = subprocess.run(["/usr/bin/python3", "-I", "-c", _DIMINUIR, caminho], capture_output=True, timeout=30)
        return base64.b64encode(r.stdout).decode() if r.returncode == 0 and r.stdout else None
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        Path(caminho).unlink(missing_ok=True)
