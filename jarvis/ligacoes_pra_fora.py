"""A NOVA liga pra fora (13/12/2026, fase 4, etapa 5, pedido do Léo).

- Pra alguém: só quando o Léo manda, só pra quem está na lista de conhecidos dele (a mesma do
  privado), no máximo LIMITE_DIA ligações por dia (contando as pra ele), e quem não atende não
  é chamado de novo (ela avisa e ele decide). Ela passa o recado por voz e a resposta da pessoa
  volta pra ele por mensagem.
- Pro Léo: só urgente (alguém da família procurando ele, problema sério no PC). No horário de
  silêncio, só EMERGÊNCIA de verdade (alguém da família em perigo, algo que precisa dele naquele
  exato momento); problema de PC nunca é emergência. A mensagem vai SEMPRE (ela é silenciosa).

Horário de silêncio (só pra ligação; mensagem pode a qualquer hora):
- todo dia: 23h às 6h;
- de segunda a sexta, no ano letivo (15/02 a 15/12, menos as férias de 10/07 a 30/07):
  7h ao meio-dia (escola) e 19h às 22h (SENAI).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ESTADO = Path.home() / ".local/share/jarvis/ligacoes-feitas.json"
LIMITE_DIA = 5


def ano_letivo(d: dt.date) -> bool:
    if (d.month, d.day) < (2, 15) or (d.month, d.day) > (12, 15):
        return False
    return not ((7, 10) <= (d.month, d.day) <= (7, 30))


def em_silencio(agora: dt.datetime) -> bool:
    h = agora.hour
    if h >= 23 or h < 6:
        return True
    if agora.weekday() < 5 and ano_letivo(agora.date()):
        return 7 <= h < 12 or 19 <= h < 22
    return False


def _feitas(estado_arq: Path, hoje: str) -> int:
    try:
        d = json.loads(estado_arq.read_text(encoding="utf-8"))
        return int(d.get(hoje, 0)) if isinstance(d, dict) else 0
    except (OSError, ValueError):
        return 0


def gastar(agora: dt.datetime | None = None, estado_arq: Path = ESTADO) -> bool:
    """Conta uma ligação de hoje. False = já deu o limite do dia (não liga)."""
    hoje = f"{(agora or dt.datetime.now()):%Y-%m-%d}"
    n = _feitas(estado_arq, hoje)
    if n >= LIMITE_DIA:
        return False
    try:
        estado_arq.parent.mkdir(parents=True, exist_ok=True)
        estado_arq.write_text(json.dumps({hoje: n + 1}), encoding="utf-8")
    except OSError:
        pass
    return True


class Chamador:
    """Quem decide e pede a ligação (as ferramentas das NOVAs chamam aqui)."""

    def __init__(self, ligacoes, grupo, avisar, estado_arq: Path = ESTADO) -> None:
        self.ligacoes = ligacoes      # jarvis.grupo.ligacao.Ligacoes (a ponte dela)
        self.grupo = grupo            # o GrupoFamilia do número dela (a lista, os nomes, o dono)
        self.avisar = avisar          # (texto) -> mensagem pro WhatsApp dele (LadoWhats.avisar)
        self.estado_arq = estado_arq
        self.agora = dt.datetime.now  # os testes trocam

    def _jid_do_dono(self) -> str:
        dono = getattr(self.grupo.whatsapp, "dono", None)
        numero = (dono.meu_jid() if dono is not None else "").split("@")[0].split(":")[0]
        return f"{numero}@s.whatsapp.net" if numero else ""

    def pro_leo(self, motivo: str, emergencia: bool, persona: str, quem: str = "") -> str:
        motivo = (motivo or "").strip()
        de = f"{quem}: " if quem else ""
        self.avisar(f"*{'EMERGÊNCIA' if emergencia else 'Urgente'}*\n{de}{motivo}")
        agora = self.agora()
        if em_silencio(agora) and not emergencia:
            return ("Mandei mensagem pra ele. Não liguei: é horário de silêncio dele (aula, SENAI ou noite), "
                    "e ligação nesse horário só em emergência de verdade.")
        jid = self._jid_do_dono()
        if not jid:
            return "Mandei mensagem pra ele. Não deu pra ligar: não achei o número dele."
        if not gastar(agora, self.estado_arq):
            return "Mandei mensagem pra ele. Não liguei: já deu o limite de ligações de hoje."
        # A ligação ainda não conhece a Capri (14/12/2026): quem liga é a Friday (mesma voz).
        persona = "friday" if persona == "capri" else persona
        r = self.ligacoes.ligar(jid, persona, motivo, "", dono=True, ao_terminar=self._depois_do_leo)
        return ("Mandei mensagem e estou ligando pra ele agora." if r == "ligando"
                else f"Mandei mensagem pra ele. A ligação não saiu ({r}).")

    def _depois_do_leo(self, r: dict) -> None:
        if not r.get("atendida"):
            self.avisar("*Ligação*\nTe liguei e tu não atendeu. O motivo está na mensagem de cima.")

    def pra_alguem(self, jid: str, nome: str, recado: str, persona: str) -> str:
        from jarvis.grupo import privado as pv
        tel = jid.split("@")[0].split(":")[0] if jid.endswith("@s.whatsapp.net") else \
            pv.telefone(self.grupo.whatsapp, jid)
        lista = getattr(self.grupo, "_lista", None)
        if not tel or lista is None or not lista.pode(tel):
            return ("Não liguei: essa pessoa não está na lista de conhecidos dele (quem conversou com ele "
                    "este ano). Diga isso a ele.")
        if not gastar(self.agora(), self.estado_arq):
            return "Não liguei: já deu o limite de 5 ligações por dia. Diga isso a ele."
        nome = nome or self.grupo._nome_da_pessoa(f"{tel}@s.whatsapp.net") or "a pessoa"

        def depois(r: dict) -> None:
            if not r.get("atendida"):
                self.avisar(f"*Ligação pra {nome}*\nNão atendeu. Quer que eu tente de novo ou mande por mensagem?")
            elif not r.get("recado_dado"):
                resumo = ""
                try:
                    from jarvis.grupo.familia import Msg
                    resumo = self.grupo._resumo(nome, [Msg("ligação", t, q) for q, t in r.get("conversa") or []])
                except Exception:
                    pass
                self.avisar(f"*Ligação pra {nome}*\nPassei o recado." + (f"\n{resumo}" if resumo else ""))
        persona = "friday" if persona == "capri" else persona   # pros outros a Capri não existe
        r = self.ligacoes.ligar(f"{tel}@s.whatsapp.net", persona, recado, nome, dono=False, ao_terminar=depois)
        if r == "depois":
            return (f"Ligo pra {nome} assim que esta ligação com ele acabar. A resposta chega pra ele por "
                    "mensagem; diga isso numa frase.")
        return (f"Ligando pra {nome} agora. A resposta chega pra ele por mensagem; diga isso numa frase."
                if r == "ligando" else f"A ligação não saiu ({r}). Diga isso a ele.")
