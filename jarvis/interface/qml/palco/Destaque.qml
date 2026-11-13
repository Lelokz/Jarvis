import QtQuick

// Aponta uma coisa na TELA do Léo: um anel pulsando em volta do ponto (x, y,
// nas coordenadas da tela_olhar) e uma etiqueta com seta. Ponha com onde "livre".
Item {
    id: d
    property real alvoX: 0
    property real alvoY: 0
    property real raio: 46
    property string texto: ""
    property real escala: 1.5            // a foto da tela_olhar tem 1280 de largura; a tela, 1920
    readonly property real px: alvoX * escala
    readonly property real py: alvoY * escala
    Repeater {
        model: 2
        Rectangle {
            x: d.px - width / 2; y: d.py - height / 2; width: d.raio * 2; height: width; radius: width / 2
            color: "transparent"; border.width: 4; border.color: Estilo.cor
            SequentialAnimation on scale {
                loops: Animation.Infinite
                PauseAnimation { duration: index * 600 }
                NumberAnimation { from: 0.8; to: 1.6; duration: 1200; easing.type: Easing.OutCubic }
            }
            SequentialAnimation on opacity {
                loops: Animation.Infinite
                PauseAnimation { duration: index * 600 }
                NumberAnimation { from: 1; to: 0; duration: 1200 }
            }
        }
    }
    Rectangle { x: d.px - d.raio; y: d.py - d.raio; width: d.raio * 2; height: width; radius: d.raio; color: Estilo.brilho(Estilo.cor, 0.12); border.width: 3; border.color: Estilo.cor }
    Rectangle {
        id: etiqueta; visible: d.texto !== ""
        readonly property bool embaixo: d.py < 200
        x: Math.max(10, d.px - width / 2); y: embaixo ? d.py + d.raio + 26 : d.py - d.raio - height - 26
        width: et.implicitWidth + 30; height: et.implicitHeight + 18; radius: 12; color: Estilo.cor
        Text { id: et; anchors.centerIn: parent; text: d.texto; color: "#0b0e14"; font.family: Estilo.familia; font.pixelSize: 17; font.weight: Font.Bold }
        transform: Translate {
            SequentialAnimation on y {
                loops: Animation.Infinite
                NumberAnimation { from: 0; to: -7; duration: 600; easing.type: Easing.InOutSine }
                NumberAnimation { from: -7; to: 0; duration: 600; easing.type: Easing.InOutSine }
            }
        }
    }
}
