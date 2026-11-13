import QtQuick

// O fundo das peças: vidro escuro com a borda acesa na cor da persona.
Item {
    id: v
    property color cor: Estilo.cor
    property real raio: 22
    property real acesa: 0.35            // força da borda/brilho (0..1)
    default property alias conteudo: dentro.data
    // brilho de fora (camadas, sem efeito gráfico: leve)
    Repeater {
        model: 4
        Rectangle {
            anchors.fill: parent; anchors.margins: -(index + 1) * 3
            radius: v.raio + (index + 1) * 3
            color: "transparent"
            border.width: 3; border.color: Estilo.brilho(v.cor, v.acesa * 0.10 * (4 - index) / 4)
        }
    }
    Rectangle {
        anchors.fill: parent; radius: v.raio
        gradient: Gradient {
            GradientStop { position: 0; color: Estilo.fundo2 }
            GradientStop { position: 1; color: Estilo.fundo }
        }
        border.width: 1.5; border.color: Estilo.brilho(v.cor, 0.25 + v.acesa * 0.6)
    }
    Item { id: dentro; anchors.fill: parent }
}
