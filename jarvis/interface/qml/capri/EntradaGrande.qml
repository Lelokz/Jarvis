import QtQuick

// A entrada grandona da Capri (aprovada pelo Léo em vídeo, 15/12/2026,
// "5 - raios cartoon mais simples"): quando ele chama, um raio cai no meio da
// tela, ela se forma grandona acenando, faz a carinha debochada e vira raio
// até o lugar da companheira pequena. Raios em desenho animado: lâminas
// chapadas com contorno preto, 12 desenhos por segundo. Ela NÃO usa glitch.
// Quem manda o tempo (t, em segundos desde o início) é a CapriCompanheira.
Item {
    id: cena
    property real t: 0
    property var peito: [width / 2, height * 0.555]   // onde o raio cai (o peito dela grandona)
    property real alvoX: width - 300                  // onde o raio de ida chega (a companheira)
    property real alvoY: height / 2
    property real fala: -1                            // voz dela (0..1); -1 = mexe a boca sozinha

    function mix(a, b, k) { return a + (b - a) * k }
    function suave(x) { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x) }
    function hash(n) { var v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v) }
    function estouro(x) { x = Math.max(0, Math.min(1, x)); return 1 - Math.exp(-7 * x) * Math.cos(10 * x) }
    function pulso(dt, larg) { return dt < 0 ? 0 : Math.exp(-dt / larg) }

    // ---- tempos
    readonly property real tLider: 0.35     // o raio desce (líder, em degraus)
    readonly property real tImpacto: 0.5    // bate: ela se forma
    // 16/12/2026 (pedido do Léo): sem o 2º tchauzinho (ela já tinha parado de falar, só
    // perdia tempo). A carinha debochada encurtou e tudo depois dela veio 0,75 s antes.
    readonly property real tCarga: 3.2      // arcos aumentam nela
    readonly property real tVira: 3.45      // ela vira raio
    readonly property real tChega: 3.67     // o raio chega no lugar da pequena
    readonly property real tFim: 4.25
    readonly property real tremor: 9 * Math.max(t > tImpacto ? pulso(t - tImpacto, 0.12) : 0, t > tVira ? 0.5 * pulso(t - tVira, 0.1) : 0)

    // escurece a tela enquanto ela está grande (o raio brilha mais no escuro)
    Rectangle { anchors.fill: parent; color: "#05010a"
        opacity: 0.5 * (cena.t < cena.tImpacto ? cena.suave((cena.t - cena.tLider + 0.1) / 0.2) : cena.t < cena.tVira ? 1 : 1 - cena.suave((cena.t - cena.tVira) / 0.5)) }

    Item {
        id: mundo
        width: cena.width; height: cena.height
        x: (cena.hash(cena.quadro) - 0.5) * cena.tremor
        y: (cena.hash(cena.quadro + 9) - 0.5) * cena.tremor
        // ---- ela grandona
        readonly property real kGrande: cena.t < cena.tImpacto ? 0 : cena.t < cena.tVira ? 0.82 + 0.18 * cena.estouro((cena.t - cena.tImpacto) / 0.45)
                                        : Math.max(0, 1 - (cena.t - cena.tVira) / 0.1)
        readonly property real deboche: cena.t > 2.55 && cena.t < 3.3 ? cena.suave((cena.t - 2.55) / 0.2) * (1 - cena.suave((cena.t - 3.05) / 0.25)) : 0
        Item {
            id: grande
            anchors.fill: parent
            visible: mundo.kGrande > 0.01
            z: 1
            CapriFrente {
                escala: 1.75 * Math.max(0.02, mundo.kGrande) * cena.height / 1080
                pose: cena.t < 2.55 ? "acenando" : "parada"
                t: cena.t
                fala: cena.fala >= 0 ? Math.max(cena.fala, mundo.deboche * 0.55)
                      : cena.t > 1.2 && cena.t < 2.5 ? 0.35 + 0.65 * Math.abs(Math.sin(cena.t * 9.7) * Math.sin(cena.t * 3.3 + 1)) : mundo.deboche * 0.55
                x: cena.peito[0] - 480 * escala; y: cena.peito[1] - 720 * escala
                rotation: mundo.deboche * -8
            }
        }
    }


    // ---- os RAIOS em estilo desenho animado: lâminas chapadas com contorno
    // preto, poucos zigue-zagues longos, pontas afiadas, fios finos do lado.
    // Tudo anda "de 2 em 2" (12 desenhos por segundo), como anime.
    readonly property int quadro: Math.floor(t * 12)
    readonly property real tq: quadro / 12
    // quadros de impacto (tela preta, raio branco): na batida e quando ela vira raio
    readonly property bool invertido: {
        var d = Math.round((tq - tImpacto) * 12), v = Math.round((tq - tVira) * 12)
        return d === 0
    }
    Rectangle { anchors.fill: parent; z: 1.5; color: "#0a0008"; visible: cena.invertido }

    Canvas {
        id: raios
        x: mundo.x; y: mundo.y
        width: cena.width; height: cena.height
        z: 2
        renderTarget: Canvas.FramebufferObject
        property int qq: cena.quadro
        onQqChanged: requestPaint()

        readonly property string corpo: cena.invertido ? "#ffffff" : "#ff1f55"
        readonly property string miolo: cena.invertido ? "#ffffff" : "#ffc4d4"
        readonly property string borda: cena.invertido ? "#ff1f55" : "#12000a"
        readonly property string verde: cena.invertido ? "#ffffff" : "#19ff7a"

        // caminho em Z: poucos pontos, cada um jogado pra um lado
        function zigue(ax, ay, bx, by, sem, n, amp) {
            var dx = bx - ax, dy = by - ay, L = Math.sqrt(dx * dx + dy * dy) || 1, nx = -dy / L, ny = dx / L
            var p = [[ax, ay]], lado = cena.hash(sem) > 0.5 ? 1 : -1
            for (var i = 1; i < n; i++) {
                var f = (i + (cena.hash(sem + i * 1.7) - 0.5) * 0.5) / n
                var o = lado * (0.25 + 1.0 * cena.hash(sem + i * 3.3)) * amp * L / n
                lado = -lado
                p.push([ax + dx * f + nx * o, ay + dy * f + ny * o])
            }
            p.push([bx, by]); return p
        }
        // corta o caminho numa fração do comprimento (a ponta anda)
        function ate(p, k) {
            if (k >= 1) return p
            var tot = 0, i
            for (i = 1; i < p.length; i++) tot += Math.hypot(p[i][0] - p[i-1][0], p[i][1] - p[i-1][1])
            var falta = tot * Math.max(0, k), q = [p[0]]
            for (i = 1; i < p.length; i++) {
                var s = Math.hypot(p[i][0] - p[i-1][0], p[i][1] - p[i-1][1])
                if (s >= falta) { var f = falta / (s || 1); q.push([p[i-1][0] + (p[i][0] - p[i-1][0]) * f, p[i-1][1] + (p[i][1] - p[i-1][1]) * f]); return q }
                falta -= s; q.push(p[i])
            }
            return q
        }
        // lâmina: o caminho vira um polígono que afina até a ponta
        function lamina(g, p, w0, w1, cor, bl, corB, alfa, sem) {
            if (p.length < 2) return
            var n = p.length, E = [], D = []
            for (var i = 0; i < n; i++) {
                var a = p[Math.max(0, i - 1)], b = p[Math.min(n - 1, i + 1)]
                var dx = b[0] - a[0], dy = b[1] - a[1], l = Math.sqrt(dx * dx + dy * dy) || 1
                var w = (w0 + (w1 - w0) * i / (n - 1)) * (i > 0 && i < n - 1 ? 0.75 + 0.6 * cena.hash(sem + i * 9.1) : 1) / 2
                E.push([p[i][0] - dy / l * w, p[i][1] + dx / l * w]); D.push([p[i][0] + dy / l * w, p[i][1] - dx / l * w])
            }
            g.globalAlpha = alfa
            g.beginPath(); g.moveTo(E[0][0], E[0][1])
            for (i = 1; i < n; i++) g.lineTo(E[i][0], E[i][1])
            for (i = n - 1; i >= 0; i--) g.lineTo(D[i][0], D[i][1])
            g.closePath()
            g.lineJoin = "miter"; g.miterLimit = 8
            if (bl > 0) { g.lineWidth = bl * 2; g.strokeStyle = corB; g.stroke() }
            g.fillStyle = cor; g.fill()
        }
        function linha(g, p, larg, cor, alfa) {
            g.globalAlpha = alfa; g.beginPath(); g.moveTo(p[0][0], p[0][1])
            for (var i = 1; i < p.length; i++) g.lineTo(p[i][0], p[i][1])
            g.lineJoin = "miter"; g.lineCap = "butt"; g.lineWidth = larg; g.strokeStyle = cor; g.stroke()
        }
        // um raio: sombra chapada, lâmina rosa com contorno, miolo claro,
        // lâmina verde cruzando, fios finos do lado e galhos curtos
        function raio(g, ax, ay, bx, by, sem, larg, k, galhos) {
            var L = Math.hypot(bx - ax, by - ay), n = Math.max(3, Math.round(L / 120))
            var dx = (bx - ax) / (L || 1), dy = (by - ay) / (L || 1)
            var p = ate(zigue(ax, ay, bx, by, sem, n, 1.2), k)
            var v = ate(zigue(ax, ay, bx, by, sem + 50, n + 1, 0.9), k)
            var bl = Math.max(2, larg * 0.14)
            if (!cena.invertido) lamina(g, p, larg * 2.6, larg * 0.8, "#ff1f55", 0, "", 0.22, sem)   // brilho chapado (cel)
            lamina(g, p, larg, 0, raios.corpo, bl, raios.borda, 1, sem)
            lamina(g, p, larg * 0.38, 0, raios.miolo, 0, "", 1, sem + 3)
            lamina(g, v, larg * 0.34, 0, raios.verde, bl * 0.8, raios.borda, 1, sem + 7)
            // fios finos acompanhando
            for (var f = 0; f < 2; f++) {
                if (cena.hash(sem * 2.3 + f) > 0.4) continue
                var o = (f ? 1 : -1) * larg * (1.2 + cena.hash(sem + f * 5));
                var fio = ate(zigue(ax + dy * o, ay - dx * o, bx + dy * o * 0.3, by - dx * o * 0.3, sem + 90 + f, n * 2, 0.7), k * 0.9)
                linha(g, fio, Math.max(1.5, larg * 0.08), raios.corpo, 0.9)
            }
            if (!galhos) return
            for (var i = 1; i < p.length - 1; i++) {
                var h = cena.hash(sem * 5.1 + i * 3.7)
                if (h > 0.4) continue
                var ang = Math.atan2(dy, dx) + (cena.hash(sem + i) > 0.5 ? 1 : -1) * (0.5 + h * 0.8)
                var c = L / n * (0.6 + h * 0.6)
                var gp = zigue(p[i][0], p[i][1], p[i][0] + Math.cos(ang) * c, p[i][1] + Math.sin(ang) * c, sem + i * 31, 3, 1.0)
                lamina(g, gp, larg * 0.45, 0, raios.corpo, bl * 0.8, raios.borda, 1, sem + i)
            }
        }
        // estrela de impacto (pontas afiadas, chapada, com contorno)
        function estrela(g, cx, cy, r, sem, pontas) {
            function forma(esc) {
                g.beginPath()
                for (var i = 0; i < pontas * 2; i++) {
                    var a = (i + (cena.hash(sem + i) - 0.5) * 0.5) * Math.PI / pontas
                    var rr = (i % 2 ? 0.32 : 0.7 + 0.6 * cena.hash(sem + i * 2.1)) * r * esc
                    if (i === 0) g.moveTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr); else g.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr)
                }
                g.closePath()
            }
            g.globalAlpha = 1; g.lineJoin = "miter"; g.miterLimit = 10
            forma(1); g.lineWidth = 8; g.strokeStyle = raios.borda; g.stroke(); g.fillStyle = raios.corpo; g.fill()
            forma(0.55); g.fillStyle = raios.miolo; g.fill()
            forma(0.25); g.fillStyle = "#ffffff"; g.fill()
        }
        // anel de choque: aro chapado que abre
        function anel(g, cx, cy, r, larg) {
            if (larg < 1) return
            g.globalAlpha = 1; g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2)
            g.lineWidth = larg + 6; g.strokeStyle = raios.borda; g.stroke()
            g.lineWidth = larg; g.strokeStyle = raios.corpo; g.stroke()
        }
        // linhas de foco (anime): cunhas finas apontando pro centro
        function foco(g, cx, cy, sem) {
            g.globalAlpha = 0.85; g.fillStyle = cena.invertido ? "#ffffff" : "#ffd6e2"
            for (var i = 0; i < 46; i++) {
                if (cena.hash(sem + i * 1.3) > 0.45) continue
                var a = (i + cena.hash(sem + i)) / 46 * Math.PI * 2, r0 = 420 + cena.hash(sem + i * 4.4) * 260, r1 = 1500, w = 0.006 + cena.hash(sem + i * 7) * 0.01
                g.beginPath(); g.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0)
                g.lineTo(cx + Math.cos(a - w) * r1, cy + Math.sin(a - w) * r1); g.lineTo(cx + Math.cos(a + w) * r1, cy + Math.sin(a + w) * r1)
                g.closePath(); g.fill()
            }
        }
        // estilhaços: triângulos chapados que voam e caem
        function cacos(g, cx, cy, d, n, sem) {
            if (d < 0 || d > 0.6) return
            for (var i = 0; i < n; i++) {
                var vida = 1 - d / (0.3 + cena.hash(sem + i) * 0.3)
                if (vida <= 0) continue
                var a = cena.hash(sem + i * 3.1) * Math.PI * 2, vel = 600 + cena.hash(sem + i * 7.9) * 1100
                var x = cx + Math.cos(a) * vel * d, y = cy + (Math.sin(a) * vel - 350) * d + 1500 * d * d
                var s = 6 + 16 * vida, r = cena.hash(sem + i * 5.5) * 6 + d * 12
                g.globalAlpha = 1; g.beginPath()
                g.moveTo(x + Math.cos(r) * s * 1.6, y + Math.sin(r) * s * 1.6)
                g.lineTo(x + Math.cos(r + 2.4) * s * 0.6, y + Math.sin(r + 2.4) * s * 0.6)
                g.lineTo(x + Math.cos(r + 3.9) * s * 0.6, y + Math.sin(r + 3.9) * s * 0.6); g.closePath()
                g.lineJoin = "miter"; g.lineWidth = 5; g.strokeStyle = raios.borda; g.stroke()
                g.fillStyle = cena.invertido ? "#ffffff" : (i % 3 === 0 ? "#19ff7a" : "#ff1f55"); g.fill()
            }
        }
        // arcos curtos correndo por cima dela
        function arcosNela(g, sem, n, larg) {
            for (var i = 0; i < n; i++) {
                var s = sem * 17 + i * 13
                var x0 = cena.peito[0] - 320 + cena.hash(s) * 660, y0 = cena.peito[1] - 520 + cena.hash(s + 1) * 780
                var a = cena.hash(s + 2) * Math.PI * 2, c = 110 + cena.hash(s + 3) * 170
                raio(g, x0, y0, x0 + Math.cos(a) * c, y0 + Math.sin(a) * c, s, larg, 1, false)
            }
        }
        onPaint: {
            var g = getContext("2d"); g.reset()
            var t = cena.tq, q = cena.quadro, c = cena.peito, cx = c[0], cy = c[1] - 40
            var dImp = t - cena.tImpacto
            // 1) líder desce em 3 degraus; depois o raio grosso pisca (3 desenhos se revezando)
            if (t >= cena.tLider && t < cena.tImpacto)
                raio(g, cx + 260, -80, cx, cy, 3, 14, (Math.floor((t - cena.tLider) * 12) + 1) / 3, false)
            if (dImp >= 0 && dImp < 0.5) {
                var some = dImp > 0.34 && q % 2 === 1
                if (!some) raio(g, cx + 260, -80, cx, cy, 3 + (q % 3) * 11, dImp < 0.17 ? 34 : 26, 1, true)
            }
            // 2) impacto: linhas de foco, anel, estrela
            if (dImp >= 0 && dImp < 0.17) foco(g, cx, cy, q)
            if (dImp >= 0 && dImp < 0.42) anel(g, cx, cy, 90 + 1200 * dImp, 20 * (1 - dImp / 0.42))
            if (dImp >= 0 && dImp < 0.34) estrela(g, cx, cy, dImp < 0.17 ? 180 + 50 * (q % 2) : 150 * (1 - (dImp - 0.17) / 0.17), q * 7, 8)
            cacos(g, cx, cy, dImp, 12, 11)
            // 3) arcos nela: forte enquanto se forma, um de vez em quando, e carregando
            if (dImp > 0.17 && dImp < 0.75) arcosNela(g, q, 3, 11)
            else if (t > cena.tImpacto + 0.75 && t < cena.tCarga && (t * 1.3) % 1 < 0.17) arcosNela(g, Math.floor(t * 1.3) * 7 + q % 2, 1, 11)
            if (t > cena.tCarga && t < cena.tVira) arcosNela(g, q, 4, 12)
            // 4) ela vira raio: lâmina corre do peito até a janela, estrela na ponta
            var ax = cena.alvoX, ay = cena.alvoY
            if (t >= cena.tVira && t < cena.tChega + 0.34) {
                var ida = Math.min(1, (t - cena.tVira + 1 / 12) / (cena.tChega - cena.tVira + 1 / 12))
                var dCh = t - cena.tChega
                if (!(dCh > 0.17 && q % 2 === 1)) raio(g, cx, cy, ax, ay, 21 + (q % 3) * 13, dCh < 0.09 ? 44 : 34, ida, true)
                if (ida < 1) {
                    var hx = cx + (ax - cx) * ida, hy = cy + (ay - cy) * ida
                    estrela(g, hx, hy, 50 + 12 * (q % 2), q * 3, 7)
                }
            }
            var dC = t - cena.tChega
            if (dC >= 0 && dC < 0.34) { anel(g, ax, ay, 40 + 600 * dC, 12 * (1 - dC / 0.34)); estrela(g, ax, ay, dC < 0.17 ? 95 : 55, q * 5, 8) }
            cacos(g, ax, ay, dC, 7, 5)
            if (dC > 0.08 && dC < 0.34) arcosNela2(g, ax, ay, q)
        }
        function arcosNela2(g, x0, y0, q) {
            for (var j = 0; j < 2; j++) {
                var an = cena.hash(q * 3 + j) * Math.PI * 2
                raio(g, x0, y0, x0 + Math.cos(an) * 120, y0 + Math.sin(an) * 120, j * 9 + q, 8, 1, false)
            }
        }
    }
}
