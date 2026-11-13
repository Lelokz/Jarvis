import QtQuick

// Ranking que se monta: as barras crescem e depois a lista se REORDENA animada
// do jeito que chegou (`itens` na ordem que ela achou) pro maior primeiro
// (`maiorPrimeiro`: false = o menor ganha, ex.: preço). itens: [{nome, valor, detalhe}].
Item {
    id: r
    property string titulo: ""
    property var itens: []
    property bool maiorPrimeiro: true
    property string unidade: ""
    property real largura: 520
    implicitWidth: largura; implicitHeight: 70 + itens.length * 58 + 16
    function fmt(v) { return r.unidade === "R$" ? Estilo.reais(v) : (Math.round(v * 10) / 10) + (r.unidade ? " " + r.unidade : "") }
    readonly property real maximo: Math.max.apply(null, itens.map(function (i) { return i.valor }).concat([1]))
    property bool ordenado: false
    Timer { interval: 1500; running: true; onTriggered: r.ordenado = true }
    function posicao(i) {
        if (!r.ordenado) return i
        var v = r.itens[i].valor, pos = 0
        for (var k = 0; k < r.itens.length; k++) {
            var o = r.itens[k].valor
            if ((r.maiorPrimeiro ? o > v : o < v) || (o === v && k < i)) pos++
        }
        return pos
    }
    Vidro { anchors.fill: parent }
    Text { x: 24; y: 20; text: r.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 19; font.weight: Font.DemiBold }
    Repeater {
        model: r.itens
        Item {
            id: linha
            readonly property int pos: r.posicao(index)
            x: 20; width: r.largura - 40; height: 50
            y: 64 + pos * 58
            Behavior on y { NumberAnimation { duration: 900; easing.type: Easing.InOutBack } }
            Rectangle {
                width: 34; height: 34; radius: 17; anchors.verticalCenter: parent.verticalCenter
                color: linha.pos === 0 && r.ordenado ? Estilo.ouro : "#1f2738"
                Behavior on color { ColorAnimation { duration: 500 } }
                Text { anchors.centerIn: parent; text: linha.pos + 1; color: linha.pos === 0 && r.ordenado ? "#10131a" : Estilo.medio; font.family: Estilo.familia; font.pixelSize: 15; font.weight: Font.Bold }
            }
            Rectangle {
                x: 46; anchors.verticalCenter: parent.verticalCenter; height: 40; radius: 10
                color: Estilo.brilho(linha.pos === 0 && r.ordenado ? Estilo.ouro : Estilo.cor, 0.18)
                width: 0
                NumberAnimation on width { to: (linha.width - 46) * Math.max(0.12, modelData.valor / r.maximo); duration: 900; easing.type: Easing.OutCubic }
            }
            Column {
                x: 60; anchors.verticalCenter: parent.verticalCenter
                Text { text: modelData.nome; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 16; font.weight: Font.Medium }
                Text { visible: !!modelData.detalhe; text: modelData.detalhe || ""; color: Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 12 }
            }
            Text { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                   text: r.fmt(modelData.valor); color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 17; font.weight: Font.Bold }
        }
    }
}
