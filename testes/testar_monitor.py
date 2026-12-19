"""O Monitor do Sistema com abas (19/12/2026). Só mexe em programas e pastas de mentira."""
import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from jarvis.monitor import espaco, inicio, programas  # noqa: E402

ok = falhou = 0
def checa(nome, cond):
    global ok, falhou
    if cond: ok += 1
    else: falhou += 1; print("FALHOU:", nome, flush=True)

def espera(cond, s=10):
    ate = time.time() + s
    while time.time() < ate:
        if cond(): return True
        time.sleep(0.15)
    return False

JANELA = """
import sys
from PySide6.QtGui import QGuiApplication, QRasterWindow
class J(QRasterWindow):
    def closeEvent(self, e): e.ignore() if sys.argv[1] == 'teimosa' else e.accept()
a = QGuiApplication(['janela' + sys.argv[1]]); a.setApplicationName('janela' + sys.argv[1])
j = J(); j.resize(200, 100); j.show(); sys.exit(a.exec())
"""

def achar(p, nome):
    r = p.ler()
    for onde in ("abertos", "fundo", "sistema"):
        for x in r[onde]:
            if x["nome"] == nome: return onde, x
    return None, None

def sem_janela(tmp):
    exe = {n: tmp / n for n in ("prog-manso", "prog-teimoso")}
    shutil.copy("/bin/bash", exe["prog-manso"]); shutil.copy("/bin/bash", exe["prog-teimoso"])
    manso = subprocess.Popen([exe["prog-manso"], "-c", "while true; do sleep 0.3; done"])
    teimoso = subprocess.Popen([exe["prog-teimoso"], "-c", "trap '' TERM; while true; do sleep 0.3; done"])
    try:
        p = programas.Programas()
        p.por_exe.update({"prog-manso": ("Manso", ""), "prog-teimoso": ("Teimoso", "")})
        time.sleep(0.3)
        checa("sem janela vai pro segundo plano", achar(p, "Manso")[0] == "fundo")
        p.fechar("Manso")
        checa("fecha o de segundo plano", espera(lambda: manso.poll() is not None, 3))
        checa("some da lista", achar(p, "Manso")[1] is None)
        p.fechar("Teimoso")
        checa("mostra fechando", achar(p, "Teimoso")[1]["estado"] == "fechando")
        checa("vira travado", espera(lambda: achar(p, "Teimoso")[1]["estado"] == "travado", 9))
        p.forcar("Teimoso")
        checa("forçar fecha", espera(lambda: teimoso.poll() is not None, 3))
        checa("não fecha o Linux", p.fechar(programas.SISTEMA) is False and p.forcar(programas.SISTEMA) is False)
        checa("não fecha o que não existe", p.fechar("Nada disso") is False)
        velho = subprocess.Popen(["sleep", "30"])
        programas._matar(velho.pid, 1, 9); time.sleep(0.2)
        checa("número reaproveitado não morre", velho.poll() is None); velho.kill()
    finally:
        for x in (manso, teimoso):
            if x.poll() is None: x.kill()

