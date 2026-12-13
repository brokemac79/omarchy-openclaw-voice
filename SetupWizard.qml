import QtQuick
import Quickshell.Io
import qs.Commons as Commons

Column {
  id: root
  spacing: 10
  signal done()
  property string mode: "live"
  property string step: "preview"
  property string digest: ""
  property string plan: ""
  property string note: ""
  property bool safe: false
  readonly property bool working: worker.running
  function reset() {
    if (working) return
    step = "preview"; digest = ""; plan = ""; note = ""
  }
  function run() {
    if (!safe || working || !visible) return
    const path = decodeURIComponent(Qt.resolvedUrl("tools/onboard.py").toString().replace(/^file:\/\//, ""))
    const args = ["/usr/bin/python3", "-B", path, step, mode]
    if (step === "apply") args.push(digest)
    worker.command = args
    worker.running = true
    note = "Working…"
  }
  Process {
    id: worker
    stdout: SplitParser {
      onRead: line => {
        try {
          const result = JSON.parse(line)
          root.note = String(result.message || "").slice(0, 1500)
          if (result.ok !== true) { root.step = "preview"; root.plan = ""; return }
          if (root.step === "preview" && result.digest && result.plan) {
            root.plan = result.plan
            root.digest = result.digest
            root.step = "apply"
          } else if (root.step === "apply") {
            root.plan = ""; root.step = "start"
          } else root.step = "done"
        } catch (_) { root.reset(); root.note = "Invalid setup response. Check the installation guide." }
      }
    }
    onExited: if (root.note === "Working…") {
      root.reset()
      root.note = "Setup unavailable. Check Python and the plugin files."
    }
  }
  component Copy: Text {
    width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
    color: Commons.Color.notifications.text; font.pixelSize: 13
  }
  Copy { text: "Set up OpenClaw Voice"; font.bold: true; font.pixelSize: 17 }
  Copy { text: "Use your existing OpenClaw settings. Installation stops the default companion. Start connects to the Gateway separately. Neither action starts voice." }
  Repeater {
    model: ["GPT Live · existing settings", "Add Dictate & Review", "Add Local Voice Assistant"]
    delegate: VoiceButton {
      required property int index
      required property string modelData
      readonly property string key: ["live","dictate","assistant"][index]
      visible: root.step === "preview"
      width: root.width
      enabled: !root.working
      label: (root.mode === key ? "●  " : "○  ") + modelData
      onPressed: { root.reset(); root.mode = key }
    }
  }
  Copy { visible: root.step === "preview"; text: "Local modes require installed speech models. Review the plugin source before running setup." }
  Copy { visible: text !== ""; text: root.safe ? root.note : "End voice and close audio checks before setup." }
  Copy { visible: text !== ""; text: root.plan; font.pixelSize: 11 }
  VoiceButton {
    objectName: "setupNext"
    width: parent.width; visible: root.step !== "done"
    enabled: root.safe && !root.working
    label: ({preview:"Check & preview",apply:"Apply this plan",start:"Start & connect"})[root.step] || ""
    onPressed: root.run()
  }
  VoiceButton {
    width: parent.width; enabled: !root.working
    label: "Back to controls"
    onPressed: { root.reset(); root.done() }
  }
}
