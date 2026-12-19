"""python -m jarvis.som [som|programas|avisos]"""

import sys

from jarvis.som.janela import abrir

ABAS = {"som": 0, "programas": 1, "avisos": 2}
sys.exit(abrir(ABAS.get(sys.argv[1] if len(sys.argv) > 1 else "som", 0)))
