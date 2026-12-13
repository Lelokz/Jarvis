"""Os avisos que iam pro app e agora vão como mensagem da NOVA pro WhatsApp dele (13/12/2026,
fase 4, etapa 4). Aqui só os que nascem de um estado olhado de tempos em tempos (o laço do
assistente chama a cada 30 s): o limite do Claude e o backup do mês. Os outros (avisos dos
grupos, pedidos dos amigos, lembretes) mandam direto de onde nascem.

São avisos de FUNÇÃO: o texto é fixo de propósito (não é a NOVA conversando).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ESTADO = Path.home() / ".local/share/jarvis/avisos-whats.json"
LIMITE = 0.9              # avisa uma vez quando passa disto (por janela do limite)
BACKUP_A_PARTIR_DAS = 9   # o backup roda de madrugada: a mensagem espera a manhã
BACKUP_NOVO_DIAS = 3      # backup mais velho que isso já não é novidade

JANELAS = {"cinco_horas": "das 5 horas", "semana": "da semana"}
DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _ler(arq: Path) -> dict:
    try:
        d = json.loads(arq.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(arq: Path, d: dict) -> None:
    try:
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def limite(uso: dict, estado_arq: Path = ESTADO) -> list[str]:
    """`uso`: o Agente.uso ({"semana": {"uso": 0-1, "volta_em": época}, ...})."""
    estado = _ler(estado_arq)
    avisos = []
    for chave, nome in JANELAS.items():
        j = uso.get(chave) or {}
        try:
            valor, volta = float(j.get("uso")), float(j.get("volta_em") or 0)
        except (TypeError, ValueError):
            continue
        if valor < LIMITE or estado.get(f"limite_{chave}") == volta:
            continue
        estado[f"limite_{chave}"] = volta
        quando = ""
        if volta:
            v = dt.datetime.fromtimestamp(volta)
            quando = f" Renova {DIAS[v.weekday()]} às {v:%H:%M}."
        avisos.append(f"*Limite do Claude*\nO limite {nome} está em {round(valor * 100)}%.{quando}")
    if avisos:
        _gravar(estado_arq, estado)
    return avisos


def backup(agora: dt.datetime | None = None, estado_arq: Path = ESTADO, backup_arq: Path | None = None) -> str | None:
    """O resultado do backup do mês, uma vez só (separado do "contado" do bom dia)."""
    agora = agora or dt.datetime.now()
    if agora.hour < BACKUP_A_PARTIR_DAS:
        return None
    if backup_arq is None:
        from jarvis.monitor import backup as b
        backup_arq = b.ESTADO
    r = _ler(backup_arq)
    quando = str(r.get("quando") or "")
    estado = _ler(estado_arq)
    if not quando or estado.get("backup") == quando:
        return None
    estado["backup"] = quando
    _gravar(estado_arq, estado)
    try:
        if agora - dt.datetime.fromisoformat(quando) > dt.timedelta(days=BACKUP_NOVO_DIAS):
            return None   # velho (ex.: o de antes deste aviso existir): só marca
    except ValueError:
        return None
    if r.get("ok"):
        return f"*Backup da NOVA*\nO backup de {r.get('mes', 'este mês')} foi feito: {r.get('mb')} MB no Drive."
    return f"*Backup da NOVA*\nO backup deste mês NÃO foi feito: {r.get('erro', 'erro desconhecido')}."
