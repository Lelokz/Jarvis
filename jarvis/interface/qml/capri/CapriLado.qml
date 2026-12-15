import QtQuick

// Boneco da Capri DE LADO: corpo do desenho oficial de perfil (guia da CDPR)
// com a cabeça e o cabelo do desenho de FRENTE encaixados no pescoço.
// Coordenadas = da imagem corpo-lado.png (958x1974); ela olha pra esquerda
// (espelho: true vira pra direita).
Item {
    id: capri
    property real escala: 0.3
    property real t: 0
    property string pose: "sentada"
    property real fala: 0
    property bool espelho: false
    property real tamCabelo: 0.72        // tamanho do cabelo (1 = como no desenho)
    property real inclinaCabeca: 15     // giro da cabeça na pose sentada (mais = mais reta)
    property var soPecas: []
    property real aceno: 0              // 1 = acena com o braço da frente (o mouse dele chegou perto)
    property real aponta: 0             // 1 = aponta pra frente (o cursor dela vai mexer ali)
    property real ouvindo: 0            // 1 = te ouvindo: cabeça inclinada, curiosa, olhos brilhando
    property real pensando: 0           // 1 = pensando: mão no queixo, olha pra cima, cacos girando
    property real vx: 0
    property real vy: 0
    width: 958 * escala; height: 1974 * escala

    readonly property var info: ({
        cabecaLado: { x: 0, y: 0 }, tronco: { x: 268, y: 770 }, bracoT: { x: 81, y: 954 },
        bracoF_cima: { x: 424, y: 839 }, bracoF_baixo: { x: 485, y: 1022 },
        coxaT: { x: 275, y: 1150 }, canelaT: { x: 293, y: 1468 }, coxaF: { x: 352, y: 1196 }, canelaF: { x: 423, y: 1440 },
        verde1: { x: 200, y: 1400 }, verde2: { x: 316, y: 1550 }, rosa: { x: 548, y: 1277 },
        // do desenho de frente (pasta pecas/)
        cabeca: { x: 408, y: 562 }, cabelo: { x: 0, y: 0 }
    })
    // pescoço: o ponto (470,745) da cabeça de frente vai no (430,772) do corpo de lado
    readonly property var pescocoFrente: [470, 745]
    property real pescocoLadoX: 378
    property real pescocoLadoY: 800
    readonly property var pescocoLado: [pescocoLadoX, pescocoLadoY]

    function mul(m, n) { return [m[0]*n[0] + m[2]*n[1], m[1]*n[0] + m[3]*n[1], m[0]*n[2] + m[2]*n[3], m[1]*n[2] + m[3]*n[3], m[0]*n[4] + m[2]*n[5] + m[4], m[1]*n[4] + m[3]*n[5] + m[5]] }
    function tr(x, y) { return [1, 0, 0, 1, x, y] }
    function rot(g) { var r = g * Math.PI / 180, c = Math.cos(r), s = Math.sin(r); return [c, s, -s, c, 0, 0] }
    function esc(sx, sy) { return [sx, 0, 0, sy, 0, 0] }
    function ap(m, x, y) { return [m[0]*x + m[2]*y + m[4], m[1]*x + m[3]*y + m[5]] }
    function noPivo(px, py, g, sx, sy) { return mul(tr(px, py), mul(rot(g), mul(esc(sx, sy), tr(-px, -py)))) }
    function mat(m) { return Qt.matrix4x4(m[0], m[2], 0, m[4], m[1], m[3], 0, m[5], 0, 0, 1, 0, 0, 0, 0, 1) }
    function ruido(x, s) { return (Math.sin(x * 1.0 + s * 1.7) * 0.5 + Math.sin(x * 2.31 + s * 4.1) * 0.3 + Math.sin(x * 4.77 + s * 2.9) * 0.2) }
    function hash(n) { var s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s) }

    // ---- alvo de cada junta. Ângulos = giro a partir do desenho (+ = horário na tela).
    // Ela olha pra ESQUERDA: "pra frente" = girar no sentido horário as pernas.
    function alvo() {
        var t = capri.t, P = capri.pose, f = capri.fala
        var resp = Math.sin(t * 2 * Math.PI / 3.4)
        var a = { dy: 0, corpo: 0, cabeca: 0, coxaT: 0, canelaT: 0, coxaF: 0, coxaFsy: 1, canelaF: 0, bracoT: 0, bracoFc: 0, bracoFb: 0, cabSx: capri.tamCabelo, cabSy: capri.tamCabelo, cabGiro: 0 }
        if (P === "sentada") {
            // empoleirada como no ombro do D, de pernas CRUZADAS: a preta (direita dela)
            // vai pra frente meio descendo; a vermelha (esquerda) passa por cima, coxa
            // quase deitada, joelho à frente da canela preta, e a canela vermelha desce
            // inclinada pra trás cruzando na frente da preta. Pernas saem à frente do corpo.
            // (giro = inclinação da peça no desenho - direção que eu quero)
            var chute = hash(Math.floor(t / 3.3)) > 0.5 ? Math.sin(((t % 3.3) / 3.3) * Math.PI) : 0
            a.dy = resp * 3
            a.corpo = -18 + ruido(t * 0.35, 11) * 2 + resp * 1.2
            a.coxaT = 87 + ruido(t * 0.4, 13) * 1.5            // coxa preta deitada em cima da janela
            a.canelaT = -91 + Math.sin(t * 2.0) * 2
            a.coxaF = 122.5 + ruido(t * 0.3, 14) * 1.5; a.coxaFsy = 1.7
            a.canelaF = -138.7 + Math.sin(t * 2.3) * 4 + chute * 9      // o pé de cima balança
            a.bracoT = -35 + resp * 2
            a.bracoFc = 64 + ruido(t * 0.5, 9) * 3
            a.bracoFb = 47 + ruido(t * 0.7, 10) * 4
            a.cabeca = capri.inclinaCabeca + ruido(t * 0.5, 12) * 3         // inclinada um pouco pra frente (direita)
            a.cabSx = capri.tamCabelo; a.cabSy = capri.tamCabelo
            a.cabGiro = 1 + 18 - capri.inclinaCabeca   // o cabelo fica mais em pé que a cabeça
        }
        if (capri.pensando > 0.5) {
            a.bracoFc = 45; a.bracoFb = 140
            a.cabeca -= 10; a.canelaF = -138.7 + Math.sin(t * 1.2) * 3
        } else if (capri.ouvindo > 0.5) {
            a.cabeca += 12 + Math.sin(t * 0.9) * 2; a.canelaF = -138.7 + Math.sin(t * 1.6) * 6
        }
        if (capri.aponta > 0.5) { a.bracoFc = 118; a.bracoFb = -8; a.cabeca -= 4 }
        else if (capri.aceno > 0.5) { a.bracoFc = 72; a.bracoFb = 95 + Math.sin(t * 11) * 20; a.cabeca += 4 }
        if (f > 0.05) {
            a.cabeca += Math.sin(t * 7.3) * 5 * f + 2
            a.bracoFb += Math.sin(t * 5.1) * 12 * f
            a.bracoFc += Math.sin(t * 2.3) * 5 * f
            a.corpo += Math.sin(t * 3.1) * 1.5 * f
        }
        return a
    }
    readonly property var cfgMola: ({ dy: [300, 0.6], corpo: [220, 0.6], cabeca: [140, 0.45], bracoT: [160, 0.42], bracoFc: [150, 0.45], bracoFb: [110, 0.38], cabSx: [200, 0.6], cabSy: [200, 0.6] })
    property var est: null
    property var sec: null
    property real ultimoT: -1
    property var mats: ({})
    function fisicaOk() {
        for (var k in est) if (!isFinite(est[k][0]) || !isFinite(est[k][1])) return false
        for (var q in sec) { var v = sec[q]; if (v.length ? (!isFinite(v[0]) || !isFinite(v[1])) : !isFinite(v)) return false }
        return true
    }
    function passo() {
        var a = alvo(), dt = capri.t - ultimoT
        // 15/12: uma conta infinita (mouse rápido) quebrava o cabelo e o corpo pra sempre
        if (est && !fisicaOk()) est = null
        if (!est || dt <= 0 || dt > 0.5) {
            est = {}; for (var k in a) est[k] = [a[k], 0]
            sec = { cab: [0, 0], lvx: [0, 0], lvy: [0, 0] }
            dt = 0
        }
        ultimoT = capri.t
        var n = Math.max(1, Math.ceil(dt / 0.004)), h = dt / n
        function mola(s, alvoV, k, z) { for (var i = 0; i < n; i++) { var c = 2 * z * Math.sqrt(k); s[1] += (k * (alvoV - s[0]) - c * s[1]) * h; s[0] += s[1] * h } }
        for (var nome in a) { var c = cfgMola[nome] || [400, 0.75]; mola(est[nome], a[nome], c[0], c[1]) }
        var tt = capri.t
        mola(sec.cab, -capri.vx * 0.012 - est.cabeca[1] * 0.06 + ruido(tt * 0.8, 20) * 1.2, 45, 0.28)
        mola(sec.lvx, Math.sin(tt * 1.3) * 10 - capri.vx * 0.05, 30, 0.35); mola(sec.lvy, Math.sin(tt * 1.7) * 14 - capri.vy * 0.04, 30, 0.35)
        montar()
    }
    function montar() {
        var v = {}; for (var k in est) v[k] = est[k][0]
        var m = {}
        var base = tr(0, v.dy)
        var corpo = mul(base, noPivo(380, 1215, v.corpo, 1, 1))   // gira no quadril: o short não descola das coxas
        m.tronco = corpo
        m.bracoT = mul(corpo, noPivo(316, 975, v.bracoT, 1, 1))
        m.bracoF_cima = mul(corpo, noPivo(458, 852, v.bracoFc, 1, 1))
        m.bracoF_baixo = mul(m.bracoF_cima, noPivo(510, 1022, v.bracoFb, 1, 1))
        // cabeça de frente presa no pescoço
        var pesc = mul(corpo, tr(pescocoLado[0] - pescocoFrente[0], pescocoLado[1] - pescocoFrente[1]))
        m.cabeca = mul(pesc, noPivo(pescocoFrente[0], pescocoFrente[1], v.cabeca, 1, 1))
        m.cabelo = mul(m.cabeca, noPivo(480, 700, sec.cab[0] + v.cabGiro, v.cabSx, v.cabSy))
        // pernas: coxa gira no quadril; canela gira no joelho (já levado pela coxa)
        var pernas = mul(base, tr(-18, -12))    // as pernas saem um pouco à frente e entram no short
        m.coxaT = mul(pernas, noPivo(314, 1165, v.coxaT, 1, 1))
        m.canelaT = mul(m.coxaT, noPivo(317, 1468, v.canelaT, 1, 1))
        m.coxaF = mul(pernas, noPivo(370, 1215, v.coxaF, 1, v.coxaFsy))
        var jF = ap(m.coxaF, 445, 1440)        // joelho (a canela não herda o esticão da coxa)
        m.canelaF = mul(tr(jF[0], jF[1]), mul(rot(v.coxaF + v.canelaF), tr(-445, -1440)))
        m.verde1 = mul(m.canelaT, tr(sec.lvx[0], sec.lvy[0]))
        m.verde2 = m.canelaT
        m.rosa = mul(m.canelaF, tr(-120 - sec.lvx[0] * 0.6, 230 + sec.lvy[0] * 0.6))   // caco rosa junto da canela vermelha
        mats = m
    }
    onTChanged: passo()
    Component.onCompleted: passo()

    readonly property real piscada: {
        var k = Math.floor(t / 2.7), melhor = 0
        for (var i = k - 1; i <= k + 1; i++) {
            var t0 = i * 2.7 + hash(i) * 2.0
            var tempos = hash(i + 50) > 0.72 ? [t0, t0 + 0.28] : [t0]
            for (var j = 0; j < tempos.length; j++) {
                var d = t - tempos[j]
                if (d > -0.06 && d < 0.14) melhor = Math.max(melhor, d < 0 ? 1 + d / 0.06 : 1 - d / 0.14)
            }
        }
        return Math.max(0, melhor)
    }

    Item {
        id: mundo
        width: 958; height: 1974
        transform: [
            Scale { origin.x: 479; xScale: capri.espelho ? -1 : 1 },
            Scale { xScale: capri.escala; yScale: capri.escala }
        ]
        Repeater {
            model: ["cabelo", "bracoT", "tronco", "coxaT", "canelaT", "coxaF", "canelaF", "bracoF_cima", "bracoF_baixo", "cabeca"]
            Image {
                source: modelData === "cabeca" ? "pecas/cabeca.png" : modelData === "cabelo" ? "pecas/cabelo-lado.png" : "pecas-lado/" + modelData + ".png"
                smooth: true; mipmap: true
                // pensando: o braço da frente passa NA FRENTE do rosto (mão no queixo)
                z: capri.pensando > 0.5 && modelData.indexOf("bracoF") === 0 ? 10 + index * 0.01 : index
                visible: capri.soPecas.length === 0 || capri.soPecas.indexOf(modelData) >= 0
                transform: Matrix4x4 { matrix: capri.mats[modelData] ? capri.mat(capri.mul(capri.mats[modelData], capri.tr(capri.info[modelData].x, capri.info[modelData].y))) : Qt.matrix4x4() }
            }
        }
        // pensando: cacos de glitch (rosa e verde) girando devagar em volta da cabeça
        Item {
            z: 21
            visible: capri.pensando > 0.5
            transform: Matrix4x4 { matrix: capri.mats.cabeca ? capri.mat(capri.mats.cabeca) : Qt.matrix4x4() }
            Repeater {
                model: 7
                Rectangle {
                    readonly property real ang: capri.t * 0.9 + index * 2 * Math.PI / 7
                    readonly property real raio: 470 + Math.sin(capri.t * 1.7 + index) * 30
                    width: 40 + (index % 3) * 18; height: width * (index % 2 ? 0.55 : 1)
                    x: 480 + Math.cos(ang) * raio - width / 2
                    y: 560 + Math.sin(ang) * raio * 0.5 - height / 2
                    rotation: capri.t * 60 * (index % 2 ? 1 : -1) + index * 30
                    color: index % 2 ? "#00f866" : "#ff1f55"
                    opacity: capri.hash(index + Math.floor(capri.t * 8)) > 0.12 ? 0.9 : 0.15   // pisca como glitch
                }
            }
        }
        // rosto (pálpebras e boca) por cima da cabeça de frente
        Canvas {
            z: 20
            width: 924; height: 1965
            transform: Matrix4x4 { matrix: capri.mats.cabeca ? capri.mat(capri.mats.cabeca) : Qt.matrix4x4() }
            property real piscada: capri.piscada
            property real boca: capri.fala
            property real brilho: capri.ouvindo > 0.5 ? 0.55 + 0.25 * Math.sin(capri.t * 3) : 0
            onBrilhoChanged: requestPaint()
            onPiscadaChanged: requestPaint()
            onBocaChanged: requestPaint()
            onPaint: {
                var g = getContext("2d"); g.reset()
                var olhos = [[447, 690, 16], [511, 665, 20]]
                if (brilho > 0.02) for (var b = 0; b < 2; b++) {
                    var ob = olhos[b], gr = g.createRadialGradient(ob[0], ob[1], ob[2] * 0.4, ob[0], ob[1], ob[2] * 3.2)
                    gr.addColorStop(0, Qt.rgba(0, 0.97, 0.4, 0.75 * brilho)); gr.addColorStop(1, Qt.rgba(0, 0.97, 0.4, 0))
                    g.fillStyle = gr; g.beginPath(); g.arc(ob[0], ob[1], ob[2] * 3.2, 0, 2 * Math.PI); g.fill()
                }
                if (piscada > 0.02) for (var i = 0; i < 2; i++) {
                    var o = olhos[i], r = o[2] + 2
                    g.save(); g.translate(o[0], o[1]); g.rotate(-21 * Math.PI / 180)
                    g.beginPath(); g.rect(-r - 1, -r - 1, 2 * r + 2, (2 * r + 2) * piscada); g.fillStyle = "#00f866"; g.fill()
                    if (piscada > 0.8) { g.beginPath(); g.moveTo(-r + 2, 1); g.quadraticCurveTo(0, 7, r - 2, 1); g.lineWidth = 3.5; g.strokeStyle = "#0c0420"; g.stroke() }
                    g.restore()
                }
                if (boca > 0.08) {
                    g.save(); g.translate(488, 719); g.rotate(-24 * Math.PI / 180)
                    var w = 30, hh = 5 + boca * 17
                    g.beginPath(); g.moveTo(-w, -3); g.lineTo(w, -5); g.quadraticCurveTo(w * 0.7, hh, 0, hh); g.quadraticCurveTo(-w * 0.8, hh * 0.9, -w, -3); g.closePath()
                    g.fillStyle = "#f4f4f4"; g.fill(); g.lineWidth = 2.5; g.strokeStyle = "#0c0420"; g.stroke()
                    g.fillStyle = "#0c0420"
                    for (var d = 0; d < 5; d++) { var x0 = -w + 8 + d * 11; g.beginPath(); g.moveTo(x0, -4); g.lineTo(x0 + 6, -4); g.lineTo(x0 + 3, 3); g.closePath(); g.fill() }
                    g.restore()
                }
            }
        }
    }
}
