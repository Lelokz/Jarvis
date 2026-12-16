import QtQuick
import QtQuick.Window

// A barrinha do Modo Ajudante (12/11/2026), a aprovada pelo Léo em vídeo: fica
// embaixo, no meio da tela, um pouco acima da barra de tarefas. Entra como uma
// bolinha que estica (mola); VERDE te ouvindo, ROXO pensando, na COR DA PERSONA
// falando; as barrinhas mexem de verdade com o volume (o do microfone quando
// ele fala, o da voz dela quando ela fala), faíscas nas batidas fortes, borda
// que gira pensando. A legenda anda JUNTO com a fala: cada frase aparece no
// tempo do áudio dela (evento fala_trecho), nunca num ritmo fixo.
Window {
    id: barra
    // 13/11: no teste real ela tava grande demais; tudo é desenhado no tamanho
    // antigo e encolhido por esta escala (0,62 = uns 510 de largura na tela).
    readonly property real escala: 0.62
    // 270 de altura com a pílula a 90 do pé: sobra lugar pro brilho em volta (antes cortava)
    // e pra legenda em cima. A janela desce 40 por cima da barra de tarefas, só com o brilho.
    // 13/11: a legenda grande quebra linha e o balão cresce PRA CIMA (a janela cresce junto,
    // senão o texto saía do balão e era cortado). Até 6 linhas; passou, mostra as últimas.
    property int linhasLegenda: 1
    readonly property int maxLinhas: 6
    // A Capri (14/12/2026): a barra dela é a da maquete aprovada (o busto dela atrás da ponta
    // esquerda, contorno quebrado, lascas): mais larga e mais alta pro busto caber.
    property bool capri: false
    // 15/12/2026: quem manda é a janela (capriPedido/nomePedido/corPedido), mas a barra só
    // troca de cara ABERTA. Fechando (o X dorme a NOVA e a persona volta pro Jarvis no meio
    // da animação) ela continua com a cara que tinha: antes parecia que havia duas barras.
    property bool capriPedido: false
    property string nomePedido: "JARVIS"
    property color corPedido: "#4da3ff"
    function copiarPersona() { capri = capriPedido; nomePersona = nomePedido; corPersona = corPedido }
    onCapriPedidoChanged: if (aberta || !visible) copiarPersona()
    onNomePedidoChanged: if (aberta || !visible) copiarPersona()
    onCorPedidoChanged: if (aberta || !visible) copiarPersona()
    width: Math.round((capri ? 1100 : 980) * escala)
    height: Math.round((capri ? Math.max(480, 300 + linhasLegenda * 32) : 270 + (linhasLegenda - 1) * 32) * escala)
    // Janela de verdade, não "filha" da janela grande: senão o Cinnamon some com
    // ela junto quando a NOVA minimiza (foi o que aconteceu no teste de 12/11).
    transientParent: null
    x: Screen.virtualX + (Screen.width - width) / 2
    y: Screen.virtualY + Screen.desktopAvailableHeight - height + Math.round(46 * escala)
    color: "transparent"
    // 13/11: a máscara de clique do X11 cortava o DESENHO também (sumiam a legenda e o
    // brilho). Agora a barra inteira deixa o clique passar e os botões têm janelinha própria.
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
           | Qt.WindowTransparentForInput
    title: "NOVA · Modo Voz"

    property string estado: "dormindo"       // o da NOVA
    property real nivelMic: 0
    property color corPersona: "#4da3ff"
    property string nomePersona: "JARVIS"
    signal fechar()

    // ---- o que a barra mostra agora ----
    property real abrindo: 0                 // 0 -> 1 (a mola de entrar)
    property real nivelFala: 0
    property string legenda: ""
    property string rotulo: ""
    property var frase: null                 // {texto, dur, t0}
    property real ultimaFala: 0
    property bool pausado: false

    readonly property string modo: estado === "pensando" ? "pensando"
        : (estado === "falando" ? "falando" : (estado === "escutando" || estado === "ouvindo") ? "ouvindo" : "parado")
    readonly property color corAlvo: pausado ? Qt.darker(corPersona, 1.6) : modo === "ouvindo" ? "#38d39f" : modo === "pensando" ? "#9b7bff" : corPersona

    // O Modo Voz (13/11/2026): a barra só existe na tela enquanto ela está acordada.
    // `aberta` true = abre com a mola; false = encolhe de volta pra bolinha e some.
    property bool aberta: false
    onAbertaChanged: {
        if (aberta) { copiarPersona(); sair.stop(); if (!visible) abrindo = 0; visible = true; raise(); entrar.restart() }
        else if (visible) { entrar.stop(); sair.restart() }
    }
    onVisibleChanged: if (visible && abrindo === 0) entrar.restart()
    NumberAnimation { id: entrar; target: barra; property: "abrindo"; to: 1; duration: 1400 }
    SequentialAnimation {
        id: sair
        NumberAnimation { target: barra; property: "abrindo"; to: 0; duration: 750; easing.type: Easing.InCubic }
        ScriptAction { script: barra.visible = false }
    }

    Connections {
        target: typeof ponte !== "undefined" ? ponte : null
        ignoreUnknownSignals: true
        function onFalaTrecho(texto, dur) {
            // pedaço sem texto = continuação da mesma frase: a legenda anda mais devagar
            if (texto) barra.frase = { texto: texto, dur: Math.max(0.3, dur), t0: Date.now() / 1000 }
            else if (barra.frase) barra.frase = { texto: barra.frase.texto, dur: barra.frase.dur + dur, t0: barra.frase.t0 }
            barra.ultimaFala = Date.now() / 1000
        }
        function onFalaNivel(v) { barra.nivelFala = v }
        // pausou: a voz parou, então a legenda some junto (13/11)
        function onPausaMudou(p) { barra.pausado = p; if (p) { barra.frase = null; barra.legenda = "" } }
        // A fala do Léo NÃO vira legenda (pedido dele, 12/11): a barra verde já mostra que está ouvindo.
        function onVoceDisse(texto, origem) { barra.frase = null; barra.legenda = "" }
        // 13/11: "ouvindo" NÃO apaga mais nada (o microfone fica aberto enquanto ela
        // trabalha, e isso sumia com o "Pensando…" em 1 s). Só a fala dele limpa.
        function onEstadoMudou(e) {
            if (e === "pensando") { barra.frase = null; barra.legenda = "Pensando…" }
        }
    }

    // A legenda da frase que está tocando: as letras aparecem no tempo do áudio dela.
    // O rótulo pequeno em cima da legenda: o que ela está fazendo agora.
    function rotuloAgora() {
        if (pausado && modo !== "falando") return "PAUSADO"
        if (modo === "falando") return nomePersona
        if (modo === "pensando") return capri ? "PENSANDO" : nomePersona + " · PENSANDO"
        if (modo === "ouvindo") return "TE OUVINDO"
        return nomePersona
    }
    function legendaDaFala() {
        if (!frase) return legenda !== "" ? legenda : (modo === "ouvindo" ? "Ouvindo…" : "")
        // a última frase dela fica uns 6 s depois de acabar
        if (modo !== "falando" && Date.now() / 1000 > frase.t0 + frase.dur + 6)
            return modo === "ouvindo" ? "Ouvindo…" : ""
        var k = Math.min(1, (Date.now() / 1000 - frase.t0) / (frase.dur * 0.94))
        var n = Math.max(1, Math.round(frase.texto.length * k))
        // não corta palavra no meio: anda até o fim da palavra que está sendo dita
        var fim = frase.texto.indexOf(" ", n); if (k >= 1 || fim < 0) fim = frase.texto.length
        return frase.texto.slice(0, Math.min(fim, n + 2))
    }

    Timer { interval: 16; running: barra.visible; repeat: true; onTriggered: tela.requestPaint() }

    Canvas {
        id: tela
        opacity: Math.min(1, barra.abrindo * 2.5)     // aparece/some junto com a mola
        anchors.fill: parent
        renderTarget: Canvas.FramebufferObject
        property var alt: []
        property var parts: []
        property real rmsS: 0
        property real brilho: 0
        property var cor: [77, 163, 255]
        property int f: 0
        property real ultimoNivel: 0
        function rgba(c, a) { return "rgba(" + (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0) + "," + a + ")" }
        function clara(c, k) { return [c[0] + (255 - c[0]) * k, c[1] + (255 - c[1]) * k, c[2] + (255 - c[2]) * k] }
        // quebra a frase em linhas que cabem em `max` (palavra inteira; palavra gigante quebra no meio)
        function quebrar(g, texto, max) {
            var palavras = texto.split(" "), linhas = [], atual = ""
            for (var i = 0; i < palavras.length; i++) {
                var tenta = atual ? atual + " " + palavras[i] : palavras[i]
                if (g.measureText(tenta).width <= max || !atual) atual = tenta
                else { linhas.push(atual); atual = palavras[i] }
                while (g.measureText(atual).width > max && atual.length > 1) {
                    var n = atual.length
                    while (n > 1 && g.measureText(atual.slice(0, n)).width > max) n--
                    linhas.push(atual.slice(0, n)); atual = atual.slice(n)
                }
            }
            if (atual) linhas.push(atual)
            return linhas
        }
        // ---- a barra da Capri (a maquete aprovada em 14/12/2026, agora animada) ----
        function rnd(i) { var v = Math.sin(i * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v) }
        function pintarCapri(g, W, H, cx, base, x, y, w, h, modo, k) {
            var rms = rmsS, rosa = [255, 36, 92], verde = [43, 255, 136]
            if (h < 4) return
            function liso() {
                var c = Math.min(18, h / 4); g.beginPath(); g.moveTo(x + c, y); g.lineTo(x + w - c, y); g.lineTo(x + w, y + c); g.lineTo(x + w, y + h - c)
                g.lineTo(x + w - c, y + h); g.lineTo(x + c, y + h); g.lineTo(x, y + h - c); g.lineTo(x, y + c); g.closePath()
            }
            function casco(dx, dy, tremor) {
                var c = Math.min(18, h / 4), pts = [], n = 14
                pts.push([x + c, y])
                for (var i = 1; i < n; i++) {
                    var px = x + c + (w - 2 * c) * i / n
                    var sobe = rnd(i) > 0.62 ? (6 + rnd(i + 40) * 12 * (1 + rms)) * Math.min(1, h / 72) : 0
                    pts.push([px - 6, y]); pts.push([px, y - sobe]); pts.push([px + 6, y])
                }
                pts.push([x + w - c, y]); pts.push([x + w, y + c]); pts.push([x + w, y + h - c]); pts.push([x + w - c, y + h])
                for (i = n - 1; i >= 1; i--) {
                    px = x + c + (w - 2 * c) * i / n
                    var desce = rnd(i + 90) > 0.75 ? (4 + rnd(i + 70) * 8 * (1 + rms)) * Math.min(1, h / 72) : 0
                    pts.push([px + 5, y + h]); pts.push([px, y + h + desce]); pts.push([px - 5, y + h])
                }
                pts.push([x + c, y + h]); pts.push([x, y + h - c]); pts.push([x, y + c])
                g.beginPath()
                for (i = 0; i < pts.length; i++) {
                    var tx = pts[i][0] + dx + (tremor ? (rnd(i + f * 7) - 0.5) * tremor : 0)
                    var ty = pts[i][1] + dy + (tremor ? (rnd(i * 3 + f) - 0.5) * tremor : 0)
                    if (i === 0) g.moveTo(tx, ty); else g.lineTo(tx, ty)
                }
                g.closePath()
            }
            // brilho em volta
            for (var b = 6; b >= 1; b--) { g.strokeStyle = rgba(cor, 0.05); g.lineWidth = b * (5 + rms * 5); g.lineJoin = "round"; liso(); g.stroke() }
            casco(0, 0, 0); g.fillStyle = "rgba(12,6,14,0.95)"; g.fill()
            // purpurina por dentro
            g.save(); casco(0, 0, 0); g.clip()
            for (var p = 0; p < 140; p++) {
                var pisca = 0.5 + 0.5 * Math.sin(f * 0.07 + p * 2.3)
                g.fillStyle = rgba(clara(cor, 0.4), 0.10 + 0.25 * pisca); g.fillRect(x + rnd(p) * w, y + rnd(p + 500) * h, 1.6, 1.6)
            }
            g.restore()
            // a borda com os fantasmas roxos deslocados (glitch de cor)
            var sep = modo === "falando" ? 2 + rms * 3 : 1.2
            g.lineWidth = 1.6
            g.strokeStyle = "rgba(155,44,255,0.7)"; casco(-sep, 0, modo === "falando" ? 2 : 0); g.stroke()
            g.strokeStyle = "rgba(180,60,255,0.5)"; casco(sep, 0, modo === "falando" ? 2 : 0); g.stroke()
            g.lineWidth = 2.2; g.strokeStyle = rgba(cor, 1); casco(0, 0, 0); g.stroke()
            // as barrinhas: lascas inclinadas, mexendo com o volume de verdade
            var N = 40, ix = x + 160, iw = Math.max(0, w - 160 - 120), passo = iw / N
            var vis = Math.max(0, (k - 0.35) / 0.65)
            if (alt.length !== N) { alt = []; for (var i0 = 0; i0 < N; i0++) alt.push(4) }
            for (var i = 0; i < N; i++) {
                var d = Math.abs(i - (N - 1) / 2) / ((N - 1) / 2), a
                if (modo === "falando" || modo === "ouvindo") {
                    var mexe = 0.55 + 0.45 * Math.sin(f * 0.37 + i * 1.7) * Math.cos(f * 0.21 + i * 0.6)
                    a = 5 + rms * 50 * (1 - d * 0.55) * mexe
                } else if (modo === "pensando") a = 6 + 14 * (0.5 + 0.5 * Math.sin(i * 0.42 - f * 0.38)) * (1 - d * 0.5)
                else a = 5 + 2 * Math.sin(f * 0.09 + i * 0.5)
                alt[i] += (a - alt[i]) * (a > alt[i] ? 0.55 : 0.2)
                var mostra = Math.max(0, Math.min(1, vis * 1.6 - d * 0.6)); if (mostra <= 0) continue
                var hb = alt[i] * mostra, bx = ix + i * passo, bw = passo * 0.62, inc = 3
                g.globalAlpha = 0.55 + 0.45 * (1 - d)
                var gr = g.createLinearGradient(0, base - hb / 2, 0, base + hb / 2)
                gr.addColorStop(0, rgba(clara(cor, 0.6), 1)); gr.addColorStop(0.5, rgba(cor, 1)); gr.addColorStop(1, rgba(clara(cor, 0.6), 1))
                g.fillStyle = gr
                g.beginPath(); g.moveTo(bx + inc, base - hb / 2); g.lineTo(bx + bw + inc, base - hb / 2)
                g.lineTo(bx + bw - inc, base + hb / 2); g.lineTo(bx - inc, base + hb / 2); g.closePath(); g.fill()
            }
            g.globalAlpha = 1
            // o glitch: uma faixa da barra escorrega (falando alto, de vez em quando)
            if (modo === "falando" && rms > 0.4) {
                var fy = y + 18 + rnd(f) * (h - 36)
                g.fillStyle = rgba(verde, 0.35); g.fillRect(x + 140 + rnd(f + 3) * 300, fy, 160, 3)
                g.fillStyle = rgba(rosa, 0.6); g.fillRect(x + 220 + rnd(f + 9) * 300, fy + 6, 110, 2)
            }
            // os botões (os mesmos lugares da barra de sempre: a janelinha deles fica igual)
            if (w > 300 && h > 40) {
                g.globalAlpha = Math.min(1, (w - 300) / 300)
                g.fillStyle = barra.pausado ? rgba(cor, 0.25) : "#1a0f1a"; g.beginPath(); g.arc(x + w - 80, base, 15, 0, 7); g.fill()
                g.strokeStyle = barra.pausado ? rgba(cor, 0.8) : "#3a2238"; g.lineWidth = 1; g.stroke()
                g.fillStyle = barra.pausado ? rgba(cor, 1) : "#c9b9c7"
                if (barra.pausado) { g.beginPath(); g.moveTo(x + w - 84, base - 6); g.lineTo(x + w - 74, base); g.lineTo(x + w - 84, base + 6); g.closePath(); g.fill() }
                else { g.fillRect(x + w - 85, base - 6, 3, 12); g.fillRect(x + w - 78, base - 6, 3, 12) }
                g.fillStyle = "#1a0f1a"; g.beginPath(); g.arc(x + w - 40, base, 15, 0, 7); g.fill()
                g.strokeStyle = "#3a2238"; g.stroke()
                g.fillStyle = "#c9b9c7"; g.font = "600 12px 'Inter Variable'"; g.textAlign = "center"; g.textBaseline = "middle"
                g.fillText("✕", x + w - 40, base + 1); g.textAlign = "start"; g.globalAlpha = 1
            }
            // a legenda num balão de cantos cortados (à direita do busto dela)
            var texto = barra.legendaDaFala()
            if (k > 0.8 && texto) {
                g.font = "500 24px 'Inter Variable'"
                var linhas = quebrar(g, texto, W - 460)
                if (linhas.length > barra.maxLinhas) linhas = linhas.slice(linhas.length - barra.maxLinhas)
                if (linhas.length !== barra.linhasLegenda) barra.linhasLegenda = Math.max(1, linhas.length)
                var larg = 0; for (var li = 0; li < linhas.length; li++) larg = Math.max(larg, g.measureText(linhas[li]).width)
                var tw = Math.max(larg, 160), bh = 20 + linhas.length * 32, c2 = 12
                var lx = Math.max(x + 230, cx - tw / 2 - 22), ly = base - 64 - bh
                lx = Math.min(lx, W - tw - 60)
                function balao(dx) {
                    g.beginPath(); g.moveTo(lx + c2 + dx, ly); g.lineTo(lx + tw + 44 + dx, ly); g.lineTo(lx + tw + 44 + dx, ly + bh - c2)
                    g.lineTo(lx + tw + 44 - c2 + dx, ly + bh); g.lineTo(lx + dx + 40, ly + bh); g.lineTo(lx + dx + 30, ly + bh + 10); g.lineTo(lx + dx + 26, ly + bh)
                    g.lineTo(lx + dx, ly + bh); g.lineTo(lx + dx, ly + c2); g.closePath()
                }
                balao(0); g.fillStyle = "rgba(12,6,14,0.92)"; g.fill()
                g.lineWidth = 1.2; g.strokeStyle = rgba(verde, 0.45); balao(-1.5); g.stroke()
                g.lineWidth = 1.5; g.strokeStyle = rgba(cor, 0.9); balao(0); g.stroke()
                g.fillStyle = rgba(cor, 1); g.font = "800 11px 'Inter Variable'"; g.textBaseline = "alphabetic"
                g.fillText(barra.rotuloAgora().split("").join(" "), lx + 22, ly - 8)
                g.fillStyle = "#f2e6ee"; g.font = "500 24px 'Inter Variable'"; g.textBaseline = "middle"
                for (li = 0; li < linhas.length; li++) g.fillText(linhas[li], lx + 22, ly + 26 + li * 32)
                if (!barra.pausado && barra.frase && texto.length < barra.frase.texto.length) {
                    var cxx = lx + 22 + g.measureText(linhas[linhas.length - 1]).width + 4
                    g.fillStyle = rgba(cor, (f % 16) < 9 ? 1 : 0.2); g.fillRect(cxx, ly + 14 + (linhas.length - 1) * 32, 3, 24)
                }
            } else if (barra.linhasLegenda !== 1) barra.linhasLegenda = 1
            // o busto acompanha a barra subindo (e balança com a fala)
            busto.y = (base - 345) * barra.escala - (modo === "falando" ? rmsS * 4 : 0)
            busto.x = (cx - 410 - 96) * barra.escala + Math.sin(f * 0.03) * 1.5
        }
        function mola(t) { t = Math.min(1, Math.max(0, t)); return 1 - Math.exp(-6 * t) * Math.cos(9 * t) }
        function pilula(g, x, y, w, h) {
            var r = h / 2; g.beginPath(); g.moveTo(x + r, y); g.lineTo(x + w - r, y); g.arc(x + w - r, y + r, r, -Math.PI / 2, Math.PI / 2)
            g.lineTo(x + r, y + h); g.arc(x + r, y + r, r, Math.PI / 2, 3 * Math.PI / 2); g.closePath()
        }
        onPaint: {
            var g = getContext("2d"); g.reset(); f++
            var S = barra.escala; g.scale(S, S)
            var W = width / S, H = height / S
            var N = 56; if (alt.length !== N) { alt = []; for (var i0 = 0; i0 < N; i0++) alt.push(4) }
            var alvo = [barra.corAlvo.r * 255, barra.corAlvo.g * 255, barra.corAlvo.b * 255]
            for (var c = 0; c < 3; c++) cor[c] += (alvo[c] - cor[c]) * 0.14
            var modo = barra.pausado ? "parado" : barra.modo
            var rms = modo === "falando" ? barra.nivelFala : modo === "ouvindo" ? barra.nivelMic : 0
            rmsS += (rms - rmsS) * (rms > rmsS ? 0.6 : 0.18)
            var k = barra.abrindo
            // 13/11: abrir/fechar bem visível: sobe de baixo enquanto a bolinha estica (e desce ao fechar)
            var sk = Math.min(1, k * 1.5), sobe = Math.pow(1 - sk, 3) * 80
            var cx = W / 2, base = H - 90 + sobe
            var w = 72 + (820 - 72) * mola((k - 0.25) / 0.75), h = 72 * Math.min(1, mola(k * 2.2))
            w += rmsS * 26
            var x = cx - w / 2, y = base - h / 2
            if (barra.capri) { pintarCapri(g, W, H, cx, base, x, y, w, h, modo, k); return }
            brilho += ((modo === "pensando" ? 0.55 : 0.35 + rmsS * 0.9) - brilho) * 0.15
            // o brilho em volta: contornos translúcidos em camadas (a sombra borrada do
            // Canvas é calculada no processador e travava a janela)
            if (h > 8) for (var b = 7; b >= 1; b--) {
                var e = b * (4 + brilho * 4)
                g.strokeStyle = rgba(cor, Math.min(1, brilho) * 0.05); g.lineWidth = e
                pilula(g, x, y, w, h); g.stroke()
            }
            pilula(g, x, y, w, h); g.fillStyle = "rgba(9,12,18,0.93)"; g.fill()
            var gb = g.createConicalGradient(cx, base, f * (modo === "pensando" ? 0.16 : 0.035))
            gb.addColorStop(0, rgba(clara(cor, 0.5), 1)); gb.addColorStop(0.25, rgba(cor, 0.35)); gb.addColorStop(0.5, rgba(cor, 0.9))
            gb.addColorStop(0.75, rgba(cor, 0.3)); gb.addColorStop(1, rgba(clara(cor, 0.5), 1))
            g.lineWidth = 2; g.strokeStyle = gb; pilula(g, x, y, w, h); g.stroke()
            // as barrinhas: o volume de verdade espalhado do meio pras pontas
            var ix = x + 82, iw = Math.max(0, w - 82 - 70), passo = iw / N
            var vis = Math.max(0, (k - 0.35) / 0.65)
            for (var i = 0; i < N; i++) {
                var d = Math.abs(i - (N - 1) / 2) / ((N - 1) / 2), a
                if (modo === "falando" || modo === "ouvindo") {
                    var mexe = 0.55 + 0.45 * Math.sin(f * 0.37 + i * 1.7) * Math.cos(f * 0.21 + i * 0.6)
                    a = 4 + rmsS * 48 * (1 - d * 0.55) * mexe
                } else if (modo === "pensando") a = 6 + 14 * (0.5 + 0.5 * Math.sin(i * 0.42 - f * 0.38)) * (1 - d * 0.5)
                else a = 4 + 2 * Math.sin(f * 0.09 + i * 0.5)
                alt[i] += (a - alt[i]) * (a > alt[i] ? 0.55 : 0.2)
                var mostra = Math.max(0, Math.min(1, vis * 1.6 - d * 0.6)); if (mostra <= 0) continue
                var hb = alt[i] * mostra, bx = ix + i * passo + passo * 0.22, bw = passo * 0.56
                var gr = g.createLinearGradient(0, base - hb / 2, 0, base + hb / 2)
                gr.addColorStop(0, rgba(clara(cor, 0.55), 0.95)); gr.addColorStop(0.5, rgba(cor, 1)); gr.addColorStop(1, rgba(clara(cor, 0.55), 0.95))
                g.fillStyle = gr; g.globalAlpha = 0.55 + 0.45 * (1 - d)
                var hh = Math.max(bw, hb)
                g.beginPath(); g.roundedRect(bx, base - hh / 2, bw, hh, bw / 2, bw / 2); g.fill(); g.globalAlpha = 1
                if (rmsS > 0.35 && hb > 34 && Math.random() < 0.05)
                    parts.push({ x: bx + bw / 2, y: base - hb / 2, vy: -1.2 - Math.random() * 1.6, vx: (Math.random() - 0.5) * 0.8, v: 1 })
            }
            var vivas = []
            for (var p = 0; p < parts.length; p++) { var q = parts[p]; q.x += q.vx; q.y += q.vy; q.vy *= 0.985; q.v -= 0.022; if (q.v > 0) vivas.push(q) }
            parts = vivas
            g.save(); g.globalCompositeOperation = "lighter"
            for (p = 0; p < parts.length; p++) { g.fillStyle = rgba(clara(cor, 0.4), parts[p].v * 0.9); g.beginPath(); g.arc(parts[p].x, parts[p].y, 2.2 + parts[p].v * 1.5, 0, 7); g.fill() }
            g.restore()
            // a legenda
            var texto = barra.legendaDaFala()
            if (k > 0.8 && texto) {
                var rot = barra.rotuloAgora()
                g.font = "500 24px 'Inter Variable'"
                var linhas = quebrar(g, texto, W - 124)
                if (linhas.length > barra.maxLinhas) linhas = linhas.slice(linhas.length - barra.maxLinhas)
                if (linhas.length !== barra.linhasLegenda) barra.linhasLegenda = Math.max(1, linhas.length)
                var larg = 0; for (var li = 0; li < linhas.length; li++) larg = Math.max(larg, g.measureText(linhas[li]).width)
                var tw = Math.max(larg, 160), bh = 20 + linhas.length * 32
                var lx = cx - tw / 2 - 22, ly = base - 52 - bh
                g.fillStyle = "rgba(9,12,18,0.88)"; g.beginPath(); g.roundedRect(lx, ly, tw + 44, bh, 16, 16); g.fill()
                g.strokeStyle = rgba(cor, 0.4); g.lineWidth = 1; g.stroke()
                g.fillStyle = rgba(cor, 1); g.font = "700 10px 'Inter Variable'"; g.textBaseline = "alphabetic"
                g.fillText(rot.split("").join(" "), lx + 22, ly - 8)
                g.fillStyle = "#e6ebf2"; g.font = "500 24px 'Inter Variable'"; g.textBaseline = "middle"
                for (li = 0; li < linhas.length; li++) g.fillText(linhas[li], lx + 22, ly + 26 + li * 32)
                if (!barra.pausado && barra.frase && texto.length < barra.frase.texto.length) {
                    var ult = linhas[linhas.length - 1]
                    var cxx = lx + 22 + g.measureText(ult).width + 4
                    g.fillStyle = rgba(cor, (f % 16) < 9 ? 1 : 0.2); g.fillRect(cxx, ly + 14 + (linhas.length - 1) * 32, 3, 24)
                }
            } else if (barra.linhasLegenda !== 1) barra.linhasLegenda = 1
            // os botões: pausar/continuar e fechar (sai do Modo Ajudante)
            if (w > 300 && h > 40) {
                g.globalAlpha = Math.min(1, (w - 300) / 300)
                g.fillStyle = barra.pausado ? rgba(cor, 0.25) : "#181e29"; g.beginPath(); g.arc(x + w - 80, base, 15, 0, 7); g.fill()
                g.strokeStyle = barra.pausado ? rgba(cor, 0.8) : "#2a3446"; g.lineWidth = 1; g.stroke()
                g.fillStyle = barra.pausado ? rgba(cor, 1) : "#b9c1cf"
                if (barra.pausado) { g.beginPath(); g.moveTo(x + w - 84, base - 6); g.lineTo(x + w - 74, base); g.lineTo(x + w - 84, base + 6); g.closePath(); g.fill() }
                else { g.fillRect(x + w - 85, base - 6, 3, 12); g.fillRect(x + w - 78, base - 6, 3, 12) }
                g.fillStyle = "#181e29"; g.beginPath(); g.arc(x + w - 40, base, 15, 0, 7); g.fill()
                g.strokeStyle = "#2a3446"; g.lineWidth = 1; g.stroke()
                g.fillStyle = "#b9c1cf"; g.font = "600 12px 'Inter Variable'"; g.textAlign = "center"; g.textBaseline = "middle"
                g.fillText("✕", x + w - 40, base + 1); g.textAlign = "start"; g.globalAlpha = 1
            }
            atomo.x = (x + 36) * S - atomo.width / 2; atomo.y = base * S - atomo.height / 2
            atomo.scale = Math.min(1, mola(k * 2)) * (1 + rmsS * 0.12)
        }
    }

    // A Capri: o busto dela (o desenho oficial) atrás da ponta esquerda; a barra tapa os ombros.
    Image {
        id: busto
        z: -1
        visible: barra.capri
        source: "capri/busto.png"; smooth: true; mipmap: true
        height: 220; width: 924 * height / 960
        opacity: Math.max(0, Math.min(1, (barra.abrindo - 0.3) * 2.5))
        rotation: barra.modo === "pensando" ? -4 : 0
        Behavior on rotation { NumberAnimation { duration: 400; easing.type: Easing.OutBack } }
    }
    // O átomo da NOVA na ponta esquerda (o mesmo da janela): gira mais rápido pensando.
    Esfera {
        id: atomo
        visible: !barra.capri
        width: Math.round(62 * barra.escala); height: width
        // nasce fora da vista: antes do 1º desenho ele piscava lá em cima (13/11)
        y: barra.height
        opacity: Math.min(1, barra.abrindo * 3)
        cor: barra.corAlvo
        corDeFundo: "#090c12"
        velocidade: barra.modo === "pensando" ? 3.2 : barra.modo === "parado" ? 0.7 : 1.5
        nivel: barra.modo === "falando" ? barra.nivelFala : barra.nivelMic
        sendoVista: barra.visible
    }

    // Os botões ❚❚ (pausa/continua, sem cancelar) e ✕ (sai do Modo Ajudante): uma janelinha
    // invisível só em cima deles, a única parte da barra que pega clique.
    Window {
        id: botoes
        transientParent: null
        flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        visible: barra.visible && barra.abrindo > 0.6
        width: Math.round(80 * barra.escala); height: Math.round(40 * barra.escala)
        x: barra.x + barra.width / 2 + (410 - 100) * barra.escala
        y: barra.y + barra.height - (90 + 20) * barra.escala
        MouseArea {
            x: 0; width: parent.width / 2; height: parent.height
            cursorShape: Qt.PointingHandCursor
            onClicked: if (typeof ponte !== "undefined") ponte.pausar()
        }
        MouseArea {
            x: parent.width / 2; width: parent.width / 2; height: parent.height
            cursorShape: Qt.PointingHandCursor
            // 14/11: o ✕ para tudo e ela dorme (a barra fecha junto). Antes abria a janela.
            onClicked: if (typeof ponte !== "undefined") ponte.fecharBarra()
        }
    }
}
