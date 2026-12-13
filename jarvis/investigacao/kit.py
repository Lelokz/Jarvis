"""O kit do Modo Investigação (13/12/2026): ferramentas que a NOVA chama pelo terminal
quando está investigando. Roda no ambiente próprio, no HD
(Arquivo/Programas/nova-investigacao/venv), pelo atalho `nova-investiga`.

    nova-investiga youtube "busca" [-n 20]        vídeos do YouTube (título, canal, link, duração, data)
    nova-investiga legendas LINK [--idioma pt,en] o texto falado de um vídeo (legenda), pra achar uma frase
    nova-investiga quadros VIDEO [-n 8]           tira os quadros mais diferentes do vídeo (pra busca reversa)
    nova-investiga imagem IMAGEM                  busca reversa (Yandex e TinEye): onde mais essa imagem aparece
    nova-investiga musica ARQUIVO                 Shazam: qual música toca no áudio/vídeo
    nova-investiga ocr IMAGEM                     o texto escrito na imagem
    nova-investiga fala ARQUIVO                   transcreve a fala de um áudio/vídeo (Whisper)
    nova-investiga arquivo LINK                   versões antigas da página no arquivo da internet (Wayback)
    nova-investiga wiki "termo" [--idioma pt]     resumo da Wikipédia
    nova-investiga baixar LINK                    baixa vídeo/imagem/áudio pra pasta atual
    nova-investiga confere CLIPE LINK_OU_VIDEO    o clipe está dentro desse vídeo? em que minuto? (compara quadros)

A saída é texto simples, uma coisa por linha, pra ela ler.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

_ESTUDIO = Path.home() / ".local/share/lelokz-estudio/ffmpeg"
FFMPEG = shutil.which("ffmpeg") or str(_ESTUDIO / "ffmpeg")
FFPROBE = shutil.which("ffprobe") or str(_ESTUDIO / "ffprobe")
JARVIS_PY = Path.home() / "Projetos/Jarvis/.venv/bin/python"
UA = "nova-investiga/1.0 (assistente pessoal)"


def _yt_dlp(*args: str) -> subprocess.CompletedProcess:
    exe = Path(sys.executable).with_name("yt-dlp")
    extra = ["--js-runtimes", "node"] if shutil.which("node") else []
    return subprocess.run([str(exe), *extra, *args], capture_output=True, text=True, timeout=300)


def _json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def youtube(busca: str, n: int) -> None:
    r = _yt_dlp("--flat-playlist", "-j", f"ytsearch{n}:{busca}")
    for linha in r.stdout.splitlines():
        try:
            v = json.loads(linha)
        except ValueError:
            continue
        dur = v.get("duration")
        dur = f"{int(dur) // 60}:{int(dur) % 60:02d}" if dur else "?"
        print(f"{v.get('title')} | {v.get('channel') or v.get('uploader')} | {dur} | "
              f"{v.get('url') or 'https://www.youtube.com/watch?v=' + str(v.get('id'))}")
    if not r.stdout.strip():
        print("nada achado", r.stderr.strip()[-300:])


def legendas(link: str, idiomas: str) -> None:
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
        _yt_dlp("--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", idiomas,
                "--sub-format", "json3", "-o", f"{tmp}/l.%(ext)s", link)
        achou = False
        for arq in sorted(Path(tmp).glob("*.json3")):
            achou = True
            print(f"--- legenda {arq.suffixes[0].strip('.')} ---")
            dados = json.loads(arq.read_text())
            for ev in dados.get("events", []):
                texto = "".join(s.get("utf8", "") for s in ev.get("segs", []) or []).strip()
                if texto:
                    t = int(ev.get("tStartMs", 0)) // 1000
                    print(f"[{t // 60}:{t % 60:02d}] {texto}")
        if not achou:
            print("esse vídeo não tem legenda nesses idiomas")


def quadros(video: str, n: int) -> None:
    pasta = Path(video).with_suffix("").name + "-quadros"
    Path(pasta).mkdir(exist_ok=True)
    # Os quadros onde a cena muda; se forem poucos, completa com quadros a cada pedaço igual.
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", video, "-vf", "select='gt(scene,0.25)',scale=960:-2",
                    "-vsync", "vfr", "-frames:v", str(n), f"{pasta}/cena-%02d.jpg"], timeout=300)
    if len(list(Path(pasta).glob("*.jpg"))) < max(3, n // 2):
        dur = subprocess.run([FFPROBE, "-v", "error",
                              "-show_entries", "format=duration", "-of", "csv=p=0", video],
                             capture_output=True, text=True).stdout.strip()
        dur = float(dur or 5)
        for i in range(n):
            t = dur * (i + 0.5) / n
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                            "-vf", "scale=960:-2", f"{pasta}/parte-{i + 1:02d}.jpg"], timeout=60)
    for f in sorted(Path(pasta).glob("*.jpg")):
        print(f.resolve())


def imagem(arq: str) -> None:
    from PicImageSearch import Network, Tineye, Yandex

    async def buscar():
        async with Network() as c:
            for nome, cls in (("Yandex", Yandex), ("TinEye", Tineye)):
                try:
                    r = await cls(client=c).search(file=arq)
                except Exception as e:  # noqa: BLE001
                    print(f"--- {nome}: falhou ({type(e).__name__}) ---")
                    continue
                itens = getattr(r, "raw", None) or []
                print(f"--- {nome}: {len(itens)} resultados ---")
                for i in itens[:25]:
                    titulo = getattr(i, "title", "") or ""
                    print(f"{titulo[:120]} | {getattr(i, 'url', '')}")
    asyncio.run(buscar())
    print("(Google Lens não entra aqui: se precisar, abra lens.google.com pelo navegador.)")


def musica(arq: str) -> None:
    from shazamio import Shazam
    r = asyncio.run(Shazam().recognize(arq))
    t = r.get("track") or {}
    if not t:
        print("o Shazam não reconheceu nenhuma música")
        return
    print(f"{t.get('title')} - {t.get('subtitle')} | {t.get('url', '')}")


def ocr(arq: str) -> None:
    from rapidocr_onnxruntime import RapidOCR
    res, _ = RapidOCR()(arq)
    for item in res or []:
        print(item[1])
    if not res:
        print("nenhum texto na imagem")


def fala(arq: str) -> None:
    # O Whisper que a NOVA já tem, no ambiente dela (na placa se der, senão no processador).
    codigo = (
        "import sys\n"
        "from jarvis import cuda_setup; cuda_setup.preparar()\n"
        "from faster_whisper import WhisperModel\n"
        "try:\n m = WhisperModel('large-v3-turbo', device='cuda', compute_type='int8_float16')\n"
        " segs, info = m.transcribe(sys.argv[1], vad_filter=False); segs = list(segs)\n"
        "except Exception:\n m = WhisperModel('small', device='cpu', compute_type='int8')\n"
        " segs, info = m.transcribe(sys.argv[1], vad_filter=False)\n"
        "print('idioma:', info.language)\n"
        "for s in segs:\n print(f'[{int(s.start)//60}:{int(s.start)%60:02d}] {s.text.strip()}')\n")
    r = subprocess.run([str(JARVIS_PY), "-c", codigo, str(Path(arq).resolve())], capture_output=True, text=True,
                       timeout=900, cwd=str(JARVIS_PY.parent.parent.parent))
    print(r.stdout.strip() or ("falhou: " + r.stderr.strip()[-300:]))


def arquivo(link: str) -> None:
    url = ("https://web.archive.org/cdx/search/cdx?output=json&limit=40&collapse=timestamp:6&url="
           + urllib.parse.quote(link, safe=""))
    try:
        linhas = _json(url)
    except Exception:  # noqa: BLE001 - a lista completa às vezes não responde: vai ano a ano
        linhas = None
    if linhas is None:
        vistos = set()
        for ano in ("2010", "2014", "2017", "2020", "2022", "2024", "2026"):
            try:
                snap = _json("https://archive.org/wayback/available?timestamp=" + ano + "&url="
                             + urllib.parse.quote(link, safe=""))["archived_snapshots"].get("closest") or {}
            except Exception:  # noqa: BLE001
                continue
            if snap.get("url") and snap["url"] not in vistos:
                vistos.add(snap["url"])
                ts = snap.get("timestamp", "")
                print(f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} | {snap.get('status')} | {snap['url']}")
        if not vistos:
            print("nenhuma versão guardada dessa página (ou o arquivo da internet não respondeu)")
        return
    if len(linhas) <= 1:
        print("nenhuma versão guardada dessa página")
        return
    for l in linhas[1:]:
        ts, orig, status = l[1], l[2], l[4]
        print(f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} | {status} | https://web.archive.org/web/{ts}/{orig}")


def wiki(termo: str, idioma: str) -> None:
    base = f"https://{idioma}.wikipedia.org/w/api.php?format=json&"
    busca = _json(base + "action=query&list=search&srlimit=5&srsearch=" + urllib.parse.quote(termo))
    resultados = busca.get("query", {}).get("search", [])
    if not resultados:
        print("nada na Wikipédia")
        return
    titulo = resultados[0]["title"]
    pag = _json(base + "action=query&prop=extracts&explaintext=1&exintro=1&redirects=1&titles="
                + urllib.parse.quote(titulo))
    for p in pag.get("query", {}).get("pages", {}).values():
        print(f"{p.get('title')} | https://{idioma}.wikipedia.org/wiki/{urllib.parse.quote(p.get('title', ''))}")
        print(p.get("extract", "")[:3000])
    outros = [r["title"] for r in resultados[1:]]
    if outros:
        print("outros artigos:", "; ".join(outros))


def baixar(link: str) -> None:
    r = _yt_dlp("-o", "%(title).80s [%(id)s].%(ext)s", "--print", "after_move:filepath", link)
    print(r.stdout.strip() or ("não deu: " + r.stderr.strip()[-300:]))


def _assinaturas(video: str, passo: float) -> list[tuple[float, int]]:
    """Uma "impressão" de 64 bits por quadro (dHash), um quadro a cada `passo` segundos."""
    r = subprocess.run([FFMPEG, "-v", "error", "-i", video, "-vf", f"fps=1/{passo},scale=9:8,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, timeout=1800)
    dados, saida = r.stdout, []
    for i in range(len(dados) // 72):
        q = dados[i * 72:(i + 1) * 72]
        bits = 0
        for y in range(8):
            for x in range(8):
                bits = (bits << 1) | (q[y * 9 + x] > q[y * 9 + x + 1])
        saida.append((i * passo, bits))
    return saida


def confere(clipe: str, alvo: str) -> None:
    if alvo.startswith("http"):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            r = _yt_dlp("-f", "bv*[height<=360]/b[height<=360]/worst", "-o", f"{tmp}/v.%(ext)s",
                        "--print", "after_move:filepath", alvo)
            arq = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
            if not arq:
                print("não deu pra baixar o vídeo:", r.stderr.strip()[-200:])
                return
            return confere(clipe, arq)
    c = _assinaturas(clipe, 0.5)
    v = _assinaturas(alvo, 0.5)
    if not c or not v:
        print("não deu pra ler um dos vídeos")
        return
    dist = lambda a, b: bin(a ^ b).count("1")
    melhor = (99.0, 0.0)
    for ini in range(0, max(1, len(v) - len(c) + 1)):
        d = sum(dist(c[k][1], v[ini + k][1]) for k in range(min(len(c), len(v) - ini))) / len(c)
        if d < melhor[0]:
            melhor = (d, v[ini][0])
    d, t = melhor
    veredito = "É ESSE (bate quase igual)" if d <= 4 else "parecido, conferir no olho" if d <= 12 else "não é esse"
    print(f"{veredito} | diferença média {d:.1f}/64 | começa em {int(t) // 60}:{int(t) % 60:02d}")


def main() -> int:
    p = argparse.ArgumentParser(prog="nova-investiga")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("youtube"); s.add_argument("busca"); s.add_argument("-n", type=int, default=20)
    s = sub.add_parser("legendas"); s.add_argument("link"); s.add_argument("--idioma", default="pt.*,en.*")
    s = sub.add_parser("quadros"); s.add_argument("video"); s.add_argument("-n", type=int, default=8)
    s = sub.add_parser("imagem"); s.add_argument("arquivo")
    s = sub.add_parser("musica"); s.add_argument("arquivo")
    s = sub.add_parser("ocr"); s.add_argument("arquivo")
    s = sub.add_parser("fala"); s.add_argument("arquivo")
    s = sub.add_parser("arquivo"); s.add_argument("link")
    s = sub.add_parser("wiki"); s.add_argument("termo"); s.add_argument("--idioma", default="pt")
    s = sub.add_parser("baixar"); s.add_argument("link")
    s = sub.add_parser("confere"); s.add_argument("clipe"); s.add_argument("alvo")
    a = p.parse_args()
    {"youtube": lambda: youtube(a.busca, a.n), "legendas": lambda: legendas(a.link, a.idioma),
     "quadros": lambda: quadros(a.video, a.n), "imagem": lambda: imagem(a.arquivo),
     "musica": lambda: musica(a.arquivo), "ocr": lambda: ocr(a.arquivo), "fala": lambda: fala(a.arquivo),
     "arquivo": lambda: arquivo(a.link), "wiki": lambda: wiki(a.termo, a.idioma),
     "baixar": lambda: baixar(a.link), "confere": lambda: confere(a.clipe, a.alvo)}[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
