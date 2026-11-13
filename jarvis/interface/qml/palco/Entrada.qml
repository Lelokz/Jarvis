import QtQuick

// Faz o filho entrar com mola (sobe, cresce e acende). `atraso` em ms pra
// entrarem um depois do outro.
Item {
    id: e
    property int atraso: 0
    property real de: 40            // de quantos px de baixo
    property real x0: 0             // ou de lado
    default property alias conteudo: dentro.data
    implicitWidth: dentro.childrenRect.width; implicitHeight: dentro.childrenRect.height
    width: implicitWidth; height: implicitHeight
    Item {
        id: dentro
        width: e.width; height: e.height
        opacity: 0; scale: 0.92
        transform: Translate { id: tr; y: e.de; x: e.x0 }
    }
    SequentialAnimation {
        running: true
        PauseAnimation { duration: e.atraso }
        ParallelAnimation {
            NumberAnimation { target: dentro; property: "opacity"; to: 1; duration: 380 }
            NumberAnimation { target: dentro; property: "scale"; to: 1; duration: 650; easing.type: Easing.OutBack; easing.overshoot: 1.4 }
            NumberAnimation { target: tr; property: "y"; to: 0; duration: 650; easing.type: Easing.OutBack }
            NumberAnimation { target: tr; property: "x"; to: 0; duration: 650; easing.type: Easing.OutBack }
        }
    }
}
