import QtQuick

// The players page: who plays each slot, their team and name.
// Reads `win` and `view` from main.qml.

Column {
    id: page
    width: parent.width
    spacing: 4
    visible: view.menuPage === "players"

    Repeater {
        model: view.menuPage === "players" ? view.playersModel : []
        delegate: Rectangle {
            id: prow
            required property var modelData
            required property int index
            readonly property bool current: view.playersRow === index
            readonly property bool editing: view.renaming === index
            readonly property bool off: modelData.kind === "off"
            width: page.width
            height: 44
            radius: 7
            color: current ? win.well : "transparent"
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                onEntered: view.setPlayersRow(prow.index)
            }
            Rectangle {   // tank colour
                x: 12; width: 12; height: 12; radius: 3
                anchors.verticalCenter: parent.verticalCenter
                color: prow.modelData.color
                opacity: prow.off ? 0.35 : 1
            }
            Rectangle {   // name, click to rename
                x: 32
                width: 150; height: 30; radius: 6
                anchors.verticalCenter: parent.verticalCenter
                color: prow.editing ? "#0e0905" : (nameMouse.containsMouse ? win.wellHover : "transparent")
                border.color: prow.editing ? win.amber : "transparent"
                Text {
                    id: nameText
                    x: 9
                    anchors.verticalCenter: parent.verticalCenter
                    text: prow.modelData.name
                    color: prow.off ? win.inkSoft : (prow.current ? win.amber : win.ink)
                    font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                }
                Rectangle {   // caret
                    visible: prow.editing
                    x: nameText.x + nameText.implicitWidth + 2
                    width: 2; height: 18
                    anchors.verticalCenter: parent.verticalCenter
                    color: win.amber
                    SequentialAnimation on opacity {
                        running: prow.editing
                        loops: Animation.Infinite
                        NumberAnimation { from: 1; to: 0; duration: 500 }
                        NumberAnimation { from: 0; to: 1; duration: 500 }
                    }
                }
                MouseArea {
                    id: nameMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.IBeamCursor
                    onEntered: view.setPlayersRow(prow.index)
                    onClicked: view.startRename(prow.index)
                }
            }
            Text {   // this player's drive keys, needed to dodge
                x: 190
                anchors.verticalCenter: parent.verticalCenter
                visible: prow.modelData.kind === "human"
                text: prow.modelData.keys
                color: win.inkSoft
                font.family: uiFont; font.pixelSize: 12; font.weight: Font.DemiBold
            }
            Rectangle {   // team, click or T to switch
                x: 250
                visible: prow.modelData.teams
                width: 64; height: 30; radius: 6
                anchors.verticalCenter: parent.verticalCenter
                opacity: prow.off ? 0.35 : 1
                color: prow.modelData.team === "A" ? "#78beff" : "#ff8c6e"
                border.color: teamMouse.containsMouse ? win.ink : "transparent"
                Text {
                    anchors.centerIn: parent
                    text: "Team " + prow.modelData.team
                    color: win.bedrock
                    font.family: uiFont; font.pixelSize: 14; font.weight: Font.Bold
                }
                MouseArea {
                    id: teamMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: view.setPlayersRow(prow.index)
                    onClicked: view.toggleTeam(prow.index)
                }
            }
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Repeater {
                    model: prow.modelData.kinds
                    delegate: Rectangle {
                        id: kseg
                        required property var modelData
                        readonly property bool on: prow.modelData.kind === modelData.value
                        width: ksegText.implicitWidth + 18
                        height: 30; radius: 6
                        opacity: modelData.disabled ? 0.35 : 1
                        color: on ? win.amber : (ksegMouse.containsMouse && !modelData.disabled ? win.wellHover : "#22180f")
                        Text {
                            id: ksegText
                            anchors.centerIn: parent
                            text: kseg.modelData.text
                            color: kseg.on ? win.bedrock : win.ink
                            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        MouseArea {
                            id: ksegMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: kseg.modelData.disabled ? Qt.ArrowCursor : Qt.PointingHandCursor
                            onEntered: view.setPlayersRow(prow.index)
                            onClicked: view.setPlayerKind(prow.index, kseg.modelData.value)
                        }
                    }
                }
            }
        }
    }
    Repeater {
        model: view.menuPage === "players" ? [{ label: "Start new match with these players", act: "new" },
                                              { label: "Back", act: "back" }] : []
        delegate: Rectangle {
            id: parow
            required property var modelData
            required property int index
            readonly property int rowIndex: view.playersModel.length + index
            readonly property bool current: view.playersRow === rowIndex
            width: page.width
            height: 36
            radius: 7
            color: current ? win.well : "transparent"
            Text {
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                text: parow.modelData.label
                color: parow.current ? win.amber : win.ink
                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
            }
            Text {
                x: 280
                anchors.verticalCenter: parent.verticalCenter
                visible: parow.modelData.act === "new" && view.playersPending
                text: "changes waiting"
                color: win.amber
                font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                font.letterSpacing: 1; font.capitalization: Font.AllUppercase
            }
            Text {
                anchors.right: parent.right; anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                visible: parow.current
                text: "Enter"
                color: win.inkSoft
                font.family: uiFont; font.pixelSize: 13
            }
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: view.setPlayersRow(parow.rowIndex)
                onClicked: parow.modelData.act === "new" ? view.newMatch() : view.closePage()
            }
        }
    }
}
