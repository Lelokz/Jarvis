"""O 👀 na hora e cada conversa à parte (08/12/2026). WhatsApp e Claude de mentira.

    .venv/bin/python testes/testar_rapidez_grupo.py
"""
import datetime as dt
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia, historico, figurinhas, privado as pv  # noqa: E402

falhou = 0


def checa(nome, cond, detalhe=""):
    global falhou
    falhou += not cond
    print(f"  {'PASSOU' if cond else 'FALHOU'}  {nome}  {'' if cond else detalhe}", flush=True)


for t in ("Friday, que horas são?", "oi friday", "Jarvis", "bom dia Friday!", "me ajuda aqui, Jarvis?", "friday me conta uma piada"):
    checa(f"é pra ela: {t}", familia.chamou_direto(t))
for t in ("a Friday é muito legal", "Friday é engraçada", "o Jarvis quebrou", "ontem a friday falou isso", "vou jantar",
          "perguntei pro Jarvis e ele não sabia"):
    checa(f"na dúvida, espera: {t}", not familia.chamou_direto(t))

tmp = Path(tempfile.mkdtemp(prefix="rapidez-", dir=os.environ.get("TMPDIR")))
pv.BASE = tmp / "privado"
familia.memorias.pasta_do_grupo = lambda jid: tmp / "grupos" / jid
ajustes.grupos_ativos = lambda: ["a@g.us", "b@g.us"]
ajustes.nome_de_quem_usa = lambda: "Léo"
familia.aprovacoes.resolvidas = lambda _o: []
figurinhas.laco = lambda *a: None
ANA, FORA = "5548988887777", "5548900000000"


class Zap:
    da_nova, api = True, "http://127.0.0.1:9/api/send"

    def __init__(self):
        self.msgs, self.reacoes, self.dono = {}, [], self

    def chega(self, jid, texto, quem="5548911110000", quando=None):
        i = f"M{sum(map(len, self.msgs.values()))}"
        self.msgs.setdefault(jid, []).append((quem, 0, texto, quando or dt.datetime.now(), i, "", ""))
        return i

    def _consultar(self, sql, a):
        if "GROUP BY" in sql:
            return [(j, max(m[3] for m in ms)) for j, ms in self.msgs.items() if not j.endswith("g.us")]
        return list(reversed(self.msgs.get(a[0], []))) if a else []

    def _quando(self, t): return t
    def _nomes(self): return {}, {}, {}
    def nome_de(self, j): return "Ana"
    def e_o_dono(self, j): return False
    def meu_jid(self): return ""

    def reagir(self, jid, i, rem, emoji):
        time.sleep(0.5)   # a reação lenta não pode segurar nada
        self.reacoes.append((i, time.time()))
        return True


z = Zap()
g = familia.GrupoFamilia(z, "x", "x")
g._laco_historico = lambda: None
g._lista.pode = lambda tel: tel == ANA
solta = threading.Event()
atendidas = []


async def atender(jid, persona, chamadas, seguidas=None, **k):
    atendidas.append((jid, [m.id for m in chamadas], time.time()))
    if jid == "a@g.us":
        solta.wait(8)
g._atender = atender
g.start()
time.sleep(2.2)
t0 = time.time()
m1 = z.chega("a@g.us", "Friday, conta uma história comprida")
time.sleep(1.8)
m2 = z.chega("a@g.us", "Friday, e outra coisa")                 # ela está ocupada com a primeira
m3 = z.chega("b@g.us", "Jarvis, oi")
m4 = z.chega("b@g.us", "a Friday é muito legal")
m5 = z.chega(f"{ANA}@s.whatsapp.net", "tudo bem?", ANA)
m6 = z.chega(f"{FORA}@s.whatsapp.net", "oi", FORA)
t1 = time.time()
time.sleep(2.6)
vistas = {i for i, _ in z.reacoes}
checa("👀 com ela ocupada na mesma conversa", {m1, m2} <= vistas, vistas)
checa("👀 no outro grupo e no privado", {m3, m5} <= vistas, vistas)
checa("sem 👀 falando dela e em quem não está na lista", not {m4, m6} & vistas, vistas)
checa("👀 em até 1,5 s (0,5 s é a reação)", max(t for i, t in z.reacoes if i != m1) - t1 < 1.5)
feitas = {i for _, ids, _ in atendidas for i in ids}
checa("os outros não esperam a conversa ocupada", {m3, m5} <= feitas and m2 not in feitas, feitas)
solta.set()
time.sleep(2)
feitas = [i for _, ids, _ in atendidas for i in ids]
checa("a que esperou é atendida depois, uma vez só", feitas.count(m2) == 1 and feitas.count(m1) == 1, feitas)
checa("um 👀 por mensagem", len(z.reacoes) == len({i for i, _ in z.reacoes}), z.reacoes)
s = dt.datetime.now().replace(microsecond=0) + dt.timedelta(seconds=1)
a = z.chega("b@g.us", "Jarvis, um", quando=s)
time.sleep(1.6)
b = z.chega("b@g.us", "Jarvis, dois", quando=s)                  # mesmo segundo, chegou depois
time.sleep(1.6)
feitas = [i for _, ids, _ in atendidas for i in ids]
checa("duas no mesmo segundo: nenhuma se perde", feitas.count(a) == 1 and feitas.count(b) == 1, feitas)
checa("ela sabe que atende ligação", "{ligacoes}" in familia.PERSONA.read_text() and
      "{ligacoes}" in familia.PERSONA_PRIVADO.read_text() and "dá, sim" in familia.LIGACOES)
print("FALHOU" if falhou else "tudo certo")
os._exit(bool(falhou))
