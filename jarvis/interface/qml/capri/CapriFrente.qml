import QtQuick

// O boneco da Capri DE FRENTE (em pé, acenando, agarrada, caindo, pouso): o desenho OFICIAL (guia de cosplay da CD Projekt Red)
// cortado em peças. Cada junta é uma MOLA que persegue o alvo da pose (nada
// pula de um ângulo pro outro): o corpo chega um pouco antes, braços, cabeça,
// cabelo e cacos chegam atrasados e passam do ponto — é isso que dá vida.
// Coordenadas da imagem original (924 x 1965); `escala` encolhe pra tela.
Item {
    id: capri
    property real escala: 0.2
    property real t: 0                  // segundos (quem anima manda, quadro a quadro)
    property bool semCabelo: false
    property var soPecas: []
    readonly property var zPerfil: ({ cabelo: 0, lascaVerde: 1, tronco: 3, bracoE: 3.5, coxaE: 4, canelaE: 5, lascaRosa: 6, coxaD: 7, canelaD: 8, bracoD_cima: 9, bracoD_baixo: 10, cabeca: 11 })
    property string pose: "parada"      // parada | acenando | andando | agachada | pulando | pouso | sentada
    property real fala: 0               // 0..1 (volume da voz)
    property real ouvindo: 0            // 1 = te ouvindo: cabeça inclinada, curiosa, olhos brilhando
    property real pensando: 0           // 1 = pensando: mão no queixo, olha pra cima, cacos girando
    property real vx: 0                 // velocidade na tela (px/s), pro cabelo reagir
    property real vy: 0
    property real ancoraY: 1990
    property string tinta: ""           // "roxo" | "verde": silhueta pintada (pro glitch)         // onde fica o "chão" do esticar/amassar (pés ou assento)
    width: 924 * escala; height: 1965 * escala

    readonly property var info: ({
        cabelo: { x: 0, y: 0 }, cabeca: { x: 408, y: 562 }, tronco: { x: 289, y: 742 },
        bracoE: { x: 8, y: 745 }, bracoD_cima: { x: 492, y: 768 }, bracoD_baixo: { x: 568, y: 1110 },
        coxaE: { x: 312, y: 1080 }, canelaE: { x: 368, y: 1479 }, coxaD: { x: 420, y: 1168 }, canelaD: { x: 504, y: 1469 },
        lascaVerde: { x: 256, y: 1304 }, lascaRosa: { x: 647, y: 1432 }
    })

    // ---- 2D: [a b c d e f] -> x' = a x + c y + e ; y' = b x + d y + f
    function mul(m, n) { return [m[0]*n[0] + m[2]*n[1], m[1]*n[0] + m[3]*n[1], m[0]*n[2] + m[2]*n[3], m[1]*n[2] + m[3]*n[3], m[0]*n[4] + m[2]*n[5] + m[4], m[1]*n[4] + m[3]*n[5] + m[5]] }
    function tr(x, y) { return [1, 0, 0, 1, x, y] }
    function rot(g) { var r = g * Math.PI / 180, c = Math.cos(r), s = Math.sin(r); return [c, s, -s, c, 0, 0] }
    function esc(sx, sy) { return [sx, 0, 0, sy, 0, 0] }
    function ap(m, x, y) { return [m[0]*x + m[2]*y + m[4], m[1]*x + m[3]*y + m[5]] }
    function noPivo(px, py, g, sx, sy) { return mul(tr(px, py), mul(rot(g), mul(esc(sx, sy), tr(-px, -py)))) }
    function mat(m) { return Qt.matrix4x4(m[0], m[2], 0, m[4], m[1], m[3], 0, m[5], 0, 0, 1, 0, 0, 0, 0, 1) }

    // ruído suave (soma de senos com frequências "tortas": nunca repete igual)
    function ruido(x, s) { return (Math.sin(x * 1.0 + s * 1.7) * 0.5 + Math.sin(x * 2.31 + s * 4.1) * 0.3 + Math.sin(x * 4.77 + s * 2.9) * 0.2) }
    function hash(n) { var s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s) }
    function suave(x) { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x) }

    // ---- o ALVO de cada junta agora (as molas perseguem isso)
    function alvo() {
        var t = capri.t, P = capri.pose, f = capri.fala
        var a = { dx: 0, dy: 0, quadril: 0, corpo: 0, cabeca: 0, coxaE: 0, coxaEsy: 1, canelaE: 0, canelaEsy: 1, coxaD: 0, coxaDsy: 1, canelaD: 0, canelaDsy: 1,
                  bracoE: 0, bracoDc: 0, bracoDb: 0, bracoDsy: 1, sx: 1, sy: 1, junta: 0, cabSx: 0.72, cabSy: 0.72 }   // cabelo 28% menor (escolha dele, 14/12)
        var resp = Math.sin(t * 2 * Math.PI / 3.4)                 // respiração
        // parada: o peso troca de perna devagar, olha em volta, nunca fica igual
        a.quadril = ruido(t * 0.35, 1) * 10
        a.corpo = ruido(t * 0.3, 2) * 2.2
        a.dy = resp * 5
        a.cabeca = ruido(t * 0.45, 3) * 7 + (hash(Math.floor(t / 5)) > 0.6 ? 9 * suave(((t % 5) - 2) * 3) * suave((4 - (t % 5)) * 3) : 0)
        a.bracoE = ruido(t * 0.5, 4) * 5 + resp * 2
        a.bracoDc = ruido(t * 0.4, 5) * 4 - resp * 1.5; a.bracoDb = ruido(t * 0.6, 6) * 7
        a.coxaE = -a.quadril * 0.12; a.coxaD = -a.quadril * 0.12
        a.canelaE = ruido(t * 0.5, 7) * 2; a.canelaD = ruido(t * 0.5, 8) * 2
        if (P === "acenando") {
            // pulinhos de empolgação, corpo inclinado pro aceno, cabeça de lado
            var h = Math.abs(Math.sin(t * Math.PI * 2.2))
            a.dy = -Math.pow(h, 0.7) * 30 + 6
            a.bracoE = 82 + Math.sin(t * 10) * 16
            a.corpo = -5 + Math.sin(t * 4.4) * 2; a.cabeca = 11 + Math.sin(t * 4.4 + 1) * 4
            a.bracoDc = 10 + Math.sin(t * 4.4) * 6; a.bracoDb = -14
            a.canelaE = 6 * h; a.canelaD = -6 * h
            a.sy = 1 + (1 - h) * -0.03; a.sx = 1 + (1 - h) * 0.02
        } else if (P === "andando") {
            var c = t * 2 * Math.PI * 1.15                      // passos
            var sn = Math.sin(c), cs = Math.cos(c)
            a.quadril = sn * 16                                  // o peso vai pra perna de apoio
            a.corpo = sn * 4.5 + 3                              // inclina junto, um pouco pra frente
            a.dy = -Math.pow(Math.abs(sn), 0.75) * 26 + 10      // mais baixo no pisar, alto no passar
            // a perna que passa dobra o joelho e "vem pra frente" (encurta)
            var e = Math.max(0, sn), d = Math.max(0, -sn)
            a.coxaE = -a.quadril * 0.14 + e * 9;  a.coxaEsy = 1 - e * 0.16; a.canelaE = Math.pow(e, 1.3) * 30
            a.coxaD = -a.quadril * 0.14 - d * 9;  a.coxaDsy = 1 - d * 0.16; a.canelaD = -Math.pow(d, 1.3) * 30
            a.bracoE = -Math.sin(c - 0.6) * 14 + 4; a.bracoDc = Math.sin(c - 0.6) * 16; a.bracoDb = Math.sin(c - 1.2) * 12 + 8
            a.cabeca = -a.corpo * 0.7 + Math.sin(2 * c - 0.8) * 3  // a cabeça segura o equilíbrio e balança
            a.sy = 1 - Math.pow(1 - Math.abs(sn), 4) * 0.035; a.sx = 1 + Math.pow(1 - Math.abs(sn), 4) * 0.025
        } else if (P === "agachada") {
            a.coxaE = 30; a.canelaE = -58; a.coxaD = -27; a.canelaD = 54; a.coxaEsy = 0.84; a.coxaDsy = 0.84
            a.dy = 150; a.bracoE = -18; a.bracoDc = 26; a.bracoDb = 12; a.corpo = 5; a.cabeca = -8; a.quadril = 0
            a.sy = 0.95; a.sx = 1.04
        } else if (P === "pulando") {
            a.coxaE = -22; a.canelaE = 40; a.coxaD = 26; a.canelaD = -36; a.coxaEsy = 0.9; a.coxaDsy = 0.9
            a.bracoE = 88; a.bracoDc = -40; a.bracoDb = -30; a.corpo = -6; a.cabeca = -12; a.quadril = 0; a.dy = 0
            a.sy = 1.07; a.sx = 0.95
        } else if (P === "pouso") {
            a.coxaE = 12; a.canelaE = -18; a.coxaD = -11; a.canelaD = 17; a.coxaEsy = 0.5; a.coxaDsy = 0.5
            a.dy = 60; a.bracoE = 30; a.bracoDc = -30; a.bracoDb = -20; a.corpo = 4; a.cabeca = 6
            a.sy = 0.9; a.sx = 1.07
        } else if (P === "sentada") {
            // empoleirada de PERFIL, igual no ombro do D: quadril na ponta, corpo
            // inclinado pra frente, joelho vermelho na altura do peito, a perna preta
            // reta pra frente, canelas caindo retas; só a cabeça olha pra cá.
            // (ângulos já descontam a inclinação que cada peça tem no desenho)
            a.quadril = 0; a.dy = resp * 3; a.junta = 1
            var chute = hash(Math.floor(t / 3.3)) > 0.5 ? Math.sin(((t % 3.3) / 3.3) * Math.PI) : 0
            a.coxaD = -98 + ruido(t * 0.3, 14) * 2
            a.canelaD = 127 + Math.sin(t * 1.9) * 2
            a.coxaE = -89 + ruido(t * 0.4, 13) * 2
            a.canelaE = 87 + Math.sin(t * 2.3) * 4 - chute * 9          // a preta balança o pé
            a.corpo = 36 + ruido(t * 0.35, 11) * 2 + resp * 1.5
            a.cabeca = -30 + ruido(t * 0.5, 12) * 6
            a.bracoE = -64 + resp * 2                                    // braço preto cai pra trás
            a.bracoDc = -42 + ruido(t * 0.5, 9) * 3; a.bracoDb = -50 + ruido(t * 0.7, 10) * 4   // cotovelo no joelho, mão pendendo pra frente
        } else if (P === "segurada") {
            // pendurada pelo mouse, esperneando de frente: o joelho sobe pra frente
            // (a coxa encurta) e a canela fica pendurada; nada dobra pro lado
            a.quadril = 0; a.dy = 0; a.corpo = 0
            var pe = Math.sin(t * 11), pd = Math.sin(t * 11 + Math.PI)
            a.coxaE = 3; a.coxaEsy = 0.78 - 0.3 * Math.max(0, pe); a.canelaE = -3 + pe * 2
            a.coxaD = -3; a.coxaDsy = 0.78 - 0.3 * Math.max(0, pd); a.canelaD = 3 + pd * 2
            a.canelaEsy = 0.95 - 0.12 * Math.max(0, -pe); a.canelaDsy = 0.95 - 0.12 * Math.max(0, -pd)
            a.bracoE = 95 + Math.sin(t * 11) * 22; a.bracoDc = -70 + Math.sin(t * 9 + 1) * 25; a.bracoDb = -30 + Math.sin(t * 12) * 20
            a.cabeca = 14 + Math.sin(t * 6) * 5
        } else if (P === "caindo") {
            a.quadril = 0; a.dy = 0; a.corpo = -4
            a.coxaE = 6; a.coxaEsy = 0.7; a.canelaE = -4; a.coxaD = -7; a.coxaDsy = 0.9; a.canelaD = 4; a.canelaEsy = 0.92
            a.bracoE = 120 + Math.sin(t * 18) * 10; a.bracoDc = -120 + Math.sin(t * 17) * 10; a.bracoDb = -20
            a.cabeca = -10; a.sy = 1.06; a.sx = 0.96
        }
        if (P === "parada" && capri.pensando > 0.5) {
            // braço de cima encurtado (vem pra frente, na direção da tela): senão a mão não chega no queixo
            a.bracoDc = 20; a.bracoDb = 172; a.bracoDsy = 0.42
            a.cabeca = -8 + ruido(t * 0.4, 3) * 2
        } else if (P === "parada" && capri.ouvindo > 0.5) {
            a.cabeca = 12 + Math.sin(t * 0.9) * 2; a.corpo += 2
        }
        if (f > 0.05) {
            // falando: a cabeça acompanha as sílabas e o braço gesticula
            a.cabeca += Math.sin(t * 7.3) * 5 * f + 3
            if (P !== "acenando") { a.bracoDb += Math.sin(t * 5.1) * 14 * f - 8; a.bracoDc += Math.sin(t * 2.3) * 6 * f }
            a.corpo += Math.sin(t * 3.1) * 1.5 * f
        }
        return a
    }

    // ---- as molas: k = rigidez, z = amortecimento (<1 passa do ponto e volta)
    readonly property var cfgMola: ({
        dx: [260, 0.75], dy: [300, 0.6], quadril: [120, 0.8], corpo: [220, 0.6], cabeca: [140, 0.45],
        coxaE: [500, 0.8], coxaEsy: [500, 0.8], canelaE: [420, 0.7], canelaEsy: [420, 0.7], coxaD: [500, 0.8], coxaDsy: [500, 0.8], canelaD: [420, 0.7], canelaDsy: [420, 0.7],
        bracoE: [160, 0.42], bracoDc: [150, 0.45], bracoDb: [110, 0.38], sx: [380, 0.35], sy: [380, 0.35], junta: [300, 0.9], cabSx: [200, 0.6], cabSy: [200, 0.6]
    })
    property var est: null              // {nome: [valor, velocidade]}
    property var sec: null              // movimento secundário: cabelo e cacos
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
            sec = { cab: [0, 0], cabSy: [1, 0], lvx: [0, 0], lvy: [0, 0], lrx: [0, 0], lry: [0, 0], vyAnt: 0 }
            dt = 0
        }
        ultimoT = capri.t
        var n = Math.max(1, Math.ceil(dt / 0.004)), h = dt / n
        function mola(s, alvoV, k, z) { for (var i = 0; i < n; i++) { var c = 2 * z * Math.sqrt(k); s[1] += (k * (alvoV - s[0]) - c * s[1]) * h; s[0] += s[1] * h } }
        for (var nome in a) { var c = cfgMola[nome] || [300, 0.8]; mola(est[nome], a[nome], c[0], c[1]) }
        // cabelo: atrasa contra o movimento (vento), sobe/desce com o pulo, e acompanha a cabeça
        var ay = dt > 0 ? (capri.vy - sec.vyAnt) / dt : 0; sec.vyAnt = capri.vy
        mola(sec.cab, -capri.vx * 0.012 - est.cabeca[1] * 0.06 - est.corpo[1] * 0.05 + ruido(capri.t * 0.8, 20) * 1.2, 45, 0.28)
        mola(sec.cabSy, 1 + Math.max(-0.08, Math.min(0.08, capri.vy * 0.00012 + ay * 0.00001)), 70, 0.3)
        // cacos: flutuam em órbita e ficam pra trás quando ela se mexe
        var tt = capri.t
        mola(sec.lvx, Math.sin(tt * 1.3) * 16 - capri.vx * 0.05, 30, 0.35); mola(sec.lvy, Math.sin(tt * 1.7) * 22 - capri.vy * 0.04, 30, 0.35)
        mola(sec.lrx, Math.sin(tt * 1.1 + 2) * 18 - capri.vx * 0.06, 26, 0.35); mola(sec.lry, Math.cos(tt * 1.5) * 20 - capri.vy * 0.05, 26, 0.35)
        montar()
    }

    function montar() {
        var v = {}; for (var k in est) v[k] = est[k][0]
        var m = {}
        var amassa = noPivo(440, capri.ancoraY, 0, v.sx, v.sy)
        var base = mul(amassa, tr(v.dx, v.dy))
        var meio = mul(base, tr(v.quadril, 0))
        var corpo = mul(meio, noPivo(440, 1120, v.corpo, 1, 1))
        m.tronco = mul(corpo, noPivo(440, 1000, 0, 1 - 0.3 * v.junta, 1))
        m.cabeca = mul(corpo, noPivo(470, 745, v.cabeca, 1, 1))
        m.cabelo = mul(m.cabeca, noPivo(480, 700, sec.cab[0], (1 + (1 - sec.cabSy[0]) * 0.5) * v.cabSx, sec.cabSy[0] * v.cabSy))
        m.bracoE = mul(corpo, noPivo(398, 800, v.bracoE, 1, 1))
        var cima = noPivo(560, 800, v.bracoDc, 1, v.bracoDsy)
        m.bracoD_cima = mul(corpo, cima)
        var cot = ap(cima, 585, 1110)          // cotovelo (o antebraço não herda o encurtado)
        m.bracoD_baixo = mul(corpo, mul(tr(cot[0], cot[1]), mul(rot(v.bracoDc + v.bracoDb), tr(-585, -1110))))
        // pernas: o quadril desloca, os pés ficam — a coxa inclina pra compensar
        var inclina = -Math.atan2(v.quadril, 820) * 180 / Math.PI
        var pernas = [["coxaE", "canelaE", 372, 1095, 398, 1480, v.coxaE, v.coxaEsy, v.canelaE, v.canelaEsy], ["coxaD", "canelaD", 470, 1180, 528, 1470, v.coxaD, v.coxaDsy, v.canelaD, v.canelaDsy]]
        for (var i = 0; i < 2; i++) {
            var p = pernas[i]
            var jx = (421 - p[2]) * v.junta, jy = (1137 - p[3]) * v.junta
            var mc = mul(mul(meio, tr(jx, jy)), noPivo(p[2], p[3], p[6] + inclina, 1, p[7]))
            m[p[0]] = mc
            var j = ap(mc, p[4], p[5])
            m[p[1]] = mul(tr(j[0], j[1]), mul(rot(p[6] + inclina + p[8]), mul(esc(base[0], base[3] * p[9]), tr(-p[4], -p[5]))))
        }
        m.lascaVerde = mul(m.canelaE, tr(-10 + sec.lvx[0] * 0.6, sec.lvy[0] * 0.6))
        m.lascaRosa = mul(m.canelaD, tr(10 + sec.lrx[0] * 0.6, sec.lry[0] * 0.6))
        mats = m
    }
    onTChanged: passo()
    Component.onCompleted: passo()

    // piscadas em tempos irregulares (às vezes duas seguidas)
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
        width: 924; height: 1965
        transform: Scale { xScale: capri.escala; yScale: capri.escala }
        Repeater {
            model: ["cabelo", "lascaVerde", "lascaRosa", "coxaE", "canelaE", "coxaD", "canelaD", "tronco", "bracoD_cima", "bracoD_baixo", "cabeca", "bracoE"]
            Image {
                source: "pecas/" + (capri.tinta ? capri.tinta + "/" : "") + modelData + ".png"; smooth: true; mipmap: true
                visible: !(capri.semCabelo && modelData === "cabelo") && (capri.soPecas.length === 0 || capri.soPecas.indexOf(modelData) >= 0)
                z: capri.pose === "sentada" ? capri.zPerfil[modelData]
                   : capri.pensando > 0.5 && capri.pose === "parada" && modelData.indexOf("bracoD") === 0 ? 11.2 + index * 0.01 : index
                transform: Matrix4x4 { matrix: capri.mats[modelData] ? capri.mat(capri.mul(capri.mats[modelData], capri.tr(capri.info[modelData].x, capri.info[modelData].y))) : Qt.matrix4x4() }
            }
        }
        // pensando: cacos de glitch (rosa e verde) girando devagar em volta da cabeça
        Item {
            z: 12
            visible: capri.pensando > 0.5 && capri.pose === "parada"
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
        // o rosto: pálpebras e boca por cima do desenho, presos na cabeça
        Canvas {
            id: rosto
            z: capri.pose === "sentada" ? 11.5 : 10.5
            visible: !capri.tinta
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
