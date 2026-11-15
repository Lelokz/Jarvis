"""O número próprio da NOVA (14/11/2026, pedido do Léo).

A NOVA ganhou um chip só dela (WhatsApp Business no celular dele, notificações
desligadas). Uma SEGUNDA ponte (a mesma whatsmeow, cópia `ponte-nova`) entra
nesse número como aparelho conectado e fica no HD, porta 8081.

Divisão (decisão dele):
- número do Léo: a NOVA trabalhando POR ELE (avisos, ler, contatos, mandar
  como ele, arquivos). Mandar mensagem = sempre pelo número dele, a não ser
  que ele diga que é pelo número dela.
- número da NOVA: ela falando por ela (grupos, privado, ligações).

Regra dele: NADA disto entra em ação antes de o número dela estar conectado.
`logada()` é a porta: sem a ponte dela logada, tudo segue no número dele.
"""

from __future__ import annotations

from pathlib import Path

import requests

from .whatsapp import WhatsApp

PASTA = Path("/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/NOVA - WhatsApp da NOVA (ponte)")
PORTA = 8081
BANCO = PASTA / "store" / "messages.db"
API = f"http://127.0.0.1:{PORTA}/api/send"


def logada(porta: int = PORTA, pasta: Path = PASTA) -> bool:
    """A ponte da NOVA está de pé e com a conta dela conectada?"""
    if not (pasta / "store" / "whatsapp.db").is_file():
        return False
    try:
        r = requests.get(f"http://127.0.0.1:{porta}/api/estado", timeout=1.5)
        return bool((r.json() if r.content else {}).get("logado"))
    except (requests.RequestException, ValueError):
        return False


class WhatsAppDaNova(WhatsApp):
    """O WhatsApp do número dela. Os nomes vêm da agenda DO LÉO (a dela não tem
    ninguém salvo), e o Léo é reconhecido pelo número dele: aqui as mensagens
    "minhas" são DELA."""

    da_nova = True

    def __init__(self, dono: WhatsApp, banco: Path = BANCO, api: str = API) -> None:
        super().__init__(banco, api, avisar_grupos=True)
        self.dono = dono

    def _nomes(self) -> tuple[dict, dict, dict]:
        lid_pn, pn_nome, lid_nome = super()._nomes()   # o que o número dela sabe (nome de perfil)
        d_lid_pn, d_pn_nome, d_lid_nome = self.dono._nomes()   # a agenda dele ganha
        self._salvos = set(self.dono._salvos)
        return {**lid_pn, **d_lid_pn}, {**pn_nome, **d_pn_nome}, {**lid_nome, **d_lid_nome}

    def e_o_dono(self, remetente: str) -> bool:
        meu = self.dono.meu_jid().split("@")[0]
        usuario = remetente.split("@")[0].split(":")[0]
        if not meu or not usuario:
            return False
        lid_pn = self._nomes()[0]
        return usuario == meu or lid_pn.get(usuario) == meu

    def _sou_eu(self, usuario: str) -> bool:   # nas enquetes: o voto do Léo
        return self.e_o_dono(usuario)
