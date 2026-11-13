"""As rotinas por voz (13/11/2026): guardadas como memória, achadas pelo nome
falado, listadas na aba Memórias, editáveis, e a hora marcada avisando no
WhatsApp. Sem Claude e sem microfone."""
from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import memorias  # noqa: E402

ok = falhou = 0


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        memorias.ROTINAS = Path(t)
        (memorias.ROTINAS / "modo-escola.md").write_text(
            "# Modo escola\nChamar: rotina da escola\n\n1. Desbloquear\n2. VS Code\n", encoding="utf-8")
        (memorias.ROTINAS / "boa-noite.md").write_text("# Boa noite\n\n1. Bloquear\n", encoding="utf-8")
        (memorias.ROTINAS / "boa-noite-longa.md").write_text("# Boa noite longa\n\n1. X\n", encoding="utf-8")
        print("-- achar pelo nome --")
        c = memorias.rotina_chamada
        checa("título com vírgula e caixa", c("Friday, MODO ESCOLA!")[0] == "Modo escola")
        checa("outro jeito de chamar", c("roda a rotina da escola pra mim")[0] == "Modo escola")
        checa("acento e hífen", c("boa-nóite")[0] == "Boa noite")
        checa("o nome mais comprido ganha", c("boa noite longa agora")[0] == "Boa noite longa")
        checa("pedaço de palavra não conta", c("modo escolar") is None)
        checa("nada a ver", c("abre o youtube") is None)
        print("-- na aba Memórias --")
        ids = [m["id"] for m in memorias.listar() if m["tipo"] == "rotina"]
        checa("aparecem como rotina", sorted(ids) == ["rotina:boa-noite", "rotina:boa-noite-longa", "rotina:modo-escola"], ids)
        lida = memorias.ler("rotina:modo-escola")
        checa("abre com o título", lida["titulo"] == "Modo escola")
        r = memorias.salvar("rotina:modo-escola", lida["texto"] + "3. Remote Control\n", lida["versao"])
        checa("salva a edição", r["ok"] and "Remote Control" in (memorias.ROTINAS / "modo-escola.md").read_text())
        checa("caminho esquisito recusado", memorias._caminho("rotina:../x") is None)

    print("-- hora marcada avisa no WhatsApp --")
    import assistente
    mandadas = []
    w = types.SimpleNamespace(meu_jid=lambda: "5500@s.whatsapp.net",
                              enviar=lambda jid, texto: mandadas.append((jid, texto)) or (True, ""))
    falso = types.SimpleNamespace(agente=types.SimpleNamespace(whatsapp=w),
                                  registrador=types.SimpleNamespace(registrar_estado=lambda *a, **k: None),
                                  _rotina_do_recado="13/11 07:00 — rodar a rotina modo escola")
    assistente.Ciclo._avisar_rotina_feita(falso, "Modo escola pronto.", False)
    checa("mandou pro próprio Léo", mandadas and mandadas[0][0] == "5500@s.whatsapp.net", mandadas)
    checa("com a rotina e a fala", mandadas and "modo escola" in mandadas[0][1] and "pronto" in mandadas[0][1])
    assistente.Ciclo._avisar_rotina_feita(falso, "de novo", False)
    checa("só uma vez", len(mandadas) == 1)
    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
