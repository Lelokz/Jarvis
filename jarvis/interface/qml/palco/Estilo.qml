pragma Singleton
import QtQuick

// O jeito do palco (13/11/2026): as peças que a NOVA usa pra mostrar coisa na
// tela do Léo no Modo Ajudante. A cor segue a persona (Friday rosa, Jarvis azul).
QtObject {
    property color cor: "#4da3ff"
    readonly property color fundo: "#e60b0e14"
    readonly property color fundo2: "#f0141a24"
    readonly property color texto: "#eef2f8"
    readonly property color medio: "#b9c1cf"
    readonly property color fraco: "#7e879b"
    readonly property color traco: "#2a3446"
    readonly property color bom: "#38d39f"
    readonly property color ruim: "#ff6b6b"
    readonly property color ouro: "#ffc94d"
    readonly property string familia: "Inter Variable"
    function brilho(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function reais(v) {
        var s = Math.round(v * 100) / 100
        var inteiro = Math.floor(s), cent = Math.round((s - inteiro) * 100)
        var t = inteiro.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".")
        return "R$ " + t + "," + (cent < 10 ? "0" : "") + cent
    }
}
