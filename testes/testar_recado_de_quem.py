"""Quem anotou o recado é quem lembra, e o grupo confere se a mensagem saiu (16/11/2026).

- A Friday anotava "lembrar a vó" e na hora quem lembrava era o Jarvis.
- A ponte ficou sem a porta de envio e a Friday dizia "mandado" sem nada sair."""
import asyncio
import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.grupo import familia  # noqa: E402
from jarvis.nucleo import recados  # noqa: E402

ok = falhou = 0


def checa(nome, cond):
    global ok, falhou
    print(f"  {'PASSOU' if cond else 'FALHOU'}  {nome}")
    ok, falhou = ok + bool(cond), falhou + (not cond)


tmp = Path(tempfile.mkdtemp(prefix="recado-quem-"))
familia.memorias.GRUPOS = tmp / "grupos"
arq = tmp / "memoria.md"

print("-- marca quem anotou --")
arq.write_text("# Grupo\n- 2026-11-01 08:00 | antigo sem nome\n- anotação solta\n")
antes = recados.linhas(arq)
arq.write_text(arq.read_text() + "- 2026-11-02 09:00 | lembrar a vó da receita\n- toda seg 07:30 — avisar da aula\n")
recados.marcar_quem(arq, antes, "Friday")
t = arq.read_text()
checa("recado novo ganha (Friday)", "| (Friday) lembrar a vó da receita" in t)
checa("o que repete também", "— (Friday) avisar da aula" in t)
checa("o antigo fica sem nome", "| antigo sem nome" in t)
checa("anotação solta não muda", "- anotação solta" in t)
recados.marcar_quem(arq, recados.linhas(arq) - {l for l in t.splitlines() if "receita" in l}, "Jarvis")
checa("não troca o dono de quem já tem", "(Friday) lembrar a vó" in arq.read_text() and "(Jarvis)" not in arq.read_text())

print("-- na hora, quem anotou lembra --")
v = recados.vencidos(arq, dt.datetime(2026, 11, 3, 7, 40))
quem = dict(recados.de_quem(x) for x in v)
checa("o da Friday vai pra Friday, sem o (Friday) no texto",
      quem.get("Friday", "").endswith("— lembrar a vó da receita"))
checa("o antigo fica com o Jarvis", quem.get("Jarvis", "").endswith("— antigo sem nome"))


class G(familia.GrupoFamilia):
    def __init__(self):
        self.chamadas = []
        self.prefixos = familia.PREFIXOS

    async def _atender(self, jid, persona, chamadas, **k):
        self.chamadas.append((persona, k.get("recados_da_hora")))


g = G()
venceram = ["20/11 08:00 — (Friday) lembrar a vó", "20/11 08:00 — dar bom dia"]
por_quem = {}
for r in venceram:
    q, texto = recados.de_quem(r)
    por_quem.setdefault(q.lower(), []).append(texto)
for p, lista in por_quem.items():
    asyncio.run(g._atender("x@g.us", p, [], recados_da_hora=lista))
checa("cada recado com a persona dele", sorted(c[0] for c in g.chamadas) == ["friday", "jarvis"])
fonte = Path(familia.__file__).read_text()
checa("o grupo usa quem anotou (não mais o Jarvis fixo)",
      'self._atender(jid, "jarvis", [], recados_da_hora=venceram)' not in fonte and "recados.de_quem(r)" in fonte)

print("-- o envio que falha não vira 'mandado' --")
avisos = []


class W:
    def __init__(self, ok):
        self.ok = ok

    def enviar(self, jid, texto, arquivo=None):
        return self.ok, "" if self.ok else "connection refused"


g2 = G()
g2._notificar = lambda texto, titulo="": avisos.append(texto)
g2.whatsapp = W(False)
checa("falhou: _mandar devolve False", g2._mandar("x@g.us", "oi", "friday") is False)
checa("e avisa o dono (app/PC)", len(avisos) == 1 and "não está enviando" in avisos[0])
g2._mandar("x@g.us", "oi de novo", "friday")
checa("só um aviso a cada 10 min", len(avisos) == 1)
g2.whatsapp = W(True)
checa("deu certo: True", g2._mandar("x@g.us", "oi", "friday") is True)
checa("a ferramenta responder diz que NÃO saiu", "NÃO saiu" in fonte and "Não diga a ninguém que mandou" in fonte)

print(f"\n{ok} passaram, {falhou} falharam")
