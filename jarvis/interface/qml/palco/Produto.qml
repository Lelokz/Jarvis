import QtQuick

// Um produto: foto, nome, preço que conta até o valor, estrelas, entrega e os
// pontos importantes entrando um por um. `pontos`: textos, ou {texto, bom}
// (bom: true = verde ✓, false = vermelho ✕). `vencedor` acende e ganha o selo.
Item {
    id: p
    property string nome: ""
    property string foto: ""
    property real preco: 0
    property real precoAntigo: 0
    property string loja: ""
    property string entrega: ""
    property real nota: 0
    property int avaliacoes: 0
    property var pontos: []
    property string selo: ""
    property bool vencedor: false
    property int atraso: 0
    property real largura: 340
    implicitWidth: largura; implicitHeight: col.height + 40

    property real precoVisto: 0
    SequentialAnimation {
        running: true
        PauseAnimation { duration: p.atraso + 350 }
        NumberAnimation { target: p; property: "precoVisto"; from: 0; to: p.preco; duration: 1100; easing.type: Easing.OutCubic }
    }
    property real respira: 0
    SequentialAnimation on respira {
        running: p.vencedor; loops: Animation.Infinite
        NumberAnimation { from: 0; to: 1; duration: 1400; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0; duration: 1400; easing.type: Easing.InOutSine }
    }

    Vidro { anchors.fill: parent; acesa: p.vencedor ? 0.7 + 0.3 * p.respira : 0.25; cor: p.vencedor ? Estilo.ouro : Estilo.cor }

    Column {
        id: col
        x: 20; y: 20; width: p.largura - 40; spacing: 12
        Rectangle {
            width: parent.width; height: 190; radius: 14; color: "#ffffff"; clip: true
            Image {
                id: img; anchors.fill: parent; anchors.margins: 12; source: p.foto; fillMode: Image.PreserveAspectFit
                asynchronous: true; smooth: true; mipmap: true
                scale: 1.0
                SequentialAnimation on scale { loops: Animation.Infinite
                    NumberAnimation { from: 1.0; to: 1.05; duration: 5000; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 1.05; to: 1.0; duration: 5000; easing.type: Easing.InOutSine } }
            }
            Text { anchors.centerIn: parent; visible: img.status !== Image.Ready; text: "📦"; font.pixelSize: 64; opacity: 0.5 }
        }
        Text { width: parent.width; text: p.nome; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
               color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 18; font.weight: Font.DemiBold }
        Row {
            spacing: 10
            Text { text: Estilo.reais(p.precoVisto); color: p.vencedor ? Estilo.ouro : Estilo.texto; font.family: Estilo.familia; font.pixelSize: 30; font.weight: Font.Bold }
            Text { visible: p.precoAntigo > 0; anchors.baseline: parent.children[0].baseline; text: Estilo.reais(p.precoAntigo)
                   font.strikeout: true; color: Estilo.fraco; font.family: Estilo.familia; font.pixelSize: 15 }
        }
        Row {
            visible: p.nota > 0 || p.loja !== ""
            spacing: 8
            Row { spacing: 1
                Repeater { model: 5
                    Text { text: "★"; font.pixelSize: 17; color: index < Math.round(p.nota) ? Estilo.ouro : Estilo.traco } } }
            Text { text: (p.nota > 0 ? p.nota.toFixed(1) : "") + (p.avaliacoes > 0 ? " (" + p.avaliacoes.toLocaleString(Qt.locale("pt_BR"), "f", 0) + ")" : "")
                   + (p.loja !== "" ? "  ·  " + p.loja : ""); color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: 14 }
        }
        Row { visible: p.entrega !== ""; spacing: 6
            Text { text: "🚚"; font.pixelSize: 14 }
            Text { text: p.entrega; color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: 14 } }
        Rectangle { width: parent.width; height: 1; color: Estilo.traco; visible: p.pontos.length > 0 }
        Repeater {
            model: p.pontos
            Entrada {
                atraso: p.atraso + 600 + index * 140; de: 0; x0: -20
                Row {
                    spacing: 9; width: col.width
                    readonly property var item: typeof modelData === "string" ? { texto: modelData } : modelData
                    Rectangle { width: 20; height: 20; radius: 10; y: 1
                        color: Estilo.brilho(parent.item.bom === false ? Estilo.ruim : parent.item.bom === true ? Estilo.bom : Estilo.cor, 0.2)
                        Text { anchors.centerIn: parent; text: parent.parent.item.bom === false ? "✕" : parent.parent.item.bom === true ? "✓" : "•"; font.pixelSize: 12; font.bold: true
                               color: parent.parent.item.bom === false ? Estilo.ruim : parent.parent.item.bom === true ? Estilo.bom : Estilo.cor } }
                    Text { width: col.width - 30; text: parent.item.texto; wrapMode: Text.WordWrap; color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: 15 }
                }
            }
        }
    }
    // o selo pendurado em cima
    Rectangle {
        visible: p.selo !== ""
        anchors.horizontalCenter: parent.horizontalCenter; y: -16
        width: seloTxt.implicitWidth + 28; height: 32; radius: 16
        color: p.vencedor ? Estilo.ouro : Estilo.cor
        scale: 0
        SequentialAnimation on scale { PauseAnimation { duration: p.atraso + 1300 }
            NumberAnimation { to: 1; duration: 600; easing.type: Easing.OutBack; easing.overshoot: 2.5 } }
        Text { id: seloTxt; anchors.centerIn: parent; text: p.selo.toUpperCase(); color: "#10131a"; font.family: Estilo.familia; font.pixelSize: 13; font.weight: Font.Black; font.letterSpacing: 1 }
    }
}
