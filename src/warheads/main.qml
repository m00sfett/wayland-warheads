import QtQuick
import QtQuick.Window
import QtQuick.Effects
import org.kde.layershell 1.0 as LayerShell
import Warheads 1.0

Window {
    id: win
    visible: false
    color: "transparent"
    title: "Wayland Warheads"
    LayerShell.Window.scope: "wayland-warheads"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                               | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: 0  // 0 = respect the panel's reserved space: sit on top of the taskbar
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityOnDemand

    readonly property var hud: view.hud
    readonly property var opts: view.settings

    // Palette: the HUD is the bedrock under the dirt; amber is the fire of the shells.
    readonly property color bedrock: "#1b130c"
    readonly property color seam: "#4a3524"
    readonly property color well: "#2e2217"
    readonly property color wellHover: "#3d2d1f"
    readonly property color ink: "#f3e7d3"
    readonly property color inkSoft: "#bba78b"
    readonly property color amber: "#ffc24a"

    component Label: Text {
        color: win.inkSoft
        font.family: uiFont
        font.pixelSize: 11
        font.weight: Font.DemiBold
        font.letterSpacing: 1.3
        font.capitalization: Font.AllUppercase
    }
    component Value: Text {
        color: win.ink
        font.family: uiFont
        font.pixelSize: 20
        font.weight: Font.DemiBold
        font.features: { "tnum": 1 }
    }
    component Meter: Rectangle {   // hp / fuel bar
        property real value: 1
        property color fill: win.ink
        height: 8
        radius: height / 2
        color: "#0e0905"
        border.color: "#3b2a1c"
        Rectangle {
            x: 1; y: 1
            height: parent.height - 2
            radius: height / 2
            width: Math.max(height, (parent.width - 2) * Math.max(0, Math.min(1, parent.value)))
            color: parent.fill
            Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        }
    }

    Item {
        id: content
        anchors.fill: parent
        property real lift: win.hud.panelOffset || 0
        Behavior on lift { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        anchors.bottomMargin: lift

        Item {
            id: stage
            x: win.hud.shakeX || 0
            y: win.hud.shakeY || 0
            width: parent.width
            height: parent.height - hudHeight
            TerrainView { objectName: "terrain"; anchors.fill: parent }
            GameView { id: view; objectName: "view"; anchors.fill: parent; focus: true }
        }

        Text {   // fast-forward offer once only CPUs are left
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.3 - height - 8
            visible: !!win.hud.ffHint
            text: win.hud.ffHint || ""
            color: win.amber
            font.family: uiFont
            font.pixelSize: 20
            font.weight: Font.DemiBold
            style: Text.Raised
            styleColor: "#5a3a10"
        }

        // round result, centered in the sky
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.3
            spacing: 6
            visible: !!win.hud.message
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: win.hud.message || ""
                color: win.amber
                font.family: uiFont
                font.pixelSize: win.hud.over ? 64 : 44
                font.weight: Font.DemiBold
                style: Text.Raised
                styleColor: "#5a3a10"
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !!win.hud.over
                text: "Next round starts in a moment · N skips"
                color: win.ink
                font.family: uiFont
                font.pixelSize: 16
                style: Text.Outline
                styleColor: "#80000000"
            }
        }

        // ---------------------------------------------------------------- HUD
        Rectangle {
            id: bar
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: hudHeight
            color: Qt.rgba(win.bedrock.r, win.bedrock.g, win.bedrock.b, 0.95)
            Rectangle { width: parent.width; height: 1; color: win.seam }

            // left: you
            Row {
                id: left
                anchors.left: parent.left
                anchors.leftMargin: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 26

                Column {
                    spacing: 5
                    anchors.verticalCenter: parent.verticalCenter
                    Row {
                        spacing: 8
                        Rectangle {
                            width: 7; height: 7; radius: 4
                            anchors.verticalCenter: parent.verticalCenter
                            color: win.hud.meTurn ? win.amber : "transparent"
                            border.color: win.hud.meTurn ? win.amber : win.seam
                        }
                        Text {
                            text: win.hud.me ? win.hud.me.name : ""
                            color: win.hud.me ? win.hud.me.color : win.ink
                            font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                        }
                        Text {
                            text: win.hud.me ? win.hud.me.hp : ""
                            color: win.ink
                            font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            font.features: { "tnum": 1 }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: win.hud.me ? (win.hud.me.team ? "Team " + win.hud.me.team + " · " : "")
                                  + win.hud.me.score + (win.hud.me.score === 1 ? " win" : " wins") : ""
                            color: win.inkSoft
                            font.family: uiFont; font.pixelSize: 12; font.weight: Font.DemiBold
                        }
                    }
                    Meter {
                        width: 150
                        value: win.hud.me ? win.hud.me.hp / 100 : 0
                        fill: win.hud.me && win.hud.me.hp > 30 ? win.hud.me.color : win.amber
                    }
                }

                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Label { text: "Angle" }
                    Value { text: (win.hud.angle !== undefined ? win.hud.angle : 0) + "°" }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Label { text: "Power" }
                    Value { text: win.hud.power !== undefined ? win.hud.power : 0 }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 7
                    Label { text: "Fuel" }
                    Meter { width: 64; height: 6; value: win.hud.fuel || 0; fill: win.inkSoft }
                }

                // weapon slots
                Row {
                    spacing: 6
                    anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: win.hud.weapons || []
                        delegate: Rectangle {
                            id: slot
                            required property var modelData
                            required property int index
                            readonly property bool active: win.hud.weapon === index
                            width: 76; height: 38; radius: 6
                            opacity: modelData.locked ? 0.42 : (modelData.empty ? 0.55 : 1)
                            color: active ? Qt.rgba(1, 0.76, 0.29, 0.16)
                                          : (hover.containsMouse && !modelData.locked ? win.wellHover : win.well)
                            border.color: active ? win.amber : "transparent"
                            border.width: 1.5
                            Text {
                                x: 7; y: 4
                                text: slot.modelData.key
                                color: slot.active ? win.amber : win.inkSoft
                                font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                            }
                            Row {
                                anchors.right: parent.right; anchors.rightMargin: 7; y: 4
                                spacing: 4
                                Item {   // padlock
                                    visible: slot.modelData.locked
                                    width: 7; height: 10
                                    Rectangle {
                                        width: 6; height: 6; radius: 3; x: 0.5
                                        color: "transparent"; border.color: win.inkSoft; border.width: 1.3
                                    }
                                    Rectangle { y: 3.5; width: 7; height: 6; radius: 1.2; color: win.inkSoft }
                                }
                                Text {
                                    text: slot.modelData.locked ? slot.modelData.need : slot.modelData.ammo
                                    color: win.inkSoft
                                    font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                                }
                            }
                            Text {
                                x: 7; anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                                text: slot.modelData.name
                                color: slot.active ? win.amber : win.ink
                                font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                            }
                            MouseArea {
                                id: hover
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: slot.modelData.locked ? Qt.ArrowCursor : Qt.PointingHandCursor
                                onClicked: view.selectWeapon(slot.index)
                            }
                        }
                    }
                }
            }

            // center: wind, score, menu
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                // the minimize button hangs off the right end without moving wind and round
                anchors.horizontalCenterOffset: view.canMinimize ? (38 + spacing) / 2 : 0
                anchors.verticalCenter: parent.verticalCenter
                spacing: 30

                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4
                    Label { text: "Wind"; anchors.horizontalCenter: parent.horizontalCenter }
                    Row {
                        spacing: 8
                        anchors.horizontalCenter: parent.horizontalCenter
                        Item {   // arrow: length = strength, direction = sign
                            width: 70; height: 14
                            anchors.verticalCenter: parent.verticalCenter
                            readonly property real w: win.hud.wind || 0
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                height: 3; radius: 1.5
                                width: Math.max(4, Math.abs(parent.w) * 52)
                                x: parent.w >= 0 ? parent.width / 2 - 4 : parent.width / 2 + 4 - width
                                color: "#9ad0ff"
                            }
                            Canvas {
                                id: head
                                width: 10; height: 12
                                anchors.verticalCenter: parent.verticalCenter
                                readonly property real w: parent.w
                                x: w >= 0 ? parent.width / 2 - 4 + Math.max(4, Math.abs(w) * 52) - 3
                                          : parent.width / 2 + 4 - Math.max(4, Math.abs(w) * 52) - 7
                                rotation: w >= 0 ? 0 : 180
                                onPaint: {
                                    var c = getContext("2d");
                                    c.reset();
                                    c.fillStyle = "#9ad0ff";
                                    c.beginPath(); c.moveTo(0, 0); c.lineTo(10, 6); c.lineTo(0, 12); c.closePath();
                                    c.fill();
                                }
                            }
                        }
                        Text {
                            text: win.hud.windText || "0.0"
                            color: win.ink
                            font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            font.features: { "tnum": 1 }
                        }
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: win.hud.windNext || ""
                        color: win.inkSoft
                        font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                    }
                }

                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Round"
                    }
                    Value {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: win.hud.round || 1
                        font.pixelSize: 22
                    }
                }

                Rectangle {   // options button (slider icon)
                    id: menuButton
                    width: 38; height: 34; radius: 7
                    anchors.verticalCenter: parent.verticalCenter
                    color: view.menuOpen ? Qt.rgba(1, 0.76, 0.29, 0.16) : (mb.containsMouse ? win.wellHover : win.well)
                    border.color: view.menuOpen ? win.amber : "transparent"
                    border.width: 1.5
                    Repeater {
                        model: [0.3, 0.68, 0.45]
                        delegate: Item {
                            required property real modelData
                            required property int index
                            x: 9; y: 9 + index * 7; width: 20; height: 2
                            Rectangle { anchors.fill: parent; radius: 1; color: view.menuOpen ? win.amber : win.ink }
                            Rectangle {
                                width: 6; height: 6; radius: 3
                                anchors.verticalCenter: parent.verticalCenter
                                x: parent.width * modelData - 3
                                color: menuButton.color
                                border.color: view.menuOpen ? win.amber : win.ink
                                border.width: 1.5
                            }
                        }
                    }
                    MouseArea {
                        id: mb
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: view.toggleMenu()
                    }
                }

                Rectangle {   // minimize to the tray
                    visible: view.canMinimize
                    width: 38; height: 34; radius: 7
                    anchors.verticalCenter: parent.verticalCenter
                    color: minMouse.containsMouse ? win.wellHover : win.well
                    Rectangle {
                        x: 11; y: 22; width: 16; height: 3; radius: 1.5
                        color: win.ink
                    }
                    MouseArea {
                        id: minMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: view.setMinimized(true)
                    }
                }
            }

            // right: everyone else
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 22
                Repeater {
                    model: win.hud.tanks || []
                    delegate: Column {
                        id: foe
                        required property var modelData
                        spacing: 5
                        opacity: modelData.alive ? 1 : 0.45
                        Row {
                            spacing: 7
                            anchors.right: parent.right
                            Rectangle {
                                width: 7; height: 7; radius: 4
                                anchors.verticalCenter: parent.verticalCenter
                                color: foe.modelData.active ? win.amber : "transparent"
                                border.color: foe.modelData.active ? win.amber : win.seam
                            }
                            Text {
                                text: foe.modelData.name
                                color: foe.modelData.color
                                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            }
                            Text {
                                text: foe.modelData.hp
                                color: win.ink
                                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                                font.features: { "tnum": 1 }
                            }
                        }
                        Row {
                            spacing: 7
                            anchors.right: parent.right
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: foe.modelData.thinking ? "aiming" : (foe.modelData.weapon || foe.modelData.level)
                                color: foe.modelData.thinking || foe.modelData.weapon ? win.amber : win.inkSoft
                                font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                                SequentialAnimation on opacity {
                                    running: foe.modelData.thinking
                                    loops: Animation.Infinite
                                    onRunningChanged: if (!running) foeTag.opacity = 1
                                    NumberAnimation { from: 1; to: 0.35; duration: 600; easing.type: Easing.InOutSine }
                                    NumberAnimation { from: 0.35; to: 1; duration: 600; easing.type: Easing.InOutSine }
                                }
                                id: foeTag
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: foe.modelData.score + "W"
                                color: win.inkSoft
                                font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                                font.features: { "tnum": 1 }
                            }
                            Meter {
                                anchors.verticalCenter: parent.verticalCenter
                                width: (win.hud.tanks || []).length > 1 ? 70 : 120
                                value: foe.modelData.hp / 100
                                fill: foe.modelData.hp > 30 ? foe.modelData.color : win.amber
                            }
                        }
                    }
                }
            }
        }

        // ---------------------------------------------------------- options
        Item {
            id: panel
            width: view.menuPage === "players" ? 780 : 620
            height: sheet.height
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: bar.top
            anchors.bottomMargin: 14 - (1 - opacity) * 16
            // shrinks to fit on short screens instead of reaching above the top edge
            transformOrigin: Item.Bottom
            scale: Math.min(1, (bar.y - 24) / Math.max(1, height))
            opacity: view.menuOpen ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

            MultiEffect {
                source: sheet
                anchors.fill: sheet
                shadowEnabled: true
                shadowColor: "#c0000000"
                shadowBlur: 0.9
                shadowVerticalOffset: 10
            }
            Rectangle {
                id: sheet
                width: parent.width
                height: col.height + 36
                radius: 12
                color: win.bedrock
                border.color: win.seam

                Column {
                    id: col
                    x: 22; y: 18
                    width: parent.width - 44
                    spacing: 4

                    Item {
                        width: parent.width; height: 34
                        Text {
                            text: view.menuPage === "controls" ? "Controls" : (view.menuPage === "players" ? "Players" : "Options")
                            color: win.ink
                            font.family: uiFont; font.pixelSize: 22; font.weight: Font.DemiBold
                        }
                        Text {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: "Game paused · Esc closes"
                            color: win.inkSoft
                            font.family: uiFont; font.pixelSize: 13
                        }
                    }

                    Repeater {
                        model: view.menuPage === "main" ? view.menuModel : []
                        delegate: Rectangle {
                            id: row
                            required property var modelData
                            required property int index
                            readonly property bool current: view.menuRow === index
                            readonly property bool isAction: ["new", "quit", "controls", "players"].indexOf(modelData.key) >= 0
                            width: col.width
                            height: 40
                            radius: 7
                            color: current ? win.well : "transparent"

                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onEntered: view.setMenuRow(row.index)
                                onClicked: {
                                    if (row.modelData.key === "new") view.newMatch()
                                    else if (row.modelData.key === "quit") view.requestQuit()
                                    else if (row.modelData.key === "controls") view.openControls()
                                    else if (row.modelData.key === "players") view.openPlayers()
                                }
                                cursorShape: row.isAction ? Qt.PointingHandCursor : Qt.ArrowCursor
                            }

                            Text {
                                x: 12
                                anchors.verticalCenter: parent.verticalCenter
                                text: row.modelData.label
                                color: row.current ? win.amber : (row.isAction ? win.ink : win.inkSoft)
                                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            }
                            Text {
                                x: 112
                                anchors.verticalCenter: parent.verticalCenter
                                visible: row.modelData.nextRound && (win.hud.pending || []).indexOf(row.modelData.key) >= 0
                                text: row.modelData.pendingText
                                color: win.amber
                                font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                                font.letterSpacing: 1; font.capitalization: Font.AllUppercase
                            }

                            // segmented choices
                            Row {
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 4
                                visible: row.modelData.choices.length > 0
                                Repeater {
                                    model: row.modelData.choices
                                    delegate: Rectangle {
                                        id: seg
                                        required property var modelData
                                        readonly property bool on: win.opts[row.modelData.key] === modelData.value
                                        width: Math.max(62, segText.implicitWidth + 22)
                                        height: 30; radius: 6
                                        color: on ? win.amber : (segMouse.containsMouse ? win.wellHover : "#22180f")
                                        Text {
                                            id: segText
                                            anchors.centerIn: parent
                                            text: seg.modelData.text
                                            color: seg.on ? win.bedrock : win.ink
                                            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                                        }
                                        MouseArea {
                                            id: segMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onEntered: view.setMenuRow(row.index)
                                            onClicked: view.setOption(row.modelData.key, seg.modelData.value)
                                        }
                                    }
                                }
                            }

                            // volume
                            Row {
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 12
                                visible: row.modelData.key === "volume"
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: win.opts.mute ? "Muted" : win.opts.volume + "%"
                                    color: win.ink
                                    font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                                    font.features: { "tnum": 1 }
                                }
                                Item {
                                    id: track
                                    width: 220; height: 30
                                    Rectangle {
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: parent.width; height: 6; radius: 3
                                        color: "#0e0905"; border.color: "#3b2a1c"
                                        Rectangle {
                                            height: parent.height; radius: 3
                                            width: parent.width * win.opts.volume / 100
                                            color: win.opts.mute ? win.inkSoft : win.amber
                                        }
                                    }
                                    Rectangle {
                                        width: 16; height: 16; radius: 8
                                        anchors.verticalCenter: parent.verticalCenter
                                        x: (parent.width - width) * win.opts.volume / 100
                                        color: win.ink
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        function setFrom(mx) {
                                            view.setOption("volume", Math.round(Math.max(0, Math.min(1, mx / width)) * 100))
                                        }
                                        onPressed: (m) => setFrom(m.x)
                                        onPositionChanged: (m) => { if (pressed) setFrom(m.x) }
                                        onEntered: view.setMenuRow(row.index)
                                    }
                                }
                                Rectangle {
                                    width: muteText.implicitWidth + 22; height: 30; radius: 6
                                    color: win.opts.mute ? win.amber : (muteMouse.containsMouse ? win.wellHover : "#22180f")
                                    Text {
                                        id: muteText
                                        anchors.centerIn: parent
                                        text: "Mute  M"
                                        color: win.opts.mute ? win.bedrock : win.ink
                                        font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                                    }
                                    MouseArea {
                                        id: muteMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: view.setOption("mute", !win.opts.mute)
                                    }
                                }
                            }

                            Text {
                                anchors.right: parent.right
                                anchors.rightMargin: 14
                                anchors.verticalCenter: parent.verticalCenter
                                visible: row.isAction && row.current
                                text: "Enter"
                                color: win.inkSoft
                                font.family: uiFont; font.pixelSize: 13
                            }
                        }
                    }

                    // ------------------------------------------------ players page
                    Repeater {
                        model: view.menuPage === "players" ? view.playersModel : []
                        delegate: Rectangle {
                            id: prow
                            required property var modelData
                            required property int index
                            readonly property bool current: view.playersRow === index
                            readonly property bool editing: view.renaming === index
                            readonly property bool off: modelData.kind === "off"
                            width: col.width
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
                            width: col.width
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

                    // ------------------------------------------------ controls page
                    Repeater {
                        model: view.menuPage === "controls" ? view.controlsModel : []
                        delegate: Rectangle {
                            id: crow
                            required property var modelData
                            required property int index
                            readonly property bool current: view.controlsRow === index
                            readonly property bool grabbing: view.capturing === modelData.action
                            width: col.width
                            height: 36
                            radius: 7
                            color: current ? win.well : "transparent"
                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onEntered: view.setControlsRow(crow.index)
                            }
                            Text {
                                x: 12
                                anchors.verticalCenter: parent.verticalCenter
                                text: crow.modelData.label
                                color: crow.current ? win.amber : win.inkSoft
                                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            }
                            Row {
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 4
                                Repeater {
                                    model: crow.modelData.keys
                                    delegate: Rectangle {
                                        id: chip
                                        required property var modelData
                                        height: 28; radius: 6
                                        width: chipText.implicitWidth + 40
                                        color: chipMouse.containsMouse ? win.wellHover : "#22180f"
                                        border.color: win.seam
                                        Text {
                                            id: chipText
                                            x: 11
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: chip.modelData.name
                                            color: win.ink
                                            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                                        }
                                        Item {   // remove cross
                                            anchors.right: parent.right; anchors.rightMargin: 9
                                            anchors.verticalCenter: parent.verticalCenter
                                            width: 10; height: 10
                                            opacity: chipMouse.containsMouse ? 1 : 0.55
                                            Rectangle { anchors.centerIn: parent; width: 12; height: 1.6; radius: 1; rotation: 45; color: win.inkSoft }
                                            Rectangle { anchors.centerIn: parent; width: 12; height: 1.6; radius: 1; rotation: -45; color: win.inkSoft }
                                        }
                                        MouseArea {
                                            id: chipMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onEntered: view.setControlsRow(crow.index)
                                            onClicked: view.removeKey(crow.modelData.action, chip.modelData.code)
                                        }
                                    }
                                }
                                Rectangle {   // add / waiting for a key
                                    id: addBtn
                                    height: 28; radius: 6
                                    width: addText.implicitWidth + 22
                                    color: crow.grabbing ? win.amber : (addMouse.containsMouse ? win.wellHover : "transparent")
                                    border.color: crow.grabbing ? win.amber : win.seam
                                    Text {
                                        id: addText
                                        anchors.centerIn: parent
                                        text: crow.grabbing ? "Press a key · Esc cancels" : "Add key"
                                        color: crow.grabbing ? win.bedrock : win.inkSoft
                                        font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                                    }
                                    SequentialAnimation on opacity {
                                        running: crow.grabbing
                                        loops: Animation.Infinite
                                        onRunningChanged: if (!running) addBtn.opacity = 1
                                        NumberAnimation { from: 1; to: 0.6; duration: 500; easing.type: Easing.InOutSine }
                                        NumberAnimation { from: 0.6; to: 1; duration: 500; easing.type: Easing.InOutSine }
                                    }
                                    MouseArea {
                                        id: addMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onEntered: view.setControlsRow(crow.index)
                                        onClicked: view.startCapture(crow.modelData.action)
                                    }
                                }
                            }
                        }
                    }
                    Repeater {
                        model: view.menuPage === "controls" ? [{ label: "Reset to defaults", act: "reset" },
                                                               { label: "Back", act: "back" }] : []
                        delegate: Rectangle {
                            id: arow
                            required property var modelData
                            required property int index
                            readonly property int rowIndex: view.controlsModel.length + index
                            readonly property bool current: view.controlsRow === rowIndex
                            width: col.width
                            height: 36
                            radius: 7
                            color: current ? win.well : "transparent"
                            Text {
                                x: 12
                                anchors.verticalCenter: parent.verticalCenter
                                text: arow.modelData.label
                                color: arow.current ? win.amber : win.ink
                                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                            }
                            Text {
                                anchors.right: parent.right; anchors.rightMargin: 14
                                anchors.verticalCenter: parent.verticalCenter
                                visible: arow.current
                                text: "Enter"
                                color: win.inkSoft
                                font.family: uiFont; font.pixelSize: 13
                            }
                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onEntered: view.setControlsRow(arow.rowIndex)
                                onClicked: arow.modelData.act === "reset" ? view.resetKeys() : view.closeControls()
                            }
                        }
                    }
                    Text {
                        visible: view.menuPage === "controls" && view.keyNote !== ""
                        topPadding: 6
                        text: view.keyNote
                        color: win.amber
                        font.family: uiFont; font.pixelSize: 13; font.weight: Font.DemiBold
                    }

                    Text {
                        topPadding: 10
                        text: view.menuPage === "controls"
                              ? "↑ ↓ choose   Enter add key   Backspace remove last   Esc back   Shift aims faster   Esc and 1–9 are fixed"
                              : view.menuPage === "players"
                              ? "↑ ↓ choose   ← → Human, CPU skill or Off   T team   Enter rename   Changes start with a new match   Esc back"
                              : "↑ ↓ choose   ← → change   Enter confirm   1–9 or Tab weapons   Esc close"
                        color: win.inkSoft
                        font.family: uiFont; font.pixelSize: 12
                    }
                }
            }
        }
    }

    MouseArea {   // while asking, nothing behind the dialog takes clicks; a click outside keeps playing
        z: 10
        anchors.fill: parent
        visible: view.askQuit
        onClicked: view.cancelQuit()
    }

    Rectangle {   // quit? asked before the match is thrown away
        id: quitAsk
        z: 11      // above the nuke flash, which the pause freezes
        visible: view.askQuit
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

    Rectangle {   // nuke flash over the whole screen
        anchors.fill: parent
        color: "#fffbe8"
        opacity: win.hud.flash || 0
        visible: opacity > 0
    }
}
