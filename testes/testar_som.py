"""A tela de Som (19/12/2026), num sistema de som separado: não toca nem ouve nada do PC."""
import json, math, os, struct, subprocess, sys, time
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
if "--dentro" not in sys.argv:
    r = subprocess.run(["timeout", "110", str(RAIZ / "testes/som_de_mentira.sh"), sys.executable, __file__, "--dentro", *sys.argv[1:]], stderr=subprocess.PIPE, text=True)
    print("\n".join(l for l in r.stderr.splitlines() if not any(x in l for x in ("dbus-daemon", "Conexão terminada", "connection", "Pipe quebrado", "unconnected"))))
    sys.exit(r.returncode)

from jarvis.som import aparelhos as A, escuta  # noqa: E402
ok = falhou = 0
def checa(nome, cond):
    global ok, falhou
    if cond: ok += 1
    else: falhou += 1; print("FALHOU:", nome, flush=True)
def espera(cond, s=5):
    ate = time.time() + s
    while time.time() < ate:
        try:
            if cond(): return True
        except OSError: pass       # o sistema de som ainda estava se arrumando
        time.sleep(0.08)
    return False

# nomes, com os aparelhos de verdade do Léo
pci, usb = {"device.bus": "pci", "alsa.card_name": "HD-Audio Generic"}, {"device.bus": "usb"}
checa("caixa", A.nome_saida(pci, "analog-output-lineout", "", [])[0] == "Caixa ou fone")
checa("fone da frente", A.nome_saida(pci, "analog-output-headphones", "", [])[0] == "Fone")
checa("monitor", A.nome_saida(pci, "hdmi-output-0", "", [("LG", "HDMI")]) == ("Monitor LG", "Pelo cabo HDMI", "monitor"))
checa("fone sem fio", A.nome_saida({**usb, "alsa.card_name": "H510-PRO Wireless headset"}, "analog-output", "", []) == ("Fone sem fio", "H510-PRO", "fone"))
checa("microfone", A.nome_entrada({**usb, "alsa.card_name": "fifine Microphone"}, "analog-input-mic", "", set())[0] == "Microfone Fifine")
checa("webcam", A.nome_entrada({**usb, "alsa.card_name": "Fifine K420"}, "analog-input-mic", "", {"fifine k420"}) == ("Webcam", "Fifine K420", "webcam"))
checa("microfone do fone", A.nome_entrada({**usb, "alsa.card_name": "H510-PRO Wireless headset"}, "analog-input-mic", "", set())[0] == "Microfone do fone")
vol = {"volume": {"a": {"value": 65536}}, "mute": False, "properties": {}, "index": 1}
porta = lambda n, d: {"name": n, "availability": d}
placa = {**vol, "name": "placa", "active_port": "analog-output-lineout", "ports": [porta("analog-output-lineout", "available"), porta("analog-output-headphones", "available")]}
l = A.linhas([placa], "placa", lambda *a: A.nome_saida({"device.bus": "pci"}, *a[1:], []))
checa("fone na frente vira outra linha", [(x["nome"], x["padrao"]) for x in l] == [("Caixa ou fone", True), ("Fone", False)])
vazia = {**vol, "name": "v", "active_port": "x", "ports": [porta("x", "not available")]}
checa("nada encaixado não aparece", A.linhas([vazia], "outro", lambda *a: ("", "", "")) == [])

