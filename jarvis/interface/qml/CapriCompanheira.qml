import QtQuick
import QtQuick.Window
import QtQuick.Effects
import "capri"

// A Capri companheira (etapa 5, 14/12/2026), no Modo Voz, por cima de tudo.
// O desenho é o oficial (guia da CDPR) montado em boneco (capri/). Aprovado
// pelo Léo em foto e vídeo: sentada DE LADO na borda (como no ombro do D),
// vira raio e corre do ponto A ao B (sem glitch, 15/12) em vez de andar, ele agarra ela com o mouse, gravidade.
//
// O que ela percebe (sentidos.janelas/mouse/teclado, lidos do X11):
// - senta na borda de cima da janela ATIVA, perto do canto, por dentro; janela
//   maximizada (sem borda à vista): senta na beira da barra de tarefas;
// - a janela mexe: ela vai junto; some (fechou/minimizou): ela CAI até a próxima
//   borda ou o chão; a ativa muda: teleporta pra lá; tapada por outra: muda;
// - o mouse dele chega perto: ela acena; agarrou: fica pendurada e esperneia;
// - ele usando a tela (digitando/clicando): ela sai e fica só a barra; parado
//   de novo: volta; longe do PC (10 min sem nada): some;
// - o cursor dela vai clicar (evento capri_mira): ela vai (raio) pra perto e aponta.
// A janela é transparente pro clique; só a janelinha `pegador`, em cima da
// cabeça e do tronco dela, pega o mouse (pra ele agarrar).
Window {
    id: comp
    readonly property real s: 0.2                    // o tamanho dela (o do vídeo aprovado)
    property bool ativa: false                       // Capri + Modo Voz + NOVA conectada
    property string estado: "dormindo"               // o da NOVA
    property bool quieta: false                      // jogo, gravação, modo foco, tela cheia na frente
    property bool pausado: false
    readonly property bool acordada: estado !== "dormindo"
    // a barra fica fechada enquanto ela está aqui (ou já decidiu aparecer: senão a barra pisca antes)
    readonly property bool naTela: st !== "fora" || queroEstar
    readonly property bool queroEstar: querAparecer()

    x: Screen.virtualX; y: Screen.virtualY
    width: Screen.width; height: Screen.height
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
           | Qt.WindowTransparentForInput | Qt.X11BypassWindowManagerHint
    title: "NOVA · Capri"
    // mapeada enquanto a Capri está ativa (fora = não desenha nada): sumir e voltar a janela
    // a cada teleporte/saída deixava o compositor sem redesenhar (teste de 15/12)
    visible: ativa || st !== "fora"
    transientParent: null

    // ---- o estado dela --------------------------------------------------
    property string st: "fora"     // fora | entrando | sentada | empe | segura | caindo | pouso | saindo
    property var lugar: null       // {jan: id (0 = chão), modo: "sentada"|"empe", ox (sentada) | dx (em pé): da esquerda da janela, lado "dir"|"esq" (pra onde olha, sentada) | x (chão)}
    property var proximo: null     // pra onde vai quando terminar de sumir
    property real px: 0; property real py: 0      // o apoio na tela: assento (sentada) ou pés
    property real vxq: 0; property real vyq: 0
    property real t: 0
    property real tAnt: 0
    property real desde: 0                         // quando entrou no estado
    // 15/12: ela NÃO usa glitch: vira raio (cartoon, aprovado) e corre do ponto A ao B
    property real branco: 0                        // silhueta branca (vira raio / se forma)
    property bool escondida: false                 // virou raio (o boneco some)
    property var viagem: null                      // {ax, ay, bx, by (null = o peito dela), t0, dur}
    readonly property int quadro: Math.floor(t * 12)   // o raio anda "de 2 em 2", como anime
    function peito() { return [rigX + rigW * 0.5, rigY + rigH * (usaLado ? 0.47 : 0.42)] }
    property bool olhaDireita: true                // sentada: pra que lado ela olha
    readonly property real chao: Screen.desktopAvailableHeight
    readonly property real gravidade: 3200

    // o que ele está fazendo
    property bool usando: false
    property real atividadeIni: 0
    property real miraEm: -99
    property var mira: null
    readonly property bool trabalhando: t - miraEm < 8
    property real ativaMudouEm: 0
    property int ultimaAtiva: 0
    property real tapadaDesde: 0
    property real pertoDesde: 0
    property real acenoAte: 0
    property real acenoLivre: 0
    property real apontaAte: 0

    function mudar(novo) { st = novo; desde = t }
    function clamp(v, a, b) { return Math.max(a, Math.min(b, v)) }
    function hash(n) { var v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v) }
    function suave(x) { x = clamp(x, 0, 1); return x * x * (3 - 2 * x) }

    // ---- as janelas -----------------------------------------------------
    function janelas() { return (typeof sentidos !== "undefined" && sentidos.janelas) ? sentidos.janelas : [] }
    function acharJanela(id) { var js = janelas(); for (var i = 0; i < js.length; i++) if (js[i].id === id) return js[i]; return null }
    function janelaAtiva() { var js = janelas(); for (var i = 0; i < js.length; i++) if (js[i].ativa) return js[i]; return null }
    function janelaEm(x, y) {
        var js = janelas()
        for (var i = js.length - 1; i >= 0; i--) { var j = js[i]; if (x >= j.x && x < j.x + j.w && y >= j.y && y < j.y + j.h) return j }
        return null
    }
    // a borda de cima de `j` está à vista no ponto x (nenhuma janela por cima)?
    function bordaAVista(j, x) { var em = janelaEm(x, j.y + 4); return em !== null && em.id === j.id }
    // ---- onde ela fica (16/12/2026: QUALQUER lugar, ela escolhe) ---------
    // Sentada: em qualquer ponto da borda de cima de uma janela (as pernas penduradas).
    // De pé: em cima de uma janela ou em qualquer ponto do chão (beira da barra de
    // tarefas). Nunca no ar: ela tem gravidade. De tempos em tempos muda de lugar sozinha.
    property real humor: 1                 // o gosto do momento (sorteado quando ela fica inquieta)
    property real vontadeEm: 50            // quando ela pensa em mudar de lugar sozinha
    property real avaliouEm: 0
    property bool semApego: false
    function cabeEmCima(j, modo) { return j.y > (modo === "sentada" ? 250 : 420) }   // a cabeça cabe na tela
    function candidatos() {
        var r = [], js = janelas()
        for (var i = 0; i < js.length; i++) {
            var j = js[i]
            if (j.maximizada || j.cheia || j.w < 160) continue
            var n = Math.max(1, Math.floor((j.w - 80) / 110))
            for (var k = 0; k <= n; k++) {
                var ox = Math.round(40 + (j.w - 80) * k / n), xx = j.x + ox
                if (xx < 80 || xx > width - 80 || !bordaAVista(j, xx)) continue
                if (cabeEmCima(j, "sentada")) {
                    // perto da beira da tela olha pra dentro (as pernas não saem da tela)
                    var dir = xx < 220 ? true : xx > width - 220 ? false : hash(j.id * 3.1 + k * 7.7 + humor) > 0.5
                    r.push({ jan: j.id, modo: "sentada", ox: ox, lado: dir ? "dir" : "esq" })
                }
                if (cabeEmCima(j, "empe")) r.push({ jan: j.id, modo: "empe", dx: ox })
            }
        }
        for (var fx = 90; fx < width - 60; fx += 140) r.push({ jan: 0, modo: "empe", x: fx })
        if (lugar && (st === "sentada" || st === "empe") && lugarValido(lugar)) r.push(lugar)   // onde já está (ex.: onde caiu)
        return r
    }
    // ainda dá pra ficar ali? (a borda à vista, a cabeça cabe, dentro da tela)
    function lugarValido(l) {
        var p = pontoDo(l)
        if (!p || p[0] < 40 || p[0] > width - 40) return false
        if (!l.jan) return true
        var j = acharJanela(l.jan)
        return j && !j.maximizada && !j.cheia && bordaAVista(j, p[0]) && cabeEmCima(j, l.modo)
    }
    function nota(l, alvo) {
        var p = pontoDo(l)
        if (!p) return -99
        if (alvo) return -Math.sqrt(Math.pow(p[0] - alvo.x - 110, 2) + Math.pow((p[1] - alvo.y) * 0.7, 2)) / 100
                         + (l.modo === "sentada" ? 0.3 : 0)
        var n = 0, a = janelaAtiva()
        if (a && l.jan === a.id) n += 1.5                       // perto do que ele está fazendo
        if (l.modo === "sentada") n += 0.4                      // ela gosta de sentar
        if (typeof sentidos !== "undefined")                    // e de não ficar no caminho do mouse dele
            n += Math.min(1, Math.sqrt(Math.pow(sentidos.mouseX - x - p[0], 2) + Math.pow(sentidos.mouseY - y - p[1], 2)) / 700)
        if (lugar && mesmoLugar(l, lugar)) n += semApego ? -3 : 2.0   // está bem onde está: fica
        return n + hash(l.jan * 0.013 + p[0] * 0.0071 + (l.modo === "sentada" ? 5 : 0) + humor) * 1.2
    }
    function melhor(alvo) {
        var cs = candidatos(), m = null, nm = -1e9
        for (var i = 0; i < cs.length; i++) { var n = nota(cs[i], alvo); if (n > nm) { nm = n; m = cs[i] } }
        return m || noChao(Math.round(width * 0.74))
    }
    function lugarIdeal() { return (trabalhando && mira) ? melhor(mira) : melhor(null) }
    function noChao(px) { return { jan: 0, modo: "empe", x: clamp(px, 60, width - 60) } }
    function lugarPerto(x, y) { return melhor({ x: x, y: y }) }
    function pontoDo(l) {
        if (!l) return null
        if (l.jan) {
            var j = acharJanela(l.jan)
            if (!j) return null
            if (l.ox !== undefined) return [j.x + l.ox, j.y]
            return [j.x + l.dx, j.y]
        }
        return [l.x, chao]
    }
    function mesmoLugar(a, b) {
        if (!a || !b || a.jan !== b.jan || a.modo !== b.modo) return false
        var pa = pontoDo(a), pb = pontoDo(b)
        return pa && pb && Math.abs(pa[0] - pb[0]) < 40 && Math.abs(pa[1] - pb[1]) < 40
    }

    // ---- aparecer e sumir (o teleporte) ----------------------------------
    function ir(l) {
        if (st === "fora") { chegar(l); return }
        proximo = l
        if (st !== "saindo") { escondida = false; mudar("saindo") }
    }
    function chegar(l, origem) {
        var p = pontoDo(l)
        if (!p) { l = noChao(Math.round(width * 0.74)); p = pontoDo(l) }
        lugar = l; proximo = null
        px = p[0]; py = p[1]
        console.log("capri: lugar " + JSON.stringify(l) + " em " + Math.round(px) + "," + Math.round(py))
        // na ponta da esquerda olha pra esquerda (as pernas pra fora da janela), na da direita, pra direita
        olhaDireita = (trabalhando && mira) ? !(mira.x < px - 40) : l.lado !== "esq"
        vontadeEm = Math.max(vontadeEm, t + 40 + Math.random() * 70)
        mudar("entrando")
        // o raio vem de onde ela estava (ou do alto da tela) até o peito dela no lugar novo
        var b = peito(), a = origem || [clamp(b[0] + 160, 20, width - 20), -60]
        viagem = { ax: a[0], ay: a[1], bx: null, by: null, t0: t, dur: clamp(Math.hypot(b[0] - a[0], b[1] - a[1]) / 4500, 0.12, 0.25) }
        escondida = true; branco = 0
    }

    // ---- quer estar na tela? ---------------------------------------------
    function querAparecer() {
        if (!ativa || quieta) return false
        var a = janelaAtiva()
        if (a && a.cheia) return false                         // vídeo/jogo em tela cheia
        if (typeof sentidos !== "undefined" && sentidos.semNada > 600 && !acordada && !trabalhando) return false
        if (trabalhando) return true
        return !usando
    }
    function atualizarUso() {
        if (typeof sentidos === "undefined") return
        if (acordada || trabalhando || st === "segura") { atividadeIni = 0; return }   // as mãos dela não contam
        var tecla = sentidos.semTecla
        var nela = sentidos.mouseX >= pegador.x && sentidos.mouseX < pegador.x + pegador.width
                   && sentidos.mouseY >= pegador.y && sentidos.mouseY < pegador.y + pegador.height
        if (tecla < 0.5 && t - soltouEm > 1.5 && !(nela && sentidos.botoes)) { if (atividadeIni === 0) atividadeIni = t }
        else if (tecla > 4) atividadeIni = 0
        if (atividadeIni > 0 && t - atividadeIni > 1.8) usando = true
        if (tecla > 20) usando = false
    }

    // ---- o passo (a cada quadro) -----------------------------------------
    function passo() {
        var agora = Date.now() / 1000
        var dt = tAnt > 0 ? clamp(agora - tAnt, 0, 0.1) : 0.016
        tAnt = agora; t += dt
        atualizarUso()
        var quer = querAparecer()
        if (!ativa && st !== "fora") { st = "fora"; branco = 0; escondida = false; viagem = null; return }
        // 15/12: nunca mais "caindo pra sempre": conta quebrada ou queda de mais de 3 s
        if (st !== "fora" && (!isFinite(px) || !isFinite(py) || !isFinite(vxq) || !isFinite(vyq)
                              || !isFinite(mvx) || !isFinite(mvy) || !isFinite(pend)
                              || (st === "caindo" && t - desde > 3))) {
            console.log("capri: conserto (" + st + " " + px + "," + py + ")")
            vxq = 0; vyq = 0; mvx = 0; mvy = 0; pend = 0; pendV = 0
            px = width / 2; py = chao; chegar(lugarIdeal()); return
        }

        // a janela ativa mudou: espera 1,2 s firme antes de ir
        var a = janelaAtiva(), aid = a ? a.id : 0
        if (aid !== ultimaAtiva) { ultimaAtiva = aid; ativaMudouEm = t }

        if (st === "fora") {
            if (quer) chegar(lugarIdeal())
            return
        }
        if (st === "entrando") {
            // o raio corre; quando chega ela aparece num clarão branco (1 desenho)
            seguirLugar()
            var dur = viagem ? viagem.dur : 0.15, k = t - desde
            escondida = k < dur
            branco = k >= dur && k < dur + 1 / 12 ? 1 : 0
            if (k >= dur + 0.3) { branco = 0; escondida = false; viagem = null; mudar(lugar.modo) }
            return
        }
        if (st === "saindo") {
            // 1 desenho de silhueta branca, e ela vira raio
            seguirLugar()
            var q = t - desde
            if (q < 1 / 12) { branco = 1; return }
            branco = 0
            if (!escondida) {
                escondida = true
                var pe = peito()
                if (proximo && quer) { chegar(proximo, pe); return }
                // sai da tela: o raio sobe
                viagem = { ax: pe[0], ay: pe[1], bx: clamp(pe[0] + 140, 20, width - 20), by: -100, t0: t, dur: 0.15 }
                proximo = null
            }
            if (q > 1 / 12 + 0.45) { escondida = false; viagem = null; st = "fora" }
            return
        }
        if (st === "segura") return                      // quem manda é o mouse (pegador)
        if (st === "caindo") { cair(dt); return }
        if (st === "pouso") { seguirLugar(); if (t - desde > 0.4) mudar("empe"); return }

        // sentada ou em pé
        if (!quer && (!acordada || quieta)) { proximo = null; mudar("saindo"); return }
        if (lugar.jan) {
            var j = acharJanela(lugar.jan)
            if (!j) { soltarNoAr(); return }                     // fechou/minimizou: cai
            if (j.maximizada || j.cheia) { ir(lugarIdeal()); return }
            var p = pontoDo(lugar)
            // tapada (outra janela por cima) ou a janela foi pra fora da tela: muda de lugar
            var ruim = !lugarValido(lugar)
            if (ruim) { if (tapadaDesde === 0) tapadaDesde = t } else tapadaDesde = 0
            if (tapadaDesde > 0 && t - tapadaDesde > 1.5) { tapadaDesde = 0; ir(lugarIdeal()); return }
        }
        seguirLugar()
        reagirAoMouse()
        if (t - desde < 1.0 || t - avaliouEm < 0.5) return       // pensa em lugar 2x por segundo
        avaliouEm = t
        // inquieta: de tempos em tempos ela muda de lugar sozinha (o gosto do momento muda)
        if (!trabalhando && t > vontadeEm) {
            vontadeEm = t + 40 + Math.random() * 70
            humor = Math.random() * 100
            if (Math.random() < 0.6) {
                semApego = true; var outro = lugarIdeal(); semApego = false
                if (!mesmoLugar(outro, lugar)) { ir(outro); return }
            }
        }
        // a ativa mudou ou apareceu um lugar bem melhor: teleporta (onde está bem, ela fica)
        if (t - ativaMudouEm > 1.2) {
            var ideal = lugarIdeal()
            if (!mesmoLugar(ideal, lugar)) ir(ideal)
        }
    }
    function seguirLugar() {
        var p = pontoDo(lugar)
        if (!p) return
        // a janela andou: ela vai junto (a velocidade balança o cabelo)
        var dx = p[0] - px, dy = p[1] - py
        vxq = vxq * 0.7 + dx * 60 * 0.3; vyq = vyq * 0.7 + dy * 60 * 0.3
        px = p[0]; py = p[1]
    }
    function soltarNoAr() {
        // estava sentada: o apoio dos pés fica uns 90 px abaixo do assento
        if (st === "sentada") py += (1990 - 1150) * s     // o quadril fica onde estava
        vxq = 0; vyq = 0; lugar = null
        mudar("caindo")
    }
    function cair(dt) {
        var antes = py
        vyq += gravidade * dt
        px += vxq * dt; py += vyq * dt
        if (px < 50) { px = 50; vxq = -vxq * 0.4 }
        if (px > width - 50) { px = width - 50; vxq = -vxq * 0.4 }
        vxq *= Math.pow(0.6, dt)
        if (vyq > 0) {
            var js = janelas()
            for (var i = js.length - 1; i >= 0; i--) {
                var j = js[i]
                if (j.maximizada || j.cheia) continue
                if (antes <= j.y && py >= j.y && px > j.x + 15 && px < j.x + j.w - 15 && bordaAVista(j, px)) {
                    py = j.y; pousar({ jan: j.id, modo: "empe", dx: px - j.x }); return
                }
            }
        }
        if (py >= chao) { py = chao; pousar({ jan: 0, modo: "empe", x: px }) }
    }
    function pousar(l) {
        lugar = l; vyq = 0; vxq = 0; mudar("pouso")
        console.log("capri: pousou " + JSON.stringify(l) + " em " + Math.round(px) + "," + Math.round(py))
    }
    function reagirAoMouse() {
        if (typeof sentidos === "undefined") return
        var c = cabeca()
        var d = Math.hypot(sentidos.mouseX - c[0], sentidos.mouseY - c[1])
        if (d < 170) { if (pertoDesde === 0) pertoDesde = t } else pertoDesde = 0
        if (pertoDesde > 0 && t - pertoDesde > 0.8 && t > acenoLivre) { acenoAte = t + 2.2; acenoLivre = t + 25 }
    }

    // ---- onde está o desenho ---------------------------------------------
    readonly property bool usaLado: st === "sentada" || ((st === "entrando" || st === "saindo") && lugar && lugar.modo === "sentada")
    readonly property string pose: st === "segura" ? "segurada" : st === "caindo" ? "caindo" : st === "pouso" ? "pouso"
                                   : (t < acenoAte ? "acenando" : usaLado ? "sentada" : "parada")
    // canto de cima à esquerda do boneco
    readonly property real rigX: usaLado ? (olhaDireita ? px - 578 * s : px - 380 * s) : px - 440 * s
    readonly property real rigY: usaLado ? py - 1195 * s : py - 1990 * s
    readonly property real rigW: (usaLado ? 958 : 924) * s
    readonly property real rigH: (usaLado ? 1974 : 1965) * s
    function cabeca() {
        if (usaLado) return [rigX + (olhaDireita ? 958 - 480 : 480) * s, rigY + 700 * s]
        return [rigX + 480 * s, rigY + 640 * s]
    }

    // ---- o pêndulo de quando está pendurada -------------------------------
    property real pend: 0; property real pendV: 0
    property real mxAnt: 0; property real myAnt: 0; property real mvx: 0; property real mvy: 0
    property real soltouEm: -99

    // ---- a fala dela (o mesmo relógio da legenda da barra) ----------------
    property real nivelFala: 0
    property var frase: null
    property string legenda: ""
    Connections {
        target: typeof ponte !== "undefined" ? ponte : null
        ignoreUnknownSignals: true
        function onFalaTrecho(texto, dur) {
            if (texto) comp.frase = { texto: texto, dur: Math.max(0.3, dur), t0: Date.now() / 1000 }
            else if (comp.frase) comp.frase = { texto: comp.frase.texto, dur: comp.frase.dur + dur, t0: comp.frase.t0 }
        }
        function onFalaNivel(v) { comp.nivelFala = v }
        function onPausaMudou(p) { comp.pausado = p; if (p) { comp.frase = null; comp.legenda = "" } }
        function onVoceDisse(texto, origem) { comp.frase = null; comp.legenda = "" }
        function onEstadoMudou(e) { if (e === "pensando") comp.frase = null }
        function onCapriMira(x, y, acao) {
            if (!comp.ativa) return
            comp.mira = { x: x - comp.x, y: y - comp.y }
            comp.miraEm = comp.t
            comp.apontaAte = comp.t + 2.5
            var l = comp.lugarPerto(comp.mira.x, comp.mira.y)
            if (comp.st === "fora") comp.chegar(l)
            else if ((comp.st === "sentada" || comp.st === "empe") && !comp.mesmoLugar(l, comp.lugar)) comp.ir(l)
            else if (comp.st === "sentada") comp.olhaDireita = !(x - comp.x < comp.px - 40)
        }
    }
    readonly property string modoFala: estado === "pensando" ? "pensando" : estado === "falando" ? "falando"
                                       : (estado === "escutando" || estado === "ouvindo") ? "ouvindo" : "parado"
    // 15/12: balão SÓ quando ela fala (pedido dele). Ouvindo/pensando ela mostra de
    // outro jeito; o balão de cor trocando era da barra, não da companheira.
    function legendaAgora() {
        if (modoFala !== "falando" || !frase) return ""
        var agora = Date.now() / 1000
        var k = Math.min(1, (agora - frase.t0) / (frase.dur * 0.94))
        var n = Math.max(1, Math.round(frase.texto.length * k))
        var fim = frase.texto.indexOf(" ", n); if (k >= 1 || fim < 0) fim = frase.texto.length
        return frase.texto.slice(0, Math.min(fim, n + 2))
    }

    // ---- o relógio ---------------------------------------------------------
    readonly property bool rapido: st === "segura" || st === "caindo" || st === "entrando" || st === "saindo" || st === "pouso"
                                   || Math.abs(vxq) > 5 || Math.abs(vyq) > 5
    Timer {
        interval: comp.st === "fora" ? 250 : comp.rapido ? 16 : 33
        running: comp.ativa || comp.st !== "fora"
        repeat: true
        onTriggered: { comp.passo(); if (comp.st !== "fora" && (balao.sujo || comp.legendaAgora() !== "")) balao.requestPaint() }
    }
    onAtivaChanged: if (typeof sentidos !== "undefined") sentidos.ligar(ativa)

    // ---- ela -----------------------------------------------------------------
    Item {
        id: grupo
        x: comp.rigX; y: comp.rigY; width: comp.rigW; height: comp.rigH
        visible: comp.st !== "fora" && !comp.escondida
        transform: [
            Rotation { origin.x: 480 * comp.s; origin.y: 610 * comp.s; angle: comp.st === "segura" ? comp.pend : 0 }
        ]
        Item {
            id: capa
            width: comp.rigW; height: comp.rigH
            Item {
                id: corpo
                width: comp.rigW; height: comp.rigH
                layer.enabled: comp.branco > 0
                CapriLado {
                    visible: comp.usaLado
                    escala: comp.s; espelho: comp.olhaDireita; pose: "sentada"; t: comp.usaLado ? comp.t : 0
                    fala: comp.modoFala === "falando" ? comp.nivelFala : 0
                    ouvindo: comp.modoFala === "ouvindo" ? 1 : 0
                    pensando: comp.modoFala === "pensando" ? 1 : 0
                    vx: comp.vxq; vy: comp.vyq
                    aceno: comp.t < comp.acenoAte ? 1 : 0
                    aponta: comp.t < comp.apontaAte ? 1 : 0
                }
                CapriFrente {
                    visible: !comp.usaLado
                    escala: comp.s; pose: comp.pose; t: comp.usaLado ? 0 : comp.t
                    fala: comp.modoFala === "falando" ? comp.nivelFala : 0
                    ouvindo: comp.modoFala === "ouvindo" ? 1 : 0
                    pensando: comp.modoFala === "pensando" ? 1 : 0
                    vx: comp.st === "segura" ? comp.mvx : comp.vxq; vy: comp.st === "segura" ? comp.mvy : comp.vyq
                    ancoraY: 1990
                }
            }
        }
        // silhueta branca (1 desenho) quando ela vira raio ou se forma
        MultiEffect {
            source: corpo; width: comp.rigW; height: comp.rigH
            visible: comp.branco > 0
            colorization: 1; colorizationColor: "#ffffff"; brightness: 1
        }
    }
    // ---- o raio dela (cartoon, o da prévia 5 aprovada em 15/12) ---------------
    Canvas {
        id: raio
        anchors.fill: parent
        renderTarget: Canvas.FramebufferObject
        property bool limpo: true
        property int qq: comp.quadro
        onQqChanged: if (comp.viagem || !limpo) requestPaint()
        function zigue(ax, ay, bx, by, sem, n, amp) {
            var dx = bx - ax, dy = by - ay, L = Math.sqrt(dx * dx + dy * dy) || 1, nx = -dy / L, ny = dx / L
            var p = [[ax, ay]], lado = comp.hash(sem) > 0.5 ? 1 : -1
            for (var i = 1; i < n; i++) {
                var f = (i + (comp.hash(sem + i * 1.7) - 0.5) * 0.5) / n
                var o = lado * (0.25 + comp.hash(sem + i * 3.3)) * amp * L / n
                lado = -lado
                p.push([ax + dx * f + nx * o, ay + dy * f + ny * o])
            }
            p.push([bx, by]); return p
        }
        function ate(p, k) {
            if (k >= 1) return p
            var tot = 0, i
            for (i = 1; i < p.length; i++) tot += Math.hypot(p[i][0] - p[i-1][0], p[i][1] - p[i-1][1])
            var falta = tot * Math.max(0, k), q = [p[0]]
            for (i = 1; i < p.length; i++) {
                var sg = Math.hypot(p[i][0] - p[i-1][0], p[i][1] - p[i-1][1])
                if (sg >= falta) { var f = falta / (sg || 1); q.push([p[i-1][0] + (p[i][0] - p[i-1][0]) * f, p[i-1][1] + (p[i][1] - p[i-1][1]) * f]); return q }
                falta -= sg; q.push(p[i])
            }
            return q
        }
        // lâmina chapada com contorno preto que afina até a ponta
        function lamina(g, p, w0, w1, cor, bl, alfa, sem) {
            if (p.length < 2) return
            var n = p.length, E = [], D = [], i
            for (i = 0; i < n; i++) {
                var a = p[Math.max(0, i - 1)], b = p[Math.min(n - 1, i + 1)]
                var dx = b[0] - a[0], dy = b[1] - a[1], l = Math.sqrt(dx * dx + dy * dy) || 1
                var w = (w0 + (w1 - w0) * i / (n - 1)) * (i > 0 && i < n - 1 ? 0.75 + 0.6 * comp.hash(sem + i * 9.1) : 1) / 2
                E.push([p[i][0] - dy / l * w, p[i][1] + dx / l * w]); D.push([p[i][0] + dy / l * w, p[i][1] - dx / l * w])
            }
            g.globalAlpha = alfa; g.beginPath(); g.moveTo(E[0][0], E[0][1])
            for (i = 1; i < n; i++) g.lineTo(E[i][0], E[i][1])
            for (i = n - 1; i >= 0; i--) g.lineTo(D[i][0], D[i][1])
            g.closePath(); g.lineJoin = "miter"; g.miterLimit = 8
            if (bl > 0) { g.lineWidth = bl * 2; g.strokeStyle = "#12000a"; g.stroke() }
            g.fillStyle = cor; g.fill()
        }
        function relampago(g, ax, ay, bx, by, sem, larg, k) {
            var L = Math.hypot(bx - ax, by - ay), n = Math.max(3, Math.round(L / 120))
            var dx = (bx - ax) / (L || 1), dy = (by - ay) / (L || 1)
            var p = ate(zigue(ax, ay, bx, by, sem, n, 1.2), k), v = ate(zigue(ax, ay, bx, by, sem + 50, n + 1, 0.9), k)
            var bl = Math.max(1.5, larg * 0.14)
            lamina(g, p, larg * 2.6, larg * 0.8, "#ff1f55", 0, 0.22, sem)
            lamina(g, p, larg, 0, "#ff1f55", bl, 1, sem)
            lamina(g, p, larg * 0.38, 0, "#ffc4d4", 0, 1, sem + 3)
            lamina(g, v, larg * 0.34, 0, "#19ff7a", bl * 0.8, 1, sem + 7)
            if (comp.hash(sem * 2.3) < 0.4) {
                var o = larg * (1.2 + comp.hash(sem))
                var fio = ate(zigue(ax + dy * o, ay - dx * o, bx + dy * o * 0.3, by - dx * o * 0.3, sem + 90, n * 2, 0.7), k * 0.9)
                g.globalAlpha = 0.9; g.beginPath(); g.moveTo(fio[0][0], fio[0][1])
                for (var i = 1; i < fio.length; i++) g.lineTo(fio[i][0], fio[i][1])
                g.lineWidth = Math.max(1.2, larg * 0.08); g.strokeStyle = "#ff1f55"; g.stroke()
            }
        }
        function estrela(g, cx, cy, r, sem, pontas) {
            function forma(esc) {
                g.beginPath()
                for (var i = 0; i < pontas * 2; i++) {
                    var a = (i + (comp.hash(sem + i) - 0.5) * 0.5) * Math.PI / pontas
                    var rr = (i % 2 ? 0.32 : 0.7 + 0.6 * comp.hash(sem + i * 2.1)) * r * esc
                    if (i === 0) g.moveTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr); else g.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr)
                }
                g.closePath()
            }
            g.globalAlpha = 1; g.lineJoin = "miter"; g.miterLimit = 10
            forma(1); g.lineWidth = 4; g.strokeStyle = "#12000a"; g.stroke(); g.fillStyle = "#ff1f55"; g.fill()
            forma(0.55); g.fillStyle = "#ffc4d4"; g.fill()
            forma(0.25); g.fillStyle = "#ffffff"; g.fill()
        }
        function anel(g, cx, cy, r, larg) {
            if (larg < 1) return
            g.globalAlpha = 1; g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2)
            g.lineWidth = larg + 4; g.strokeStyle = "#12000a"; g.stroke()
            g.lineWidth = larg; g.strokeStyle = "#ff1f55"; g.stroke()
        }
        onPaint: {
            var g = getContext("2d"); g.reset()
            var v = comp.viagem
            if (!v || comp.st === "fora") { limpo = true; return }
            limpo = false
            var q = comp.quadro, d = (q - Math.floor(v.t0 * 12)) / 12           // tempo "de 2 em 2"
            var b = v.bx === null ? comp.peito() : [v.bx, v.by]
            var k = Math.min(1, (d + 1 / 12) / (v.dur + 1 / 12)); k = 1 - (1 - k) * (1 - k)
            var dc = d - v.dur                                                    // desde que chegou
            if (dc > 0.3) return
            // o raio: corre, chega, pisca 2x e some
            if (!(dc > 0.1 && q % 2 === 1)) relampago(g, v.ax, v.ay, b[0], b[1], 21 + (q % 3) * 13, dc >= 0 && dc < 0.09 ? 16 : 12, k)
            if (k < 1) estrela(g, v.ax + (b[0] - v.ax) * k, v.ay + (b[1] - v.ay) * k, 22 + 6 * (q % 2), q * 3, 7)
            else if (v.bx === null) {                                            // chegou nela: estrela e anel
                anel(g, b[0], b[1], 20 + 260 * dc, 7 * (1 - dc / 0.3))
                if (dc < 0.2) estrela(g, b[0], b[1], dc < 0.1 ? 42 : 26, q * 5, 8)
            }
        }
    }

    // ---- o balão dela (cantos cortados, sombra roxa, rótulo C A P R I) -------
    Canvas {
        id: balao
        anchors.fill: parent
        visible: comp.st !== "fora"
        renderTarget: Canvas.FramebufferObject
        function quebrar(g, texto, max) {
            var palavras = texto.split(" "), linhas = [], atual = ""
            for (var i = 0; i < palavras.length; i++) {
                var tenta = atual ? atual + " " + palavras[i] : palavras[i]
                if (g.measureText(tenta).width <= max || !atual) atual = tenta
                else { linhas.push(atual); atual = palavras[i] }
            }
            if (atual) linhas.push(atual)
            return linhas.slice(Math.max(0, linhas.length - 5))
        }
        property var sujo: null
        onPaint: {
            var g = getContext("2d")
            if (sujo) g.clearRect(sujo[0], sujo[1], sujo[2], sujo[3]); else g.reset()
            sujo = null
            var texto = comp.st === "segura" || comp.st === "caindo" || comp.escondida || comp.branco > 0 ? "" : comp.legendaAgora()
            if (!texto) return
            // 15/12: 40% menor e na fonte Chakra Petch (escolha dele, "fonte A")
            g.font = "600 14px 'Chakra Petch'"
            var linhas = quebrar(g, texto, 276), larg = 0
            for (var i = 0; i < linhas.length; i++) larg = Math.max(larg, g.measureText(linhas[i]).width)
            var tw = Math.max(larg, 72) + 26, bh = 13 + linhas.length * 18
            var c = comp.cabeca()
            var esquerda = c[0] - tw - 36 > 10          // cabe à esquerda da cabeça? senão vai pra direita
            var bx = esquerda ? c[0] - tw - 36 : c[0] + 36
            var by = comp.clamp(c[1] - bh - 30, 20, comp.height - bh - 40)
            bx = comp.clamp(bx, 10, comp.width - tw - 10)
            function forma(dx, dy) {
                var k = 8, rx = bx + dx, ry = by + dy
                g.beginPath(); g.moveTo(rx + k, ry); g.lineTo(rx + tw, ry); g.lineTo(rx + tw, ry + bh - k)
                if (esquerda) {
                    g.lineTo(rx + tw - k, ry + bh); g.lineTo(rx + tw - 16, ry + bh); g.lineTo(rx + tw + 24, ry + bh + 18)
                    g.lineTo(rx + tw - 32, ry + bh); g.lineTo(rx, ry + bh)
                } else {
                    g.lineTo(rx + tw - k, ry + bh); g.lineTo(rx + 32, ry + bh); g.lineTo(rx - 24, ry + bh + 18)
                    g.lineTo(rx + 16, ry + bh); g.lineTo(rx, ry + bh)
                }
                g.lineTo(rx, ry + k); g.closePath()
            }
            forma(3, 2.5); g.fillStyle = "#9b2cff"; g.fill()
            forma(0, 0); g.fillStyle = "rgba(12,6,14,0.95)"; g.fill(); g.lineWidth = 2
            g.strokeStyle = "#ff1f55"; g.stroke()
            g.fillStyle = g.strokeStyle; g.font = "700 8px 'Chakra Petch'"; g.textBaseline = "alphabetic"
            g.fillText("C A P R I", bx + 12, by - 5)
            g.fillStyle = "#f6eaf0"; g.font = "600 14px 'Chakra Petch'"; g.textBaseline = "middle"
            for (i = 0; i < linhas.length; i++) g.fillText(linhas[i], bx + 13, by + 16 + i * 18)
            sujo = [bx - 50, by - 30, tw + 110, bh + 80]
        }
    }

    // ---- o pegador: a única parte que pega o mouse (cabeça e tronco dela) -----
    Window {
        id: pegador
        transientParent: null
        flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.X11BypassWindowManagerHint
        color: "transparent"
        title: "NOVA · Capri (pegar)"
        readonly property bool segurando: comp.st === "segura" || area.pressed
        visible: comp.ativa && (comp.st === "sentada" || comp.st === "empe" || segurando)
        // segurando: a tela inteira (as coordenadas do mouse viram as da tela)
        x: segurando ? comp.x : comp.x + comp.rigX + (comp.usaLado ? (comp.olhaDireita ? 958 - 700 : 250) : 250) * comp.s
        y: segurando ? comp.y : comp.y + comp.rigY + (comp.usaLado ? 430 : 400) * comp.s
        width: segurando ? comp.width : 450 * comp.s
        height: segurando ? comp.height : (comp.usaLado ? 820 : 750) * comp.s
        MouseArea {
            id: area
            anchors.fill: parent
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            property real ix: 0; property real iy: 0; property real it: 0
            property real gx: 0; property real gy: 0
            onPressed: function (m) {
                gx = pegador.x + m.x; gy = pegador.y + m.y
                ix = gx; iy = gy; it = comp.t
                comp.mxAnt = gx; comp.myAnt = gy; comp.mvx = 0; comp.mvy = 0
            }
            onPositionChanged: function (m) {
                gx = pegador.x + m.x; gy = pegador.y + m.y
                if (comp.st !== "segura" && Math.hypot(gx - ix, gy - iy) > 6) {
                    comp.lugar = null; comp.pend = 0; comp.pendV = 0
                    comp.mudar("segura")
                }
                if (comp.st === "segura") {
                    var lx = gx - comp.x, ly = gy - comp.y
                    comp.px = lx - 480 * comp.s + 440 * comp.s
                    comp.py = ly - 610 * comp.s + 1990 * comp.s
                }
            }
            onCanceled: if (comp.st === "segura") { comp.vxq = 0; comp.vyq = 0; comp.soltouEm = comp.t; comp.mudar("caindo") }
            onReleased: function (m) {
                if (comp.st === "segura") {
                    comp.vxq = comp.clamp(comp.mvx * 0.7, -2500, 2500)
                    comp.vyq = Math.min(0, comp.mvy) * 0.5
                    comp.soltouEm = comp.t
                    comp.mudar("caindo")
                } else if (comp.t - it < 0.35) {
                    comp.acenoAte = comp.t + 1.8           // um cutucão: ela acena
                }
            }
        }
    }
    // a velocidade do mouse dele e o pêndulo (a cada quadro, enquanto segura)
    Timer {
        interval: 16; repeat: true; running: comp.st === "segura"
        property real tA: 0
        onTriggered: {
            var agora = Date.now() / 1000, dt = tA > 0 ? comp.clamp(agora - tA, 0.008, 0.1) : 0.016
            tA = agora
            var gx = area.gx, gy = area.gy
            comp.mvx = comp.mvx * 0.6 + ((gx - comp.mxAnt) / dt) * 0.4
            comp.mvy = comp.mvy * 0.6 + ((gy - comp.myAnt) / dt) * 0.4
            comp.mxAnt = gx; comp.myAnt = gy
            var alvoP = comp.clamp(-comp.mvx * 0.03, -38, 38), k = 30, z = 0.18
            var n = Math.ceil(dt / 0.004), h = dt / n
            for (var i = 0; i < n; i++) { comp.pendV += (k * (alvoP - comp.pend) - 2 * z * Math.sqrt(k) * comp.pendV) * h; comp.pend += comp.pendV * h }
        }
        onRunningChanged: tA = 0
    }
}
