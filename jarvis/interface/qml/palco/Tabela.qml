import QtQuick

// Tabela de comparação: colunas = coisas comparadas, linhas = características.
// `melhor` por linha: "maior", "menor" ou "" (sem destaque); a melhor célula
// acende. linhas: [{nome, valores: [...], melhor}]. Números puros comparam.
Item {
    id: t
    property string titulo: ""
    property var colunas: []
    property var linhas: []
    property real larguraNome: 170
    property real larguraCol: 150
    implicitWidth: larguraNome + colunas.length * larguraCol + 48; implicitHeight: 70 + 50 + linhas.length * 44 + 20
    function melhorDe(l) {
        if (!l.melhor) return -1
        var b = -1
        for (var i = 0; i < l.valores.length; i++) {
            var v = parseFloat(String(l.valores[i]).replace(/[^0-9,.-]/g, "").replace(".", "").replace(",", "."))
            if (isNaN(v)) continue
            if (b < 0) { b = i; continue }
            var w = parseFloat(String(l.valores[b]).replace(/[^0-9,.-]/g, "").replace(".", "").replace(",", "."))
            if (l.melhor === "maior" ? v > w : v < w) b = i
        }
        return b
    }
    Vidro { anchors.fill: parent }
    Text { x: 24; y: 20; text: t.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 19; font.weight: Font.DemiBold }
    Row {
        x: 24 + t.larguraNome; y: 66
        Repeater { model: t.colunas
            Text { width: t.larguraCol; horizontalAlignment: Text.AlignHCenter; text: modelData; elide: Text.ElideRight
                   color: Estilo.cor; font.family: Estilo.familia; font.pixelSize: 15; font.weight: Font.Bold } }
    }
    Column {
        x: 24; y: 104
        Repeater {
            model: t.linhas
            Entrada {
                atraso: 200 + index * 120; de: 14
                Rectangle {
                    readonly property int melhor: t.melhorDe(modelData)
                    width: t.larguraNome + t.colunas.length * t.larguraCol; height: 44; radius: 8
                    color: index % 2 ? "transparent" : "#0dffffff"
                    Text { x: 10; anchors.verticalCenter: parent.verticalCenter; width: t.larguraNome - 14; elide: Text.ElideRight; text: modelData.nome
                           color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: 15 }
                    Row {
                        x: t.larguraNome
                        Repeater { model: modelData.valores
                            Item { width: t.larguraCol; height: 44
                                Rectangle { anchors.centerIn: parent; width: parent.width - 16; height: 32; radius: 8
                                    visible: index === parent.parent.parent.melhor; color: Estilo.brilho(Estilo.bom, 0.16); border.width: 1; border.color: Estilo.brilho(Estilo.bom, 0.6) }
                                Text { anchors.centerIn: parent; text: modelData; color: index === parent.parent.parent.melhor ? Estilo.bom : Estilo.texto
                                       font.family: Estilo.familia; font.pixelSize: 15; font.weight: index === parent.parent.parent.melhor ? Font.Bold : Font.Normal } } }
                    }
                }
            }
        }
    }
}
