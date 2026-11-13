import QtQuick

// Gráfico que se desenha sozinho: "linha" (com área e bolinha no último ponto)
// ou "barras" (crescem uma depois da outra). `pontos`: [{rotulo, valor}].
// `marca`: valor de referência (ex.: o preço que ele quer) vira linha tracejada.
Item {
    id: g
    property string titulo: ""
    property string tipo: "linha"
    property var pontos: []
    property string unidade: ""          // "R$" formata em reais
    property real marca: NaN
    property string rotuloMarca: ""
    property real largura: 620
    property real altura: 300
    implicitWidth: largura; implicitHeight: altura
    property real progresso: 0
    NumberAnimation on progresso { from: 0; to: 1; duration: 1600; easing.type: Easing.InOutCubic }
    onProgressoChanged: tela.requestPaint()
    function fmt(v) { return g.unidade === "R$" ? Estilo.reais(v) : (Math.round(v * 10) / 10) + (g.unidade ? " " + g.unidade : "") }

    Vidro { anchors.fill: parent }
    Text { x: 24; y: 18; text: g.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 19; font.weight: Font.DemiBold }
    Canvas {
        id: tela
        anchors { fill: parent; leftMargin: 70; rightMargin: 30; topMargin: g.titulo ? 62 : 26; bottomMargin: 44 }
        onPaint: {
            var c = getContext("2d"); c.reset()
            var n = g.pontos.length; if (n === 0) return
            var vals = g.pontos.map(function (p) { return p.valor })
            if (!isNaN(g.marca)) vals.push(g.marca)
            var mx = Math.max.apply(null, vals), mn = g.tipo === "barras" ? 0 : Math.min.apply(null, vals)
            var folga = (mx - mn) * 0.12 || 1; mx += folga; if (g.tipo !== "barras") mn -= folga
            function Y(v) { return height - (v - mn) / (mx - mn) * height }
            c.strokeStyle = "#1f2734"; c.lineWidth = 1
            for (var k = 0; k <= 4; k++) { var yy = Math.round(height * k / 4) + 0.5; c.beginPath(); c.moveTo(0, yy); c.lineTo(width, yy); c.stroke() }
            var cor = Estilo.cor
            if (g.tipo === "barras") {
                var w = width / n
                for (var i = 0; i < n; i++) {
                    var p = Math.max(0, Math.min(1, g.progresso * n * 0.7 - i * 0.7 + 0.7))
                    var h = (height - Y(g.pontos[i].valor)) * p
                    var grad = c.createLinearGradient(0, height - h, 0, height)
                    grad.addColorStop(0, Qt.rgba(cor.r, cor.g, cor.b, 1)); grad.addColorStop(1, Qt.rgba(cor.r, cor.g, cor.b, 0.25))
                    c.fillStyle = grad
                    var bx = i * w + w * 0.18, bw = w * 0.64
                    c.beginPath(); c.roundedRect(bx, height - h, bw, h, 8, 8); c.fill()
                }
            } else {
                var t = g.progresso * (n - 1)
                var xs = function (i) { return n === 1 ? width / 2 : i * width / (n - 1) }
                c.beginPath(); c.moveTo(xs(0), Y(g.pontos[0].valor))
                var ultX = xs(0), ultY = Y(g.pontos[0].valor)
                for (var j = 1; j < n && j - 1 < t; j++) {
                    var f = Math.min(1, t - (j - 1))
                    ultX = xs(j - 1) + (xs(j) - xs(j - 1)) * f
                    ultY = Y(g.pontos[j - 1].valor) + (Y(g.pontos[j].valor) - Y(g.pontos[j - 1].valor)) * f
                    c.lineTo(ultX, ultY)
                }
                c.strokeStyle = cor; c.lineWidth = 3.5; c.lineJoin = "round"; c.stroke()
                c.lineTo(ultX, height); c.lineTo(xs(0), height); c.closePath()
                var ga = c.createLinearGradient(0, 0, 0, height)
                ga.addColorStop(0, Qt.rgba(cor.r, cor.g, cor.b, 0.35)); ga.addColorStop(1, Qt.rgba(cor.r, cor.g, cor.b, 0))
                c.fillStyle = ga; c.fill()
                c.fillStyle = cor; c.beginPath(); c.arc(ultX, ultY, 6, 0, 7); c.fill()
                c.fillStyle = Qt.rgba(cor.r, cor.g, cor.b, 0.25); c.beginPath(); c.arc(ultX, ultY, 13, 0, 7); c.fill()
            }
            if (!isNaN(g.marca)) {
                c.strokeStyle = "#38d39f"; c.lineWidth = 2; c.setLineDash([8, 6])
                c.beginPath(); c.moveTo(0, Y(g.marca)); c.lineTo(width * g.progresso, Y(g.marca)); c.stroke(); c.setLineDash([])
            }
        }
    }
    // rótulos embaixo e valores do lado
    Repeater {
        model: g.pontos
        Text {
            readonly property real n: g.pontos.length
            x: tela.x + (g.tipo === "barras" ? (index + 0.5) * tela.width / n : (n === 1 ? tela.width / 2 : index * tela.width / (n - 1))) - width / 2
            y: tela.y + tela.height + 10
            text: modelData.rotulo || ""; color: Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 13
            opacity: g.progresso * n > index ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 300 } }
        }
    }
    Text { x: 14; y: tela.y - 8; width: 52; horizontalAlignment: Text.AlignRight; text: g.pontos.length ? g.fmt(Math.max.apply(null, g.pontos.map(function (p) { return p.valor }))) : ""
           color: Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 11 }
    Text { visible: !isNaN(g.marca) && g.rotuloMarca !== ""; anchors { right: tela.right; bottom: tela.top; bottomMargin: 4 }
           text: "— " + g.rotuloMarca; color: Estilo.bom; font.family: Estilo.familia; font.pixelSize: 13 }
}
