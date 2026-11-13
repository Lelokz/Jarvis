import QtQuick

// Uma linha do tempo que se acende da esquerda pra direita. itens: [{quando, texto}].
// Ex.: quando chega cada compra, os passos de um plano, a semana.
Item {
    id: l
    property string titulo: ""
    property var itens: []
    property real largura: Math.max(520, itens.length * 170)
    implicitWidth: largura; implicitHeight: 190
    property real progresso: 0
    NumberAnimation on progresso { from: 0; to: 1; duration: 600 + l.itens.length * 350; easing.type: Easing.InOutQuad }
    Vidro { anchors.fill: parent }
    Text { x: 24; y: 18; text: l.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 19; font.weight: Font.DemiBold }
    readonly property real passo: (l.largura - 80) / Math.max(1, l.itens.length - 1)
    Rectangle { x: 40; y: 96; width: l.largura - 80; height: 3; radius: 2; color: Estilo.traco }
    Rectangle { x: 40; y: 96; width: (l.largura - 80) * l.progresso; height: 3; radius: 2; color: Estilo.cor }
    Repeater {
        model: l.itens
        Item {
            readonly property bool aceso: l.progresso * (l.itens.length - 1) >= index - 0.01
            x: 40 + index * l.passo; y: 97
            Rectangle { anchors.centerIn: parent; width: parent.aceso ? 18 : 12; height: width; radius: width / 2
                color: parent.aceso ? Estilo.cor : "#1f2738"; border.width: 3; border.color: Estilo.fundo2
                Behavior on width { NumberAnimation { duration: 350; easing.type: Easing.OutBack; easing.overshoot: 3 } } }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: -40; text: modelData.quando || ""
                   color: parent.aceso ? Estilo.cor : Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 14; font.weight: Font.Bold }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: 20; width: Math.min(160, l.passo - 10); horizontalAlignment: Text.AlignHCenter
                   wrapMode: Text.WordWrap; maximumLineCount: 3; text: modelData.texto || ""
                   color: parent.aceso ? Estilo.texto : Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 14
                   Behavior on color { ColorAnimation { duration: 300 } } }
        }
    }
}
