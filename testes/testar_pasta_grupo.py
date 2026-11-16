"""A pasta de cada grupo no HD (14/11/2026, pedido do Léo).

Numa pasta temporária (nada no HD de verdade): criar (uma vez só), pôr (cópia com a
origem anotada), nunca substituir, sem executar, limites, o original que mudou
(pergunta uma vez), atualizar só quando pedido, nada fora da pasta, a ferramenta do PC
e o "guarda isso" achando a mídia certa do grupo.

    .venv/bin/python testes/testar_pasta_grupo.py
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from jarvis import ajustes  # noqa: E402
from jarvis.grupo import familia, pasta  # noqa: E402

ok = falhou = 0
G, H = "111@g.us", "222@g.us"


def checa(nome, cond, detalhe=""):
    global ok, falhou
    if cond:
        ok += 1
        print(f"  PASSOU  {nome}", flush=True)
    else:
        falhou += 1
        print(f"  FALHOU  {nome}  {detalhe}", flush=True)


def erro(f, *a, **k):
    try:
        f(*a, **k)
    except pasta.PastaErro as e:
        return str(e)
    return ""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pasta-grupo-", dir=os.environ.get("TMPDIR")))
    pasta.BASE = tmp / "Grupos do WhatsApp"
    ajustes.ARQUIVO = tmp / "ajustes.json"
    casa = tmp / "casa-do-leo"
    casa.mkdir()
    trabalho = casa / "Trabalho IFA.pdf"
    trabalho.write_bytes(b"versao 1")
    secreto = casa / "diario.txt"
    secreto.write_text("x")

    print("-- P1. criar --")
    p, ja = pasta.criar(G, "IFA / 2º ano")
    checa("cria no HD com o nome do grupo (sem barra)", p.is_dir() and p.name == "IFA 2º ano" and not ja, p)
    p2, ja = pasta.criar(G, "outro nome")
    checa("já existe: usa a mesma", p2 == p and ja)
    q, _ = pasta.criar(H, "IFA / 2º ano")
    checa("outro grupo com o mesmo nome ganha pasta própria", q != p and q.name.endswith("(2)"), q)
    checa("achar pelo nome", [j for j, _ in pasta.achar_grupo("ifa 2")] == [G, H])

    print("-- P2. pôr (o Léo) --")
    alvo, troca = pasta.por(G, trabalho)
    checa("copia pra pasta", alvo.read_bytes() == b"versao 1" and alvo.parent == p and not troca)
    checa("sem permissão de executar", not os.access(alvo, os.X_OK))
    it = pasta.listar(G)
    checa("a lista diz quem pôs e que está em dia", it and it[0]["quem"] == "Léo" and not it[0]["original_mudou"], it)
    checa("o outro grupo não vê", pasta.listar(H) == [])

    print("-- P3. nunca substitui --")
    outro = tmp / "Trabalho IFA.pdf"
    outro.write_bytes(b"de outra pessoa")
    salvo = pasta.guardar(G, outro, "Trabalho IFA.pdf", "Ana")
    checa("mesmo nome vira (2)", salvo.name == "Trabalho IFA (2).pdf" and alvo.read_bytes() == b"versao 1", salvo)
    checa("quem guardou fica anotado", any(i["quem"] == "Ana" for i in pasta.listar(G)))
    sorrateiro = pasta.guardar(G, outro, "../../senhas.txt", "Ana")
    checa("nome com ../ fica dentro da pasta", sorrateiro.parent == p, sorrateiro)
    oculto = pasta.guardar(G, outro, ".bashrc", "Ana")
    checa("nome escondido perde o ponto", not oculto.name.startswith("."), oculto)

    print("-- P4. mandar: só o que está na pasta --")
    checa("o arquivo da pasta sai", pasta.para_mandar(G, "Trabalho IFA.pdf") == alvo.resolve())
    checa("caminho de fora não", erro(pasta.para_mandar, G, str(secreto)) != "")
    checa("../ não", erro(pasta.para_mandar, G, "../../casa-do-leo/diario.txt") != "")
    checa("o arquivo de controle (.nova.json) não", erro(pasta.para_mandar, G, pasta.META) != "")
    checa("de outro grupo não", erro(pasta.para_mandar, H, "Trabalho IFA.pdf") != "")
    checa("grupo sem pasta não", erro(pasta.para_mandar, "999@g.us", "x") != "")

    print("-- P5. o original mudou --")
    checa("nada mudou: nada a perguntar", pasta.mudados() == [])
    time.sleep(1.1)
    trabalho.write_bytes(b"versao 2")
    os.utime(trabalho, (time.time() + 5, time.time() + 5))
    m = pasta.mudados()
    checa("mexeu no original: aparece", len(m) == 1 and m[0]["nome"] == "Trabalho IFA.pdf", m)
    checa("a lista do grupo avisa que a cópia pode estar velha",
          next(i for i in pasta.listar(G) if i["nome"] == "Trabalho IFA.pdf")["original_mudou"])
    pasta.marcar_perguntado(m)
    checa("pergunta uma vez só por mudança", pasta.mudados() == [])
    checa("a cópia velha fica até ele dizer sim", alvo.read_bytes() == b"versao 1")
    alvo2, troca = pasta.por(G, trabalho, atualizar=True)
    checa("atualizar troca a MESMA cópia", alvo2 == alvo and troca and alvo.read_bytes() == b"versao 2")
    checa("e a lista volta a dizer em dia",
          not next(i for i in pasta.listar(G) if i["nome"] == "Trabalho IFA.pdf")["original_mudou"])

    print("-- P6. limites --")
    antigo = pasta.LIMITE_ARQUIVO, pasta.LIMITE_PASTA
    pasta.LIMITE_ARQUIVO = 4
    checa("arquivo grande demais: não", "1 GB" in erro(pasta.guardar, G, outro, "grande.bin", "Ana"))
    pasta.LIMITE_ARQUIVO, pasta.LIMITE_PASTA = 1 << 30, 10
    checa("pasta cheia: não", "10 GB" in erro(pasta.guardar, G, outro, "mais.bin", "Ana"))
    pasta.LIMITE_ARQUIVO, pasta.LIMITE_PASTA = antigo
    checa("os limites combinados: 1 GB por arquivo, 10 GB por pasta",
          pasta.LIMITE_ARQUIVO == 1 << 30 and pasta.LIMITE_PASTA == 10 << 30)

    print("-- P7. a ferramenta do PC --")
    from jarvis.agente import ferramentas as F

    class W:
        def nome_de(self, jid):
            return {G: "IFA / 2º ano", "333@g.us": "Família"}.get(jid, "")
    pasta_t, pedido_t = F._ferramentas_da_pasta(W())
    checa("sem o chip da NOVA: não tem o quem-é do privado", len(F._ferramentas_da_pasta(W())) == 2)
    W.nova = object()
    checa("com o chip da NOVA: o quem-é aparece", len(F._ferramentas_da_pasta(W())) == 3)
    del W.nova

    def chama(t, **a):
        r = asyncio.run(t.handler(a))
        return r["content"][0]["text"], bool(r.get("is_error"))
    texto, e = chama(pasta_t, grupo="família", acao="ver")
    checa("grupo que não é da NOVA: não acha", e, texto)
    ajustes.ARQUIVO.write_text('{"grupos": ["333@g.us"], "grupo_ligado": true}')
    texto, e = chama(pasta_t, grupo="família", acao="criar")
    checa("cria a pasta de um grupo ligado pelo nome", not e and pasta.pasta("333@g.us") is not None, texto)
    texto, e = chama(pasta_t, grupo="ifa", acao="ver")
    checa("dois grupos batem: pergunta qual", e and "Qual" in texto, texto)
    texto, e = chama(pasta_t, grupo=G, acao="ver")
    checa("ver lista os arquivos", not e and "Trabalho IFA.pdf" in texto and "MB" in texto, texto)
    texto, e = chama(pasta_t, grupo="família", acao="por", arquivo=str(trabalho))
    checa("pôr copia", not e and (pasta.pasta("333@g.us") / "Trabalho IFA.pdf").is_file(), texto)
    texto, _ = chama(pedido_t, id="nao-existe", liberar=True)
    checa("liberar um pedido vencido diz que venceu", "vencido" in texto, texto)

    print("-- P8. o 'guarda isso' acha a mídia certa do grupo --")
    g = familia.GrupoFamilia(None, "claude", "sonnet")
    linhas = [("M3", "5548", 1, None, 0, "image", "💜 Friday: olha"),        # foto dela mesma: pula
              ("M2", "5547", 0, "slides.pptx", 5000, "document", ""),
              ("M1", "5546", 0, "IMG-1.jpg", 900, "image", "")]

    class Banco:
        def _consultar(self, sql, args):
            return linhas
    g.whatsapp = Banco()
    g._quem = lambda r, eu, t="": {"5547": "Ana", "5546": "Bruno"}.get(r, "Léo")
    r = g._midia_recente(G)
    checa("a mais recente que não é dela", r and r[0] == "M2" and r[3] == "slides.pptx" and r[2] == "Ana", r)
    r = g._midia_recente(G, de="bruno")
    checa("de quem", r and r[0] == "M1", r)
    r = g._midia_recente(G, nome="slides")
    checa("pelo nome", r and r[0] == "M2", r)
    checa("nada que bata: None", g._midia_recente(G, de="zé") is None)

    print("-- P9. o terminal do grupo não lê o HD (a pasta é a única porta) --")
    for c in ['ls "/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Grupos do WhatsApp"',
              "cat /mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Projetos/x", "ls /media", "cat /proc/1/environ"]:
        checa(f"barrado: {c[:40]}", familia.trava_do_grupo("Bash", {"command": c}) is not None)
    for c in ["date", "curl -s wttr.in/Tokyo?format=3", "echo oi > nota.md"]:
        checa(f"livre: {c}", familia.trava_do_grupo("Bash", {"command": c}) is None)

    print(f"\n{ok} passaram, {falhou} falharam")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
