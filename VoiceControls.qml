import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons

// Closing discards inline drafts; ordinary Talk is controlled independently.
PanelWindow {
  id: root
  property var voiceState: ({})
  property bool current: false
  property bool configured: false
  property bool busy: false
  signal execute(string command)
  signal selectDestination(string id)
  signal showAnswer()
  signal showAudio()
  signal showHold()
  signal checkSetup()
  property string report: ""
  visible: false
  property string reviewPath: ""
  property bool localMode: false
  property string draftPhase: ""
  property string draftTarget: ""
  property string decoderName: "Local dictation"
  property string draftNote: ""
  readonly property bool drafting: draftPhase !== ""
  function discard() {
    draftPhase = ""
    draftTarget = ""
    draftSocket.connected = false
  }
  function transmit(data) {
    if (!draftSocket.connected) { discard(); return }
    draftSocket.write(JSON.stringify(data) + "\n")
    draftSocket.flush()
  }
  function advance() {
    if (draftPhase === "ready") { draftPhase = "starting"; transmit({action:"record"}) }
    else if (draftPhase === "recording") { draftPhase = "finishing"; transmit({action:"finish"}) }
    else if (draftPhase === "editing" && validText) {
      const message = editor.item.text.trim()
      draftPhase = "sending"
      transmit({action:"send", text:message})
    }
  }
  readonly property bool validText: !!editor.item && editor.item.text.trim().length > 0 && editor.item.text.length <= 4000
  onVisibleChanged: { if (visible) viewport.contentY = 0; else discard() }
  onCurrentChanged: if (!current) discard()
  onVoiceStateChanged: if (voiceState.presentation) discard()
  Timer {
    interval: 8000; running: root.draftPhase === "connecting"
    onTriggered: { root.draftNote = "Draft unavailable"; root.discard() }
  }
  Socket {
    id: draftSocket
    path: root.reviewPath
    onConnectionStateChanged: {
      if (connected && root.draftPhase === "connecting") root.transmit({command:root.localMode ? "local-assistant" : "review-inline"})
      else if (!connected && root.drafting) {
        root.draftNote = root.draftPhase === "sending" ? "Check chat before retrying" : "Draft closed"
        root.discard()
      }
    }
    parser: SplitParser {
      onRead: line => {
        if (!root.drafting) return
        try {
          const msg = JSON.parse(line)
          if (msg.phase === "ready") {
            root.draftTarget = msg.destination
            root.decoderName = msg.model === "offline_lite" ? "Superwhisper Offline Lite" : "Voxtype Whisper"
          }
          if (["ready","recording","processing","editing","waiting","speaking"].includes(msg.phase)) {
            root.draftPhase = msg.phase
            if (msg.phase === "editing") {
              editor.item.text = msg.text
              editor.item.cursorPosition = 0
              editor.item.forceActiveFocus()
            }
          } else {
            root.draftNote = msg.ok ? "" : "Draft unavailable"
            root.discard()
          }
        } catch (_) { root.discard() }
      }
    }
  }
  anchors { top: true; right: true }
  margins { top: 52; right: 18 }
  implicitWidth: 360
  implicitHeight: Math.min(content.implicitHeight + 28, 620, screen ? screen.height - 90 : 620)
  color: "transparent"
  exclusionMode: ExclusionMode.Ignore
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.keyboardFocus: draftPhase === "editing" ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
  WlrLayershell.namespace: "openclaw-voice-controls"

  readonly property bool inCall: current && voiceState.callRequested === true
  readonly property bool canActivate: current && voiceState.status === "idle" && !voiceState.reviewRequired && voiceState.companionVersion === "0.7.0"
  readonly property bool inputPending: voiceState.inputMuteRequested !== voiceState.inputMuted
  readonly property bool outputPending: voiceState.speechQuietRequested !== voiceState.speechQuiet
  function invoke(command) {
    if (!configured || (busy && command !== "stop")) return false
    if (command === "setup-check") { checkSetup(); return true }
    if (command === "mute" && (!inCall || inputPending)) return false
    if (["quiet", "resume-speech"].includes(command) && (!inCall || outputPending)) return false
    if (command === "review" || command === "local-assistant") {
      if (command === "local-assistant" && !voiceState.review?.local) return false
      if (!canActivate || !voiceState.review?.available) return false
      if (drafting || !reviewPath) return false
      localMode = command === "local-assistant"
      draftNote = ""
      viewport.contentY = 0
      draftPhase = "connecting"
      draftSocket.connected = true
      return true
    }
    if (["talk-timed", "standby-conversation"].includes(command)) {
      if (!canActivate || (command === "standby-conversation" && !voiceState.wakeAvailable)) return false
      execute(command); return true
    }
    if (!["hide-text", "show-text", "mute", "quiet", "resume-speech", "stop", "dismiss-result", "destinations"].includes(command)) return false
    execute(command)
    return true
  }
  function chooseDestination(id) {
    const destination = voiceState.destination || {};
    const choice = (voiceState.destinationChoices || []).find(value => value.id === id);
    if (!configured || busy || !current || !destination.canSwitch || destination.switching
        || !choice || choice.state !== "ready") return false
    selectDestination(id); return true
  }

  Rectangle {
    anchors.fill: parent
    radius: 14
    color: Commons.Color.notifications.background
    border.color: Commons.Color.notifications.border
    border.width: 1
    Flickable {
      id: viewport
      anchors.fill: parent
      anchors.margins: 14
      contentWidth: width
      contentHeight: content.implicitHeight
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      Column {
        id: content
        width: viewport.width
        spacing: 10
        Column {
          visible: root.drafting
          width: parent.width; spacing: 10
          Text { text: root.localMode ? "Local Voice Assistant" : "Dictate & Review"; color: Commons.Color.notifications.text; font.pixelSize: 15; font.bold: true }
          Text {
            width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: "To: " + root.draftTarget
            color: Commons.Color.notifications.text; font.pixelSize: 13
          }
          Text {
            width: parent.width; wrapMode: Text.Wrap
            text: ({connecting:"Preparing…",ready:root.decoderName + " · Microphone off",starting:"Starting…",
              recording:"Recording locally · 30 seconds max", finishing:"Finishing…", processing:"Microphone off · Transcribing…",
              editing:root.validText ? "Edit before sending" : "Enter 1–4000 characters",sending:"Checking destination…",waiting:"Sent · Waiting for reply…",speaking:"Reading reply aloud…"})[root.draftPhase] || ""
            color: Commons.Color.notifications.text; font.pixelSize: 13
          }
          Text {
            visible: root.localMode
            width: parent.width; wrapMode: Text.Wrap
            text: "Only text goes to OpenClaw. The reply plays aloud on this device."
            color: Commons.Color.notifications.text; font.pixelSize: 12
          }
          Flickable {
            id: textViewport
            width: parent.width; height: visible ? 155 : 0; clip: true
            visible: editor.active
            contentHeight: editor.item ? editor.item.height : 0
            Loader {
              id: editor
              width: parent.width
              active: root.draftPhase === "editing"
              sourceComponent: TextEdit {
                objectName: "inlineText"
                textFormat: TextEdit.PlainText
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                wrapMode: TextEdit.Wrap; selectByMouse: true
                color: Commons.Color.notifications.text; font.pixelSize: 15
                onCursorRectangleChanged: {
                  const view = textViewport
                  if (cursorRectangle.y < view.contentY) view.contentY = cursorRectangle.y
                  else if ((cursorRectangle.y + cursorRectangle.height) > view.contentY + view.height) view.contentY = (cursorRectangle.y + cursorRectangle.height) - view.height
                }
              }
            }
          }
          Row {
            spacing: 10
            Repeater {
              model: ["primary", "discard"]
              delegate: Rectangle {
                required property string modelData
                readonly property bool primary: modelData === "primary"
                width: 154; height: 44; radius: 7
                enabled: primary ? (["ready","recording"].includes(root.draftPhase) || (root.draftPhase === "editing" && root.validText)) : (root.localMode || root.draftPhase !== "sending")
                opacity: enabled ? 1 : 0.5
                color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.text
                Text {
                  id: actionText; anchors.centerIn: parent
                  text: parent.primary ? ({ready:"Record",recording:"Finish",editing:"Send"})[root.draftPhase] || "…" : (["waiting","speaking","sending"].includes(root.draftPhase) ? "Stop reply" : "Discard")
                  color: Commons.Color.notifications.text; font.pixelSize: 14
                }
                Accessible.role: Accessible.Button; Accessible.name: actionText.text
                Accessible.onPressAction: if (enabled) { if (primary) root.advance(); else root.discard() }
                MouseArea {
                  objectName: parent.modelData
                  anchors.fill: parent
                  onClicked: { if (parent.primary) root.advance(); else root.discard() }
                }
              }
            }
          }
        }
        Column {
          visible: !root.drafting
          width: parent.width; spacing: 10
          Text { visible: text !== ""; text: root.draftNote; color: Commons.Color.notifications.text }
        Text { text: "Voice controls"; color: Commons.Color.notifications.text; font.pixelSize: 15; font.bold: true }
        Rectangle {
          id: reviewButton
          objectName: "reviewButton"
          width: parent.width; height: 44; radius: 7
          enabled: root.configured && !root.busy && root.canActivate && !!root.voiceState.review?.available
          opacity: enabled ? 1 : 0.55
          color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.text
          Text {
            anchors.centerIn: parent
            text: "Dictate & Review"
            textFormat: Text.PlainText
            color: Commons.Color.notifications.text; font.pixelSize: 14; font.bold: true
          }
          Accessible.role: Accessible.Button; Accessible.name: "Dictate & Review"
          Accessible.onPressAction: root.invoke("review")
          MouseArea { objectName: "reviewHit"; anchors.fill: parent; onClicked: root.invoke("review") }
        }
        Rectangle {
          visible: root.voiceState.review?.local === true
          width: parent.width; height: 44; radius: 7
          enabled: root.configured && !root.busy && root.canActivate && !!root.voiceState.review?.available
          opacity: enabled ? 1 : 0.55
          color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.border
          Text { anchors.centerIn: parent; text: "Local Voice Assistant"; color: Commons.Color.notifications.text; font.pixelSize: 14 }
          Accessible.role: Accessible.Button; Accessible.name: "Local Voice Assistant"
          Accessible.onPressAction: root.invoke("local-assistant")
          MouseArea { anchors.fill: parent; onClicked: root.invoke("local-assistant") }
        }
        Rectangle {
          width: 154; height: 44; radius: 7
          color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.border
          Text { anchors.centerIn: parent; text: "Hold to talk"; color: Commons.Color.notifications.text; font.pixelSize: 13 }
          Accessible.role: Accessible.Button; Accessible.name: "Hold to talk"
          Accessible.onPressAction: root.showHold()
          MouseArea { anchors.fill: parent; onClicked: root.showHold() }
        }
        Rectangle {
          width: 154; height: 40; radius: 7
          color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.border
          Text { anchors.centerIn: parent; text: "Audio setup"; color: Commons.Color.notifications.text; font.pixelSize: 13 }
          Accessible.role: Accessible.Button; Accessible.name: "Audio setup"
          Accessible.onPressAction: root.showAudio()
          MouseArea { anchors.fill: parent; onClicked: root.showAudio() }
        }
        DestinationPicker {
          width: parent.width
          destination: root.current ? root.voiceState.destination || ({}) : ({state:"stale"})
          choices: root.current ? root.voiceState.destinationChoices || [] : []
          enabled: root.configured && !root.busy
          reviewRequired: root.voiceState.reviewRequired === true
          onSelected: id => root.chooseDestination(id)
          onRefresh: root.invoke("destinations")
        }
        Text {
          width: parent.width
          text: root.current ? (root.voiceState.text || "Microphone off") : "Audio state unknown — use End voice"
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 13
        }
        Text {
          width: parent.width
          visible: root.current && !!root.voiceState.recoveryAction
          text: root.voiceState.recoveryAction || ""
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 12
        }
        Flow {
          width: parent.width
          spacing: 8
          Repeater {
            model: [
              {label: root.inputPending ? "Updating input…" : root.voiceState.inputMuted ? "Unmute input" : "Mute input", command: "mute", available: root.inCall && !root.inputPending && !(root.voiceState.hold && root.voiceState.hold.mode)},
              {label: root.outputPending ? "Updating speech…" : root.voiceState.speechQuiet ? "Resume speech" : "Quiet", command: root.voiceState.speechQuiet ? "resume-speech" : "quiet", available: root.inCall && !root.outputPending},
              {label: root.voiceState.presentation ? "Show future text" : "Hide & clear text",
               command: root.voiceState.presentation ? "show-text" : "hide-text",
               available: root.current && (!root.voiceState.presentation || root.voiceState.status === "idle")},
              {label: "Check setup", command: "setup-check", available: true},
              {label: "Cancel request", command: "cancel-request", available: false},
              {label: "End voice", command: "stop", available: true},
              {label: "Start Talk · 2 min", command: "talk-timed", available: root.canActivate},
              {label: "Arm local standby", command: "standby-conversation", available: root.canActivate && !!root.voiceState.wakeAvailable}
            ]
            delegate: Rectangle {
              required property var modelData
              width: 154; height: 36; radius: 7
              opacity: enabled ? 1 : 0.45
              enabled: root.configured && (!root.busy || modelData.command === "stop") && modelData.available
              color: Commons.Color.notifications.background
              border.color: Commons.Color.notifications.border
              Text { anchors.centerIn: parent; text: parent.modelData.label; color: Commons.Color.notifications.text; font.pixelSize: 13 }
              Accessible.role: Accessible.Button
              Accessible.name: modelData.label
              Accessible.onPressAction: root.invoke(modelData.command)
              MouseArea { anchors.fill: parent; onClicked: root.invoke(parent.modelData.command) }
            }
          }
        }
        Text {
          width: parent.width
          visible: root.current && text !== ""
          text: ({spoken:"Reply played · full answer in chat", quiet:"Reply stopped · check chat for work status",
            noReply:"No spoken reply · check chat before retrying", accepted:"Gateway accepted draft · completion unknown", unknown:"Delivery unknown · check before retrying",
            discarded:"Draft discarded", failed:"Draft unavailable · nothing sent"})[root.voiceState.review?.phase] || ""
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 12
        }
        Text {
          width: parent.width
          visible: root.report !== ""
          text: root.report
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 12
        }
        Text {
          width: parent.width
          text: "Timed Talk opens audio now and ends after two minutes. Standby listens locally. Hold release " + (root.voiceState.hold?.releaseBehavior === "end" ? "ends voice." : "mutes input but keeps capture open.") + " Quiet silences speech. Input mute is separate. Neither Quiet nor End voice cancels submitted work."
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 12
        }
        Text {
          width: parent.width
          text: "Work status unknown. Cancel request is unavailable for this connection. A transcript is not a delivery receipt. Check the destination before repeating a request."
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          color: Commons.Color.notifications.text; font.pixelSize: 12
        }
        ActionCards {
          width: parent.width
          cards: root.current ? root.voiceState.actionCards || [] : []
          earlierUnknown: root.current ? root.voiceState.earlierUnknown || 0 : 0
          additionalUnknown: root.current && root.voiceState.additionalUnknown === true
        }
        Text {
          width: parent.width
          visible: !!root.voiceState.lastResult
          text: "Last received text (not proof of action completion):\n" + (root.voiceState.lastResult || "")
          textFormat: Text.PlainText; wrapMode: Text.WordWrap
          maximumLineCount: 6; elide: Text.ElideRight
          color: Commons.Color.notifications.text; font.pixelSize: 13
        }
        Rectangle {
          width: 154; height: 40; radius: 7
          visible: root.current && !!(root.voiceState.answer && root.voiceState.answer.text)
          color: Commons.Color.notifications.background; border.color: Commons.Color.notifications.border
          Text { anchors.centerIn: parent; text: "Open answer"; color: Commons.Color.notifications.text; font.pixelSize: 13 }
          Accessible.role: Accessible.Button; Accessible.name: "Open answer"
          Accessible.onPressAction: root.showAnswer()
          MouseArea { anchors.fill: parent; onClicked: root.showAnswer() }
        }
        Row {
          spacing: 18
          Text {
            visible: root.voiceState.reviewRequired === true || !!root.voiceState.lastResult || (root.voiceState.actionCards || []).length > 0 || root.voiceState.earlierUnknown > 0 || root.voiceState.additionalUnknown === true
            text: "Dismiss results"; color: Commons.Color.notifications.text; font.pixelSize: 12
            Accessible.role: Accessible.Button; Accessible.name: text
            Accessible.onPressAction: root.invoke("dismiss-result")
            MouseArea { anchors.fill: parent; onClicked: root.invoke("dismiss-result") }
          }
          Text {
            text: "Close controls"; color: Commons.Color.notifications.text; font.pixelSize: 12
            Accessible.role: Accessible.Button; Accessible.name: text
            Accessible.onPressAction: root.visible = false
            MouseArea { anchors.fill: parent; onClicked: root.visible = false }
          }
        }
        }
      }
    }
    Rectangle {
      anchors.right: parent.right
      anchors.rightMargin: 5
      y: 14 + Math.max(0, Math.min(1, viewport.visibleArea.yPosition)) * viewport.height
      width: 3
      height: viewport.height * Math.min(1, viewport.visibleArea.heightRatio)
      radius: 2
      visible: viewport.contentHeight > viewport.height
      color: Commons.Color.accent
      opacity: 0.6
    }
  }
}
