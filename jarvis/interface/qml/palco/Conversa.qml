import QtQuick

// Uma conversa de WhatsApp: os balões chegam um por um (com o "digitando…"
// antes dos da pessoa) e os ✓✓ ficam azuis. mensagens: [{de: "eu"|"ela", texto, hora}].
// "eu" = o que o Léo (ou a NOVA por ele) mandou, à direita.
Item {
    id: c
    property string contato: ""
    property string foto: ""
    property var mensagens: []
    property real largura: 420
    property int mostradas: 0
    implicitWidth: largura; implicitHeight: 76 + col.height + 22
    Timer { interval: 700; running: c.mostradas < c.mensagens.length; repeat: true; onTriggered: c.mostradas++ }
    Vidro { anchors.fill: parent; cor: "#25d366"; acesa: 0.3 }
    Row {
        x: 18; y: 16; spacing: 12
        Rectangle { width: 44; height: 44; radius: 22; color: "#25d366"; clip: true
            Text { anchors.centerIn: parent; text: c.contato.charAt(0).toUpperCase(); color: "#0b141a"; font.family: Estilo.familia; font.pixelSize: 20; font.weight: Font.Bold }
            Image { anchors.fill: parent; source: c.foto; fillMode: Image.PreserveAspectCrop; visible: status === Image.Ready } }
        Column { anchors.verticalCenter: parent.verticalCenter
            Text { text: c.contato; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 17; font.weight: Font.DemiBold }
            Text { text: "WhatsApp"; color: "#25d366"; font.family: Estilo.familia; font.pixelSize: 12 } }
    }
    Rectangle { x: 0; y: 72; width: parent.width; height: 1; color: Estilo.traco }
    Column {
        id: col
        x: 16; y: 86; width: c.largura - 32; spacing: 8
        Repeater {
            model: c.mensagens
            Item {
                readonly property bool minha: modelData.de === "eu"
                visible: index < c.mostradas
                width: col.width; height: visible ? bolha.height : 0
                Rectangle {
                    id: bolha
                    anchors.right: parent.minha ? parent.right : undefined
                    width: Math.min(col.width * 0.82, txt.implicitWidth + 26 + 52); height: txt.height + 30
                    radius: 14; color: parent.minha ? "#005c4b" : "#202c33"
                    scale: 0.6; opacity: 0; transformOrigin: parent.minha ? Item.BottomRight : Item.BottomLeft
                    states: State { when: bolha.parent.visible; PropertyChanges { target: bolha; scale: 1; opacity: 1 } }
                    transitions: Transition { NumberAnimation { properties: "scale,opacity"; duration: 380; easing.type: Easing.OutBack } }
                    Text { id: txt; x: 13; y: 9; width: Math.min(col.width * 0.82 - 26 - 52, implicitWidth); text: modelData.texto; wrapMode: Text.WordWrap
                           color: "#e9edef"; font.family: Estilo.familia; font.pixelSize: 15 }
                    Row {
                        anchors { right: parent.right; rightMargin: 10; bottom: parent.bottom; bottomMargin: 5 }
                        spacing: 3
                        Text { text: modelData.hora || ""; color: "#8696a0"; font.pixelSize: 11; font.family: Estilo.familia }
                        Text { visible: bolha.parent.minha; text: "✓✓"; font.pixelSize: 12; color: "#8696a0"
                               SequentialAnimation on color {
                                   running: bolha.parent.visible
                                   PauseAnimation { duration: 900 }
                                   ColorAnimation { to: "#53bdeb"; duration: 400 }
                               }
                        }
                    }
                }
            }
        }
        // digitando…
        Rectangle {
            visible: c.mostradas < c.mensagens.length && c.mensagens[c.mostradas].de !== "eu"
            width: 64; height: 34; radius: 14; color: "#202c33"
            Row { anchors.centerIn: parent; spacing: 5
                Repeater { model: 3
                    Rectangle { width: 8; height: 8; radius: 4; color: "#8696a0"
                        SequentialAnimation on y {
                            loops: Animation.Infinite
                            PauseAnimation { duration: index * 120 }
                            NumberAnimation { from: 0; to: -5; duration: 250 }
                            NumberAnimation { from: -5; to: 0; duration: 250 }
                            PauseAnimation { duration: 300 }
                        } } } }
        }
    }
}