def com_janela(tmp):
    """Numa tela escondida, com gerenciador de janelas."""
    lido, escrito = os.pipe()
    x = subprocess.Popen(["Xvfb", "-displayfd", str(escrito), "-screen", "0", "800x600x24"], pass_fds=[escrito], stderr=subprocess.DEVNULL)
    tela = ":" + os.read(lido, 16).decode().strip()
    antes, os.environ["DISPLAY"] = os.environ.get("DISPLAY"), tela
    amb = {**os.environ, "QT_QPA_PLATFORM": "xcb", "QT_QPA_PLATFORMTHEME": ""}
    ger = subprocess.Popen(["metacity", "--sm-disable", "--no-composite"], env=amb, stderr=subprocess.DEVNULL)
    try:
        (tmp / "j.py").write_text(JANELA)
        for qual in ("mansa", "teimosa"):     # solta do VS Code, senão conta como parte dele
            subprocess.run(["setsid", "-f", sys.executable, str(tmp / "j.py"), qual], env=amb, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p = programas.Programas()
        checa("com janela vai pros abertos", espera(lambda: achar(p, "janelamansa")[0] == achar(p, "janelateimosa")[0] == "abertos", 15))
        p.fechar("janelamansa")
        checa("fecha pela janela", espera(lambda: achar(p, "janelamansa")[1] is None, 5))
        p.fechar("janelateimosa")
        checa("a que pergunta vira travada", espera(lambda: (achar(p, "janelateimosa")[1] or {}).get("estado") == "travado", 9))
        p.forcar("janelateimosa")
        checa("forçar fecha a janela", espera(lambda: achar(p, "janelateimosa")[1] is None, 5))
    finally:
        ger.terminate(); x.terminate()
        if antes is None: os.environ.pop("DISPLAY")
        else: os.environ["DISPLAY"] = antes

def liga_com_o_pc(tmp):
    inicio.DO_SISTEMA, inicio.DELE = tmp / "etc", tmp / "dele"
    inicio.DO_SISTEMA.mkdir()
    original = "[Desktop Entry]\nName=Sticky\nExec=sticky\nIcon=sticky\n"
    (inicio.DO_SISTEMA / "sticky.desktop").write_text(original)
    (inicio.DO_SISTEMA / "peca.desktop").write_text("[Desktop Entry]\nName=Peca\nExec=peca\n")
    liga = lambda i: next((a["ligado"] for a in inicio.ler()["meus"] if a["id"] == i), None)
    checa("lê ligado", liga("sticky") is True and inicio.ler()["pecas"] == 1)
    inicio.ligar("sticky", False); checa("desliga", liga("sticky") is False)
    inicio.ligar("sticky", True); checa("liga de novo", liga("sticky") is True)
    checa("não mexe no do Mint", (inicio.DO_SISTEMA / "sticky.desktop").read_text() == original)
    apps = tmp / "apps"; apps.mkdir()
    (apps / "jogo.desktop").write_text("[Desktop Entry]\nName=Jogo\nExec=jogo\nActions=a;\n\n[Desktop Action a]\nName=A\nExec=b\n")
    programas.PASTAS = (apps,)
    inicio.adicionar("jogo")
    checa("adiciona", liga("jogo") is True and not inicio.instalados())
    inicio.tirar("sticky"); checa("não tira o que não foi ele que pôs", (inicio.DELE / "sticky.desktop").exists())
    inicio.tirar("jogo"); checa("tira o que ele pôs", liga("jogo") is None and (apps / "jogo.desktop").exists())

def limpeza(tmp):
    cache, fora = tmp / "cache", tmp / "fora"
    (cache / "sub").mkdir(parents=True); fora.mkdir()
    (cache / "sub/a").write_bytes(b"x" * 3_000_000); (fora / "importante").write_text("fica")
    (cache / "atalho").symlink_to(fora)
    shutil.copy("/bin/bash", tmp / "prog-cache")
    espaco.CACHES = [("t", "Teste", "", [cache], str(tmp / "prog-cache"), False)]
    ab = subprocess.Popen([tmp / "prog-cache", "-c", "while true; do sleep 0.3; done"])
    time.sleep(0.2)
    r = espaco.limpar("t")
    checa("aberto: não mexe", not r["ok"] and "Fecha o Teste" in r["porque"] and (cache / "sub/a").exists())
    ab.kill(); ab.wait()
    r = espaco.limpar("t")
    checa("limpa", r["ok"] and r["gb"] > 0.002 and cache.is_dir() and not list(cache.iterdir()))
    checa("não segue atalho", (fora / "importante").read_text() == "fica")

def tela(tmp):
    """Clica de verdade na janela escondida, com uma lista inventada."""
    import shiboken6
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QWheelEvent, QGuiApplication
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest
    from jarvis.monitor import janela
    pedidos = []
    class Falso:
        vira = False
        def ler(self):
            f = lambda i, a: {"nome": f"P{i:02}", "icone": "", "mem": (i if Falso.vira else 30 - i) / 10, "cpu": i, "n": 1, "sistema": False,
                              "servico": False, "aberto": a, "estado": "travado" if i == 1 else ""}
            return {"abertos": [f(i, True) for i in range(4)], "fundo": [f(i, False) for i in range(4, 24)],
                    "sistema": [{**f(99, False), "nome": "Linux e Mint", "sistema": True, "mem": 1}]}
        def fechar(self, n): pedidos.append(("fechar", n))
        def forcar(self, n): pedidos.append(("forcar", n))
    janela.Programas = Falso
    cache = tmp / "cachetela"; cache.mkdir(); (cache / "a").write_bytes(b"x" * 3_000_000)
    espaco.CACHES = [("t", "Teste", "Cópias", [cache], "", False)]; espaco.MINIMO = 0; espaco.GUARDADO = tmp / "g.json"
    disco = lambda: {"usado": 50, "livre": 50, "total": 100, "quando": time.time(), "grupos": [{"nome": "Grupo", "gb": 50, "partes": [{"nome": "Pedaço", "gb": 50}]}]}
    espaco.medir_ssd, espaco.medir_hd = disco, lambda: None

    def pausa(ms):                # o qWait do Qt segura as outras threads do Python; este não
        l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()

    def provar(raiz, dados):
        w = shiboken6.wrapInstance(shiboken6.getCppPointer(raiz)[0], QQuickWindow)
        def todos(i):
            for f in i.childItems():
                if f.isVisible():
                    yield f
                    yield from todos(f)
        def com(prop, valor): return [i for i in todos(w.contentItem()) if i.property(prop) == valor]
        def meio(i): return i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint()
        def clica(i): QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, meio(i)); pausa(250)
        def ate(c, s=4):
            fim = time.time() + s
            while time.time() < fim and not c(): pausa(80)
            return c()
        def roda(i, n):
            p = QPointF(meio(i))
            for _ in range(n):
                ev = QWheelEvent(p, p, QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
                ev.setTimestamp(int(time.monotonic() * 1000))      # o Qt usa a hora para a velocidade
                QGuiApplication.sendEvent(w, ev); pausa(30)
        clica(com("text", "Programas")[0])
        checa("clicar na aba troca", dados.aba == 1 and ate(lambda: com("text", "P00")))
        lista = next(i for i in todos(w.contentItem()) if i.objectName() == "listaProgramas")
        topo = lista.property("contentY")
        roda(lista, 6); ate(lambda: lista.property("contentY") > topo + 50)
        checa("a roda do mouse rola", lista.property("contentY") > topo + 50)
        barra = next(i for i in todos(lista) if i.property("minimumSize") == 0.1)
        x = barra.mapToScene(QPointF(barra.width() / 2, 0)).toPoint()
        def arrasta(de, para):
            QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, QPoint(x.x(), x.y() + de)); pausa(40)
            for k in range(1, 9): QTest.mouseMove(w, QPoint(x.x(), x.y() + de + (para - de) * k // 8)); pausa(20)
            QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, QPoint(x.x(), x.y() + para)); pausa(200)
        meio_da_alca = int(barra.height() * (barra.property("position") + barra.property("size") / 2))
        arrasta(meio_da_alca, int(barra.height()) - 4)
        checa("segurar a barra leva até o fim", lista.property("atYEnd") and com("text", "Linux e Mint"))
        arrasta(int(barra.height()) - 20, 2); lista.setProperty("contentY", lista.property("originY")); pausa(200)
        nomes = lambda: [i.property("text") for i in sorted(todos(lista), key=lambda i: meio(i).y()) if str(i.property("text")).startswith("P0")][:4]
        primeiro = nomes()
        QTest.mouseMove(w, meio(lista)); pausa(300); primeiro = nomes(); Falso.vira = True; pausa(1600)
        checa("com o mouse em cima a ordem não muda", nomes() == primeiro)
        QTest.mouseMove(w, meio(next(i for i in com("rotulo", "Fechar") if 200 < meio(i).y() < 600))); pausa(1300)
        checa("em cima do botão também não muda", nomes() == primeiro)
        QTest.mouseMove(w, QPoint(400, 8)); checa("mouse fora: reordena", ate(lambda: nomes() != primeiro))
        Falso.vira = False; pausa(1300)
        clica(com("rotulo", "Forçar")[0]); checa("botão forçar no travado", pedidos[-1:] == [("forcar", "P01")])
        b = next(i for i in com("rotulo", "Fechar") if 200 < meio(i).y() < 600); y = meio(b).y()
        alvo = min((i for i in todos(lista) if str(i.property("text")).startswith("P") and len(i.property("text")) == 3), key=lambda i: abs(meio(i).y() - y)).property("text")
        clica(b); checa("fechar fecha o da linha", pedidos[-1:] == [("fechar", alvo)])

        clica(com("text", "Armazenamento")[0])
        checa("mostra os grupos", ate(lambda: com("text", "Grupo")))
        clica(com("text", "Grupo")[0]); checa("abre o grupo", bool(com("text", "Pedaço")))
        clica(com("text", "‹  Voltar")[0]); checa("volta", not com("text", "Pedaço") and com("text", "Grupo"))
        clica(com("text", "HD")[0]); checa("sem HD avisa", ate(lambda: com("text", "Não achei esse disco")))
        clica(com("text", "SSD")[0])
        clica(com("rotulo", "Limpar")[0])
        checa("limpar num clique só", ate(lambda: com("text", "Pronto")) and not list(cache.iterdir()))

        clica(com("text", "Inicialização")[0])
        checa("lista o que liga", ate(lambda: com("text", "Notas")))
        clica(com("text", "Notas")[0]); checa("a chavinha desliga", ate(lambda: not inicio.ler()["meus"][0]["ligado"]))
        clica(com("rotulo", "Adicionar programa")[0]); checa("mostra os instalados", ate(lambda: com("text", "Jogo")))
        clica(com("text", "Jogo")[0]); checa("adiciona pela janela", ate(lambda: com("text", "Tirar") and (inicio.DELE / "jogo.desktop").exists()))
        clica(com("text", "Tirar")[0]); checa("tira pela janela", ate(lambda: not (inicio.DELE / "jogo.desktop").exists()))
        print(f"{ok} passaram, {falhou} falharam", flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
        os._exit(1 if falhou else 0)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    janela.abrir(str(tmp / "f.png"), 0, (1000, 680), 2, provar)

tmp = Path(tempfile.mkdtemp(dir=RAIZ / "rascunho"))
try:
    if "tela" not in sys.argv: sem_janela(tmp); com_janela(tmp)
    liga_com_o_pc(tmp); limpeza(tmp); tela(tmp)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
