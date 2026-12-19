import QtQuick
import QtQuick.Shapes
import QtQuick.Window
import QtQuick.Controls.Basic as C

// A tela de Som, no estilo do Monitor. `som` traz tudo; aqui só se mostra.
Window {
    id: janela
    width: 1000; height: 680
    minimumWidth: 940; minimumHeight: 650
    visible: true
    color: "#0a0c10"
    title: "Som"

    readonly property string familia: "Inter Variable"
    readonly property color superficie: "#131821"
    readonly property color traco: "#1f2734"
    readonly property color trilho: "#1c2330"
    readonly property color texto: "#e6ebf2"
    readonly property color textoMedio: "#b9c1cf"
    readonly property color textoFraco: "#7e879b"
    readonly property color azul: "#4da3ff"
    readonly property color amarelo: "#ffb454"
    readonly property color vermelho: "#ff6b6b"
    readonly property color verde: "#3fc9b0"
    readonly property int aba: som.aba
    readonly property var saida: som.saidas.find(function(s) { return s.padrao }) || null
    readonly property var entrada: som.entradas.find(function(s) { return s.padrao }) || null

    component T: Text { color: texto; font.family: familia; font.pixelSize: 13 }

    component Botao: Rectangle {
        id: botao
        property string rotulo
        property color cor: textoMedio
        property bool cheio: false
        property bool ativo: true
        signal clicado()
        width: txtBotao.implicitWidth + 28; height: 30; radius: 9
        opacity: ativo ? 1 : 0.45
        color: cheio ? Qt.rgba(cor.r, cor.g, cor.b, areaBotao.containsMouse && ativo ? 0.28 : 0.16) : areaBotao.containsMouse && ativo ? "#283244" : "#1a212d"
        T { id: txtBotao; anchors.centerIn: parent; text: botao.rotulo; color: botao.cor; font { pixelSize: 12; weight: Font.Medium } }
        MouseArea { id: areaBotao; anchors.fill: parent; hoverEnabled: true; enabled: botao.ativo; cursorShape: Qt.PointingHandCursor; onClicked: botao.clicado() }
    }

    component Escolha: Rectangle {
        id: escolha
        property var opcoes: []
        property int atual: 0
        signal escolhida(int qual)
        width: filaEsc.width + 6; height: 32; radius: 10; color: "#0e1219"; border.color: traco
        Row {
            id: filaEsc; x: 3; y: 3
            Repeater {
                model: escolha.opcoes
                Rectangle {
                    width: tEsc.implicitWidth + 24; height: 26; radius: 8
                    color: escolha.atual === index ? "#232c3b" : "transparent"
                    T { id: tEsc; anchors.centerIn: parent; text: modelData; color: escolha.atual === index ? texto : textoFraco; font { pixelSize: 12; weight: Font.Medium } }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: escolha.escolhida(index) }
                }
            }
        }
    }

    component Icone: Item {
        id: ico
        property string nome
        property string letra
        property int lado: 30
        width: lado; height: lado
        Image {
            id: imgIco; anchors.fill: parent
            source: ico.nome ? "image://tema/" + encodeURIComponent(ico.nome) : ""
            sourceSize: Qt.size(ico.lado * 2, ico.lado * 2)
            visible: status === Image.Ready && implicitWidth > 1
        }
        Rectangle {
            anchors.fill: parent; radius: 8; color: "#232c3b"; visible: !imgIco.visible
            T { anchors.centerIn: parent; text: ico.letra.charAt(0); color: textoMedio; font { pixelSize: 14; weight: Font.DemiBold } }
        }
    }

    // Barra de rolagem: aparece quando a lista passa da tela; dá pra segurar e arrastar.
    component Rolagem: C.ScrollBar {
        id: rol
        policy: size < 1 ? C.ScrollBar.AlwaysOn : C.ScrollBar.AlwaysOff
        minimumSize: 0.1
        width: 14; padding: 3
        contentItem: Rectangle { radius: 4; color: rol.pressed ? azul : rol.hovered ? "#4a5872" : "#323d51" }
        background: Rectangle { color: "transparent" }
    }

    component Rotulo: T { color: textoFraco; font { pixelSize: 11; letterSpacing: 1.1; weight: Font.Medium } }

    readonly property var desenhos: ({
        caixa: "M6 2h12a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M12 10a4 4 0 1 0 0 8a4 4 0 0 0 0-8z M12 6h.01",
        fone: "M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3",
        monitor: "M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M8 21h8 M12 17v4",
        microfone: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z M19 10v2a7 7 0 0 1-14 0v-2 M12 19v3",
        microfoneMudo: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z M19 10v2a7 7 0 0 1-14 0v-2 M12 19v3 M3 3l18 18",
        webcam: "M12 2a8 8 0 1 0 0 16a8 8 0 0 0 0-16z M12 7a3 3 0 1 0 0 6a3 3 0 0 0 0-6z M7 22h10 M12 22v-4",
        som: "M11 5L6 9H2v6h4l5 4z M15.5 8.5a5 5 0 0 1 0 7 M19 5a10 10 0 0 1 0 14",
        mudo: "M11 5L6 9H2v6h4l5 4z M22 9l-6 6 M16 9l6 6",
        tocar: "M7 4l13 8l-13 8z", certo: "M5 12l5 5l9-10", baixo: "M6 9l6 6l6-6"
    })
    component Desenho: Item {
        id: des
        property string qual
        property color cor: textoMedio
        property int lado: 20
        property real grosso: 1.8
        property bool cheio: false
        width: lado; height: lado
        Shape {
            width: 24; height: 24; scale: des.lado / 24; transformOrigin: Item.TopLeft; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeColor: des.cor; strokeWidth: des.grosso; fillColor: des.cheio ? des.cor : "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathSvg { path: janela.desenhos[des.qual] || "" } }
        }
    }
    component BotaoDesenho: Rectangle {
        id: bd
        property string qual
        property color cor: textoMedio
        property bool cheio: false
        signal clicado()
        width: 36; height: 36; radius: 10; color: areaBd.containsMouse ? "#283244" : "#1a212d"
        Desenho { anchors.centerIn: parent; qual: bd.qual; cor: bd.cor; lado: 18; cheio: bd.cheio }
        MouseArea { id: areaBd; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bd.clicado() }
    }

    // Arrasta, clica em qualquer ponto ou usa a roda. `centro`: enche a partir do meio (equilíbrio).
    component Deslizador: Item {
        id: des2
        property real valor: 0
        property real maximo: 100
        property bool apagado: false
        property bool centro: false
        property color cor: azul
        signal mudou(real v)
        readonly property real fracao: Math.max(0, Math.min(1, valor / maximo))
        height: 24
        Rectangle { id: tr; anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 6; radius: 3; color: trilho }
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter; height: 6; radius: 3; color: des2.apagado ? "#3a4458" : des2.cor
            x: des2.centro ? Math.min(0.5, des2.fracao) * parent.width : 0
            width: (des2.centro ? Math.abs(des2.fracao - 0.5) : des2.fracao) * parent.width
        }
        Rectangle { visible: des2.maximo > 100 && !des2.centro; x: parent.width * 100 / des2.maximo; anchors.verticalCenter: parent.verticalCenter; width: 2; height: 14; color: "#3a4458" }
        Rectangle { visible: des2.centro; x: parent.width / 2 - 1; anchors.verticalCenter: parent.verticalCenter; width: 2; height: 12; color: "#3a4458" }
        Rectangle {
            x: des2.fracao * (parent.width - width); anchors.verticalCenter: parent.verticalCenter; width: 18; height: 18; radius: 9
            color: des2.apagado ? "#8a94a8" : "#ffffff"; border { width: areaDes.pressed ? 4 : 0; color: des2.cor }
        }
        MouseArea {
            id: areaDes; anchors { fill: parent; topMargin: -6; bottomMargin: -6 } cursorShape: Qt.PointingHandCursor; preventStealing: true
            function por(x) { des2.mudou(Math.round(Math.max(0, Math.min(1, (x - 9) / (width - 18))) * des2.maximo)) }
            onPressed: (m) => por(m.x)
            onPositionChanged: (m) => { if (pressed) por(m.x) }
            onWheel: (w) => des2.mudou(Math.max(0, Math.min(des2.maximo, des2.valor + (w.angleDelta.y > 0 ? 5 : -5))))
        }
    }

    component Chave: Rectangle {
        property bool ligada: false
        width: 40; height: 22; radius: 11; color: ligada ? azul : "#2a3342"
        Behavior on color { ColorAnimation { duration: 160 } }
        Rectangle { y: 3; x: parent.ligada ? 21 : 3; width: 16; height: 16; radius: 8; color: parent.ligada ? "#ffffff" : "#8a94a8"; Behavior on x { NumberAnimation { duration: 160 } } }
    }

    // A lista de aparelhos para escolher um.
    component Aparelhos: Column {
        id: aps
        property var lista: []
        signal escolhido(string id)
        spacing: 8
        Repeater {
            model: aps.lista.length
            Rectangle {
                id: ap
                readonly property var p: aps.lista[index]
                width: aps.width; height: 60; radius: 12
                color: p.padrao ? Qt.rgba(azul.r, azul.g, azul.b, 0.10) : areaAp.containsMouse ? "#18202c" : "#10151d"
                border.color: p.padrao ? Qt.rgba(azul.r, azul.g, azul.b, 0.55) : traco
                Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; radius: 10; color: ap.p.padrao ? Qt.rgba(azul.r, azul.g, azul.b, 0.18) : "#1a212d"
                    Desenho { anchors.centerIn: parent; qual: ap.p.desenho; cor: ap.p.padrao ? azul : textoFraco } }
                Column { x: 60; width: parent.width - 110; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                    T { width: parent.width; elide: Text.ElideRight; text: ap.p.nome; color: ap.p.padrao ? texto : textoMedio; font { pixelSize: 14; weight: Font.Medium } }
                    T { width: parent.width; elide: Text.ElideRight; text: ap.p.diz; color: textoFraco; font.pixelSize: 12 } }
                Desenho { visible: ap.p.padrao; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } qual: "certo"; cor: azul; lado: 18; grosso: 2.4 }
                MouseArea { id: areaAp; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: aps.escolhido(ap.p.id) }
            }
        }
    }

    // ---- 1. Som e microfone ----
    component Lado: Rectangle {
        id: lado
        property string titulo
        property string subtitulo
        property var lista: []
        property var atual: null
        property bool microfone: false
        property real maximo: 100
        default property alias resto: cauda.data
        radius: 16; color: superficie; border.color: traco
        T { x: 22; y: 17; text: lado.titulo; font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; width: parent.width - 44; elide: Text.ElideRight; text: lado.subtitulo; color: textoFraco; font.pixelSize: 12 }
        T { visible: !lado.lista.length; anchors.centerIn: parent; text: lado.microfone ? "Nenhum microfone ligado no PC" : "Nenhuma caixa ou fone ligado no PC"; color: textoFraco }
        Flickable {                      // com muitos aparelhos, rola
            anchors { fill: parent; topMargin: 66; bottomMargin: 6 }
            clip: true; boundsBehavior: Flickable.StopAtBounds; contentHeight: lado.atual !== null ? cauda.y + cauda.height + 14 : escolhas.height + 8
            C.ScrollBar.vertical: Rolagem {}
            Item {
                width: parent.width; height: parent.height
                Aparelhos { id: escolhas; x: 18; y: 4; width: parent.width - 36; lista: lado.lista; onEscolhido: (i) => som.escolher(i) }
                Item {
                    id: vol
                    visible: lado.atual !== null
                    x: 22; y: escolhas.y + escolhas.height + 22; width: parent.width - 44; height: 62
                    readonly property bool mudo: lado.atual ? lado.atual.mudo : false
                    Rotulo { text: "VOLUME" }
                    T { anchors.right: parent.right; y: -8; text: vol.mudo ? "Mudo" : lado.atual ? Math.round(lado.atual.volume) + "%" : ""; color: vol.mudo ? vermelho : lado.atual && lado.atual.volume > 100 ? amarelo : texto; font { pixelSize: 24; weight: Font.DemiBold } }
                    BotaoDesenho { y: 26; qual: lado.microfone ? (vol.mudo ? "microfoneMudo" : "microfone") : (vol.mudo ? "mudo" : "som"); cor: vol.mudo ? vermelho : textoMedio; onClicado: som.mudo(lado.atual.id, !vol.mudo) }
                    Deslizador { x: 52; y: 32; width: parent.width - 52; maximo: lado.maximo; valor: lado.atual ? lado.atual.volume : 0; apagado: vol.mudo; cor: lado.atual && lado.atual.volume > 100 ? amarelo : azul; onMudou: (v) => som.volume(lado.atual.id, v) }
                }
                Item { id: cauda; visible: lado.atual !== null; x: 22; y: vol.y + vol.height + 22; width: parent.width - 44; height: childrenRect.height }
            }
        }
    }

    component AbaGeral: Item {
        id: ag
        Lado {
            id: esq; width: (parent.width - 16) / 2; height: parent.height
            titulo: "Onde sai o som"; subtitulo: "Clica pra trocar. Vale pra tudo que está tocando"
            lista: som.saidas; atual: janela.saida; maximo: som.amplifica ? 150 : 100
            Rotulo { text: "EQUILÍBRIO" }
            T { y: 24; text: "Esquerda"; color: textoFraco; font.pixelSize: 12 }
            Deslizador { x: 66; y: 20; width: parent.width - 120; centro: true; valor: janela.saida ? janela.saida.equilibrio : 50; onMudou: (v) => som.equilibrio(janela.saida.id, Math.abs(v - 50) < 4 ? 50 : v) }
            T { anchors.right: parent.right; y: 24; text: "Direita"; color: textoFraco; font.pixelSize: 12 }
            Rectangle { y: 62; width: parent.width; height: 1; color: traco }
            T { y: 79; text: "Testar as caixas"; font { pixelSize: 14; weight: Font.Medium } }
            Row { anchors.right: parent.right; y: 73; spacing: 8
                Botao { rotulo: "Esquerda"; cheio: som.testando === "esquerda"; cor: cheio ? azul : textoMedio; onClicado: som.testar("esquerda") }
                Botao { rotulo: "Direita"; cheio: som.testando === "direita"; cor: cheio ? azul : textoMedio; onClicado: som.testar("direita") } }
            Rectangle { y: 120; width: parent.width; height: 1; color: traco }
            Column { y: 131; width: parent.width - 60; spacing: 2
                T { text: "Passar de 100%"; font { pixelSize: 14; weight: Font.Medium } }
                T { width: parent.width; elide: Text.ElideRight; text: "Deixa mais alto que o normal, mas pode chiar"; color: textoFraco; font.pixelSize: 12 } }
            Chave { anchors.right: parent.right; y: 139; ligada: som.amplifica
                MouseArea { anchors { fill: parent; margins: -8 } cursorShape: Qt.PointingHandCursor; onClicked: som.porAmplifica(!som.amplifica) } }
        }
        Lado {
            anchors { left: esq.right; leftMargin: 16; right: parent.right }
            height: parent.height
            titulo: "Microfone"; subtitulo: "O que os programas e a NOVA usam pra te ouvir"
            lista: som.entradas; atual: janela.entrada; microfone: true
            Rotulo { text: "TUA VOZ AGORA" }
            T { anchors.right: parent.right; y: -2; font.pixelSize: 12
                text: janela.entrada && janela.entrada.mudo ? "Microfone mudo" : !janela.entrada ? "" : som.nivel > 0.95 ? "Alto demais, abaixa o volume" : som.falando ? "Está te ouvindo" : "Fala alguma coisa"
                color: janela.entrada && janela.entrada.mudo ? vermelho : som.nivel > 0.95 ? amarelo : som.falando ? verde : textoFraco }
            Row {
                id: medidor; y: 24; spacing: 3
                readonly property int quantos: 40
                Repeater { model: medidor.quantos
                    Rectangle { width: (medidor.parent.width - 3 * (medidor.quantos - 1)) / medidor.quantos; height: 16; radius: 2
                        color: index / medidor.quantos < som.nivel ? (index > medidor.quantos * 0.92 ? vermelho : index > medidor.quantos * 0.78 ? amarelo : verde) : trilho } }
            }
            Rectangle { y: 62; width: parent.width; height: 1; color: traco }
            Column { y: 73; width: parent.width - 140; spacing: 2
                T { text: "Ouvir como tu fica"; font { pixelSize: 14; weight: Font.Medium } }
                T { width: parent.width; elide: Text.ElideRight; text: "Grava 5 segundos e toca. Não fica guardado"; color: textoFraco; font.pixelSize: 12 } }
            Botao { anchors.right: parent.right; y: 77; cor: som.gravacao === "gravando" ? vermelho : azul; cheio: true
                rotulo: som.gravacao === "gravando" ? "Gravando…" : som.gravacao === "tocando" ? "Tocando…" : "Gravar"; onClicado: som.gravar() }
        }
    }

    // ---- 2. Programas ----
    component LinhaPrograma: Item {
        id: lp
        property var p: ({})
        property bool microfone: false
        height: 64
        Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8; topMargin: 1; bottomMargin: 1 } radius: 10; color: sobreLp.hovered ? "#18202c" : "transparent" }
        HoverHandler { id: sobreLp }
        Icone { x: 22; anchors.verticalCenter: parent.verticalCenter; nome: lp.p.icone; letra: lp.p.nome }
        Column { x: 66; width: Math.max(130, lp.width * 0.18); anchors.verticalCenter: parent.verticalCenter; spacing: 2
            T { width: parent.width; elide: Text.ElideRight; text: lp.p.nome; font { pixelSize: 14; weight: Font.Medium } }
            T { width: parent.width; elide: Text.ElideRight; font.pixelSize: 12; text: lp.p.mudo ? "Mudo" : lp.microfone ? "Te ouvindo agora" : lp.p.pausado ? "Pausado" : "Tocando agora"; color: lp.p.mudo ? vermelho : lp.p.pausado ? textoFraco : verde } }
        BotaoDesenho { id: bm; x: 66 + Math.max(130, lp.width * 0.18) + 18; anchors.verticalCenter: parent.verticalCenter; cor: lp.p.mudo ? vermelho : textoMedio
            qual: lp.microfone ? (lp.p.mudo ? "microfoneMudo" : "microfone") : (lp.p.mudo ? "mudo" : "som"); onClicado: som.mudo(lp.p.id, !lp.p.mudo) }
        Deslizador { anchors { left: bm.right; leftMargin: 16; right: pct.left; rightMargin: 6; verticalCenter: parent.verticalCenter } valor: lp.p.volume; apagado: lp.p.mudo; onMudou: (v) => som.volume(lp.p.id, v) }
        T { id: pct; width: 46; horizontalAlignment: Text.AlignRight; anchors { right: onde.left; rightMargin: 20; verticalCenter: parent.verticalCenter } text: Math.round(lp.p.volume) + "%"; font { pixelSize: 14; weight: Font.Medium } }
        Rectangle {
            id: onde
            anchors { right: parent.right; rightMargin: 22; verticalCenter: parent.verticalCenter }
            width: Math.max(176, lp.width * 0.19); height: 34; radius: 10; color: areaOnde.containsMouse ? "#283244" : "#1a212d"
            Desenho { x: 11; anchors.verticalCenter: parent.verticalCenter; qual: lp.p.ondeDesenho; lado: 16; cor: textoFraco }
            T { x: 35; width: parent.width - 60; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: lp.p.onde; color: textoMedio; font.pixelSize: 12 }
            Desenho { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } qual: "baixo"; lado: 14; cor: textoFraco }
            MouseArea { id: areaOnde; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: menu.abrir(onde, lp.p, lp.microfone) }
        }
    }
    component AbaProgramas: Rectangle {
        radius: 16; color: superficie; border.color: traco
        T { x: 22; y: 17; text: "Volume de cada programa"; font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; text: "Só mexe naquele programa. O volume geral fica igual"; color: textoFraco; font.pixelSize: 12 }
        Rectangle { x: 1; y: 70; width: parent.width - 2; height: 1; color: traco }
        Flickable {
            anchors { fill: parent; topMargin: 71; bottomMargin: 8 }
            clip: true; contentHeight: colProg.height; boundsBehavior: Flickable.StopAtBounds
            C.ScrollBar.vertical: Rolagem {}
            Column {
                id: colProg; width: parent.width
                Item { width: 1; height: 38; Rotulo { x: 22; y: 15; text: "SAINDO SOM  ·  " + som.tocando.length } }
                T { visible: !som.tocando.length; leftPadding: 22; bottomPadding: 14; text: "Nenhum programa com som agora"; color: textoFraco; font.pixelSize: 12 }
                Repeater { model: som.tocando.length; LinhaPrograma { width: colProg.width; p: som.tocando[index] || ({}) } }
                Item { width: 1; height: 44; Rotulo { x: 22; y: 21; text: "USANDO O MICROFONE  ·  " + som.ouvindo.length } }
                T { visible: !som.ouvindo.length; leftPadding: 22; bottomPadding: 14; text: "Ninguém está te ouvindo agora"; color: textoFraco; font.pixelSize: 12 }
                Repeater { model: som.ouvindo.length; LinhaPrograma { width: colProg.width; microfone: true; p: som.ouvindo[index] || ({}) } }
            }
        }
    }

    // ---- 3. Avisos ----
    component AbaAvisos: Rectangle {
        id: aa
        readonly property int ligados: som.avisos.filter(function(a) { return a.ligado }).length
        radius: 16; color: superficie; border.color: traco
        T { x: 22; y: 17; text: aa.ligados + (aa.ligados === 1 ? " aviso ligado" : " avisos ligados"); font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; text: "Os sonzinhos que o Mint faz. Clica no ▶ pra ouvir"; color: textoFraco; font.pixelSize: 12 }
        Row { anchors { right: parent.right; rightMargin: 18 } y: 20; spacing: 12
            Desenho { anchors.verticalCenter: parent.verticalCenter; qual: "som"; cor: textoFraco; lado: 18 }
            Deslizador { anchors.verticalCenter: parent.verticalCenter; width: 150; valor: som.volumeAvisos; onMudou: (v) => som.porVolumeAvisos(v) }
            T { anchors.verticalCenter: parent.verticalCenter; width: 38; text: Math.round(som.volumeAvisos) + "%"; font { pixelSize: 13; weight: Font.Medium } }
            Botao { anchors.verticalCenter: parent.verticalCenter; rotulo: aa.ligados ? "Desligar todos" : "Ligar todos"; onClicado: som.todosAvisos(aa.ligados === 0) } }
        Rectangle { x: 1; y: 70; width: parent.width - 2; height: 1; color: traco }
        GridView {
            id: gr
            anchors { fill: parent; leftMargin: 10; rightMargin: 4; topMargin: 80; bottomMargin: 8 }
            clip: true; boundsBehavior: Flickable.StopAtBounds; model: som.avisos.length
            cellWidth: Math.floor((width - 14) / (width > 1300 ? 3 : 2)); cellHeight: 66
            C.ScrollBar.vertical: Rolagem {}
            delegate: Item {
                id: ca
                readonly property var p: som.avisos[index] || ({ id: "", nome: "", ligado: false })
                width: gr.cellWidth; height: 66
                Rectangle {
                    anchors { fill: parent; margins: 4 }
                    radius: 12; color: "#10151d"; border.color: areaCa.containsMouse ? "#34425a" : traco
                    MouseArea { id: areaCa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: som.ligarAviso(ca.p.id, !ca.p.ligado) }
                    BotaoDesenho { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 34; height: 34; qual: "tocar"; cheio: true; cor: ca.p.ligado ? azul : textoFraco; onClicado: som.ouvirAviso(ca.p.id) }
                    T { x: 60; width: parent.width - 130; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ca.p.nome; color: ca.p.ligado ? texto : textoFraco; font { pixelSize: 14; weight: Font.Medium } }
                    Chave { anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } ligada: ca.p.ligado }
                }
            }
        }
    }

    // ---- tela ----
    Rectangle { x: 26; y: 22; width: 34; height: 34; radius: 11; color: Qt.rgba(azul.r, azul.g, azul.b, 0.16); Desenho { anchors.centerIn: parent; qual: "som"; cor: azul; lado: 20 } }
    T { x: 72; y: 20; text: "Som"; font { pixelSize: 20; weight: Font.DemiBold } }
    T { x: 72; y: 46; width: abas.x - 82; elide: Text.ElideRight; font.pixelSize: 12; color: textoFraco
        text: [janela.saida ? "Saindo em: " + janela.saida.nome : "Nenhuma saída de som", "O volume de cada um", "Os sons do próprio Linux"][janela.aba] }

    Rectangle {
        id: abas
        anchors { right: parent.right; rightMargin: 24; top: parent.top; topMargin: 20 }
        width: filaAbas.width + 8; height: 40; radius: 12; color: superficie; border.color: traco
        Rectangle {
            readonly property Item alvo: filaAbas.children[janela.aba] || null
            x: 4 + (alvo ? alvo.x : 0); y: 4; width: alvo ? alvo.width : 0; height: 32; radius: 9
            color: Qt.rgba(azul.r, azul.g, azul.b, 0.16)
            Behavior on x { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
            Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        }
        Row {
            id: filaAbas; x: 4; y: 4
            Repeater {
                model: ["Som e microfone", "Programas", "Avisos"]
                Item {
                    width: nomeAba.implicitWidth + 32; height: 32
                    T { id: nomeAba; anchors.centerIn: parent; text: modelData; color: janela.aba === index ? azul : areaAba.containsMouse ? texto : textoFraco; font.weight: Font.Medium }
                    MouseArea { id: areaAba; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: som.aba = index }
                }
            }
        }
    }

    Item {
        anchors { fill: parent; leftMargin: 24; rightMargin: 24; topMargin: 80; bottomMargin: 24 }
        AbaGeral { width: parent.width; height: Math.min(parent.height, 580); visible: janela.aba === 0 }
        AbaProgramas { anchors.fill: parent; visible: janela.aba === 1 }
        AbaAvisos { anchors.fill: parent; visible: janela.aba === 2 }
    }

    // Escolher onde sai o som de UM programa.
    MouseArea {
        id: menu
        objectName: "menu"
        property var p: ({})
        property bool microfone: false
        property real px: 0
        property real py: 0
        property real larg: 200
        readonly property var opcoes: [{ id: "", nome: "Seguir o geral", desenho: "certo" }].concat(microfone ? som.entradas : som.saidas)
        function abrir(item, prog, mic) { var c = item.mapToItem(null, 0, item.height + 6); p = prog; microfone = mic; px = c.x; py = c.y; larg = item.width; visible = true }
        anchors.fill: parent; visible: false; onClicked: visible = false
        Rectangle {
            width: menu.larg + 30; x: menu.px - 30; y: Math.min(menu.py, janela.height - height - 12); height: colMenu.height + 12; radius: 12; color: "#1a212d"; border.color: "#34425a"
            Column { id: colMenu; x: 6; y: 6; width: parent.width - 12
                Repeater { model: menu.opcoes
                    Rectangle { width: colMenu.width; height: 36; radius: 8; color: areaOp.containsMouse ? "#283244" : "transparent"
                        readonly property bool este: (menu.p.alvo || "") === modelData.id
                        Desenho { x: 10; anchors.verticalCenter: parent.verticalCenter; qual: modelData.desenho; lado: 16; cor: parent.este ? azul : textoFraco }
                        T { x: 36; width: parent.width - 44; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.nome; color: parent.este ? azul : texto; font.pixelSize: 13 }
                        MouseArea { id: areaOp; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { som.mandarPrograma(menu.p.id, modelData.id); menu.visible = false } } } } }
        }
    }
}
