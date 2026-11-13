import QtQuick

// Fotos passando com zoom lento (efeito documentário). fotos: urls; legendas
// opcionais na mesma ordem. `troca` em ms.
Item {
    id: g
    property var fotos: []
    property var legendas: []
    property int troca: 3500
    property real largura: 560
    property real altura: 360
    implicitWidth: largura; implicitHeight: altura
    property int atual: 0
    Timer { interval: g.troca; running: g.fotos.length > 1; repeat: true; onTriggered: g.atual = (g.atual + 1) % g.fotos.length }
    Vidro { anchors.fill: parent }
    Item {
        anchors { fill: parent; margins: 10 }
        clip: true
        Repeater {
            model: g.fotos
            Image {
                anchors.fill: parent; source: modelData; fillMode: Image.PreserveAspectCrop; asynchronous: true; smooth: true
                opacity: index === g.atual ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 900 } }
                scale: index === g.atual ? 1.12 : 1.0
                Behavior on scale { NumberAnimation { duration: g.troca + 900; easing.type: Easing.Linear } }
            }
        }
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 80
            gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#cc000000" } } }
        Text { anchors { left: parent.left; bottom: parent.bottom; margins: 16 }
            text: g.legendas[g.atual] || ""
               color: "white"; font.family: Estilo.familia; font.pixelSize: 17; font.weight: Font.DemiBold }
        Row { anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
            spacing: 6
            Repeater { model: g.fotos.length
                Rectangle { width: index === g.atual ? 20 : 8; height: 8; radius: 4; color: index === g.atual ? Estilo.cor : "#88ffffff"
                    Behavior on width { NumberAnimation { duration: 300 } } } } }
    }
}
