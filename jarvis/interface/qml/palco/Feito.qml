import QtQuick

// O aviso de "feito": entra de lado com o ✓ desenhando, e some sozinho
// (`dura` ms; 0 = fica). Pro que ela fez fora da tela: WhatsApp, memória, recado.
Item {
    id: f
    property string texto: ""
    property string detalhe: ""
    property string icone: "✓"
    property color cor: Estilo.bom
    property int dura: 9000
    implicitWidth: Math.min(480, Math.max(300, linha.width + 40)); implicitHeight: linha.height + 32
    transform: Translate { id: tr; x: 500 }
    NumberAnimation { target: tr; property: "x"; to: 0; duration: 650; easing.type: Easing.OutBack; running: true }
    SequentialAnimation { running: f.dura > 0
        PauseAnimation { duration: f.dura }
        NumberAnimation { target: tr; property: "x"; to: 520; duration: 450; easing.type: Easing.InBack } }
    Vidro { anchors.fill: parent; cor: f.cor; acesa: 0.6; raio: 18 }
    Row {
        id: linha; x: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 14
        Rectangle { width: 40; height: 40; radius: 20; color: f.cor; anchors.verticalCenter: parent.verticalCenter
            scale: 0; SequentialAnimation on scale { PauseAnimation { duration: 300 } NumberAnimation { to: 1; duration: 500; easing.type: Easing.OutBack; easing.overshoot: 3 } }
            Text { anchors.centerIn: parent; text: f.icone; color: "#0b1410"; font.pixelSize: 20; font.bold: true } }
        Column { anchors.verticalCenter: parent.verticalCenter; spacing: 2
            Text { width: Math.min(400, implicitWidth); text: f.texto; wrapMode: Text.WordWrap; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 16; font.weight: Font.DemiBold }
            Text { visible: f.detalhe !== ""; width: Math.min(400, implicitWidth); text: f.detalhe; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
                   color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: 14 } }
    }
}
