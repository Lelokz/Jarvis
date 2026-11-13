import QtQuick

// Um título grande que se escreve letra por letra, com um traço aceso embaixo.
Item {
    id: t
    property string texto: ""
    property string sub: ""
    property real tamanho: 34
    property int n: 0
    TextMetrics { id: medida; text: t.texto; font.family: Estilo.familia; font.pixelSize: t.tamanho; font.weight: Font.Bold }
    implicitWidth: Math.max(medida.advanceWidth, st.implicitWidth); implicitHeight: col.height
    NumberAnimation on n { from: 0; to: t.texto.length; duration: Math.min(900, t.texto.length * 35) }
    Column {
        id: col; spacing: 6
        Text { text: t.texto.slice(0, t.n); color: Estilo.texto; font.family: Estilo.familia; font.pixelSize: t.tamanho; font.weight: Font.Bold }
        Rectangle { height: 3; radius: 2; color: Estilo.cor; width: 0
            NumberAnimation on width { to: Math.min(160, medida.advanceWidth); duration: 700; easing.type: Easing.OutCubic } }
        Text { id: st; visible: t.sub !== ""; text: t.sub; color: Estilo.medio; font.family: Estilo.familia; font.pixelSize: t.tamanho * 0.48
               opacity: 0; NumberAnimation on opacity { to: 1; duration: 600 } }
    }
}
