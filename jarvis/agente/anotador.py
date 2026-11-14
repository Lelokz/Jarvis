"""O anotador (14/11/2026, pedido do Léo): igual ao app do Claude, a NOVA decide SOZINHA o
que vale lembrar de cada conversa, sem ele pedir. "Ela tem que pensar: será que vale a pena
salvar essa receita de bolo? Vai que ele pede pra eu lembrar."

Quando a conversa acaba (ela dorme), o Sonnet lê o pedaço novo da conversa junto com o que
já está guardado e devolve o que vale guardar. Fica em segundo plano: não gasta a vez dela
nem atrasa nada. Onde vai cada coisa:

- sobre o Léo           -> casa/CLAUDE.md, seção "O que eu sei do Léo" (ela lê em toda conversa)
- sobre uma pessoa      -> memorias/pessoas/<nome>.md
- o resto que vale ter  -> memorias/guardado.md ("Coisas que eu guardei": receita, número
                           de algo, combinado com data, ideia dele...)

Ele vê e edita tudo na aba Memórias. Nunca guarda senha, código de acesso nem dado de
cartão; nunca mexe na REGRA Nº 1.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import unicodedata
from pathlib import Path

from jarvis import memorias
from jarvis.agente import lembrar
from jarvis.agente.triagem import ler_json

ESTADO = memorias.BASE / "anotador.json"
GUARDADO = memorias.PASTA / "guardado.md"
SECAO_LEO = "## O que eu sei do Léo"
_trava = threading.Lock()

INSTRUCOES = """Você é a memória da NOVA, a assistente por voz do Léo (16 anos, Florianópolis).
Você lê o pedaço NOVO de uma conversa dele com a NOVA e decide, sozinho, o que vale GUARDAR
pra ela lembrar depois, do jeito que o app do Claude faz com a memória dele.

Vale guardar (o que ele pode querer de novo, ou que ajuda a NOVA a conhecer ele):
- fatos sobre ele: gostos, rotina, escola, planos, pessoas da vida dele, o que ele decidiu;
- coisas sobre outras pessoas que ele contou (a namorada, a mãe, um amigo);
- informação que ele pode pedir depois: receita, medida, nome de algo, um passo a passo que
  deu certo, um combinado com data, uma ideia dele;
- correção: se algo que já está guardado mudou, troque (campo "troca" com o trecho antigo).

NÃO vale guardar:
- pedido do momento que acabou ali ("abre o VS Code", "que horas são", "toca música");
- o que JÁ está guardado (mesmo dito com outras palavras);
- conversa de teste, papo sem conteúdo, o que a NOVA disse sem ele confirmar;
- senha, código, número de cartão, documento: NUNCA.
Na dúvida entre guardar ou não algo que ele PODE pedir de novo, guarde (curto).

