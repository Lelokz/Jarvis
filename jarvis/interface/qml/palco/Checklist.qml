import QtQuick

// Os passos de uma tarefa se marcando. passos: textos ou {texto, feito}.
// `atual`: o índice que está sendo feito agora (pulsa). Mandar de novo com o
// mesmo id e `feitos` maior marca os próximos com animação.
Item {
    id: k
    property string titulo: ""
    property var passos: []
    property int feitos: 0
    property int atual: feitos
    property real largura: 440
    implicitWidth: largura; implicitHeight: 66 + passos.length * 46 + 30
    property int marcados: 0
    Timer { interval: 450; running: k.marcados < k.feitos; repeat: true; onTriggered: k.marcados++ }
    Vidro { anchors.fill: parent }
    Text { x: 24; y: 20; text: k.titulo; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 19; font.weight: Font.DemiBold }
    Text { anchors { right: parent.right; rightMargin: 24; top: parent.top; topMargin: 22 }
           text: Math.min(k.marcados, k.passos.length) + "/" + k.passos.length; color: Estilo.cor; font.family: Estilo.familia; font.pixelSize: 16; font.weight: Font.Bold }
    // trilho de progresso
    Rectangle { x: 24; y: 52; width: k.largura - 48; height: 4; radius: 2; color: Estilo.traco
        Rectangle { height: parent.height; radius: 2; color: Estilo.bom; width: parent.width * Math.min(1, k.marcados / Math.max(1, k.passos.length))
            Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } } } }
    Column {
        x: 24; y: 70; spacing: 6
        Repeater {
            model: k.passos
            Entrada {
                atraso: index * 90; de: 0; x0: 30
                Row {
                    readonly property bool feito: index < k.marcados
                    readonly property bool agora: index === k.atual && !feito
                    spacing: 12; height: 40
                    Item {
                        width: 28; height: 28; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { anchors.centerIn: parent; width: 28; height: 28; radius: 14
                            color: parent.parent.feito ? Estilo.bom : "transparent"; border.width: 2
                            border.color: parent.parent.feito ? Estilo.bom : parent.parent.agora ? Estilo.cor : Estilo.traco
                            Behavior on color { ColorAnimation { duration: 250 } }
                            scale: parent.parent.feito ? 1 : 0.9; Behavior on scale { NumberAnimation { duration: 400; easing.type: Easing.OutBack; easing.overshoot: 3 } } }
                        Text { anchors.centerIn: parent; text: "✓"; color: "#0b1410"; font.pixelSize: 16; font.bold: true; visible: parent.parent.feito }
                        Rectangle { anchors.centerIn: parent; width: 28; height: 28; radius: 14; color: "transparent"; border.width: 2; border.color: Estilo.cor
                            visible: parent.parent.agora; opacity: 0
                            SequentialAnimation on scale { loops: Animation.Infinite; running: parent.visible; NumberAnimation { from: 1; to: 1.8; duration: 1000 } }
                            SequentialAnimation on opacity { loops: Animation.Infinite; running: parent.visible; NumberAnimation { from: 0.8; to: 0; duration: 1000 } } }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: typeof modelData === "string" ? modelData : modelData.texto
                        color: parent.feito ? Estilo.fraco : parent.agora ? Estilo.texto : Estilo.medio
                        font.family: Estilo.familia; font.pixelSize: 16; font.strikeout: false
                        font.weight: parent.agora ? Font.DemiBold : Font.Normal
                    }
                }
            }
        }
    }
}
