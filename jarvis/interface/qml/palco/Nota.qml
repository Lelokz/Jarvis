import QtQuick

// Texto livre em markdown (títulos, listas, **negrito**, links, tabelas simples):
// o resumo, a receita, a explicação. Entra se escrevendo de cima pra baixo.
Item {
    id: n
    property string titulo: ""
    property string texto: ""
    property string icone: ""
    property real largura: 460
    implicitWidth: largura; implicitHeight: Math.min(760, corpo.height + (titulo ? 84 : 44))
    Vidro { anchors.fill: parent }
    Row { x: 24; y: 20; spacing: 10; visible: n.titulo !== ""
        Text { visible: n.icone !== ""; text: n.icone; font.pixelSize: 22 }
        Text { text: n.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 20; font.weight: Font.DemiBold } }
    Item {
        x: 24; y: n.titulo ? 60 : 20; width: n.largura - 48; height: n.height - y - 18; clip: true
        Text {
            id: corpo; width: parent.width; text: n.texto; textFormat: Text.MarkdownText; wrapMode: Text.WordWrap
            color: Estilo.texto; linkColor: Estilo.cor; font.family: Estilo.familia; font.pixelSize: 15; lineHeight: 1.15
        }
        opacity: 0; NumberAnimation on opacity { to: 1; duration: 700 }
    }
}