Cada item: uma frase curta e clara, em português, com a data quando importa
(hoje é {hoje}). "onde": "leo" (sobre ele), "pessoa" (com "pessoa": o nome) ou "guardado"
(o resto). Responda SÓ com JSON:
{{"guardar": [{{"onde": "leo"|"pessoa"|"guardado", "pessoa": "", "texto": "...", "troca": ""}}]}}
Nada pra guardar: {{"guardar": []}}"""


def _estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar_estado(d: dict) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _slug(nome: str) -> str:
    t = unicodedata.normalize("NFD", nome.strip().lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:40] or "pessoa"


def _secao_leo(texto: str) -> str:
    i = texto.find(SECAO_LEO)
    if i < 0:
        return ""
    j = texto.find("\n## ", i + len(SECAO_LEO))
    return texto[i: j if j > 0 else len(texto)]


def _ja_guardado(casa: Path) -> str:
    partes = []
    claude = casa / "CLAUDE.md"
    if claude.exists():
        partes.append(_secao_leo(claude.read_text(encoding="utf-8")))
    if GUARDADO.exists():
        partes.append(GUARDADO.read_text(encoding="utf-8"))
    if memorias.PESSOAS.is_dir():
        for arq in sorted(memorias.PESSOAS.glob("*.md")):
            partes.append(arq.read_text(encoding="utf-8")[:1500])
    return "\n\n".join(p for p in partes if p.strip())[:12000]


_SEGREDO = re.compile(r"\b(senha|password|cvv|c[oó]digo de (seguran|acesso|verifica)|token)\b|\b\d{4}[ .-]?\d{4}[ .-]?\d{4}[ .-]?\d{4}\b",
                      re.IGNORECASE)


def _aplicar(casa: Path, itens: list) -> list[str]:
    """Escreve os itens nos arquivos certos. Devolve o que foi guardado (pra registro)."""
    feitos = []
    for it in itens[:8]:
        if not isinstance(it, dict):
            continue
        texto = " ".join(str(it.get("texto") or "").split())[:300]
        troca = " ".join(str(it.get("troca") or "").split())
        onde = str(it.get("onde") or "")
        if len(texto) < 4 or _SEGREDO.search(texto) or "REGRA Nº 1" in texto.upper():
            continue
        linha = f"- {texto}"
        if onde == "leo":
            arq = casa / "CLAUDE.md"
            atual = arq.read_text(encoding="utf-8") if arq.exists() else f"{SECAO_LEO}\n"
            if SECAO_LEO not in atual:
                atual = atual.rstrip() + f"\n\n{SECAO_LEO}\n"
            if troca and troca in atual and troca not in atual[:atual.find(SECAO_LEO)]:
                # só troca dentro da seção dele (nunca na REGRA Nº 1 lá em cima)
                atual = atual.replace(troca, texto, 1)
            else:
                i = atual.find(SECAO_LEO)
                j = atual.find("\n## ", i + len(SECAO_LEO))
                fim = j if j > 0 else len(atual)
                atual = atual[:fim].rstrip() + "\n" + linha + "\n" + atual[fim:]
            arq.write_text(atual, encoding="utf-8")
        elif onde == "pessoa" and str(it.get("pessoa") or "").strip():
            nome = " ".join(str(it["pessoa"]).split())[:40]
            memorias.PESSOAS.mkdir(parents=True, exist_ok=True)
            arq = memorias.PESSOAS / f"{_slug(nome)}.md"
            atual = arq.read_text(encoding="utf-8") if arq.exists() else f"# {nome}\n"
            atual = atual.replace(troca, texto, 1) if troca and troca in atual else atual.rstrip() + "\n" + linha + "\n"
            arq.write_text(atual, encoding="utf-8")
        else:
            GUARDADO.parent.mkdir(parents=True, exist_ok=True)
            atual = GUARDADO.read_text(encoding="utf-8") if GUARDADO.exists() else "# Coisas que eu guardei\n"
            atual = atual.replace(troca, texto, 1) if troca and troca in atual else atual.rstrip() + "\n" + linha + "\n"
            GUARDADO.write_text(atual, encoding="utf-8")
        feitos.append(f"{onde}: {texto}")
    return feitos


def anotar(casa: Path, sessao: str, pensar) -> list[str]:
    """Lê o pedaço novo da conversa `sessao` e guarda o que vale. `pensar(sistema, pedido)`."""
    if not sessao:
        return []
    with _trava:
        estado = _estado()
        conversa = lembrar.conversas(casa).get(sessao)
        if conversa is None:
            return []
        _titulo, falas = conversa
        ja = int(estado.get(sessao, 0))
        novas = falas[ja:]
        if not any(f.quem == "Léo" for f in novas):
            return []
        antes = falas[max(0, ja - 4): ja]

        def linha(f):
            return f"{f.quem}: {' '.join(f.texto.split())[:1200]}"
        pedido = ("O QUE JÁ ESTÁ GUARDADO:\n" + (_ja_guardado(casa) or "(nada)") +
                  "\n\n" + ("UM POUCO DE ANTES (contexto, já foi lido):\n" + "\n".join(map(linha, antes)) + "\n\n"
                            if antes else "") +
                  "O PEDAÇO NOVO DA CONVERSA:\n" + "\n".join(map(linha, novas[-60:])))
        hoje = dt.date.today().strftime("%d/%m/%Y")
        try:
            resposta = pensar(INSTRUCOES.format(hoje=hoje), pedido)
        except Exception as e:  # noqa: BLE001 - sem rede/limite: tenta de novo na próxima
            print(f"  anotador: {e}", flush=True)
            return []
        itens = ler_json(resposta).get("guardar")
        feitos = _aplicar(casa, itens if isinstance(itens, list) else [])
        estado[sessao] = len(falas)
        _gravar_estado(estado)
        return feitos


def anotar_depois(casa: Path, sessao: str, pensar, ao_terminar=None) -> None:
    """Em segundo plano (a NOVA não espera)."""
    def ir():
        feitos = anotar(casa, sessao, pensar)
        if ao_terminar is not None:
            ao_terminar(feitos)
    threading.Thread(target=ir, daemon=True, name="anotador").start()


def pendentes(casa: Path, dias: int = 2, maximo: int = 6) -> list[str]:
    """As conversas dos últimos `dias` com pedaço que o anotador ainda não leu (o PC
    desligou antes dela dormir, a conversa foi pelo celular...). As mais novas primeiro."""
    estado = _estado()
    limite = dt.datetime.now().timestamp() - dias * 86400
    saida = []
    for ident, (_t, falas) in lembrar.conversas(casa).items():
        if falas and falas[-1].quando >= limite and len(falas) > int(estado.get(ident, 0)) \
                and any(f.quem == "Léo" for f in falas[int(estado.get(ident, 0)):]):
            saida.append((falas[-1].quando, ident))
    return [i for _q, i in sorted(saida, reverse=True)[:maximo]]


def em_dia(casa: Path, pensar, sem: str = "") -> None:
    """Ao ligar: lê as pendentes, uma por vez, em segundo plano."""
    def ir():
        for ident in pendentes(casa):
            if ident != sem:
                anotar(casa, ident, pensar)
    threading.Thread(target=ir, daemon=True, name="anotador-em-dia").start()
