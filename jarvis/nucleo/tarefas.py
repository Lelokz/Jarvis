"""Tarefas com hora marcada (16/12/2026, pedido do Léo): "quero programar a Capri pra fazer o
que eu quiser em tal horário, sem eu ter que chamar ela nesse horário".

Não é uma lista de funções: a tarefa é o pedido dele, do jeito que ele falou, guardado com
a hora. Na hora (uns minutos antes) ela acorda sozinha e faz, com tudo o que já sabe fazer.

Fica no mesmo arquivo dos recados (recados.md), uma linha por tarefa, com a marca:

    - 2026-12-17 04:04 | (Capri) [tarefa] mandar um oi pro senhor Líbio no Loft
    - todo dia 07:00 | (Friday) [tarefa, com voz] contar a previsão do tempo

Recado comum (sem a marca) continua igual: volta na hora e ela fala.

O `Executor` roda dentro do laço da NOVA: acorda ANTES_S antes, desbloqueia o PC, entrega o
pedido, mantém ela calada, e no fim bloqueia de novo e guarda o relatório pra ela contar
quando ele chamar.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import time
from pathlib import Path

from jarvis.nucleo import recados

ANTES_S = 180            # acorda antes: desbloquear, abrir o programa e deixar pronto leva uns 2 min
ATRASO_S = 300           # NOVA desligada na hora: até 5 min depois ainda faz; mais que isso, só conta
LIMITE_S = 15 * 60       # travou: para 15 min depois da hora
NOMES = {"capri": "Capri", "friday": "Friday", "jarvis": "Jarvis"}
_MARCA = re.compile(r"^(?:\((?P<quem>Capri|Friday|Jarvis)\)\s*)?\[tarefa(?P<voz>,\s*com voz)?\]\s*(?P<texto>.+)$", re.I | re.S)


def ler_marca(texto: str) -> "dict | None":
    """"(Capri) [tarefa] mandar oi" → {persona, com_voz, tarefa}; recado comum → None."""
    m = _MARCA.match(texto.strip())
    if not m:
        return None
    return {"persona": (m["quem"] or "Jarvis").lower(), "com_voz": bool(m["voz"]), "tarefa": m["texto"].strip()}


# -- marcar, ver e desmarcar -------------------------------------------------------------

def agendar(arquivo: Path, quando: str, tarefa: str, persona: str = "jarvis", repetir: str = "",
            com_voz: bool = False, agora: dt.datetime | None = None) -> str:
    """Marca e devolve a confirmação. ValueError (com a explicação) se a hora não serve.
    `quando`: "AAAA-MM-DD HH:MM", ou só "HH:MM" (a próxima vez que der essa hora)."""
    agora = agora or dt.datetime.now()
    tarefa = " ".join(tarefa.split())
    if not tarefa:
        raise ValueError("faltou o que fazer")
    m = re.fullmatch(r"\s*(?:(\d{4}-\d{2}-\d{2})[ T])?(\d{1,2}):(\d{2})\s*", quando or "")
    if not m or int(m[2]) > 23 or int(m[3]) > 59:
        raise ValueError("a hora tem que ser AAAA-MM-DD HH:MM (ou só HH:MM)")
    h, mi = int(m[2]), int(m[3])
    marca = f"({NOMES.get(persona, 'Jarvis')}) [tarefa{', com voz' if com_voz else ''}] {tarefa}"
    if repetir.strip():
        dias = repetir.strip().lower()
        comeco = dias if dias.startswith(("todo", "toda")) else f"toda {dias}"
        if dias in ("dia", "todo dia", "todos os dias", "diário", "diario"):
            comeco = "todo dia"
        linha = f"- {comeco} {h:02d}:{mi:02d} | {marca}"
        r = recados._repete(linha)
        if r is None or (comeco != "todo dia" and not re.search(r"dom|seg|ter|qua|qui|sex|s[aá]b", comeco)):
            raise ValueError("repetir tem que ser \"todo dia\" ou os dias (\"seg qua sex\")")
        prox = recados._proxima_vez(r[0], h, mi, agora)
        nome = recados._nome_da_repeticao(r[0])
    else:
        if m[1]:
            try:
                prox = dt.datetime.fromisoformat(f"{m[1]} {h:02d}:{mi:02d}")
            except ValueError:
                raise ValueError("essa data não existe") from None
            if prox <= agora:
                raise ValueError(f"{prox:%d/%m %H:%M} já passou (agora são {agora:%d/%m %H:%M})")
        else:
            prox = agora.replace(hour=h, minute=mi, second=0, microsecond=0)
            prox += dt.timedelta(days=prox <= agora)
        linha, nome = f"- {prox:%Y-%m-%d %H:%M} | {marca}", ""
    with recados._trava:
        texto = arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""
        if linha in texto.splitlines():
            raise ValueError("essa tarefa já está marcada")
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto + ("" if not texto or texto.endswith("\n") else "\n") + linha + "\n", encoding="utf-8")
        if nome:       # a partir de agora: a vez de hoje cedo, que já passou, não conta como perdida
            tocados = _tocados(arquivo) | {recados._id(linha): agora.isoformat()}
            recados._tocados(arquivo).write_text(json.dumps(tocados), encoding="utf-8")
    falta = round((prox - agora).total_seconds() / 60)
    falta = f"{falta} min" if falta < 60 else f"{falta // 60} h {falta % 60:02d} min" if falta < 2880 else f"{falta // 1440} dias"
    return f"Marcado: {prox:%d/%m (%a) %H:%M}{', ' + nome if nome else ''}, daqui a {falta}: {tarefa} [id {recados._id(linha)}]"


def ver(arquivo: Path, feitas: Path) -> str:
    """O que está marcado (tarefas e recados) e as últimas tarefas que ela fez."""
    linhas = [f"- {dt.datetime.fromtimestamp(r['quando']):%d/%m %H:%M}{' (' + r['repete'] + ')' if r['repete'] else ''} "
              f"[{r['tipo']}{', ' + r['quem'] if r['quem'] else ''}, id {r['id']}]: {r['texto']}" for r in recados.listar(arquivo)]
    ultimas = [f"- {f['quando']}: {f['tarefa']} → {'feita' if f['ok'] else 'NÃO deu'}: {f['relato']}" for f in _ler(feitas)[-5:]]
    return ("Marcadas:\n" + ("\n".join(linhas) or "nada") + "\n\nÚltimas tarefas feitas sozinha:\n" + ("\n".join(ultimas) or "nenhuma"))


def _tocados(arquivo: Path) -> dict:
    try:
        return json.loads(recados._tocados(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# -- as que estão chegando ---------------------------------------------------------------

def chegando(arquivo: Path, agora: dt.datetime | None = None, antes_s: int = ANTES_S) -> list[dict]:
    """As tarefas cuja hora está a `antes_s` ou menos. A de uma vez sai do arquivo; a que
    repete fica, e cada vez vem uma só. `perdida`: passou da hora com a NOVA desligada."""
    if not arquivo.is_file():
        return []
    agora = agora or dt.datetime.now()
    saida: list[dict] = []
    with recados._trava:
        try:
            linhas = arquivo.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []
        tocados = _tocados(arquivo)
        ficam, mudou = [], False
        for linha in linhas:
            m = recados._LINHA.match(linha)
            t = ler_marca(m[4]) if m else None
            if t:
                try:
                    quando = dt.datetime.fromisoformat(f"{m[1]} {int(m[2]):02d}:{m[3]}")
                except ValueError:
                    ficam.append(linha); continue
                if quando - dt.timedelta(seconds=antes_s) <= agora:
                    saida.append(t | {"quando": quando, "perdida": (agora - quando).total_seconds() > ATRASO_S})
                    continue
            elif not m and (r := recados._repete(linha)) is not None and (t := ler_marca(r[3])):
                dias, h, mi, _ = r
                i = recados._id(linha)
                for vez in (recados._ultima_vez(dias, h, mi, agora), recados._proxima_vez(dias, h, mi, agora)):
                    passou = (agora - vez).total_seconds()
                    if passou >= -antes_s and tocados.get(i, "") < vez.isoformat() and (passou <= ATRASO_S or i in tocados):
                        saida.append(t | {"quando": vez, "perdida": passou > ATRASO_S})
                        tocados[i] = vez.isoformat()
                        mudou = True
            ficam.append(linha)
        if len(ficam) != len(linhas):
            arquivo.write_text("\n".join(ficam) + ("\n" if ficam else ""), encoding="utf-8")
        if mudou:
            recados._tocados(arquivo).write_text(json.dumps(tocados), encoding="utf-8")
    return sorted(saida, key=lambda t: t["quando"])


# -- o relatório -------------------------------------------------------------------------

def _ler(feitas: Path) -> list[dict]:
    try:
        return json.loads(feitas.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def guardar(feitas: Path, t: dict, ok: bool, relato: str, contada: bool) -> None:
    lista = _ler(feitas) + [{"quando": f"{t['quando']:%d/%m %H:%M}", "persona": t["persona"], "tarefa": t["tarefa"], "ok": ok,
                             "terminou": f"{dt.datetime.now():%H:%M:%S}", "relato": " ".join(relato.split())[:800], "contada": contada}]
    feitas.write_text(json.dumps(lista[-40:], ensure_ascii=False, indent=1), encoding="utf-8")


def por_contar(feitas: Path) -> str:
    """O que ela fez sozinha e ele ainda não soube (e marca como contado)."""
    lista = _ler(feitas)
    novas = [f for f in lista if not f.get("contada")]
    if not novas:
        return ""
    for f in novas:
        f["contada"] = True
    feitas.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    return ("[Enquanto ele não estava, você fez sozinha o que ele tinha deixado com hora marcada. Conte isso pra ele agora, "
            "curto e do teu jeito, junto com o que ele pediu: "
            + " | ".join(f"{f['quando']}, {f['tarefa']}: {'feita às ' + f['terminou'] if f['ok'] else 'NÃO deu certo'}. {f['relato']}"
                         for f in novas) + "]")


# -- quem executa ------------------------------------------------------------------------

def pedido(t: dict, calada: bool, bloqueado: bool, agora: dt.datetime | None = None) -> str:
    """O contexto que chega junto com o pedido dele quando a hora está perto."""
    agora = agora or dt.datetime.now()
    hora = f"{t['quando']:%H:%M}"
    partes = [f"[TAREFA COM HORA MARCADA, que ele deixou contigo pra {t['quando']:%d/%m} às {hora}. Agora são {agora:%H:%M:%S}: "
              "te acordei antes pra dar tempo de preparar. O pedido dele está no fim.]",
              "[Como fazer: prepare tudo até faltar só a última ação (abrir o programa, achar a conversa, escrever o texto, sem enviar). "
              f"A última ação sai na hora certa: numa tela_fazer só, {{\"esperar_ate\":\"{hora}\"}} seguido dela (ex.: {{\"tecla\":\"enter\"}}). "
              f"Pra {hora} não espere de outro jeito. Se já passou da hora, faça direto. Depois olhe a tela e confira que deu certo."]
    if calada:
        partes.append("[Ele NÃO está aí (pode estar dormindo). Você está sem voz, e ninguém responde pergunta: na dúvida, o caminho mais "
                      "seguro; o que não der sem ele, pare ali. Nada de palco. A tua resposta final não é falada: é o relatório "
                      "que você conta quando ele te chamar. Uma ou duas frases: o que fez, a que horas, e se conferiu que deu certo.]")
    if bloqueado:
        partes.append("[O PC estava bloqueado: já desbloqueei, e ele bloqueia sozinho quando você terminar.]")
    return "\n".join(partes)


SEM_ELE = ("(Ele não está aí: esta é uma tarefa com hora marcada. Decida pelo caminho mais seguro; se não der sem ele, "
           "pare e deixe no relatório.)")


class Executor:
    """O lado do corpo. O Ciclo chama `passo()` a cada volta, pergunta `calada` antes de
    falar, e avisa `terminou()` e `ele_chegou()`."""

    def __init__(self, ciclo, casa: Path) -> None:
        self.ciclo = ciclo
        self.arquivo, self.feitas = casa / recados.NOME, casa / "tarefas-feitas.json"
        self._mudo = casa / ".tarefa-calou-o-som"
        self.atual: "dict | None" = None
        self.calada = False
        self.bloquear_no_fim = False
        self.fila: list[dict] = []
        self._proximo = 0.0
        self._parando = self._era_calada = False
        self._som(True)              # a NOVA caiu no meio de uma tarefa: devolve o som

    def passo(self) -> None:
        agora = time.monotonic()
        if agora < self._proximo:
            return
        self._proximo = agora + 1
        if self.atual is not None:
            if not self._parando and (dt.datetime.now() - self.atual["quando"]).total_seconds() > LIMITE_S:
                self._parando = True
                self.ciclo.registrador.registrar_estado("tarefa_parou", motivo="passou de 15 min")
                self.ciclo.agente.interromper()
            return
        for t in chegando(self.arquivo):
            if t["perdida"]:
                self.ciclo.registrador.registrar_estado("tarefa_perdida", tarefa=t["tarefa"][:300])
                guardar(self.feitas, t, False, "Na hora a NOVA estava desligada, então não fiz.", contada=False)
            else:
                self.fila.append(t)
        if not self.fila:
            return
        c = self.ciclo
        falta = (self.fila[0]["quando"] - dt.datetime.now()).total_seconds()
        if c.agente.ocupado or c._pergunta is not None or c._locutor is not None or c.vad.falando:
            if falta > -120:
                return               # termina o que está fazendo com ele primeiro
        elif not c.dormindo and falta > 20:
            return                   # no meio de uma conversa: só perto da hora
        self.comecar(self.fila.pop(0))

    def comecar(self, t: dict) -> None:
        from jarvis.nucleo import tela
        c = self.ciclo
        self.atual, self._parando, self._era_calada = t, False, False
        self.calada = c.dormindo and not t["com_voz"]     # conversando com ele, fala normal
        self.bloquear_no_fim = tela.bloqueada()
        if self.bloquear_no_fim:
            if not tela.desbloquear():
                print("  tarefa marcada: não consegui desbloquear a tela", flush=True)
            if self.calada:
                self._som(False)
        c.registrador.registrar_estado("tarefa_marcada", tarefa=t["tarefa"][:300], quando=t["quando"].isoformat(),
                                       persona=t["persona"], calada=self.calada, estava_bloqueado=self.bloquear_no_fim)
        print(f"  tarefa marcada ({t['quando']:%H:%M}, {t['persona']}): {t['tarefa'][:120]}", flush=True)
        c.fazer_tarefa(t["persona"], t["tarefa"], pedido(t, self.calada, self.bloquear_no_fim),
                       f"Tarefa das {t['quando']:%H:%M}: {t['tarefa']}")

    def ele_chegou(self, certeza: bool = False) -> None:
        """Alguém chamou no meio: volta a voz e o som. `certeza` (a fala é DELE, pela voz ou
        digitada): aí o PC também não bloqueia na cara dele quando acabar."""
        if self.atual is None:
            return
        self._era_calada = self.calada or self._era_calada
        self.calada = False
        if certeza:
            self.bloquear_no_fim = False
        self._som(True)

    def volta_a_calar(self) -> None:
        """Quem chamou não era ele: segue quieta, e bloqueia no fim."""
        if self.atual is not None:
            self.calada = self._era_calada

    def terminou(self, relato: str, interrompido: bool) -> bool:
        """O pedido acabou. True se era a tarefa, e ela estava calada (o Ciclo não fala nada)."""
        if self.atual is None:
            return False
        t, calada, self.atual = self.atual, self.calada, None
        if interrompido:
            relato = ("Passou de 15 minutos da hora e parei no meio. " if self._parando else "Parou no meio. ") + relato
        guardar(self.feitas, t, not interrompido, relato or "Terminei, sem nada a contar.", contada=not calada)
        self.ciclo.registrador.registrar_estado("tarefa_terminou", interrompido=interrompido, relato=relato[:500])
        print(f"  tarefa marcada terminou: {relato[:160]}", flush=True)
        if self.bloquear_no_fim:
            from jarvis.nucleo import tela
            tela.bloquear()
        self.calada = self.bloquear_no_fim = False
        self._som(True)
        return calada

    def _som(self, ligar: bool) -> None:
        """De madrugada o programa que ela abre também apita. Com o PC bloqueado e nada tocando,
        a saída de som fica muda até o fim (música dele pra dormir: não mexe)."""
        try:
            if ligar:
                if self._mudo.exists():
                    subprocess.run(["pactl", "set-sink-mute", self._mudo.read_text().strip() or "@DEFAULT_SINK@", "0"], timeout=5, check=False)
                    self._mudo.unlink()
                return
            ler = lambda *a: subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=5,
                                            env={**__import__("os").environ, "LC_ALL": "C"}).stdout
            if re.search(r"Corked: no", ler("list", "sink-inputs")) or "yes" in ler("get-sink-mute", "@DEFAULT_SINK@"):
                return
            saida = ler("get-default-sink").strip()
            self._mudo.write_text(saida)
            subprocess.run(["pactl", "set-sink-mute", saida, "1"], timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"  tarefa marcada: som ({e})", flush=True)
