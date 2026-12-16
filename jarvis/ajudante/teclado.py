"""As teclas de cada letra (16/12/2026, o Léo: "quando ela digita, o PC trava").

Medido na tela dele: cada letra com acento travava o Cinnamon por ~1 segundo, porque a
digitação trocava o mapa do teclado do Linux inteiro a cada ç, ã, é... Uma frase com 9
acentos parou a tela por 7,6 s. Aqui NADA muda o mapa: o acento sai como sai da mão de
uma pessoa, com as teclas que o teclado já tem (AltGr+a = á, til e depois a = ã).

    r = Receitas(); r.atualizar()
    r.de("ã")   # [(49, SHIFT), (38, 0)]   -> tecla do til, depois o a
    r.de("🙂")  # None: não existe tecla (quem chama cola pela área de transferência)
"""
from __future__ import annotations

import ctypes as C
import random
import unicodedata

SHIFT, CAPS, ALTGR = 0x01, 0x02, 0x80
MORTAS = {"̀": 0xfe50, "́": 0xfe51, "̂": 0xfe52, "̃": 0xfe53, "̈": 0xfe57, "̧": 0xfe5b}
SOLTOS = {"`": 0xfe50, "'": 0xfe51, "´": 0xfe51, "^": 0xfe52, "~": 0xfe53, '"': 0xfe57, "¨": 0xfe57}
NOMES = {"€": 0x20ac, "–": 0xaaa, "—": 0xaa9, "“": 0xad2, "”": 0xad3, "‘": 0xad0, "’": 0xad1, "…": 0xaae}


class _Estado(C.Structure):
    _fields_ = [("grupo", C.c_ubyte), ("grupo_travado", C.c_ubyte), ("g_base", C.c_ushort), ("g_latch", C.c_ushort),
                ("mods", C.c_ubyte), ("base", C.c_ubyte), ("latched", C.c_ubyte), ("travados", C.c_ubyte),
                ("resto", C.c_ubyte * 16)]


class Receitas:
    """Quais teclas apertar pra sair cada letra, no teclado que está valendo AGORA."""

    def __init__(self) -> None:
        self.X = C.CDLL("libX11.so.6")
        self.X.XOpenDisplay.restype = C.c_void_p
        self.X.XOpenDisplay.argtypes = [C.c_char_p]
        self.X.XkbGetState.argtypes = [C.c_void_p, C.c_uint, C.c_void_p]
        self.X.XkbLookupKeySym.argtypes = [C.c_void_p, C.c_uint, C.c_uint, C.POINTER(C.c_uint), C.POINTER(C.c_ulong)]
        self.X.XCloseDisplay.argtypes = [C.c_void_p]
        self.tabela: dict[int, tuple[int, int]] = {}

    def atualizar(self, proprio: bool = False) -> None:
        """Lê o teclado de novo (ele pode ter trocado de layout ou ligado o Caps Lock).
        `proprio`: vai digitar pelo teclado DELA, que não tem o Caps Lock nem o layout dele."""
        d = self.X.XOpenDisplay(None)     # conexão nova: o mapa vem fresco, sem tratar avisos
        if not d:
            raise OSError("sem tela X")
        try:
            e = _Estado()
            self.X.XkbGetState(d, 0x100, C.byref(e))
            fixo = 0 if proprio else (e.grupo << 13) | (e.travados & (CAPS | 0x10))
            tabela: dict[int, tuple[int, int]] = {}
            mods, sym = C.c_uint(), C.c_ulong()
            for extra in (0, SHIFT, ALTGR, SHIFT | ALTGR):
                for kc in range(9, 120):     # só o teclado de verdade, sem as teclas de mídia
                    if 79 <= kc <= 91:       # nem o numérico (depende do Num Lock)
                        continue
                    if self.X.XkbLookupKeySym(d, kc, fixo | extra, C.byref(mods), C.byref(sym)) and sym.value:
                        tabela.setdefault(sym.value, (kc, extra))
            self.tabela = tabela
        finally:
            self.X.XCloseDisplay(d)

    @staticmethod
    def _sym(ch: str) -> int:
        return NOMES.get(ch) or (ord(ch) if ord(ch) <= 0xff else 0x01000000 + ord(ch))

    def de(self, ch: str) -> "list[tuple[int, int]] | None":
        if ch == "\n":
            return [self.tabela[0xff0d]]
        if ch == "\t":
            return [self.tabela[0xff09]]
        direta = self.tabela.get(self._sym(ch))
        if direta:
            return [direta]
        espaco = self.tabela.get(0x20)
        if ch in SOLTOS and SOLTOS[ch] in self.tabela and espaco and ch not in "´¨":
            return [self.tabela[SOLTOS[ch]], espaco]
        partes = unicodedata.normalize("NFD", ch)
        if len(partes) == 2 and partes[1] in MORTAS:
            morta, base = self.tabela.get(MORTAS[partes[1]]), self.tabela.get(self._sym(partes[0]))
            if morta and base:
                return [morta, base]
        return None


def pedacos(texto: str, receitas: Receitas) -> "list[tuple[str, list | None]]":
    """O texto em letras com as teclas; o que não tem tecla vem junto, num pedaço só (None)."""
    saida: list[tuple[str, list | None]] = []
    for ch in unicodedata.normalize("NFC", texto).replace("\r\n", "\n").replace("\r", "\n"):
        r = receitas.de(ch)
        if r is None and saida and saida[-1][1] is None:
            saida[-1] = (saida[-1][0] + ch, None)
        else:
            saida.append((ch, r))
    return saida


def ritmo(ch: str, total: int) -> float:
    """A pausa depois de cada letra: de gente digitando rápido. Texto longo vai mais ligeiro."""
    base = 0.055 if total <= 160 else max(0.014, 0.055 * 160 / total)
    pausa = base * random.uniform(0.65, 1.4)
    if ch in " ,":
        pausa += base * random.uniform(0.2, 0.9)
    elif ch in ".!?\n":
        pausa += base * random.uniform(1.0, 2.5)
    return pausa
