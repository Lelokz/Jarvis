import QtQuick
import QtQuick.Window
import "palco"

// O palco (13/11/2026): onde a NOVA mostra coisas na tela do Léo no Modo
// Ajudante, por cima de tudo e sem pegar clique. Cada coisa mostrada é um
// pedaço de QML que ELA escreve na hora (com as peças de palco/ ou do zero);
// aqui só se cria, posiciona, troca e some. Pedido dele: dinâmico, nada de
// cartão fixo, e nada indo pra janela enquanto ele está no ajudante.
Window {
    id: palco
    transientParent: null
    x: Screen.virtualX; y: Screen.virtualY
    width: Screen.width; height: Screen.height
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
           | Qt.WindowTransparentForInput
    title: "NOVA · Palco"
    visible: false

    property color cor: "#4da3ff"
    onCorChanged: Estilo.cor = cor
    Component.onCompleted: Estilo.cor = cor
    // A barra do ajudante fica embaixo: o palco não desce até ela.
    property real reservaBaixo: 200
    readonly property var cenas: ({})        // id -> objeto (o embrulho)
    property int quantas: 0
    signal mudou(int quantas)
    signal fecharPedido()
    // O Léo escreveu na caixinha do pop-up do WhatsApp e deu Enter.
    signal escreveuZap(string chat, string texto)
    property var zap: null

    readonly property string cabecalho: "import QtQuick\nimport QtQuick.Shapes\nimport \""
        + Qt.resolvedUrl("palco") + "\"\n"

    // Mostra (ou troca, se o id já existe) um pedaço de QML. Devolve "" ou o erro.
    function mostrar(id, qml, onde, chat) {
        var velho = cenas[id]
        var embrulho
        try {
            embrulho = moldura.createObject(area, { onde: onde || "centro", nome: id })
            var obj = Qt.createQmlObject(cabecalho + qml, embrulho.dentro, "palco-" + id)
            embrulho.filho = obj
        } catch (e) {
            if (embrulho) embrulho.destroy()
            var msgs = (e.qmlErrors || []).map(function (q) {
                var dela = String(q.fileName || "").indexOf("palco-") >= 0
                return (dela ? "linha " + (q.lineNumber - 3) : String(q.fileName).split("/").pop() + " linha " + q.lineNumber) + ": " + q.message
            })
            return msgs.length ? msgs.join("\n") : String(e)
        }
        // Mesmo id no mesmo lugar: troca na hora (o pop-up do WhatsApp se atualiza sem piscar).
        if (velho) { if (velho.onde === embrulho.onde) velho.destroy(); else velho.sair() }
        embrulho.chat = chat || ""
        cenas[id] = embrulho
        recontar()
        palco.visible = true
        return ""
    }
    function fechar(id) {
        if (id === "" || id === "tudo") {
            for (var k in cenas) cenas[k].sair()
            for (var j in cenas) delete cenas[j]
        } else if (cenas[id]) {
            cenas[id].sair(); delete cenas[id]
        }
        recontar()
    }
    function recontar() {
        var n = 0; for (var k in cenas) n++
        quantas = n; mudou(n)
        // o pop-up do WhatsApp aberto (o último), pra caixinha de digitar
        var z = null; for (var j in cenas) if (cenas[j].chat) z = cenas[j]
        zap = z
        if (n === 0) esconder.restart()
    }
    function lista() { var l = []; for (var k in cenas) l.push(k + " (" + cenas[k].onde + ")"); return l }
    Timer { id: esconder; interval: 700; onTriggered: if (palco.quantas === 0) palco.visible = false }

    Item { id: area; anchors.fill: parent }

    // A caixinha de digitar do pop-up do WhatsApp: janela própria (o palco não pega
    // clique nem teclado), bem em cima da barra "Responder…" da Conversa.
    Window {
        id: campoZap
        transientParent: null
        visible: palco.visible && palco.zap !== null && palco.zap.opacity > 0.5
        x: palco.zap ? palco.x + palco.zap.x + 14 : 0
        y: palco.zap ? palco.y + palco.zap.y + palco.zap.height - 56 : 0
        width: palco.zap ? palco.zap.width - 28 - 44 : 10; height: 42
        color: "transparent"
        flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        onVisibleChanged: entrada.text = ""
        Rectangle {
            anchors.fill: parent; radius: 21
            color: entrada.activeFocus ? "#2a3942" : "transparent"
            TextInput {
                id: entrada
                x: 18; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter
                color: "#e9edef"; font.family: Estilo.familia; font.pixelSize: 15; clip: true
                selectByMouse: true
                Keys.onReturnPressed: enviar()
                Keys.onEnterPressed: enviar()
                Keys.onEscapePressed: { text = ""; focus = false }
                function enviar() {
                    var t = text.trim()
                    if (t !== "" && palco.zap) palco.escreveuZap(palco.zap.chat, t)
                    text = ""
                }
            }
            MouseArea { anchors.fill: parent; visible: !entrada.activeFocus; cursorShape: Qt.IBeamCursor
                        onClicked: { campoZap.requestActivate(); entrada.forceActiveFocus() } }
        }
    }

    // O ✕ pra ele fechar tudo com o mouse (o palco não pega clique: janelinha própria).
    Window {
        id: botaoFechar
        transientParent: null
        visible: palco.visible && palco.quantas > 0
        width: 116; height: 36
        x: palco.x + (palco.width - width) / 2; y: palco.y + 10
        color: "transparent"
        flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        Rectangle {
            anchors.fill: parent; radius: 18
            color: toque.containsMouse ? "#f0222a38" : "#d0141a24"
            border.width: 1; border.color: Estilo.brilho(palco.cor, 0.6)
            Text { anchors.centerIn: parent; text: "✕  fechar"; color: "#e6ebf2"; font.family: Estilo.familia; font.pixelSize: 14; font.weight: Font.DemiBold }
            MouseArea { id: toque; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: palco.fecharPedido() }
        }
    }

    // Onde cada coisa fica. "livre" = o QML dela se posiciona na tela inteira
    // (pro Destaque apontar coisa); "canto" = em cima à direita, um embaixo do outro.
    Component {
        id: moldura
        Item {
            id: m
            property string onde: "centro"
            property string nome: ""
            property var filho: null
            property string chat: ""
            property alias dentro: dentro
            readonly property real w: filho ? (filho.width || filho.implicitWidth) : 0
            readonly property real h: filho ? (filho.height || filho.implicitHeight) : 0
            readonly property real util: palco.height - palco.reservaBaixo
            readonly property int ordemCanto: {
                var n = 0
                for (var k in palco.cenas) { if (palco.cenas[k] === m) break; if (palco.cenas[k].onde === "canto") n++ }
                return n
            }
            width: onde === "livre" ? palco.width : w
            height: onde === "livre" ? palco.height : h
            x: onde === "livre" ? 0
               : onde === "esquerda" ? 60
               : onde === "direita" ? palco.width - w - 60
               : onde === "canto" ? palco.width - w - 30
               : (palco.width - w) / 2
            y: onde === "livre" ? 0
               : onde === "topo" ? 60
               : onde === "canto" ? 30 + ordemCanto * 110
               : onde === "baixo" ? util - h - 10
               : Math.max(40, (util - h) / 2)
            // Só anima mudança de lugar DEPOIS de assentar (13/11: no teste o pop-up nascia
            // lá em cima e escorregava pro meio enquanto o tamanho dele era calculado).
            property bool assentou: false
            Timer { interval: 250; running: true; onTriggered: m.assentou = true }
            Behavior on y { enabled: m.assentou; NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
            Item { id: dentro; anchors.fill: parent }
            function sair() { saindo.start() }
            ParallelAnimation {
                id: saindo
                NumberAnimation { target: m; property: "opacity"; to: 0; duration: 350 }
                NumberAnimation { target: m; property: "scale"; to: 0.9; duration: 350; easing.type: Easing.InBack }
                onFinished: m.destroy()
            }
        }
    }
}
