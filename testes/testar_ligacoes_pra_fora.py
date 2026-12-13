"""A NOVA proativa e ligando pra fora (jarvis/ligacoes_pra_fora.py, 13/12/2026, etapa 5).

Horário de silêncio (só ligação), limite de 5 por dia, só pra conhecidos, urgente x emergência,
o resultado da ligação virando mensagem, e o que vai por mensagem quando ele está longe do PC.
Nada liga nem manda de verdade: tudo falso, arquivos temporários."""
from __future__ import annotations

import datetime as dt
import os
import queue
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import ligacoes_pra_fora as LF  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def D(ano, mes, dia, h, m=0):
    return dt.datetime(ano, mes, dia, h, m)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ligar-fora-", dir=os.environ.get("TMPDIR")))

    print("-- A. horário de silêncio (só ligação) --")
    qua_aula = D(2026, 3, 11, 9)         # quarta, ano letivo
    casos = [
        ("madrugada (3h) é silêncio", D(2026, 1, 3, 3), True),
        ("23h é silêncio", D(2026, 8, 1, 23), True),
        ("6h já pode", D(2026, 8, 1, 6), False),
        ("quarta 9h no ano letivo (escola): silêncio", qua_aula, True),
        ("quarta 12h: pode", D(2026, 3, 11, 12), False),
        ("quarta 20h (SENAI): silêncio", D(2026, 3, 11, 20), True),
        ("quarta 22h: pode", D(2026, 3, 11, 22), False),
        ("sábado 9h no ano letivo: pode", D(2026, 3, 14, 9), False),
        ("quarta 9h nas férias de julho: pode", D(2026, 7, 15, 9), False),
        ("quarta 9h em janeiro (férias): pode", D(2027, 1, 13, 9), False),
        ("15/02 (começo do ano letivo) 9h, segunda: silêncio", D(2027, 2, 15, 9), True),
        ("15/12 terça 9h (último dia): silêncio", D(2026, 12, 15, 9), True),
        ("16/12 quarta 9h: pode", D(2026, 12, 16, 9), False),
    ]
    for nome, quando, esperado in casos:
        checa(nome, LF.em_silencio(quando) is esperado, quando)

    print("-- B. limite de 5 por dia --")
    est = tmp / "feitas.json"
    dia = D(2026, 3, 14, 15)
    checa("5 passam", all(LF.gastar(dia, est) for _ in range(5)))
    checa("a 6ª não", LF.gastar(dia, est) is False)
    checa("no dia seguinte, zera", LF.gastar(dia + dt.timedelta(days=1), est))

    print("-- C. pro Léo: urgente x emergência --")
    avisos, ligou = [], []

    class Lig:
        resposta = "ligando"

        def ligar(self, jid, persona, missao, nome, dono=False, ao_terminar=None):
            ligou.append((jid, persona, missao, dono, ao_terminar))
            return self.resposta

    class Lista:
        def pode(self, tel):
            return tel == "5548988887777"

    class Zap:
        class dono:
            @staticmethod
            def meu_jid():
                return "5548911112222:5@s.whatsapp.net"

    class Grupo:
        whatsapp, _lista = Zap(), Lista()

        def _nome_da_pessoa(self, jid):
            return "Ana Clara"

        def _resumo(self, nome, msgs):
            return f"- {nome}: falou {len(msgs)} vezes"

    lig = Lig()
    ch = LF.Chamador(lig, Grupo(), avisos.append, tmp / "c.json")
    ch.agora = lambda: qua_aula
    r = ch.pro_leo("a mãe está procurando você", False, "friday", "Mãe")
    checa("urgente na aula: só mensagem, sem ligar", ligou == [] and avisos and "Mãe" in avisos[-1], (r, ligou))
    checa("e diz por que não ligou", "silêncio" in r, r)
    r = ch.pro_leo("o avô passou mal", True, "friday", "Mãe")
    checa("emergência na aula: liga", len(ligou) == 1 and ligou[0][3] is True and "EMERGÊNCIA" in avisos[-1], (r, avisos[-1:]))
    checa("pro número dele", ligou[0][0] == "5548911112222@s.whatsapp.net", ligou[0])
    ch.agora = lambda: D(2026, 3, 14, 15)
    ch.pro_leo("a mãe está procurando você", False, "jarvis")
    checa("urgente no sábado à tarde: liga", len(ligou) == 2)
    ligou[-1][4]({"atendida": False})
    time.sleep(0.1)
    checa("não atendeu: avisa por mensagem", "não atendeu" in avisos[-1], avisos[-1:])

    print("-- D. pra alguém --")
    ligou.clear()
    r = ch.pra_alguem("5548955556666@s.whatsapp.net", "Zé", "oi", "friday")
    checa("fora da lista de conhecidos: não liga", ligou == [] and "lista" in r, r)
    r = ch.pra_alguem("5548988887777@s.whatsapp.net", "", "pergunta se ela vem amanhã", "friday")
    checa("da lista: liga, com o recado", len(ligou) == 1 and ligou[0][2] == "pergunta se ela vem amanhã" and not ligou[0][3],
          ligou)
    checa("e diz que a resposta chega por mensagem", "mensagem" in r, r)
    ao = ligou[0][4]
    ao({"atendida": False})
    checa("não atendeu: pergunta se tenta de novo (sem ligar de novo sozinha)",
          "Não atendeu" in avisos[-1] and "tente de novo" in avisos[-1] and len(ligou) == 1, avisos[-1:])
    ao({"atendida": True, "recado_dado": False, "conversa": [(dt.datetime.now(), "oi"), (dt.datetime.now(), "tá")]})
    checa("atendeu sem resposta pra ele: conta que passou o recado (com o resumo)",
          "Passei o recado" in avisos[-1] and "Ana Clara" in avisos[-1], avisos[-1:])
    n = len(avisos)
    ao({"atendida": True, "recado_dado": True, "conversa": []})
    checa("a resposta já foi (recado_pro_leo): nada repetido", len(avisos) == n)
    lig.resposta = "depois"
    r = ch.pra_alguem("5548988887777@s.whatsapp.net", "Ana", "x", "friday")
    checa("durante a ligação dele: liga quando acabar", "assim que" in r, r)
    est2 = tmp / "cheio.json"
    ch2 = LF.Chamador(Lig(), Grupo(), avisos.append, est2)
    ch2.agora = lambda: D(2026, 3, 14, 15)
    for _ in range(5):
        LF.gastar(ch2.agora(), est2)
    checa("passou do limite do dia: não liga", "limite" in ch2.pra_alguem("5548988887777@s.whatsapp.net", "Ana", "x", "j"))

    print("-- E. a ferramenta e as travas --")
    from jarvis.agente import travas
    checa("outra voz pedindo pra ligar: precisa do Léo",
          travas.precisa_do_leo("mcp__jarvis__ligar", {}, tmp / "CLAUDE.md") is not None)

    print("-- F. longe do PC: o que vai por mensagem --")
    import assistente

    class C:
        persona = "friday"
        lado_whats = type("L", (), {"avisar": lambda self, t: avisos.append(t)})()
        _l = False
        pro = []
        chamador = type("Ch", (), {"pro_leo": lambda self, *a: C.pro.append(a)})()

        def longe(self):
            return self._l
    c = C()
    n = len(avisos)
    assistente.Ciclo.proativo(c, "Lembrete", "tomar água")
    checa("no PC: nada por mensagem (só falado)", len(avisos) == n)
    c._l = True
    assistente.Ciclo.proativo(c, "Lembrete", "tomar água")
    checa("longe: vai por mensagem", avisos[-1] == "*Lembrete*\ntomar água", avisos[-1:])
    assistente.Ciclo.proativo(c, "PC", "A placa de vídeo está a 90 graus.", serio=True)
    time.sleep(0.2)
    checa("sério: chama o pro_leo (mensagem + ligação se o horário deixar), nunca emergência",
          C.pro and C.pro[-1][1] is False and "90 graus" in C.pro[-1][0], C.pro)

    print("-- G. a resposta dele a um recado --")
    from jarvis.lado_whats import LadoWhats
    from jarvis.grupo.familia import Msg

    class Ag:
        saidas, persona = queue.Queue(), "jarvis"
        pedidos = []

        def pedir(self, texto, origem="voz", contexto="", voz=None):
            self.pedidos.append(contexto)

    class G2:
        whatsapp, _audios, _falar = type("Z", (), {"digitando": lambda *a: None, "baixar": lambda *a: None})(), None, None
    lado = LadoWhats(Ag(), G2())
    lado._avisados = [(time.time() - 60, "*Recado de Ana*\nvou chegar tarde")]
    lado.atender("x@s.whatsapp.net", "friday", [Msg("Léo", "responde pra ela que tudo bem", None, "M1")])
    checa("o recado recente vai junto (ela sabe do que ele fala)", "vou chegar tarde" in lado.agente.pedidos[-1],
          lado.agente.pedidos[-1:])
    lado._avisados = [(time.time() - 3 * 3600, "*Recado de Ana*\nantigo")]
    lado.atender("x@s.whatsapp.net", "friday", [Msg("Léo", "oi", None, "M2")])
    checa("recado velho (mais de 2 h): não vai", "antigo" not in lado.agente.pedidos[-1])

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
