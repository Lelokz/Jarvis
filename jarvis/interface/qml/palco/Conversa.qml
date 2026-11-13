import QtQuick

// Uma conversa de WhatsApp: os balões chegam um por um (com o "digitando…"
// antes dos da pessoa) e os ✓✓ ficam azuis. mensagens: [{de: "eu"|"ela", texto, hora}].
// "eu" = o que o Léo (ou a NOVA por ele) mandou, à direita.
// O pop-up do WhatsApp (13/11): `campo` mostra a barra de responder (o Palco põe
// por cima uma caixinha de digitar de verdade); `resposta` = o que a NOVA está
// mandando por ele: aparece se digitando na barra, vira balão e os ✓✓ ficam azuis.
// `jaVistas`: quantas já aparecem de cara (troca do pop-up sem refazer tudo).
Item {
    id: c
    property string contato: ""
    property string foto: ""
    property var mensagens: []
    property real largura: 420
    property bool campo: false
    property string resposta: ""
    property int jaVistas: 0
    property bool entrar: true
    property int mostradas: jaVistas
    property int digitadas: 0
    property bool enviada: false
    readonly property var lista: enviada ? mensagens.concat([{ de: "eu", texto: resposta, hora: Qt.formatTime(new Date(), "hh:mm") }]) : mensagens
    implicitWidth: largura; implicitHeight: 76 + col.height + 22 + (campo ? 56 : 0)
    Timer { interval: 700; running: c.mostradas < c.lista.length; repeat: true; onTriggered: c.mostradas++ }
    // a resposta se digitando na barra (como alguém escrevendo), depois sai como balão
    Timer { interval: 38; running: c.resposta !== "" && c.digitadas < c.resposta.length && c.mostradas >= c.mensagens.length
            repeat: true; onTriggered: c.digitadas++ }
    Timer { interval: 350; running: c.resposta !== "" && !c.enviada && c.digitadas >= c.resposta.length
            onTriggered: { lm.append({ de: "eu", texto: c.resposta, hora: Qt.formatTime(new Date(), "hh:mm") }); c.enviada = true; c.mostradas = lm.count } }
    transform: Translate { id: deslize; x: c.entrar ? 480 : 0 }
    NumberAnimation { target: deslize; property: "x"; to: 0; duration: 600; easing.type: Easing.OutBack; running: c.entrar }
    // a barra de responder
    Rectangle {
        visible: c.campo
        objectName: "barraDeResponder"
        z: 5        // 13/11: estava POR BAIXO do vidro do pop-up (por isso quase invisível)
        x: 14; width: c.largura - 28; height: 42; radius: 21
        anchors.bottom: parent.bottom; anchors.bottomMargin: 14
        // 13/11: no teste real ela tava quase invisível: fundo e borda mais claros
        color: "#2a3942"; border.width: 1.5; border.color: c.digitadas > 0 && !c.enviada ? "#25d366" : "#4a5d68"
        Text {
            x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70; elide: Text.ElideLeft
            text: c.resposta !== "" && !c.enviada ? c.resposta.slice(0, c.digitadas) + (c.digitadas < c.resposta.length ? "▍" : "")
                                                  : "Responder… fala comigo ou clica aqui"
            color: c.resposta !== "" && !c.enviada ? "#ffffff" : "#c5ced3"; font.family: Estilo.familia; font.pixelSize: 15
        }
        Rectangle {
            anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
            width: 36; height: 36; radius: 18; color: "#00a884"
            border.width: 2; border.color: "#5ee3a8"
            scale: c.digitadas > 0 && c.digitadas >= c.resposta.length && !c.enviada ? 1.25 : 1
            Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutBack } }
            Text { anchors.centerIn: parent; anchors.horizontalCenterOffset: 1; text: "➤"; color: "#ffffff"; font.pixelSize: 17; font.bold: true }
        }
    }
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
            model: ListModel {
                id: lm
                Component.onCompleted: { for (var i = 0; i < c.mensagens.length; i++) append({ de: c.mensagens[i].de || "", texto: c.mensagens[i].texto || "", hora: c.mensagens[i].hora || "" }) }
            }
            Item {
                readonly property bool minha: model.de === "eu"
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
                    Text { id: txt; x: 13; y: 9; width: Math.min(col.width * 0.82 - 26 - 52, implicitWidth); text: model.texto; wrapMode: Text.WordWrap
                           color: "#e9edef"; font.family: Estilo.familia; font.pixelSize: 15 }
                    Row {
                        anchors { right: parent.right; rightMargin: 10; bottom: parent.bottom; bottomMargin: 5 }
                        spacing: 3
                        Text { text: model.hora || ""; color: "#8696a0"; font.pixelSize: 11; font.family: Estilo.familia }
                        Text { visible: bolha.parent.minha; text: "✓✓"; font.pixelSize: 12; color: "#8696a0"; font.letterSpacing: -5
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
            visible: c.mostradas < c.lista.length && c.lista[c.mostradas].de !== "eu"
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
