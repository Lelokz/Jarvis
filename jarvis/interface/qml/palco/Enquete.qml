import QtQuick

// Uma enquete do WhatsApp (13/11/2026). As opções entram uma por uma, as barras
// enchem até a porcentagem de votos e as bolinhas de quem votou aparecem.
// opcoes: ["Quinta", "Sexta"] ou [{texto, votos: N, quem: ["Ana", ...]}].
// `previa`: a enquete que a NOVA montou e ainda NÃO mandou (selo "Posso mandar?").
// Mande de novo com o mesmo id e `enviada: true` depois do sim: o selo vira ✓✓.
// `meuVoto`: as opções que o Léo marcou (o círculo fica preenchido).
Item {
    id: e
    property string contato: ""
    property string pergunta: ""
    property var opcoes: []
    property bool multipla: false
    property bool previa: false
    property bool enviada: false
    property var meuVoto: []
    property real largura: 440
    property bool entrar: true

    readonly property var itens: {
        var r = []
        for (var i = 0; i < opcoes.length; i++) {
            var o = opcoes[i]
            r.push(typeof o === "string" ? { texto: o, votos: 0, quem: [] }
                                         : { texto: o.texto || "", votos: o.votos || (o.quem ? o.quem.length : 0), quem: o.quem || [] })
        }
        return r
    }
    readonly property int total: {
        var t = 0
        for (var i = 0; i < itens.length; i++) t += itens[i].votos
        return t
    }
    readonly property int maior: {
        var m = 0
        for (var i = 0; i < itens.length; i++) m = Math.max(m, itens[i].votos)
        return m
    }
    property int mostradas: 0
    Timer { interval: 160; running: e.mostradas < e.itens.length; repeat: true; onTriggered: e.mostradas++ }

    implicitWidth: largura
    implicitHeight: col.y + col.height + 58

    transform: Translate { id: deslize; x: e.entrar ? 480 : 0 }
    NumberAnimation { target: deslize; property: "x"; to: 0; duration: 600; easing.type: Easing.OutBack; running: e.entrar }

    Vidro { anchors.fill: parent; cor: "#25d366"; acesa: 0.3 }

    // cabeçalho: de onde é
    Row {
        x: 18; y: 16; spacing: 12
        Rectangle { width: 44; height: 44; radius: 22; color: "#25d366"
            Text { anchors.centerIn: parent; text: "📊"; font.pixelSize: 22 } }
        Column { anchors.verticalCenter: parent.verticalCenter
            Text { text: e.contato || "Enquete"; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 17; font.weight: Font.DemiBold
                   width: e.largura - 200; elide: Text.ElideRight }
            Text { text: "Enquete · WhatsApp"; color: "#25d366"; font.family: Estilo.familia; font.pixelSize: 12 } }
    }
    // o selo da prévia / enviada
    Rectangle {
        visible: e.previa || e.enviada
        anchors { right: parent.right; rightMargin: 16; top: parent.top; topMargin: 26 }
        height: 26; width: selo.implicitWidth + 22; radius: 13
        color: e.enviada ? "#005c4b" : "transparent"
        border.width: 1.5; border.color: e.enviada ? "#25d366" : Estilo.cor
        Behavior on color { ColorAnimation { duration: 300 } }
        Text { id: selo; anchors.centerIn: parent; text: e.enviada ? "Enviada ✓✓" : "Posso mandar?"
               color: e.enviada ? "#e9edef" : Estilo.cor; font.family: Estilo.familia; font.pixelSize: 13; font.weight: Font.DemiBold }
        SequentialAnimation on opacity {
            running: e.previa && !e.enviada; loops: Animation.Infinite
            NumberAnimation { to: 0.55; duration: 700 } NumberAnimation { to: 1; duration: 700 }
        }
    }
    Rectangle { x: 0; y: 72; width: parent.width; height: 1; color: Estilo.traco }

    Column {
        id: col
        x: 20; y: 88; width: e.largura - 40; spacing: 10
        Text { width: parent.width; text: e.pergunta; wrapMode: Text.WordWrap
               color: "#e9edef"; font.family: Estilo.familia; font.pixelSize: 18; font.weight: Font.DemiBold }
        Text { text: e.multipla ? "☑ Selecione uma ou mais opções" : "◉ Selecione uma opção"
               color: "#8696a0"; font.family: Estilo.familia; font.pixelSize: 13 }
        Item { width: 1; height: 2 }
        Repeater {
            model: e.itens.length
            Item {
                id: op
                readonly property var it: e.itens[index]
                readonly property bool marcada: e.meuVoto.indexOf(it.texto) >= 0
                readonly property real fracao: e.total > 0 ? it.votos / e.total : 0
                visible: index < e.mostradas
                width: col.width; height: visible ? 50 : 0
                opacity: 0; scale: 0.9
                states: State { when: op.visible; PropertyChanges { target: op; opacity: 1; scale: 1 } }
                transitions: Transition { NumberAnimation { properties: "opacity,scale"; duration: 320; easing.type: Easing.OutBack } }

                // marcador (círculo ou quadrado)
                Rectangle {
                    id: marca
                    width: 22; height: 22; radius: e.multipla ? 5 : 11; y: 2
                    color: op.marcada ? "#25d366" : "transparent"; border.width: 2
                    border.color: op.marcada ? "#25d366" : "#8696a0"
                    Text { anchors.centerIn: parent; visible: op.marcada; text: "✓"; color: "#0b141a"; font.pixelSize: 13; font.bold: true }
                }
                Text {
                    x: 34; width: parent.width - 34 - 40; elide: Text.ElideRight
                    text: op.it.texto; color: "#e9edef"; font.family: Estilo.familia; font.pixelSize: 15
                    font.weight: op.it.votos > 0 && op.it.votos === e.maior ? Font.DemiBold : Font.Normal
                }
                // quem votou (bolinhas com a inicial) + contagem
                Row {
                    anchors.right: parent.right; y: 1; spacing: -6; layoutDirection: Qt.RightToLeft
                    Text { leftPadding: 12; text: op.it.votos > 0 ? op.it.votos : ""; color: "#8696a0"; font.family: Estilo.familia; font.pixelSize: 14 }
                    Repeater {
                        model: Math.min(3, op.it.quem.length)
                        Rectangle { width: 20; height: 20; radius: 10; color: ["#53bdeb", "#ff7eb6", "#ffd279"][index]
                            border.width: 1.5; border.color: "#111b21"
                            Text { anchors.centerIn: parent; text: (op.it.quem[index] || "?").charAt(0).toUpperCase()
                                   color: "#0b141a"; font.pixelSize: 11; font.bold: true } }
                    }
                }
                // a barra
                Rectangle {
                    x: 34; y: 32; width: parent.width - 34; height: 7; radius: 4; color: "#2a3942"
                    Rectangle {
                        height: parent.height; radius: 4; color: "#25d366"
                        width: op.visible ? parent.width * op.fracao : 0
                        Behavior on width { NumberAnimation { duration: 900; easing.type: Easing.OutCubic } }
                    }
                }
            }
        }
    }
    Text {
        anchors { left: parent.left; leftMargin: 20; bottom: parent.bottom; bottomMargin: 18 }
        text: e.previa && !e.enviada ? "Ainda não mandei" : (e.total === 1 ? "1 pessoa votou" : e.total + " pessoas votaram")
        color: "#8696a0"; font.family: Estilo.familia; font.pixelSize: 13
    }
}
