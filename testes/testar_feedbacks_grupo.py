"""Os feedbacks dos amigos (06/12/2026): mensagens quebradas, o nome só quando precisa,
figurinhas. Sem rede, sem WhatsApp, sem Claude."""
import asyncio
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import memorias  # noqa: E402
from jarvis.grupo import enviadas, familia, figurinhas, historico, quebra  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="feedbacks-", dir=os.environ.get("TMPDIR")))
memorias.GRUPOS = tmp / "grupos"
ok = falhou = 0


def checa(nome, certo, extra=""):
    global ok, falhou
    ok, falhou = ok + bool(certo), falhou + (not certo)
    print(("  ok  " if certo else "FALHOU ") + nome + ("" if certo else f"  {extra!r}"))


G = "1@g.us"
print("-- mensagens quebradas --")
textao = " ".join(f"Esta é a frase de número {n}, comprida o bastante para pesar." for n in "abcdefghijkl")
p = quebra.mensagens(textao)
checa("textão vira de 2 a 4", 2 <= len(p) <= 4, p)
checa("sem perder nada", " ".join(p) == textao)
receita = "Bolo:\n" + "\n".join(f"- {i} xícaras de alguma coisa bem comprida mesmo" for i in range(12))
checa("lista fica inteira", quebra.mensagens(receita) == [receita])
passos = "\n\n".join(f"{i}. faça este passo com bastante calma e muito cuidado, sem pressa nenhuma" for i in range(1, 7))
checa("passo a passo fica inteiro", quebra.mensagens(passos) == [passos])
checa("curta não quebra", quebra.mensagens(["oi"]) == ["oi"])
checa("sete viram quatro", len(quebra.mensagens(list("abcdefg"))) == 4)
checa("vazias somem", quebra.mensagens(["", "  ", "a"]) == ["a"] and quebra.mensagens([]) == [])
checa("a espera é de 1 a 4 s", quebra.espera("a") == 1 and quebra.espera("a" * 900) == 4)

print("-- o nome só quando precisa --")


class W:
    def __init__(self):
        self.linhas, self.saiu, self.n, self.falha, self.sem_id, self.eventos = [], [], 0, None, False, []

    def enviar(self, jid, texto, arquivo=None):
        if self.falha is not None and len(self.saiu) >= self.falha:
            self.ultimo_id = ""
            return False, "caiu"
        self.n += 1
        self.ultimo_id = "" if self.sem_id else f"E{self.n}"
        self.saiu.append(texto)
        self.eventos.append("msg")
        return True, ""

    def enviar_figurinha(self, jid, arquivo):
        return self.enviar(jid, "FIG " + Path(arquivo).stem)

    def digitando(self, jid):
        self.eventos.append("digitando")

    def _consultar(self, sql, args=()):
        if "COUNT" in sql:
            return [(len(self.linhas),)]
        if "SELECT sender, is_from_me, content, timestamp, id, media_type, filename" in sql:
            return list(reversed(self.linhas))
        return [(s, e, c, t, m, i) for s, e, c, t, i, m, _ in self.linhas]

    _quando = staticmethod(lambda t: t)

    def nome_de(self, jid, nome=None):
        return "Ana"


esperas = []


async def sem_espera(s):
    esperas.append(s)


def grupo():
    g = familia.GrupoFamilia(W(), "x", "x")
    g._notificar = lambda *a: None
    return g


g = grupo()
familia.asyncio = type("A", (), {"sleep": staticmethod(sem_espera), "to_thread": staticmethod(asyncio.to_thread),
                                 "run": staticmethod(asyncio.run)})
asyncio.run(g._mandar_partes(G, ["um", "dois", "três"], "friday"))
checa("só a primeira leva o nome", g.whatsapp.saiu == ["🌸 Friday: um", "dois", "três"], g.whatsapp.saiu)
checa("digitando e espera entre elas", g.whatsapp.eventos == ["msg", "digitando", "msg", "digitando", "msg"]
      and len(esperas) == 2)
g._mandar(G, "quatro", "friday")
checa("a resposta seguinte vai sem nome", g.whatsapp.saiu[-1] == "quatro")
g._mandar(G, "cinco", "jarvis")
checa("trocou quem fala: com nome", g.whatsapp.saiu[-1] == "❄️ Jarvis: cinco")
g._mandar(G, "seis", "jarvis", True)
checa("lembrete: com nome", g.whatsapp.saiu[-1] == "❄️ Jarvis: seis")
checa("parada 30 min: com nome", enviadas.precisa_do_nome(G, "jarvis", time.time() + 1900)
      and not enviadas.precisa_do_nome(G, "jarvis", time.time() + 1700))
