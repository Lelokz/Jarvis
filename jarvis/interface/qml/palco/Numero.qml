import QtQuick

// Um número grande que conta até o valor, com rótulo. Bom pra "economizou R$ 120",
// "3 mensagens novas", "87%". `cor` muda o tom (padrão: a da persona).
Item {
    id: n
    property real valor: 0
    property string unidade: ""     // "R$", "%", "GB"...
    property string rotulo: ""
    property string detalhe: ""
    property color cor: Estilo.cor
    property int casas: unidade === "R$" ? 2 : 0
    implicitWidth: Math.max(260, col.width + 56); implicitHeight: col.height + 44
    property real visto: 0
    NumberAnimation on visto { from: 0; to: n.valor; duration: 1400; easing.type: Easing.OutExpo }
    Vidro { anchors.fill: parent; cor: n.cor; acesa: 0.5 }
    Column {
        id: col; anchors.centerIn: parent; spacing: 2
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: n.rotulo; color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: 15; font.letterSpacing: 1.5; font.capitalization: Font.AllUppercase }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: n.unidade === "R$" ? Estilo.reais(n.visto) : n.visto.toFixed(n.casas) + (n.unidade ? (n.unidade === "%" ? "%" : " " + n.unidade) : "")
               color: n.cor; font.family: Estilo.familia; font.pixelSize: 60; font.weight: Font.Black }
        Text { anchors.horizontalCenter: parent.horizontalCenter; visible: n.detalhe !== ""; text: n.detalhe; color: Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 14 }
    }
}
