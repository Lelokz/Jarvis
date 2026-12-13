"""O aviso de disco cheio não repete ao religar a NOVA (13/12/2026)."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.monitor import alerta  # noqa: E402

ok = falhou = 0
def checa(nome, cond):
    global ok, falhou
    if cond: ok += 1
    else: falhou += 1; print("FALHOU:", nome)

def leitura(pct):
    return {"discos": [{"ponto": "/hd", "pct": pct, "tipo": "HD", "titulo": "HD", "livre": 13}],
            "gpu": None, "cpu": {"temp": 50}, "ram": {"disponivel": 8}}

def novo(arq):
    alerta.ESTADO_DISCO = arq
    v = alerta.Vigia()
    return lambda pct: v.conferir(leitura(pct), 0.0)

with tempfile.TemporaryDirectory() as tmp:
    arq = Path(tmp) / "disco.json"
    v1 = novo(arq)
    checa("1ª vez a 96% avisa", len(v1(96)) == 1)
    checa("de novo a 96% não", v1(96) == [])
    v2 = novo(arq)
    checa("religou a 96%: quieta", v2(96) == [])
    checa("piorou pra 98%: avisa", len(v2(98)) == 1)
    v3 = novo(arq)
    checa("religou a 98%: quieta", v3(98) == [])
    checa("baixou de 93%: nada", v3(90) == [])
    v4 = novo(arq)
    checa("depois de baixar, encheu de novo: avisa", len(v4(96)) == 1)
    alerta.ESTADO_DISCO = Path(tmp) / "nao" / "existe.json"
    checa("sem arquivo: avisa normal", len(alerta.Vigia().conferir(leitura(96), 0.0)) == 1)

print(f"{ok} passaram, {falhou} falharam")
sys.exit(1 if falhou else 0)
