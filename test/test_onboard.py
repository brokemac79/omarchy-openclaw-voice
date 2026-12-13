"""Disposable desktop: real config parser and installer, no SDK import, devices or service."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools import onboard


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)
    return path


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('node'), 'Linux and Node.js required')
class OnboardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base / 'plugin'
        self.home = self.base / 'home'
        self.bin = self.base / 'bin'
        self.config = self.home / '.config/openclaw-voice/config.json'
        self.data = self.home / '.local/share'
        self.log = self.base / 'systemctl-requests'
        self.env = dict(PATH=str(self.bin), HOME=str(self.home), LOG=str(self.log))
        for name in ('install.py', 'tools/install_files.py', 'tools/onboard.py'):
            write(self.root / name, (onboard.ROOT / name).read_text())
        for source in (onboard.ROOT / 'src').glob('*.mjs'):
            write(self.root / 'src' / source.name, source.read_text())
        for name in ('LICENSE', 'LICENSE-OMA', 'LICENSE-OPENCLAW', 'CREDITS.md',
                     'manifest.json', 'package.json', 'bin/openclaw-voice', 'VoiceIndicator.qml'):
            write(self.root / name, '{}')
        for worker, expected in [('audio', ['--check']), ('review', ['--check', 'offline_lite'])]:
            write(self.root / f'native/{worker}.py',
                  f'import sys\nassert sys.argv[1:] == {expected!r}\nprint("private-marker")')
        write(self.bin / 'node', '#!/bin/sh\nexec ' + shlex.quote(shutil.which('node')) + ' "$@"\n', 0o700)
        write(self.bin / 'pactl', '#!/bin/sh\nexit 1\n', 0o700)
        write(self.bin / 'systemctl', '''#!/bin/sh
echo "$*" >> "$LOG"
[ "$2" = stop ] && [ "$FAIL_STOP" = yes ] && exit 1
case "$2" in
  show) echo loaded ;;
  stop|daemon-reload|start) echo private-marker >&2 ;;
  *) exit 1 ;;
esac
''', 0o700)
        self.sdk = write(self.data / 'openclaw-node/node_modules/openclaw' / onboard.SDK,
                         'throw new Error("never import during setup");')
        self.gateway = write(self.home / '.openclaw/openclaw.json', '{"gateway":{"auth":{"token":"private-marker"}}}')

    def invoke(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', self.root / 'tools/onboard.py', *args],
                                cwd=self.base, env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.stderr, '')
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertLess(len(result.stdout), 2048)
        self.assertNotIn('private-marker', result.stdout)
        self.assertNotIn(str(self.base), result.stdout)
        reply = json.loads(result.stdout)
        self.assertEqual(set(reply), {'ok', 'plan', 'digest', 'message'})
        self.assertIs(reply['ok'], ok, reply)
        self.assertEqual(result.returncode, 0 if ok else 1)
        if ok and args[0] == 'preview':
            self.assertRegex(reply['digest'], '^[0-9a-f]{64}$')
            self.assertIn('Stop', reply['plan'])
        else:
            self.assertEqual((reply['plan'], reply['digest']), ('', ''))
        return reply

    def test_live_preview_apply_then_explicit_start(self):
        original = self.gateway.read_bytes()
        self.invoke('start', ok=False)
        plan = self.invoke('preview')
        self.assertIn('Live Talk', plan['plan'])
        self.assertFalse(self.log.exists())
        self.assertFalse((self.home / '.config').exists())
        self.invoke('apply', plan['digest'])
        self.assertFalse(self.config.exists())
        self.assertEqual(self.gateway.read_bytes(), original)
        self.assertEqual(self.log.read_text().splitlines(), [
            '--user show openclaw-voice.service --property=LoadState --value',
            '--user stop openclaw-voice.service', '--user daemon-reload'])
        self.invoke('start', 'live')
        self.assertEqual(self.log.read_text().splitlines()[-1], '--user start openclaw-voice.service')
        self.invoke('apply', 'live', plan['digest'], ok=False)
        write(self.home / '.config/systemd/user/openclaw-voice.service', 'edited')
        self.invoke('start', ok=False)
        self.assertEqual(len(self.log.read_text().splitlines()), 4)

    def test_bad_commands_or_stale_source_and_config_never_apply(self):
        for args in [(), ('preview', 'private-marker'), ('apply', 'live'), ('start', 'live', 'extra')]:
            self.invoke(*args, ok=False)
        digest = self.invoke('preview')['digest']
        self.invoke('apply', 'dictate', digest, ok=False)
        write(self.root / 'VoiceIndicator.qml', 'new version')
        self.invoke('apply', digest, ok=False)
        digest = self.invoke('preview')['digest']
        self.config.parent.mkdir(mode=0o700, parents=True)
        config = write(self.config, '{ "unrelated": "private-marker" }\n')
        self.invoke('apply', digest, ok=False)
        self.assertFalse(self.log.exists())
        self.assertIn('dictation', self.invoke('preview', 'dictate', ok=False)['message'])
        self.invoke('apply', 'live', self.invoke('preview')['digest'])
        self.assertEqual(config.read_text(), '{ "unrelated": "private-marker" }\n')

    def test_detect_cli_and_create_only_missing_settings(self):
        self.sdk.unlink()
        self.assertIn('SDK', self.invoke('preview', ok=False)['message'])
        cli = write(self.base / 'package/openclaw.mjs', 'not executed', 0o700)
        (self.bin / 'openclaw').symlink_to(cli)
        sdk = write(cli.parent / onboard.SDK, 'not imported')
        plan = self.invoke('preview', 'dictate')
        self.assertIn('gatewaySdk', plan['plan'])
        self.invoke('apply', 'dictate', plan['digest'])
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.config.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(json.loads(self.config.read_text()), {'gatewaySdk': str(sdk),
                         'dictation': {'provider': 'superwhisper', 'model': 'offline_lite'}})
        self.invoke('start', 'dictate')

    def test_assistant_requires_assets_and_installs_minimal_config(self):
        self.assertIn('Piper', self.invoke('preview', 'assistant', ok=False)['message'])
        for name in ('voice.onnx', 'voice.onnx.json', 'runtime/bin/python'):
            write(self.data / 'openclaw-voice-models/piper' / name, 'not executed', 0o700)
        self.invoke('apply', 'assistant', self.invoke('preview', 'assistant')['digest'])
        self.assertEqual(json.loads(self.config.read_text()), {'localAssistant': True,
                         'dictation': {'provider': 'superwhisper', 'model': 'offline_lite'}})
        self.invoke('start', 'assistant')

    def test_failed_stop_blocks_config_write_and_start(self):
        self.env['FAIL_STOP'] = 'yes'
        plan = self.invoke('preview', 'dictate')
        self.invoke('apply', 'dictate', plan['digest'], ok=False)
        self.assertFalse(self.config.exists())
        self.assertFalse((self.data / 'openclaw-voice').exists())
        self.assertEqual(self.log.read_text().splitlines()[-1], '--user stop openclaw-voice.service')

    def test_unsafe_paths_conflicts_and_late_config_creation(self):
        self.env['XDG_DATA_HOME'] = '../unsafe'
        self.invoke('preview', ok=False)
        del self.env['XDG_DATA_HOME']
        self.config.parent.mkdir(mode=0o700, parents=True)
        self.config.symlink_to(self.gateway)
        self.invoke('preview', ok=False)
        self.config.unlink()
        write(self.config, '{}', 0o644)
        self.invoke('preview', ok=False)
        self.config.chmod(0o600)
        with self.assertRaises(onboard.Refusal):
            onboard.provision(self.config, b'new')
        self.assertEqual(self.config.read_bytes(), b'{}')
        write(self.home / '.local/bin/openclaw-voice', 'private-marker')
        self.assertIn('conflicts', self.invoke('preview', ok=False)['message'])
        self.assertFalse(self.log.exists())

    def test_dependency_errors_are_local_guidance_only(self):
        for path, args, hint in [
            ('native/review.py', ['dictate'], 'Superwhisper'),
            ('native/audio.py', [], 'libnice'),
            (self.gateway, [], 'openclaw.json'),
            (self.bin / 'node', [], 'Node.js'),
        ]:
            write(self.root / path, 'private-marker')
            self.assertIn(hint, self.invoke('preview', *args, ok=False)['message'])
        self.assertFalse(self.log.exists())