pactl = lambda *a: A.rodar("pactl", *a)
for n in ("caixa", "monitor"): pactl("load-module", "module-null-sink", f"sink_name={n}", f"sink_properties=node.description={n}_é")
for n in ("voz", "voz2"): pactl("load-module", "module-null-sink", f"sink_name={n}", "media.class=Audio/Source/Virtual")
s = A.Som()
checa("acha os aparelhos", espera(lambda: {x["aparelho"] for x in s.ler()["saidas"]} == {"caixa", "monitor"} and len(s.estado["entradas"]) == 2))
checa("nome com acento", s.estado["saidas"][0]["nome"].endswith("é"))
pactl("set-default-sink", "caixa"); pactl("set-default-source", "voz")
saida = lambda n: next(x for x in s.ler()["saidas"] if x["aparelho"] == n)
s.volume("caixa#", 40); checa("volume", abs(saida("caixa")["volume"] - 40) < 0.6)
s.volume("caixa#", 40, 20); x = saida("caixa"); checa("equilíbrio", abs(x["equilibrio"] - 20) <= 1 and abs(x["volume"] - 40) < 0.6)
s.volume("caixa#", 80); x = saida("caixa"); checa("mexer no volume guarda o equilíbrio", abs(x["equilibrio"] - 20) <= 1 and abs(x["volume"] - 80) < 0.6)
s.volume("caixa#", 130, 50); checa("passa de 100%", abs(saida("caixa")["volume"] - 130) < 0.6)
s.mudo("caixa#", True); checa("mudo", saida("caixa")["mudo"]); s.mudo("caixa#", False); s.volume("caixa#", 50)
s.escolher("monitor#"); checa("troca a saída", espera(lambda: saida("monitor")["padrao"])); s.escolher("caixa#")
s.volume("voz#", 60); checa("volume do microfone", abs(next(x for x in s.ler()["entradas"] if x["aparelho"] == "voz")["volume"] - 60) < 0.6)

