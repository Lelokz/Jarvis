"""O cofre das senhas da Capri (15/12/2026, plano aprovado pelo Léo).

As senhas ficam no Chaveiro do Linux (o "Login" do gnome-keyring, criptografado),
cada uma com um NOME curto e uma DESCRIÇÃO (pra que serve). A Capri só sabe a
lista (nome e descrição): a senha em si nunca passa pelo texto dela, nem pelo
histórico, nem pela memória. Ela vai direto do cofre pro lugar onde é usada.

Toda vez que uma senha sai do cofre, o diário anota (data, qual senha, o quê e
pra quê) em logs/cofre-diario.log. Ela não avisa: ele lê quando quiser.

    python -m jarvis.cofre lista
    python -m jarvis.cofre guardar                     (janelinha: ele digita)
    python -m jarvis.cofre sudo --motivo "..." [--senha pc] -- comando args...
    python -m jarvis.cofre digitar NOME --motivo "..."   (no campo selecionado)
    python -m jarvis.cofre usar NOME --motivo "..." -- comando args...   (na entrada do comando)
    python -m jarvis.cofre diario
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

ATRIBUTO = "nova-cofre"
DIARIO = Path(__file__).resolve().parent.parent / "logs" / "cofre-diario.log"
SENHA_DO_PC = "pc"


def _colecao():
    import secretstorage
    con = secretstorage.dbus_init()
    col = secretstorage.get_default_collection(con)
    if col.is_locked():
        col.unlock()
    return col


def _itens(col) -> list:
    return list(col.search_items({"app": ATRIBUTO}))


def _achar(col, nome: str):
    nome = nome.strip().lower()
    for item in _itens(col):
        if item.get_attributes().get("nome", "").lower() == nome:
            return item
    return None


def anotar(nome: str, acao: str, motivo: str) -> None:
    DIARIO.parent.mkdir(parents=True, exist_ok=True)
    with open(DIARIO, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%d/%m/%Y %H:%M:%S} | {nome} | {acao} | {motivo or '(sem motivo)'}\n")


def lista() -> list[tuple[str, str]]:
    col = _colecao()
    return sorted((i.get_attributes().get("nome", "?"), i.get_label()) for i in _itens(col))


def guardar(nome: str, descricao: str, senha: str) -> None:
    col = _colecao()
    velho = _achar(col, nome)
    if velho is not None:
        velho.delete()
    col.create_item(descricao or nome, {"app": ATRIBUTO, "nome": nome.strip().lower()},
                    senha.encode("utf-8"), replace=True)
    anotar(nome, "guardada" if velho is None else "trocada", "o Léo guardou")


def _segredo(nome: str) -> bytes:
    col = _colecao()
    item = _achar(col, nome)
    if item is None:
        raise SystemExit(f"Não tem senha com o nome {nome!r} no cofre. Veja a lista "
                         f"(python -m jarvis.cofre lista) ou peça pro Léo guardar (… cofre guardar).")
    return item.get_secret()


def _guardar_pela_janela() -> int:
    """A janelinha onde ELE digita (a senha nunca é falada: a NOVA grava o áudio)."""
    r = subprocess.run(["zenity", "--forms", "--title=Cofre da Capri",
                        "--text=Guardar uma senha (só a Capri usa, e cada uso fica no diário)",
                        "--add-entry=Nome curto (ex.: pc, netflix, email)",
                        "--add-entry=Pra que serve",
                        "--add-password=Senha", "--separator=\x1f"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("Ele cancelou: nada guardado.")
        return 1
    partes = r.stdout.rstrip("\n").split("\x1f")
    if len(partes) < 3 or not partes[0].strip() or not partes[2]:
        print("Faltou o nome ou a senha: nada guardado.")
        return 1
    guardar(partes[0], partes[1].strip(), partes[2])
    print(f"Guardada no cofre: {partes[0].strip().lower()} ({partes[1].strip() or 'sem descrição'}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    comando: list[str] = []
    if "--" in argv:                     # o comando vem inteiro depois do "--"
        i = argv.index("--")
        argv, comando = argv[:i], argv[i + 1:]
    p = argparse.ArgumentParser(prog="cofre")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lista")
    sub.add_parser("guardar")
    sub.add_parser("diario")
    s = sub.add_parser("sudo")
    s.add_argument("--motivo", required=True)
    s.add_argument("--senha", default=SENHA_DO_PC)
    d = sub.add_parser("digitar")
    d.add_argument("nome")
    d.add_argument("--motivo", required=True)
    d.add_argument("--enter", action="store_true", help="aperta Enter depois")
    u = sub.add_parser("usar")
    u.add_argument("nome")
    u.add_argument("--motivo", required=True)
    a = p.parse_args(argv)

    if a.cmd == "lista":
        itens = lista()
        if not itens:
            print("O cofre está vazio. O Léo guarda com: python -m jarvis.cofre guardar")
        for nome, desc in itens:
            print(f"{nome}: {desc}")
        return 0
    if a.cmd == "guardar":
        return _guardar_pela_janela()
    if a.cmd == "diario":
        print(DIARIO.read_text(encoding="utf-8")[-4000:] if DIARIO.exists() else "O diário está vazio.")
        return 0

    if a.cmd == "sudo":
        if not comando:
            raise SystemExit("Faltou o comando depois de --")
        senha = _segredo(a.senha)
        anotar(a.senha, "sudo: " + " ".join(comando)[:200], a.motivo)
        # -S lê a senha da entrada; -p "" não imprime pergunta. A senha não aparece em lugar nenhum.
        r = subprocess.run(["sudo", "-S", "-p", "", *comando], input=senha + b"\n")
        return r.returncode
    if a.cmd == "usar":
        if not comando:
            raise SystemExit("Faltou o comando depois de --")
        senha = _segredo(a.nome)
        anotar(a.nome, "usada em: " + " ".join(comando)[:200], a.motivo)
        return subprocess.run(comando, input=senha + b"\n").returncode
    if a.cmd == "digitar":
        senha = _segredo(a.nome).decode("utf-8")
        anotar(a.nome, "digitada no campo selecionado", a.motivo)
        # 16/12: quem digita é o cursor dela, que sabe em que janela ELA clicou (o teclado dela
        # é separado do dele: digitando por fora, a senha cairia na janela em que ele está).
        from jarvis import ajudante
        if ajudante.no_ar():
            r = ajudante.pedir({"digitar": senha, "segredo": True})
            if r.get("ok") and a.enter:
                r = ajudante.pedir({"tecla": "enter"})
            if not r.get("ok"):
                raise SystemExit("Não deu pra digitar.")
        else:
            from jarvis.ajudante.cursor import Maos
            maos = Maos()
            maos.digitar(senha)
            if a.enter:
                maos.tecla("enter")
        print("Digitada.")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