checa("outro grupo é outra conversa", enviadas.precisa_do_nome("2@g.us", "jarvis"))
h = grupo()
h.whatsapp.falha = 1
foram = asyncio.run(h._mandar_partes("3@g.us", ["a", "b", "c"], "friday"))
checa("caiu no meio: para e conta só o que saiu", foram == ["a"] and len(enviadas.ditas("3@g.us")) == 1)
k = grupo()
k.whatsapp.falha = 0
k._mandar("4@g.us", "a", "friday")
checa("a que não saiu não conta como nome dito", enviadas.precisa_do_nome("4@g.us", "friday"))

print("-- sem o nome, ainda é deles --")
agora = dt.datetime.now()
g.whatsapp.linhas = [("55", 1, "dois", agora, "E2", None, None), ("55", 1, "Friday, sou o Léo", agora, "L1", None, None),
                     ("77", 0, "dois", agora, "A1", None, None)]
m = {x.id: x for x in g._mensagens(G)}
checa("pelo id é da Friday", m["E2"].quem == "Friday" and familia.de_bot(m["E2"].texto), m["E2"])
checa("a do Léo continua do Léo", not familia.de_bot(m["L1"].texto) and m["L1"].remetente == "eu")
checa("outra pessoa com o mesmo texto não vira Friday", m["A1"].quem == "Ana" and not familia.de_bot(m["A1"].texto))
s = grupo()
s.whatsapp.sem_id = True
s._mandar("5@g.us", "a", "friday")
s._mandar("5@g.us", "Jarvis e eu", "friday")
s.whatsapp.linhas = [("55", 1, "Jarvis e eu", agora, "Z9", None, None)]
checa("sem id, pelo texto (não responde a si mesmo)", familia.de_bot(s._mensagens("5@g.us")[0].texto))
conversa = g._conversa(G)
checa("eles veem o que já disseram", "Jarvis: cinco" in conversa and "❄️" not in conversa.split("cinco")[0][-12:], conversa)
checa("sem repetir a que está no banco", conversa.count("Friday: dois") + conversa.count("Friday: 🌸 Friday: dois") == 1, conversa)
historico.Puxador(g.whatsapp, g._quem, familia.TODOS_OS_PREFIXOS).escrever(G, "g")
hist = (memorias.pasta_do_grupo(G) / "historico.txt").read_text()
checa("no histórico também", "Friday: dois" in hist and "Ana: dois" in hist, hist)

print("-- figurinhas --")
pasta = tmp / "fig"
pasta.mkdir()
figurinhas.PASTA = pasta
nomes = [c * 64 for c in "abcd"]
for n in nomes:
    (pasta / f"{n}.webp").write_bytes(b"x")
figurinhas._folha = lambda arq: b"img"
resp = [{"n": 1, "mostra": "cachorro fazendo coração", "escrito": "", "emocao": "carinho", "quando": "dar boa noite", "pesada": False},
        {"n": 2, "mostra": "xingamento", "escrito": "", "emocao": "carinho", "quando": "boa noite", "pesada": True},
        {"n": 3, "mostra": "gato", "escrito": "", "emocao": "carinho", "quando": "noite"}]
figurinhas.analisar("", "", olhar=lambda f: "ok:\n" + json.dumps(resp))
checa("a que não veio é tentada de novo", figurinhas.faltam() == [nomes[3]])
for _ in range(5):
    figurinhas.analisar("", "", olhar=lambda f: "erro")
checa("mas não para sempre", figurinhas.faltam() == [])
achou = [n for n, _ in figurinhas.procurar("carinho boa noite")]
checa("acha a certa; pesada e sem resposta ficam fora", achou == [nomes[0]], achou)
checa("pesada não sai nem pelo código", figurinhas.achar(nomes[1][:10]) is None and figurinhas.achar("../../x") is None)
checa("a usada há pouco não volta", figurinhas.procurar("carinho", {nomes[0]}) == [])
f = grupo()
checa("manda", f._mandar_figurinha("6@g.us", "friday", nomes[0][:10]) == "Figurinha mandada.")
checa("figurinha não conta como dizer o nome", enviadas.precisa_do_nome("6@g.us", "friday"))


class R:
    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d


class Req:
    RequestException = OSError


figurinhas.requests = Req
Req.post = staticmethod(lambda *a, **k: R({"success": True, "favoritas": [], "faltam": 0}))
figurinhas.atualizar("http://x/api/send")
Req.post = staticmethod(lambda *a, **k: R({"success": True, "favoritas": nomes[:1], "faltam": 2}))
figurinhas.atualizar("http://x/api/send")
checa("lista vazia ou incompleta não apaga nada", len(list(pasta.glob("*.webp"))) == 4)
Req.post = staticmethod(lambda *a, **k: R({"success": True, "favoritas": nomes[:2], "faltam": 0}))
figurinhas.atualizar("http://x/api/send")
checa("desfavoritou: sai da pasta e do catálogo", len(list(pasta.glob("*.webp"))) == 2 and len(figurinhas.catalogo()) == 2)

print(f"\n{ok} passaram, {falhou} falharam")
sys.exit(bool(falhou))
