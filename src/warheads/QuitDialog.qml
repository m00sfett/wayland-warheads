import QtQuick

// Asked before quitting throws the match away. Reads `win` and `view` from main.qml.

Item {
    anchors.fill: parent
    visible: view.askQuit

    MouseArea {   // while asking, nothing behind the dialog takes clicks; a click outside keeps playing
        z: 10
        anchors.fill: parent
        onClicked: view.cancelQuit()
    }
    Rectangle {   // quit? asked before the match is thrown away
        id: quitAsk
        z: 11      // above the nuke flash, which the pause freezes
        anchors.centerIn: parent
        width: 380; height: 150; radius: 12
        color: win.bedrock
        border.color: win.seam
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 22
            text: "Quit Wayland Warheads?"
            color: win.ink
            font.family: uiFont; font.pixelSize: 20; font.weight: Font.DemiBold
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 64
            spacing: 12
            Repeater {
                model: [{ label: "Keep playing", quit: false }, { label: "Quit", quit: true }]
                delegate: Rectangle {
                    id: qbtn
                    required property var modelData
                    width: 150; height: 36; radius: 7
                    color: qbtn.modelData.quit ? (qMouse.containsMouse ? "#c8402e" : "#a8301f")
                                               : (qMouse.containsMouse ? win.wellHover : win.well)
                    Text {
                        anchors.centerIn: parent
                        text: qbtn.modelData.label
                        color: win.ink
                        font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                    }
                    MouseArea {
                        id: qMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: qbtn.modelData.quit ? view.quit() : view.cancelQuit()
                    }
                }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 114
            text: "Enter quits · Esc keeps playing"
            color: win.inkSoft
            font.family: uiFont; font.pixelSize: 12
        }
    }
}
