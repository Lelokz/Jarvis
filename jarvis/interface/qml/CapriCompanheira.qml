import QtQuick
import QtQuick.Window
import QtQuick.Effects
import "capri"

// A Capri companheira (etapa 5, 14/12/2026), no Modo Voz, por cima de tudo.
// O desenho é o oficial (guia da CDPR) montado em boneco (capri/). Aprovado
// pelo Léo em foto e vídeo: sentada DE LADO na borda (como no ombro do D),
// teleporte com glitch em vez de andar, ele agarra ela com o mouse, gravidade.
//
// O que ela percebe (sentidos.janelas/mouse/teclado, lidos do X11):
// - senta na borda de cima da janela ATIVA, perto do canto, por dentro; janela
//   maximizada (sem borda à vista): senta na beira da barra de tarefas;
// - a janela mexe: ela vai junto; some (fechou/minimizou): ela CAI até a próxima
//   borda ou o chão; a ativa muda: teleporta pra lá; tapada por outra: muda;
// - o mouse dele chega perto: ela acena; agarrou: fica pendurada e esperneia;
// - ele usando a tela (digitando/clicando): acordada ela FICA (15/12: a Capri não tem barra);
//   de novo: volta; longe do PC (10 min sem nada): some;
// - o cursor dela vai clicar (evento capri_mira): ela teleporta pra perto e aponta.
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
    readonly property bool naTela: st !== "fora" || queroEstar || grandona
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
    property real gl: 0                            // glitch (0..1)
    property real colapso: 0                       // a linha do teleporte (0..1)
    property bool olhaDireita: true                // sentada: pra que lado ela olha
    readonly property real chao: Screen.desktopAvailableHeight
    readonly property real gravidade: 3200

    // ---- a entrada grandona (15/12/2026, aprovada em vídeo): ele chama, um raio
    // cai no meio da tela, ela aparece grandona acenando e vira raio até o lugar dela
    property bool grandona: false
    property real grandeIni: 0
    property real ultimaGrande: -999
    property var grandeLugar: null
    property var grandeAlvo: [0, 0]
    property bool grandeFixo: false
    readonly property real tGrande: grandona ? t - grandeIni : 0
    function alvoDe(l) {
        var p = pontoDo(l) || [width * 0.74, chao]
        return l && l.modo === "sentada" ? [p[0], p[1] - 30] : [p[0], p[1] - 150]
    }
    function chamarGrande() {
        // não repete se ele chamou de novo há menos de 1 min, nem com jogo/vídeo na frente
        if (!ativa || quieta || grandona || st === "segura" || t - ultimaGrande < 60) return
        var a = janelaAtiva()
        if (a && a.cheia) return
        grandona = true; grandeIni = t; ultimaGrande = t; grandeFixo = false
        st = "fora"; gl = 0; colapso = 0; proximo = null
        grandeLugar = lugarDoPedido() || sortear(0); grandeAlvo = alvoDe(grandeLugar); avisouOi = false
        console.log("capri: entrada grandona -> " + JSON.stringify(grandeLugar))
    }
    // 16/12/2026: o "oi" dela espera ESTE aviso (ela grandona acenando), não um tempo fixo
    property bool avisouOi: true
    readonly property real tImpactoOi: 0.75     // o raio bateu e ela já está acenando (EntradaGrande: 0,5 → 2,7)
    function avisarOi() {
        avisouOi = true
        if (typeof ponte !== "undefined" && ponte.capriApareceu) ponte.capriApareceu()
    }
    function entrarAcordada() { chamarGrande(); if (!grandona) avisarOi() }   // sem entrada (repetiu em 1 min): oi já
    onAcordadaChanged: if (acordada && ativa) entrarAcordada()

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
    function estouro(x) { x = clamp(x, 0, 1); return 1 - Math.exp(-7 * x) * Math.cos(10 * x) }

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
    function lugarIdeal() {
        if (trabalhando && mira) return melhor(mira)
        var lp = lugarDoPedido()
        return lp || melhor(null)
    }
    // ---- 16/12/2026: ele manda ela pra um lugar ("senta no navegador", "vem pra cá") --------
    // Fica lá (sem passear) até ele liberar ("livre") ou ela dormir.
    property var pedido: null       // { onde, janela, modo, ponto: [x, y], escolhido }
    function bate(j, q) {
        q = q.toLowerCase()
        return (j.programa || "").toLowerCase().indexOf(q) >= 0 || (j.titulo || "").toLowerCase().indexOf(q) >= 0
    }
    function pedirLugar(onde, nomeJanela, modo) {
        if (onde === "livre") { pedido = null; vontadeEm = t + 6; return }
        var mx = typeof sentidos !== "undefined" ? sentidos.mouseX - x : width / 2
        var my = typeof sentidos !== "undefined" ? sentidos.mouseY - y : chao / 2
        var pontos = { esquerda: [width * 0.1, chao * 0.6], direita: [width * 0.9, chao * 0.6],
                       meio: [width / 2, chao * 0.5], mouse: [mx, my], chao: [width / 2, chao] }
        pedido = { onde: onde, janela: nomeJanela, modo: modo, ponto: pontos[onde] || null, escolhido: null }
        var l = lugarDoPedido()
        console.log("capri: pedido " + onde + " " + nomeJanela + " " + modo + " -> " + JSON.stringify(l))
        if (l && (st === "sentada" || st === "empe" || st === "fora") && !mesmoLugar(l, lugar)) ir(l)
    }
    function lugarDoPedido() {
        var pd = pedido
        if (!pd) return null
        if (pd.escolhido && lugarValido(pd.escolhido)) return pd.escolhido
        var cs = candidatos(), bons = []
        function modoOk(c) { return !pd.modo || c.modo === pd.modo }
        if (pd.onde === "janela") {
            var js = janelas(), alvo = null
            for (var i = 0; i < js.length; i++) if (bate(js[i], pd.janela) && (!alvo || js[i].ativa)) alvo = js[i]
            if (alvo) {
                pd.ponto = [alvo.x + alvo.w / 2, alvo.y]
                for (var k = 0; k < cs.length; k++) if (cs[k].jan === alvo.id && modoOk(cs[k])) bons.push(cs[k])
                if (!bons.length) for (k = 0; k < cs.length; k++) if (cs[k].jan === alvo.id) bons.push(cs[k])
            }
        } else if (pd.onde === "chao") {
            for (var c = 0; c < cs.length; c++) if (!cs[c].jan) bons.push(cs[c])
        }
        var esc = null
        if (bons.length) {
            // na janela: o ponto da borda mais perto do meio dela; no chão: o mais perto do meio
            var nd = 1e9
            for (var b = 0; b < bons.length; b++) {
                var p = pontoDo(bons[b]); if (!p) continue
                var d = pd.ponto ? Math.abs(p[0] - pd.ponto[0]) + Math.abs(p[1] - pd.ponto[1]) * 0.5 : 0
                if (d < nd) { nd = d; esc = bons[b] }
            }
        } else if (pd.ponto) {
            // a janela sumiu/não cabe, ou é um lado da tela: o lugar que existe mais perto dali
            var nd2 = 1e9
            for (var e = 0; e < cs.length; e++) {
                if (!modoOk(cs[e])) continue
                var q = pontoDo(cs[e]); if (!q) continue
                var d2 = Math.hypot(q[0] - pd.ponto[0], (q[1] - pd.ponto[1]) * 0.7)
                if (d2 < nd2) { nd2 = d2; esc = cs[e] }
            }
        }
        pd.escolhido = esc
        return esc
    }
    // 16/12/2026: ela ESCOLHE de verdade (antes a conta dava sempre o mesmo ponto, x=370):
    // sorteia entre os lugares bons, longe de onde está (`longe` px) e do mouse dele.
    function sortear(longe) {
        var cs = candidatos(), bons = [], nm = -1e9, pa = lugar ? pontoDo(lugar) : null
        humor = Math.random() * 100
        for (var i = 0; i < cs.length; i++) {
            var p = pontoDo(cs[i])
            if (!p || (pa && longe && Math.abs(p[0] - pa[0]) + Math.abs(p[1] - pa[1]) < longe)) continue
            var n = nota(cs[i], null) - (lugar && mesmoLugar(cs[i], lugar) ? 9 : 0)
            bons.push({ l: cs[i], n: n }); nm = Math.max(nm, n)
        }
        bons = bons.filter(function (b) { return b.n > nm - 1.6 })
        return bons.length ? bons[Math.floor(Math.random() * bons.length)].l : melhor(null)
    }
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
        if (st !== "saindo") mudar("saindo")
    }
    function chegar(l) {
        var p = pontoDo(l)
        if (!p) { l = noChao(Math.round(width * 0.74)); p = pontoDo(l) }
        lugar = l; proximo = null
        px = p[0]; py = p[1]
        console.log("capri: lugar " + JSON.stringify(l) + " em " + Math.round(px) + "," + Math.round(py))
        // na ponta da esquerda olha pra esquerda (as pernas pra fora da janela), na da direita, pra direita
        olhaDireita = (trabalhando && mira) ? !(mira.x < px - 40) : l.lado !== "esq"
        vontadeEm = Math.max(vontadeEm, t + 14 + Math.random() * 22)
        mudar("entrando")
    }

    // ---- quer estar na tela? ---------------------------------------------
    function querAparecer() {
        if (!ativa || quieta) return false
        var a = janelaAtiva()
        if (a && a.cheia) return false                         // vídeo/jogo em tela cheia
        if (typeof sentidos !== "undefined" && sentidos.semNada > 600 && !acordada && !trabalhando) return false
        // 15/12/2026: ela não tem mais barra. Acordada (conversando/trabalhando) ela FICA de
        // corpo mesmo com ele usando a tela (escolhe um canto longe do mouse dele).
        if (trabalhando || acordada) return true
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
        if (!ativa) { grandona = false; pedido = null }
        if (!ativa && st !== "fora") { st = "fora"; gl = 0; colapso = 0; return }
        // 15/12: nunca mais "caindo pra sempre": conta quebrada ou queda de mais de 3 s
        if (st !== "fora" && (!isFinite(px) || !isFinite(py) || !isFinite(vxq) || !isFinite(vyq)
                              || !isFinite(mvx) || !isFinite(mvy) || !isFinite(pend)
                              || (st === "caindo" && t - desde > 3))) {
            console.log("capri: conserto (" + st + " " + px + "," + py + ")")
            vxq = 0; vyq = 0; mvx = 0; mvy = 0; pend = 0; pendV = 0
            px = width / 2; py = chao; chegar(lugarIdeal()); return
        }

        if (grandona) {
            var tg = t - grandeIni
            // perto de virar raio, confere de novo pra onde ela vai (a janela pode ter mexido)
            if (!avisouOi && tg > tImpactoOi) avisarOi()
            // perto de virar raio: se o lugar escolhido sumiu (a janela mexeu), escolhe outro
            if (!grandeFixo && tg > 3.15) { grandeFixo = true; if (!lugarValido(grandeLugar)) grandeLugar = sortear(0); grandeAlvo = alvoDe(grandeLugar) }
            if (tg >= 3.67 && st === "fora") { chegar(grandeLugar); gl = 0; colapso = 0; mudar(lugar.modo) }
            if (tg >= 4.25) grandona = false   // os tempos são os da EntradaGrande (tChega 3,67, tFim 4,25)
            if (st === "fora") return
        }

        // a janela ativa mudou: espera 1,2 s firme antes de ir
        var a = janelaAtiva(), aid = a ? a.id : 0
        if (aid !== ultimaAtiva) { ultimaAtiva = aid; ativaMudouEm = t }

        if (st === "fora") {
            if (quer) chegar(lugarIdeal())
            return
        }
        if (st === "entrando") {
            var k = (t - desde) / 0.55
            colapso = 1 - suave(k / 0.55); gl = 1 - suave((k - 0.25) / 0.75)
            seguirLugar()
            if (k >= 1) { colapso = 0; gl = 0; mudar(lugar.modo) }
            return
        }
        if (st === "saindo") {
            var q = (t - desde) / 0.45
            gl = suave(q / 0.55); colapso = suave((q - 0.5) / 0.5)
            seguirLugar()
            if (q >= 1) {
                gl = 0; colapso = 0
                if (proximo && quer) chegar(proximo)
                else { proximo = null; st = "fora" }
            }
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
        // 16/12/2026: ele reclamou que ela NUNCA se mexia sozinha (era 40–110 s e 60% de chance)
        if (!trabalhando && !pedido && t > vontadeEm) {
            vontadeEm = t + 14 + Math.random() * 22
            var outro = sortear(350)
            if (!mesmoLugar(outro, lugar)) { ir(outro); return }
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
        function onEstadoMudou(e) { if (e === "pensando" && !comp.tocando) comp.frase = null }
        function onCapriLugar(onde, nomeJanela, modo) { if (comp.ativa) comp.pedirLugar(onde, nomeJanela, modo) }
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
    // 15/12: a frase tocando JÁ é fala (o estado "falando" às vezes chega depois da 1ª frase)
    property real agoraS: 0
    readonly property bool tocando: frase !== null && agoraS < frase.t0 + frase.dur + 0.25
    readonly property string modoFala: estado === "falando" || tocando ? "falando" : estado === "pensando" ? "pensando"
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
    readonly property bool rapido: grandona || st === "segura" || st === "caindo" || st === "entrando" || st === "saindo" || st === "pouso"
                                   || Math.abs(vxq) > 5 || Math.abs(vyq) > 5
    Timer {
        interval: comp.grandona ? 16 : comp.st === "fora" ? 250 : comp.rapido ? 16 : 33
        running: comp.ativa || comp.st !== "fora"
        repeat: true
        onTriggered: { comp.agoraS = Date.now() / 1000; comp.passo(); if (comp.st !== "fora" && (balao.sujo || comp.legendaAgora() !== "")) balao.requestPaint() }
    }
    onAtivaChanged: {
        if (typeof sentidos !== "undefined") sentidos.ligar(ativa)
        if (ativa && acordada) entrarAcordada()
    }

    // ---- ela -----------------------------------------------------------------
    Item {
        id: grupo
        x: comp.rigX; y: comp.rigY; width: comp.rigW; height: comp.rigH
        visible: comp.st !== "fora"
        transform: [
            Rotation { origin.x: 480 * comp.s; origin.y: 610 * comp.s; angle: comp.st === "segura" ? comp.pend : 0 },
            Scale {
                origin.x: comp.usaLado ? (comp.olhaDireita ? 578 : 380) * comp.s : 440 * comp.s
                origin.y: (comp.usaLado ? 1195 : 1150) * comp.s
                yScale: 1 - comp.colapso * 0.985; xScale: 1 + comp.colapso * 0.8
            },
            Scale {   // a pequena se forma do raio da entrada grandona (com molinha)
                readonly property real k: comp.grandona ? Math.max(0.03, comp.estouro((comp.tGrande - 3.67) / 0.35)) : 1
                origin.x: comp.usaLado ? (comp.olhaDireita ? 578 : 380) * comp.s : 440 * comp.s
                origin.y: (comp.usaLado ? 1195 : 1990) * comp.s
                xScale: k; yScale: k
            }
        ]
        Item {
            id: capa
            width: comp.rigW; height: comp.rigH
            opacity: comp.gl > 0.01 ? 0.15 : 1
            Item {
                id: corpo
                width: comp.rigW; height: comp.rigH
                layer.enabled: comp.gl > 0.01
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
        // o glitch: fantasmas roxo e verde e faixas que escorregam
        Loader {
            active: comp.gl > 0.01
            sourceComponent: fantasmas
        }
    }
    Component {
        id: fantasmas
        Item {
            MultiEffect { source: corpo; width: comp.rigW; height: comp.rigH; colorization: 1; colorizationColor: "#9b2cff"
                          opacity: 0.8 * comp.gl; x: 30 * comp.gl * (comp.hash(Math.floor(comp.t * 24)) - 0.2) }
            MultiEffect { source: corpo; width: comp.rigW; height: comp.rigH; colorization: 1; colorizationColor: "#00f866"
                          opacity: 0.6 * comp.gl; x: -26 * comp.gl * (comp.hash(Math.floor(comp.t * 24) + 9) - 0.2); y: 3 }
            Repeater {
                model: 16
                Item {
                    id: faixa
                    readonly property real y0: index * comp.rigH / 16
                    readonly property real deslize: comp.hash(index * 7 + Math.floor(comp.t * 20)) > 0.4
                        ? (comp.hash(index + Math.floor(comp.t * 20) * 3) - 0.5) * 180 * comp.gl : 0
                    x: -120; y: y0; width: comp.rigW + 240; height: comp.rigH / 16 * (0.6 + comp.hash(index * 3.1) * 0.7); clip: true
                    visible: comp.hash(index * 5 + Math.floor(comp.t * 16)) < 0.35 + 0.65 * (1 - comp.gl)
                    ShaderEffect { property variant source: corpo; x: 120 + faixa.deslize; y: -faixa.y0; width: comp.rigW; height: comp.rigH }
                }
            }
        }
    }
    // a linha de neon do teleporte (e faísquinhas)
    Item {
        readonly property real c: comp.colapso
        visible: c > 0.5 && comp.st !== "fora"
        opacity: (c - 0.5) * 2
        x: comp.usaLado ? comp.px : comp.px; y: comp.usaLado ? comp.py : comp.rigY + 1150 * comp.s
        Rectangle { x: -170 * parent.c * comp.s / 0.2; y: -3; width: 340 * parent.c * comp.s / 0.2; height: 6; radius: 3; color: "#ffffff" }
        Rectangle { x: -200 * parent.c * comp.s / 0.2; y: -7; width: 400 * parent.c * comp.s / 0.2; height: 14; radius: 7; color: "#ff1f55"; opacity: 0.6; z: -1 }
        Rectangle { x: -230 * parent.c * comp.s / 0.2; y: -12; width: 460 * parent.c * comp.s / 0.2; height: 24; radius: 12; color: "#9b2cff"; opacity: 0.25; z: -2 }
        Repeater { model: 10; Rectangle { width: 6; height: 6; color: index % 2 ? "#00f866" : "#ff1f55"
            x: (comp.hash(index + Math.floor(comp.t * 30)) - 0.5) * 380; y: (comp.hash(index * 3 + Math.floor(comp.t * 30)) - 0.5) * 50 } }
    }

    // a entrada grandona (só existe enquanto acontece)
    Loader {
        anchors.fill: parent
        z: 5
        active: comp.grandona
        sourceComponent: EntradaGrande {
            t: comp.tGrande
            alvoX: comp.grandeAlvo[0]; alvoY: comp.grandeAlvo[1]
            fala: comp.modoFala === "falando" ? comp.nivelFala : 0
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
            var texto = comp.st === "segura" || comp.st === "caindo" || comp.gl > 0.3 ? "" : comp.legendaAgora()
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
