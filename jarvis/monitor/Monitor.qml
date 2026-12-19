import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic as C

// O Monitor do Sistema. Aprovado em 08/11/2026 (Desempenho) e 19/12/2026 (as abas).
// A cor diz o estado de longe: azul tranquilo, amarelo puxado, vermelho no limite.
Window {
    id: janela
    width: 1000; height: 680
    minimumWidth: 940; minimumHeight: 650
    visible: true
    color: "#0a0c10"
    title: "Monitor do Sistema"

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
    readonly property color corCache: "#7387a8"
    readonly property var tons: ["#4da3ff", "#8b7bff", "#3fc9b0", "#7387a8", "#c58af9", "#5a6b88"]

    readonly property var d: monitor ? monitor.dados : ({})
    readonly property bool pronto: d.cpu !== undefined
    readonly property var gpu: d.gpu || null
    readonly property var cpu: d.cpu || ({ nome: "", nucleos: 0, uso: 0, temp: null })
    readonly property var ram: d.ram || ({ total: 1, usada: 0, cache: 0, livre: 0 })
    readonly property var discos: d.discos || []
    readonly property var internet: d.internet || ({ baixando: 0, enviando: 0 })
    readonly property var historia: d.historia || ({ cpu: [], gpu: [], baixando: [], enviando: [] })
    readonly property var programas: monitor ? monitor.programas : ({ abertos: [], fundo: [], sistema: [] })
    readonly property var espaco: monitor ? monitor.espaco : ({ limpar: [], estados: {}, medindo: [] })
    readonly property var inicio: monitor ? monitor.inicio : ({ meus: [], pecas: 0, instalados: [], erro: "" })
    readonly property int aba: monitor ? monitor.aba : 0
    property string discoAberto: "ssd"      // o que a aba Armazenamento mostra

    // ---- contas ----
    function corPara(v, chave) {
        if (v === null || v === undefined) return azul
        var l = limites[chave]
        return v >= l[1] ? vermelho : v >= l[0] ? amarelo : azul
    }
    function pior(a, b) { return (a === vermelho || b === vermelho) ? vermelho : (a === amarelo || b === amarelo) ? amarelo : azul }
    function palavra(c) { return c === vermelho ? "No limite" : c === amarelo ? "Puxado" : "Tranquilo" }
    function virgula(x, casas) { return Number(x).toFixed(casas).replace(".", ",") }
    function tamanho(gb) { return gb < 1 ? Math.round(gb * 1024) + " MB" : virgula(gb, 1) + " GB" }
    function velocidade(b) { return b < 1024 * 1024 ? Math.round(b / 1024) + " KB/s" : virgula(b / 1048576, b < 10485760 ? 1 : 0) + " MB/s" }
    function haQuanto(t) {
        var m = Math.round((Date.now() / 1000 - t) / 60)
        return m < 2 ? "agora" : m < 60 ? "há " + m + " min" : m < 2880 ? "há " + Math.round(m / 60) + " h" : "há " + Math.round(m / 1440) + " dias"
    }
    function campeao(chave) {        // quem mais gasta, para os cartões do Desempenho
        var melhor = null, todos = programas.abertos.concat(programas.fundo)
        for (var i = 0; i < todos.length; i++) if (!melhor || todos[i][chave] > melhor[chave]) melhor = todos[i]
        return melhor
    }
    function resumoGeral() {
        if (!pronto) return "Lendo o PC…"
        var r = []
        if (gpu && gpu.temp >= limites.temp_gpu[1]) r.push("placa de vídeo quente")
        if (cpu.temp !== null && cpu.temp >= limites.temp_cpu[1]) r.push("processador quente")
        if (100 * ram.usada / ram.total >= limites.ram[1]) r.push("memória acabando")
        for (var i = 0; i < discos.length; i++) if (discos[i].pct >= limites.disco[1]) r.push(discos[i].titulo + " quase cheio")
        return r.length ? "Atenção: " + r.join(", ") : "Tudo tranquilo"
    }

    // ---- peças ----
    component T: Text { color: texto; font.family: familia; font.pixelSize: 13 }

    component Anel: Item {
        id: anel
        property real valor: 0
        property color cor: azul
        Behavior on valor { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
        Behavior on cor { ColorAnimation { duration: 400 } }
        onWidthChanged: tela.requestPaint()
        onValorChanged: tela.requestPaint()
        onCorChanged: tela.requestPaint()
        width: 138; height: 138
        Canvas {
            id: tela
            anchors.fill: parent
            onPaint: {
                var c = getContext("2d"); c.reset()
                var r = width / 2 - 8, cx = width / 2, cy = height / 2
                var ini = Math.PI * 0.75, fim = Math.PI * 2.25
                c.lineCap = "round"; c.lineWidth = 11
                c.strokeStyle = trilho; c.beginPath(); c.arc(cx, cy, r, ini, fim); c.stroke()
                if (anel.valor > 0.5) {
                    c.strokeStyle = anel.cor
                    c.beginPath(); c.arc(cx, cy, r, ini, ini + (fim - ini) * Math.min(100, anel.valor) / 100); c.stroke()
                }
            }
        }
        Row {
            anchors.centerIn: parent
            T { id: numAnel; text: Math.round(anel.valor); font { pixelSize: Math.round(anel.width * 0.29); weight: Font.DemiBold } }
            T { text: "%"; color: textoFraco; font.pixelSize: 18; anchors.baseline: numAnel.baseline }
        }
        T { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: parent.height * 0.07 } text: "em uso"; color: textoFraco; font.pixelSize: 12 }
    }

    component Barra: Rectangle {
        property real fracao: 0
        property color corBarra: azul
        Behavior on fracao { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
        height: 10; radius: height / 2; color: trilho
        Rectangle {
            width: Math.max(parent.height, parent.width * Math.min(1, parent.fracao)); height: parent.height; radius: parent.radius
            color: parent.corBarra; visible: parent.fracao > 0.001
            Behavior on color { ColorAnimation { duration: 400 } }
        }
    }

    // O último minuto. `teto` 0 = acompanha o maior valor (internet).
    component Grafico: Canvas {
        id: graf
        property var pontos: []
        property var pontos2: []
        property color cor: azul
        property color cor2: verde
        property real teto: 100
        property real piso: 1
        onPontosChanged: requestPaint()
        onCorChanged: requestPaint()
        onWidthChanged: requestPaint()
        onPaint: {
            var c = getContext("2d"); c.reset()
            c.strokeStyle = trilho; c.lineWidth = 1
            c.beginPath(); c.moveTo(0, height - 0.5); c.lineTo(width, height - 0.5); c.stroke()
            var maior = teto
            if (!teto) maior = Math.max(piso, Math.max.apply(null, [0].concat(pontos)), Math.max.apply(null, [0].concat(pontos2)))
            var linha = function(p, cor, cheio) {
                if (!p || p.length < 2) return
                var passo = width / 59, x0 = width - (p.length - 1) * passo
                var y = function(v) { return height - 2 - (height - 5) * Math.min(1, v / maior) }
                c.beginPath(); c.moveTo(x0, y(p[0]))
                for (var i = 1; i < p.length; i++) c.lineTo(x0 + i * passo, y(p[i]))
                c.strokeStyle = cor; c.lineWidth = 2; c.lineJoin = "round"; c.stroke()
                if (cheio) {
                    c.lineTo(width, height); c.lineTo(x0, height); c.closePath()
                    var g = c.createLinearGradient(0, 0, 0, height)
                    g.addColorStop(0, Qt.rgba(cor.r, cor.g, cor.b, 0.28)); g.addColorStop(1, Qt.rgba(cor.r, cor.g, cor.b, 0.02))
                    c.fillStyle = g; c.fill()
                }
            }
            linha(pontos, cor, true); linha(pontos2, cor2, false)
        }
    }

    component Selo: Rectangle {
        id: selo
        property color cor: azul
        Behavior on cor { ColorAnimation { duration: 400 } }
        height: 24; radius: 12
        width: rotulo.implicitWidth + 30
        color: Qt.rgba(cor.r, cor.g, cor.b, 0.13)
        Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 6; height: 6; radius: 3; color: selo.cor }
        T { id: rotulo; x: 20; anchors.verticalCenter: parent.verticalCenter; text: palavra(selo.cor); color: selo.cor; font { pixelSize: 12; weight: Font.Medium } }
    }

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

    component Cartao: Rectangle {
        id: cartao
        property string titulo
        property string subtitulo
        property color cor: azul
        property bool comSelo: true
        property bool clicavel: false
        signal clicado()
        radius: 16; color: superficie; border.color: clicavel && areaCartao.containsMouse ? "#34425a" : traco
        MouseArea { id: areaCartao; anchors.fill: parent; enabled: cartao.clicavel; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: cartao.clicado() }
        T { x: 22; y: 17; text: cartao.titulo; font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; width: cartao.width - 44; elide: Text.ElideRight; text: cartao.subtitulo; color: textoFraco; font.pixelSize: 12 }
        Selo { visible: cartao.comSelo; cor: cartao.cor; anchors { right: parent.right; top: parent.top; rightMargin: 16; topMargin: 14 } }
    }

    component Rotulo: T { color: textoFraco; font { pixelSize: 11; letterSpacing: 1.1; weight: Font.Medium } }

    // ---- 1. Desempenho ----
    component Peca: Cartao {
        id: peca
        property real uso: 0
        property var temp: null
        property string chaveTemp: "temp_cpu"
        property var pontos: []
        property string rotulo2
        property string valor2
        property real fracao2: 0
        property string icone2
        readonly property color corUso: janela.corPara(uso, "uso")
        readonly property color corTemp: janela.corPara(temp, chaveTemp)
        // Em tela cheia o anel cresce, e a coluna do lado fica no meio dele.
        readonly property real lado: Math.max(138, Math.min(210, height * 0.33))
        readonly property real dy: (lado - 138) / 2
        readonly property real xDir: lado + 54
        readonly property real largDir: width - xDir - 24
        cor: pior(corUso, corTemp)
        Anel { x: 26; y: 70; width: peca.lado; height: peca.lado; valor: peca.uso; cor: peca.corUso }
        Rotulo { x: peca.xDir; y: 76 + peca.dy; text: "TEMPERATURA" }
        T { x: peca.xDir; y: 92 + peca.dy; text: peca.temp === null ? "—" : Math.round(peca.temp) + " °C"; color: peca.corTemp; font { pixelSize: 24; weight: Font.DemiBold } }
        Barra { x: peca.xDir; y: 126 + peca.dy; width: peca.largDir; height: 6; fracao: peca.temp === null ? 0 : peca.temp / 100; corBarra: peca.corTemp }
        Rotulo { x: peca.xDir; y: 148 + peca.dy; text: peca.rotulo2 }
        Icone { id: ic2; x: peca.xDir; y: 168 + peca.dy; lado: 20; visible: peca.icone2 !== ""; nome: peca.icone2; letra: peca.valor2 }
        T { x: peca.xDir + (ic2.visible ? 28 : 0); y: 168 + peca.dy; width: peca.largDir - (ic2.visible ? 28 : 0); elide: Text.ElideRight; text: peca.valor2; color: textoMedio; font { pixelSize: 14; weight: Font.Medium } }
        Barra { x: peca.xDir; y: 196 + peca.dy; width: peca.largDir; height: 6; fracao: peca.fracao2; corBarra: corPara(100 * peca.fracao2, "uso") }
        Grafico { x: 22; y: 84 + peca.lado; width: peca.width - 44; height: Math.max(20, peca.height - y - 34); pontos: peca.pontos; cor: peca.corUso }
        T { anchors { right: parent.right; rightMargin: 22; bottom: parent.bottom; bottomMargin: 11 } text: "último minuto"; color: textoFraco; font.pixelSize: 11 }
    }

    component Disco: Cartao {
        id: disco
        property var info
        readonly property real pct: info.pct
        titulo: info.titulo
        subtitulo: info.tamanho + " GB · " + (info.papel || info.modelo)
        cor: janela.corPara(pct, "disco")
        clicavel: true
        Row {
            x: 22; y: 72
            T { id: numDisco; text: Math.round(disco.info.livre); font { pixelSize: 36; weight: Font.DemiBold } }
            T { text: " GB livres"; color: textoFraco; font.pixelSize: 14; anchors.baseline: numDisco.baseline }
        }
        Barra { x: 22; y: 126; width: disco.width - 44; fracao: disco.pct / 100; corBarra: disco.cor }
        T { x: 22; y: 146; text: Math.round(disco.pct) + "% cheio de " + Math.round(disco.info.total) + " GB"; color: textoMedio }
        T { x: 22; y: 172; text: "Lendo  " + velocidade(disco.info.lendo); color: textoFraco; font.pixelSize: 12 }
        T { x: 22; y: 190; text: "Gravando  " + velocidade(disco.info.gravando); color: textoFraco; font.pixelSize: 12 }
    }

    component AbaDesempenho: Item {
        id: ad
        readonly property int vao: 16
        readonly property var gastaCpu: campeao("cpu")
        readonly property var gastaRam: campeao("mem")
        opacity: pronto ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 280 } }
        Row {
            id: cima
            width: parent.width; height: ad.height - ad.vao - Math.max(232, Math.min(270, (ad.height - ad.vao) * 0.42))
            spacing: ad.vao
            Peca {
                visible: gpu !== null
                width: (cima.width - ad.vao) / 2; height: cima.height
                titulo: "Placa de vídeo"; subtitulo: gpu ? gpu.nome : ""
                uso: gpu ? gpu.uso : 0; temp: gpu ? gpu.temp : null; chaveTemp: "temp_gpu"; pontos: historia.gpu
                rotulo2: "MEMÓRIA DE VÍDEO"
                valor2: gpu ? virgula(gpu.memoria_usada, 1) + " de " + virgula(gpu.memoria_total, 0) + " GB" : ""
                fracao2: gpu ? gpu.memoria_usada / gpu.memoria_total : 0
            }
            Peca {
                width: gpu !== null ? (cima.width - ad.vao) / 2 : cima.width; height: cima.height
                titulo: "Processador"; subtitulo: cpu.nome + " · " + cpu.nucleos + " núcleos"
                uso: cpu.uso; temp: cpu.temp; chaveTemp: "temp_cpu"; pontos: historia.cpu
                rotulo2: "QUEM MAIS USA AGORA"
                valor2: ad.gastaCpu ? ad.gastaCpu.nome + " · " + Math.round(ad.gastaCpu.cpu) + "%" : "—"
                icone2: ad.gastaCpu ? ad.gastaCpu.icone : ""
                fracao2: ad.gastaCpu ? ad.gastaCpu.cpu / 100 : 0
                clicavel: true; onClicado: { abaProgramas.ordem = 1; monitor.aba = 1 }
            }
        }
        Row {
            id: baixo
            y: cima.height + ad.vao
            width: parent.width; height: parent.height - y
            spacing: ad.vao
            readonly property int pequenos: discos.length + 1
            readonly property real larguraRam: Math.max(300, width * 0.31)
            readonly property real larguraPequeno: (width - larguraRam - spacing * pequenos) / pequenos
            Cartao {
                id: cRam
                width: baixo.larguraRam; height: baixo.height
                readonly property real pct: 100 * ram.usada / ram.total
                titulo: "Memória RAM"
                subtitulo: ad.gastaRam ? "Quem mais usa: " + ad.gastaRam.nome + " · " + tamanho(ad.gastaRam.mem) : ""
                cor: janela.corPara(pct, "ram")
                clicavel: true; onClicado: { abaProgramas.ordem = 0; monitor.aba = 1 }
                Row {
                    x: 22; y: 72
                    T { id: numRam; text: virgula(ram.usada, 1); font { pixelSize: 36; weight: Font.DemiBold } }
                    T { text: " de " + virgula(ram.total, 1) + " GB em uso"; color: textoFraco; font.pixelSize: 14; anchors.baseline: numRam.baseline }
                }
                // Uma barra em três partes: em uso | em cache | livre.
                Item {
                    id: trilhoRam
                    x: 22; y: 126; width: cRam.width - 44; height: 10
                    property real fUso: ram.usada / ram.total
                    property real fCache: ram.cache / ram.total
                    Behavior on fUso { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
                    Behavior on fCache { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
                    Rectangle { anchors.fill: parent; radius: 5; color: trilho }
                    Rectangle { id: bUso; width: parent.width * trilhoRam.fUso; height: 10; radius: 5; color: cRam.cor; Behavior on color { ColorAnimation { duration: 400 } } }
                    Rectangle { x: bUso.width + 2; width: Math.max(0, parent.width * trilhoRam.fCache - 2); height: 10; radius: 5; color: corCache; opacity: 0.55 }
                }
                Column {
                    x: 22; y: 148; spacing: 5
                    Repeater {
                        model: 3
                        Row {
                            id: legenda
                            readonly property var info: [{ c: cRam.cor, t: "Em uso", v: ram.usada }, { c: corCache, t: "Cache (solta se precisar)", v: ram.cache }, { c: "#3a4458", t: "Livre", v: ram.livre }][index]
                            spacing: 8
                            Rectangle { width: 8; height: 8; radius: 4; color: legenda.info.c; anchors.verticalCenter: parent.verticalCenter }
                            T { width: cRam.width - 44 - 24 - 60; elide: Text.ElideRight; text: legenda.info.t; color: textoMedio; font.pixelSize: 12 }
                            T { width: 60; horizontalAlignment: Text.AlignRight; text: virgula(legenda.info.v, 1) + " GB"; font { pixelSize: 12; weight: Font.Medium } }
                        }
                    }
                }
            }
            Repeater {
                // Pelo número de discos, não pela lista: a lista nova a cada segundo recriaria os cartões.
                model: discos.length
                Disco {
                    width: baixo.larguraPequeno; height: baixo.height; info: discos[index]
                    onClicado: { janela.discoAberto = info.ponto === "/" ? "ssd" : "hd"; monitor.aba = 2 }
                }
            }
            Cartao {
                width: baixo.larguraPequeno; height: baixo.height
                titulo: "Internet"; subtitulo: "Agora"; comSelo: false
                Row { x: 22; y: 74; spacing: 8
                    Rectangle { width: 8; height: 8; radius: 4; color: azul; anchors.verticalCenter: parent.verticalCenter }
                    Column { T { text: "Baixando"; color: textoFraco; font.pixelSize: 11 } T { text: velocidade(internet.baixando); font { pixelSize: 16; weight: Font.DemiBold } } } }
                Row { x: 22; y: 114; spacing: 8
                    Rectangle { width: 8; height: 8; radius: 4; color: verde; anchors.verticalCenter: parent.verticalCenter }
                    Column { T { text: "Enviando"; color: textoFraco; font.pixelSize: 11 } T { text: velocidade(internet.enviando); font { pixelSize: 16; weight: Font.DemiBold } } } }
                Grafico { x: 22; y: 160; width: parent.width - 44; height: Math.max(16, parent.height - y - 18); teto: 0; piso: 102400; pontos: historia.baixando; pontos2: historia.enviando }
            }
        }
    }

    // ---- 2. Programas ----
    component AbaProgramas: Rectangle {
        id: ap
        radius: 16; color: superficie; border.color: traco
        property int ordem: 0                       // 0 memória, 1 processador
        // Com o mouse na lista a ordem congela: o botão não foge do clique. Guardado dentro de um
        // objeto para mudar sem avisar o QML (senão a conta de `linhas` chama ela mesma).
        readonly property var memoria: ({ posicao: {} })
        readonly property var linhas: montar(programas, ordem, mouseNaLista.hovered || lista.rolando)

        function montar(p, ordem, parada) {
            var k = ordem === 0 ? "mem" : "cpu", fixa = ap.memoria.posicao, r = [], nova = {}
            var grupo = function(itens, titulo, vazio) {
                var l = itens.slice()
                l.sort(function(a, b) {
                    var x = parada ? fixa[a.nome] : undefined, y = parada ? fixa[b.nome] : undefined
                    return x !== undefined && y !== undefined ? x - y : x !== undefined ? -1 : y !== undefined ? 1 : b[k] - a[k]
                })
                r.push({ titulo: titulo, quantos: l.length, vazio: l.length ? "" : vazio })
                for (var i = 0; i < l.length; i++) { nova[l[i].nome] = r.length; r.push(l[i]) }
            }
            grupo(p.abertos, "Abertos", "Nenhuma janela aberta")
            grupo(p.fundo, "Em segundo plano", "Nada rodando escondido")
            if (p.sistema.length) r.push(p.sistema[0])
            if (!parada) ap.memoria.posicao = nova
            return r
        }

        T { x: 22; y: 17; text: programas.abertos.length + (programas.abertos.length === 1 ? " aberto" : " abertos") + " e " + programas.fundo.length + " em segundo plano"; font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; text: "Memória: " + virgula(ram.usada, 1) + " de " + virgula(ram.total, 1) + " GB   ·   Processador: " + Math.round(cpu.uso) + "%"; color: textoFraco; font.pixelSize: 12 }
        Row {
            anchors { right: parent.right; rightMargin: 18; top: parent.top; topMargin: 18 }
            spacing: 10
            T { anchors.verticalCenter: parent.verticalCenter; text: "Mais pesado em"; color: textoFraco; font.pixelSize: 12 }
            Escolha { opcoes: ["Memória", "Processador"]; atual: ap.ordem; onEscolhida: (q) => ap.ordem = q }
        }
        Rectangle { x: 1; y: 70; width: parent.width - 2; height: 1; color: traco }
        Item {
            anchors { fill: parent; topMargin: 71; bottomMargin: 8 }
            // No pai da lista: continua valendo com o mouse em cima de um botão de dentro dela.
            HoverHandler { id: mouseNaLista }
            ListView {
                id: lista
                objectName: "listaProgramas"
                readonly property bool rolando: moving || rolagem.pressed
                anchors.fill: parent
                clip: true; model: ap.linhas.length; boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: Rolagem { id: rolagem }
                delegate: Item {
                    id: linha
                    readonly property var p: ap.linhas[index] || ({ titulo: "", quantos: 0, vazio: "" })
                    readonly property bool cabeca: p.titulo !== undefined
                    readonly property bool fixo: !cabeca && (p.sistema || p.servico)
                    readonly property real larg: Math.max(130, width * 0.15)
                    readonly property real largMem: Math.max(170, width * 0.22)
                    width: ListView.view.width; height: cabeca ? (p.vazio ? 62 : 38) : 56
                    T { visible: linha.cabeca; x: 22; y: 15; text: linha.cabeca ? linha.p.titulo.toUpperCase() + "  ·  " + linha.p.quantos : ""; color: textoFraco; font { pixelSize: 11; letterSpacing: 1.1; weight: Font.DemiBold } }
                    T { visible: linha.cabeca && linha.p.vazio !== ""; x: 22; y: 36; text: linha.cabeca ? linha.p.vazio : ""; color: textoFraco; font.pixelSize: 12 }
                    Loader {
                        anchors.fill: parent; active: !linha.cabeca
                        sourceComponent: Item {
                            readonly property var p: linha.p
                            readonly property bool travado: p.estado === "travado"
                            Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 16; topMargin: 1; bottomMargin: 1 } radius: 10
                                color: travado ? Qt.rgba(1, 0.42, 0.42, 0.07) : sobre.hovered ? "#18202c" : "transparent" }
                            HoverHandler { id: sobre }
                            Icone { x: 22; anchors.verticalCenter: parent.verticalCenter; nome: p.icone || ""; letra: p.nome || "" }
                            Column {
                                x: 66; anchors.verticalCenter: parent.verticalCenter; width: colCpu.x - 80; spacing: 2
                                T { width: parent.width; elide: Text.ElideRight; text: p.nome || ""; font { pixelSize: 14; weight: Font.Medium } }
                                T { width: parent.width; elide: Text.ElideRight; font.pixelSize: 12; color: travado ? vermelho : textoFraco
                                    text: travado ? (p.aberto ? "Não fechou. Veja se pede pra salvar" : "Não fechou sozinho") : p.sistema ? "O próprio sistema, não dá pra fechar" : p.servico ? "Serviço do sistema" : p.n === 1 ? "1 processo" : p.n + " processos juntos" }
                            }
                            Column {
                                id: colCpu; x: parent.width - 166 - linha.largMem - 36 - linha.larg; width: linha.larg; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                                T { text: virgula(p.cpu || 0, p.cpu >= 0.05 && p.cpu < 10 ? 1 : 0) + "% do processador"; color: ap.ordem === 1 ? texto : textoMedio; font.pixelSize: 12 }
                                Barra { width: parent.width; height: 5; fracao: (p.cpu || 0) / 100; corBarra: corPara(p.cpu, "uso") }
                            }
                            Column {
                                x: parent.width - 166 - linha.largMem; width: linha.largMem; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                                T { text: tamanho(p.mem || 0) + " de memória"; color: ap.ordem === 0 ? texto : textoMedio; font.pixelSize: 12 }
                                Barra { width: parent.width; height: 5; fracao: (p.mem || 0) / ram.total; corBarra: corPara(100 * (p.mem || 0) / ram.total, "uso") }
                            }
                            Botao {
                                visible: !linha.fixo; anchors { right: parent.right; rightMargin: 28; verticalCenter: parent.verticalCenter }
                                rotulo: travado ? "Forçar" : p.estado === "fechando" ? "Fechando…" : "Fechar"
                                cor: travado ? vermelho : textoMedio; cheio: travado; ativo: p.estado !== "fechando"
                                onClicado: travado ? monitor.forcar(p.nome) : monitor.fechar(p.nome)
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- 3. Armazenamento ----
    component AbaArmazenamento: Item {
        id: aa
        property int dentro: -1
        readonly property var disco: espaco[janela.discoAberto] || ({})
        readonly property var grupos: disco.grupos || []
        readonly property var itens: dentro >= 0 && grupos[dentro] ? grupos[dentro].partes : grupos
        readonly property bool medindo: espaco.medindo.indexOf(janela.discoAberto) >= 0
        readonly property var limpaveis: espaco.limpar.filter(function(i) { return i.gb > 0 && !i.aberto && !i.senha && espaco.estados[i.id] !== "limpando" })
        readonly property real total: espaco.limpar.reduce(function(s, i) { return s + i.gb }, 0)
        onGruposChanged: if (grupos && dentro >= grupos.length) dentro = -1
        Rectangle {
            id: esq; width: (parent.width - 16) * 0.5; height: parent.height; radius: 16; color: superficie; border.color: traco
            Escolha { x: 18; y: 18; opcoes: ["SSD", "HD"]; atual: janela.discoAberto === "ssd" ? 0 : 1; onEscolhida: (q) => { aa.dentro = -1; janela.discoAberto = q ? "hd" : "ssd" } }
            Selo { visible: aa.grupos.length > 0; cor: corPara(100 * aa.disco.usado / aa.disco.total, "disco"); anchors { right: parent.right; top: parent.top; margins: 22 } }
            T { visible: !aa.grupos.length; anchors.centerIn: parent; horizontalAlignment: Text.AlignHCenter; color: textoFraco; lineHeight: 1.3
                text: aa.medindo ? (janela.discoAberto === "hd" ? "Medindo o HD…\nNa primeira vez leva uns minutos" : "Medindo o SSD…") : "Não achei esse disco" }
            Item {
                anchors.fill: parent; visible: aa.grupos.length > 0
                Row { x: 22; y: 64
                    T { id: nLivre; text: virgula(aa.disco.livre || 0, 1); font { pixelSize: 38; weight: Font.DemiBold } }
                    T { text: " GB livres de " + Math.round(aa.disco.total || 0); color: textoFraco; font.pixelSize: 15; anchors.baseline: nLivre.baseline } }
                Rectangle {
                    id: pilha; x: 22; y: 124; width: parent.width - 44; height: 14; radius: 7; color: trilho; clip: true
                    Row { spacing: 2; Repeater { model: aa.grupos.length
                        Rectangle { width: Math.max(1, pilha.width * aa.grupos[index].gb / aa.disco.total - 2); height: 14; radius: 3; color: tons[index % tons.length]; opacity: aa.dentro < 0 || aa.dentro === index ? 1 : 0.25 } } }
                }
                Item {
                    x: 22; y: 150; width: parent.width - 44; height: 34; visible: aa.dentro >= 0
                    T { id: voltar; anchors.verticalCenter: parent.verticalCenter; text: "‹  Voltar"; color: azul; font.weight: Font.Medium
                        MouseArea { anchors { fill: parent; margins: -8 } cursorShape: Qt.PointingHandCursor; onClicked: aa.dentro = -1 } }
                    T { anchors { left: voltar.right; leftMargin: 20; right: parent.right; verticalCenter: parent.verticalCenter } horizontalAlignment: Text.AlignRight; elide: Text.ElideRight
                        text: aa.dentro >= 0 && aa.grupos[aa.dentro] ? aa.grupos[aa.dentro].nome + " · " + virgula(aa.grupos[aa.dentro].gb, 1) + " GB" : ""; font.weight: Font.DemiBold }
                }
                ListView {
                    x: 10; y: aa.dentro < 0 ? 154 : 188; width: parent.width - 16; height: parent.height - y - 44
                    clip: true; model: aa.itens.length; boundsBehavior: Flickable.StopAtBounds
                    C.ScrollBar.vertical: Rolagem {}
                    delegate: Rectangle {
                        id: lg
                        readonly property var g: aa.itens[index] || ({ nome: "", gb: 0 })
                        width: ListView.view.width - 14; height: aa.dentro < 0 ? 50 : 42; radius: 10; color: areaG.containsMouse && aa.dentro < 0 ? "#18202c" : "transparent"
                        Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 3; color: tons[(aa.dentro < 0 ? index : aa.dentro) % tons.length] }
                        T { x: 34; width: parent.width - 150; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: lg.g.nome; font.pixelSize: 14 }
                        T { anchors { right: parent.right; rightMargin: aa.dentro < 0 ? 32 : 10; verticalCenter: parent.verticalCenter } text: tamanho(lg.g.gb); color: textoMedio; font { pixelSize: 14; weight: Font.Medium } }
                        T { visible: aa.dentro < 0; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: "›"; color: textoFraco; font.pixelSize: 18 }
                        MouseArea { id: areaG; anchors.fill: parent; hoverEnabled: true; enabled: aa.dentro < 0; cursorShape: Qt.PointingHandCursor; onClicked: aa.dentro = index }
                    }
                }
                T { x: 22; anchors { bottom: parent.bottom; bottomMargin: 16 } color: textoFraco; font.pixelSize: 12; text: aa.medindo ? "Medindo de novo…" : "Medido " + haQuanto(aa.disco.quando || 0) }
                T { visible: !aa.medindo; anchors { right: parent.right; rightMargin: 22; bottom: parent.bottom; bottomMargin: 16 } color: azul; font { pixelSize: 12; weight: Font.Medium } text: "Medir de novo"
                    MouseArea { anchors { fill: parent; margins: -8 } cursorShape: Qt.PointingHandCursor; onClicked: monitor.medirDisco(janela.discoAberto) } }
            }
        }
        Rectangle {
            anchors { left: esq.right; leftMargin: 16; right: parent.right }
            height: parent.height; radius: 16; color: superficie; border.color: traco
            T { x: 22; y: 17; text: aa.total > 0 ? "Dá pra limpar " + tamanho(aa.total) + " do SSD" : "Nada pra limpar no SSD"; font { pixelSize: 16; weight: Font.DemiBold } }
            T { x: 22; y: 43; width: parent.width - 44; wrapMode: Text.WordWrap; lineHeight: 1.25; color: textoMedio; font.pixelSize: 12
                text: "Limpar só apaga o cache: cópias temporárias que o programa faz de novo quando precisa. Teus arquivos, senhas e jogos ficam." }
            Botao { visible: aa.limpaveis.length > 1; anchors { right: parent.right; rightMargin: 18; top: parent.top; topMargin: 11 } height: 28; rotulo: "Limpar tudo"; cor: azul; cheio: true
                onClicado: { var l = aa.limpaveis.map(function(i) { return i.id }); for (var i = 0; i < l.length; i++) monitor.limpar(l[i]) } }
            Rectangle { x: 1; y: 88; width: parent.width - 2; height: 1; color: traco }
            ListView {
                anchors { fill: parent; topMargin: 92; bottomMargin: 8; rightMargin: 4 }
                clip: true; model: espaco.limpar.length; boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: Rolagem {}
                delegate: Item {
                    id: li
                    readonly property var p: espaco.limpar[index] || ({ id: "", nome: "", diz: "", gb: 0 })
                    readonly property string estado: espaco.estados[p.id] || ""
                    readonly property bool feito: estado === "feito"
                    width: ListView.view.width; height: 58
                    Column {
                        x: 22; width: parent.width - 210; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                        T { width: parent.width; elide: Text.ElideRight; text: li.p.nome; font { pixelSize: 14; weight: Font.Medium } }
                        T { width: parent.width; elide: Text.ElideRight; font.pixelSize: 12
                            text: li.feito ? "Pronto" : li.estado && li.estado !== "limpando" ? li.estado : li.p.aberto ? "Está aberto. Fecha ele pra limpar" : li.p.diz
                            color: li.feito ? verde : (li.estado && li.estado !== "limpando") || li.p.aberto ? amarelo : textoFraco }
                    }
                    T { anchors { right: parent.right; rightMargin: 116; verticalCenter: parent.verticalCenter } text: li.feito ? "−" + tamanho(li.p.liberou || 0) : tamanho(li.p.gb); color: li.feito ? verde : textoMedio; font { pixelSize: 14; weight: Font.Medium } }
                    Botao { visible: !li.feito; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } rotulo: li.estado === "limpando" ? "Limpando…" : "Limpar"
                        ativo: li.estado !== "limpando"; opacity: ativo && !li.p.aberto ? 1 : 0.45; onClicado: monitor.limpar(li.p.id) }
                }
            }
        }
    }

    // ---- 4. Inicialização ----
    component AbaInicio: Rectangle {
        id: ai
        radius: 16; color: superficie; border.color: traco
        property bool escolhendo: false
        readonly property int ligados: inicio.meus.filter(function(a) { return a.ligado }).length
        T { x: 22; y: 17; text: ai.escolhendo ? "Qual programa vai ligar junto?" : ai.ligados + (ai.ligados === 1 ? " programa liga" : " programas ligam") + " junto com o PC"; font { pixelSize: 16; weight: Font.DemiBold } }
        T { x: 22; y: 41; color: inicio.erro ? amarelo : textoFraco; font.pixelSize: 12; text: inicio.erro || (ai.escolhendo ? "Clica nele pra adicionar" : "Desligar aqui não apaga o programa, ele só para de abrir sozinho") }
        Botao { anchors { right: parent.right; rightMargin: 18; top: parent.top; topMargin: 20 } rotulo: ai.escolhendo ? "Cancelar" : "Adicionar programa"; cor: ai.escolhendo ? textoMedio : azul; cheio: !ai.escolhendo
            onClicado: { ai.escolhendo = !ai.escolhendo; busca.text = ""; if (ai.escolhendo) { monitor.listarInstalados(); busca.forceActiveFocus() } } }
        Rectangle { x: 1; y: 70; width: parent.width - 2; height: 1; color: traco }
        GridView {
            id: grade
            visible: !ai.escolhendo
            anchors { fill: parent; leftMargin: 10; rightMargin: 4; topMargin: 80; bottomMargin: 48 }
            clip: true; boundsBehavior: Flickable.StopAtBounds
            cellWidth: Math.floor((width - 14) / (width > 1300 ? 3 : 2)); cellHeight: 70; model: inicio.meus.length
            C.ScrollBar.vertical: Rolagem {}
            delegate: Item {
                id: ci
                readonly property var p: inicio.meus[index] || ({ id: "", nome: "", diz: "", icone: "", ligado: false, meu: false })
                width: grade.cellWidth; height: 70
                Rectangle {
                    anchors { fill: parent; margins: 4 }
                    radius: 12; color: "#10151d"; border.color: areaCi.containsMouse ? "#34425a" : traco
                    MouseArea { id: areaCi; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: monitor.ligarNoInicio(ci.p.id, !ci.p.ligado) }
                    Icone { x: 14; anchors.verticalCenter: parent.verticalCenter; nome: ci.p.icone; letra: ci.p.nome; opacity: ci.p.ligado ? 1 : 0.45 }
                    Column {
                        x: 58; width: parent.width - (ci.p.meu ? 176 : 130); anchors.verticalCenter: parent.verticalCenter; spacing: 2
                        T { width: parent.width; elide: Text.ElideRight; text: ci.p.nome; color: ci.p.ligado ? texto : textoFraco; font { pixelSize: 14; weight: Font.Medium } }
                        T { width: parent.width; elide: Text.ElideRight; text: ci.p.diz; color: textoFraco; font.pixelSize: 12 }
                    }
                    T { visible: ci.p.meu; anchors { right: parent.right; rightMargin: 68; verticalCenter: parent.verticalCenter } text: "Tirar"; color: textoFraco; font.pixelSize: 12
                        MouseArea { anchors { fill: parent; margins: -8 } cursorShape: Qt.PointingHandCursor; onClicked: monitor.tirarDoInicio(ci.p.id) } }
                    Rectangle {
                        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                        width: 40; height: 22; radius: 11; color: ci.p.ligado ? azul : "#2a3342"
                        Behavior on color { ColorAnimation { duration: 160 } }
                        Rectangle { y: 3; x: ci.p.ligado ? 21 : 3; width: 16; height: 16; radius: 8; color: ci.p.ligado ? "#ffffff" : "#8a94a8"; Behavior on x { NumberAnimation { duration: 160 } } }
                    }
                }
            }
        }
        T { visible: !ai.escolhendo; x: 22; anchors { bottom: parent.bottom; bottomMargin: 18 } text: "Outras " + inicio.pecas + " peças do sistema também ligam. Ficam de fora porque o PC precisa delas."; color: textoFraco; font.pixelSize: 12 }

        Item {
            id: escolher
            anchors { fill: parent; topMargin: 82; bottomMargin: 10 }
            visible: ai.escolhendo
            readonly property var achados: inicio.instalados.filter(function(a) { return a.nome.toLowerCase().indexOf(busca.text.toLowerCase()) >= 0 })
            Rectangle {
                x: 18; width: parent.width - 36; height: 38; radius: 10; color: "#0e1219"; border.color: busca.activeFocus ? azul : traco
                TextInput { id: busca; anchors { fill: parent; leftMargin: 14; rightMargin: 14 } verticalAlignment: TextInput.AlignVCenter; color: texto; clip: true; selectByMouse: true; selectionColor: azul
                    font { family: familia; pixelSize: 14 } Keys.onEscapePressed: ai.escolhendo = false }
                T { x: 14; anchors.verticalCenter: parent.verticalCenter; visible: !busca.text; text: "Procurar"; color: textoFraco; font.pixelSize: 14 }
            }
            T { visible: !escolher.achados.length; anchors.centerIn: parent; color: textoFraco; text: inicio.instalados.length ? "Nenhum programa com esse nome" : "Procurando os programas…" }
            ListView {
                anchors { fill: parent; topMargin: 48; leftMargin: 10; rightMargin: 4 }
                clip: true; model: escolher.achados.length; boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: Rolagem {}
                delegate: Rectangle {
                    id: ei
                    readonly property var p: escolher.achados[index] || ({ id: "", nome: "", icone: "" })
                    width: ListView.view.width - 16; height: 46; radius: 10; color: areaEi.containsMouse ? "#18202c" : "transparent"
                    Icone { x: 12; anchors.verticalCenter: parent.verticalCenter; lado: 26; nome: ei.p.icone; letra: ei.p.nome }
                    T { x: 50; width: parent.width - 60; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ei.p.nome; font.pixelSize: 14 }
                    MouseArea { id: areaEi; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { monitor.adicionarNoInicio(ei.p.id); ai.escolhendo = false } }
                }
            }
        }
    }

    // ---- tela ----
    Image { x: 28; y: 24; width: 30; height: 30; source: "image://atomo/4da3ff"; sourceSize: Qt.size(60, 60); smooth: true }
    T { x: 70; y: 20; text: "Monitor do Sistema"; font { pixelSize: 20; weight: Font.DemiBold } }
    T { x: 70; y: 46; width: abas.x - 80; elide: Text.ElideRight; font.pixelSize: 12
        readonly property string geral: resumoGeral()
        color: janela.aba === 0 && geral.indexOf("Atenção") === 0 ? amarelo : textoFraco
        text: [geral, "O mais pesado fica em cima", "O que está enchendo os discos", "O que liga junto com o PC"][janela.aba] }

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
                model: ["Desempenho", "Programas", "Armazenamento", "Inicialização"]
                Item {
                    width: nomeAba.implicitWidth + 32; height: 32
                    T { id: nomeAba; anchors.centerIn: parent; text: modelData; color: janela.aba === index ? azul : areaAba.containsMouse ? texto : textoFraco; font.weight: Font.Medium }
                    MouseArea { id: areaAba; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: monitor.aba = index }
                }
            }
        }
    }

    Item {
        anchors { fill: parent; leftMargin: 24; rightMargin: 24; topMargin: 80; bottomMargin: 24 }
        AbaDesempenho { anchors.fill: parent; visible: janela.aba === 0 }
        AbaProgramas { id: abaProgramas; objectName: "abaProgramas"; anchors.fill: parent; visible: janela.aba === 1 }
        AbaArmazenamento { objectName: "abaArmazenamento"; anchors.fill: parent; visible: janela.aba === 2 }
        AbaInicio { objectName: "abaInicio"; anchors.fill: parent; visible: janela.aba === 3 }
    }
}
