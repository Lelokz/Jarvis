import QtQuick

// Produtos lado a lado entrando um depois do outro; o `vencedor` (índice)
// acende em ouro com o `selo`. `produtos`: lista de objetos com os campos do Produto.
Item {
    id: c
    property string titulo: ""
    property var produtos: []
    property int vencedor: -1
    property string selo: "Melhor custo-benefício"
    property real largura: 320
    implicitWidth: Math.max(linha.width, tit.implicitWidth); implicitHeight: (titulo !== "" ? tit.height + 34 : 18) + linha.height
    Titulo { id: tit; visible: c.titulo !== ""; texto: c.titulo }
    Row {
        id: linha
        y: c.titulo !== "" ? tit.height + 34 : 18
        spacing: 26
        Repeater {
            model: c.produtos
            Entrada {
                atraso: index * 260; de: 60
                Produto {
                    largura: c.largura; atraso: index * 260
                    nome: modelData.nome || ""; foto: modelData.foto || ""; preco: modelData.preco || 0
                    precoAntigo: modelData.precoAntigo || 0; loja: modelData.loja || ""; entrega: modelData.entrega || ""
                    nota: modelData.nota || 0; avaliacoes: modelData.avaliacoes || 0; pontos: modelData.pontos || []
                    vencedor: index === c.vencedor; selo: index === c.vencedor ? c.selo : (modelData.selo || "")
                }
            }
        }
    }
}
