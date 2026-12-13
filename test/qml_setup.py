"""Synthetic first-run wizard; never calls the installer or touches a service."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

source = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='voice-first-run-') as tmp:
    root = Path(tmp)
    for module in ('Commons', 'Ui', 'services'):
        (root / module).symlink_to(Path('/usr/share/omarchy/shell') / module, target_is_directory=True)
    for name in ('SetupWizard.qml', 'VoiceButton.qml'):
        shutil.copyfile(source / name, root / name)
    (root / 'tools').mkdir()
    (root / 'tools/onboard.py').write_text("""
from pathlib import Path
import json, sys
with Path(__file__).with_name('steps').open('a') as f:
    print(json.dumps(sys.argv[1:]), file=f)
print(json.dumps(dict(ok=True, message='Checked', plan='Example', digest='fixture')))
""")
    (root / 'shell.qml').write_text('''import QtQuick
import Quickshell
ShellRoot {
  PanelWindow {
    implicitWidth: 360; implicitHeight: 520
    SetupWizard { id: wizard; width: 330; mode: "assistant" }
  }
  property int index: 0
  Timer { interval: 350; repeat: true; running: true; onTriggered: {
    if (wizard.working) return
    if (index === 0) { wizard.run(); wizard.safe = true }
    else if (wizard.step === ["","preview","apply","start"][index]) wizard.run()
    else { console.log("WIZARD " + wizard.step); Qt.quit() }
    index++
  } }
}''')
    run = subprocess.run(['quickshell','--path',str(root / 'shell.qml'),'--no-color'],
                         capture_output=True, text=True, timeout=10)
    output = run.stdout + run.stderr
    assert 'WIZARD done' in output, output
    assert [json.loads(line) for line in (root / 'tools/steps').read_text().splitlines()] == [
        ['preview','assistant'], ['apply','assistant','fixture'], ['start','assistant']]
    print('PASS wizard: blocked unsafe launch, separate preview, pinned apply and start.')