zero = subprocess.Popen(["pacat", "--property=application.name=Tocador", "/dev/zero"], stderr=subprocess.DEVNULL)
zero2 = subprocess.Popen(["pacat", "--property=application.name=Tocador", "/dev/zero"], stderr=subprocess.DEVNULL)
mic = subprocess.Popen(["parec", "-d", "voz"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
dopc = subprocess.Popen(["parec", "-d", "caixa.monitor"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
meu = subprocess.Popen(["pacat", *escuta.MARCA, "/dev/zero"], stderr=subprocess.DEVNULL)
prog = lambda: (s.ler()["tocando"] or [None])[0]
espera(lambda: prog() and len(prog()["sons"]) == 2 and s.estado["ouvindo"])
checa("dois sons do mesmo programa = uma linha", len(s.estado["tocando"]) == 1 and len(prog()["sons"]) == 2)
checa("microfone: só quem ouve a voz", len(s.estado["ouvindo"]) == 1 and len(s.estado["ouvindo"][0]["sons"]) == 1)
i = prog()["id"]
s.volume(i, 30); checa("volume de um programa", abs(prog()["volume"] - 30) < 0.6 and abs(saida("caixa")["volume"] - 50) < 0.6)
s.mudo(i, True); checa("mudo de um programa", prog()["mudo"] and not saida("caixa")["mudo"]); s.mudo(i, False)
onde = lambda: prog()["onde"]
checa("segue o geral", onde() == saida("caixa")["nome"] and prog()["alvo"] == "")
s.mandar(i, "monitor#"); checa("manda só ele pro monitor", espera(lambda: onde() == saida("monitor")["nome"] and prog()["alvo"] == "monitor#"))
s.mandar(i, ""); checa("volta a seguir o geral", espera(lambda: onde() == saida("caixa")["nome"] and prog()["alvo"] == ""))
s.escolher("monitor#"); checa("trocou o geral, ele vai junto", espera(lambda: onde() == saida("monitor")["nome"])); s.escolher("caixa#")

checa("avisos", len(A.avisos()) == 13)
A.ligar_aviso("map", True); checa("liga aviso", next(a for a in A.avisos() if a["id"] == "map")["ligado"])
A.por_volume_avisos(40); checa("volume dos avisos", abs(A.volume_avisos() - 40) < 0.5)
antes = A._guardado_avisos(); checa("guarda o resto", set(antes) >= {"mute", "volumes", "channels"})
som = subprocess.Popen(["paplay", "--property=media.role=event", A.arquivo_do_aviso("login")], stderr=subprocess.DEVNULL)
def dele():
    e = [x for x in json.loads(pactl("-f", "json", "list", "sink-inputs")) if x["properties"].get("media.role") in ("event", "Notification")]
    return e and abs(A._volume(e[0]) - 40) < 1
checa("o volume dos avisos vale de verdade", espera(dele, 2)); som.kill()
checa("aviso não aparece como programa", all(t["nome"] != "paplay" for t in s.ler()["tocando"]))
A.por_amplifica(True); checa("opção de passar de 100%", A.amplifica()); A.por_amplifica(False)

checa("altura da voz", escuta.altura(b"\0\0" * 100) == 0 and escuta.altura(struct.pack("<h", 32767) * 100) > 0.99)
lado = escuta.so_de_um_lado(A.arquivo_do_aviso("notification"), "esquerda"); v = struct.unpack(f"<{len(lado) // 2}h", lado)
checa("testar só a esquerda", max(v[0::2]) > 500 and max(map(abs, v[1::2])) == 0)
lado = escuta.so_de_um_lado(A.arquivo_do_aviso("notification"), "direita"); v = struct.unpack(f"<{len(lado) // 2}h", lado)
checa("testar só a direita", max(v[1::2]) > 500 and max(map(abs, v[0::2])) == 0)

# ---- a janela, com cliques ----
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from jarvis.som import janela  # noqa: E402
FOTO = RAIZ / "rascunho/som/real.png"

def pausa(ms):                # o qWait do Qt segura as outras threads do Python; este não
    l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()

def provar(w, dados):
    def todos(i):
        for f in i.childItems():
            if f.isVisible():
                yield f; yield from todos(f)
    com = lambda prop, valor: [i for i in todos(w.contentItem()) if i.property(prop) == valor]
    meio = lambda i: i.mapToScene(QPointF(i.width() / 2, i.height() / 2)).toPoint()
    def clica(i): QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, meio(i)); pausa(60)
    def ate(c, s=4):
        fim = time.time() + s
        while time.time() < fim:
            if c(): return True
            pausa(50)
        return bool(c())
    def em(i, fr): return i.mapToScene(QPointF(9 + (i.width() - 18) * fr, i.height() / 2)).toPoint()
    def arrasta(i, de, para):
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, em(i, de))
        for k in range(1, 21): QTest.mouseMove(w, em(i, de + (para - de) * k / 20)); pausa(15)
        QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, em(i, para)); pausa(50)
    barras = lambda: sorted((i for i in todos(w.contentItem()) if i.property("fracao") is not None and i.property("centro") is not None), key=lambda i: (meio(i).x() > 500, meio(i).y()))
    nome = saida("caixa")["nome"]
    checa("tela: mostra as saídas", ate(lambda: com("text", nome)))
    arrasta(barras()[0], 0.5, 0.2); vistos = []
    for _ in range(16): vistos.append(round(dados.saidas[0]["volume"])); pausa(60)
    checa("tela: arrastar muda o volume", abs(saida("caixa")["volume"] - 20) < 1.5)
    checa("tela: a bolinha não volta pra trás", set(vistos) == {vistos[0]} and abs(vistos[0] - 20) <= 1)
    arrasta(barras()[1], 0.5, 0.25); checa("tela: equilíbrio", ate(lambda: abs(saida("caixa")["equilibrio"] - 25) <= 2))
    arrasta(barras()[1], 0.25, 0.51); checa("tela: perto do meio gruda no meio", ate(lambda: saida("caixa")["equilibrio"] == 50))
    clica(com("text", saida("monitor")["nome"])[0]); checa("tela: troca a saída", ate(lambda: saida("monitor")["padrao"] and next(x for x in dados.saidas if x["aparelho"] == "monitor")["padrao"]))
    s.escolher("caixa#"); checa("tela: mudou por fora, ela acompanha", ate(lambda: dados.saidas[0]["padrao"]))
    tom = struct.pack("<4800h", *(int(9000 * math.sin(2 * math.pi * 300 * t / 48000)) for t in range(4800))) * 30
    alto = subprocess.Popen(["pacat", "-d", "monitor", "--rate=48000", "--channels=1", "--format=s16le"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    import threading; threading.Thread(target=lambda: alto.communicate(tom), daemon=True).start()
    ate(lambda: subprocess.run(["pw-link", "monitor:monitor_FL", "voz:input_FL"], stderr=subprocess.DEVNULL).returncode == 0, 2)   # o "microfone" ouve isso
    checa("tela: a barrinha sobe com a voz", ate(lambda: dados.nivel > 0.3 and dados.falando, 3))
    clica(com("rotulo", "Gravar")[0]); checa("tela: grava", ate(lambda: dados.gravacao == "gravando", 1) and ate(lambda: dados.gravacao == "tocando", 7)); checa("tela: toca e acaba", ate(lambda: dados.gravacao == "", 8))
    clica(com("rotulo", "Direita")[0]); checa("tela: testa a caixa", dados.testando == "direita" and ate(lambda: dados.testando == "", 6))
    chave = com("ligada", False)[0]; clica(chave); checa("tela: passar de 100%", ate(A.amplifica) and dados.amplifica)
    arrasta(barras()[0], 0.2, 0.9); checa("tela: volume 135", ate(lambda: abs(saida("caixa")["volume"] - 135) < 3))
    clica(com("ligada", True)[0]); checa("tela: desligou, volta pra 100", ate(lambda: abs(saida("caixa")["volume"] - 100) < 1))
    clica(com("text", "Programas")[0]); ate(lambda: dados.tocando)
    checa("tela: nos Programas não ouve o microfone", ate(lambda: dados._ouvido._p is None))
    checa("tela: programas", bool(com("text", dados.tocando[0]["nome"])))
    arrasta(barras()[0], 0.3, 0.7); checa("tela: volume do programa", ate(lambda: abs(prog()["volume"] - 70) < 2))
    menu = min(com("text", nome), key=lambda i: meio(i).y()); clica(menu); op = [i for i in com("text", saida("monitor")["nome"])]
    clica(op[-1]); checa("tela: manda o programa", ate(lambda: prog()["alvo"] == "monitor#"))
    ate(lambda: com("text", saida("monitor")["nome"])); clica(com("text", saida("monitor")["nome"])[0]); clica(com("text", "Seguir o geral")[0])
    checa("tela: volta ao geral", ate(lambda: prog()["alvo"] == ""))
    clica(com("text", "Avisos")[0]); ate(lambda: com("text", "Abrir janela"))
    clica(com("text", "Abrir janela")[0]); checa("tela: desliga o aviso", ate(lambda: not next(a for a in A.avisos() if a["id"] == "map")["ligado"]))
    clica(com("rotulo", "Desligar todos")[0]); checa("tela: desliga todos", ate(lambda: not any(a["ligado"] for a in A.avisos())))
    clica(com("rotulo", "Ligar todos")[0]); checa("tela: liga todos", ate(lambda: all(a["ligado"] for a in A.avisos())))
    for p in (zero, zero2, mic, dopc, meu): p.kill()
    clica(com("text", "Programas")[0]); checa("tela: ninguém com som", ate(lambda: com("text", "Nenhum programa com som agora") and com("text", "Ninguém está te ouvindo agora")))
    print(f"{ok} passaram, {falhou} falharam", flush=True)
    dados.fechar(); os._exit(1 if falhou else 0)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
def seguro(w, dados):
    try: provar(w, dados)
    except Exception: import traceback; traceback.print_exc(); print(f"{ok} passaram, {falhou} falharam + parou no meio", flush=True); os._exit(1)
janela.abrir(0, str(FOTO), (1000, 680), 1.5, seguro)
