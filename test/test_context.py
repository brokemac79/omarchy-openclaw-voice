"""No desktop calls: synthetic Hyprland/Wayland responses and local pipe tests."""
from contextlib import redirect_stdout
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from native import context


class Preview(unittest.TestCase):
    def setUp(self):
        self.client = {
            'address': '0xabc', 'class': 'org.gnome.TextEditor', 'initialClass': 'org.gnome.TextEditor',
            'title': 'Example', 'initialTitle': 'Example', 'pid': 100, 'mapped': True,
            'xwayland': False, 'hidden': False, 'at': [-10, 5], 'size': [40, 20],
            'workspace': {'id': 1}, 'monitor': 1, 'pinned': False,
        }
        self.clients = [self.client]
        self.layers = {'2': [], '3': []}
        self.monitor = {'name': 'Demo', 'id': 1, 'x': -100, 'y': 0,
                        'width': 200, 'height': 100, 'scale': 1, 'transform': 0,
                        'activeWorkspace': {'id': 1}, 'specialWorkspace': {'id': 0}}
        self.region = b'-8,6 10x12\n'
        self.image = b'P6\n40 20\n255\n' + bytes(40 * 20 * 3)
        self.value = b'Synthetic\ntext'
        self.lock = b'no\n'
        self.calls = []
        mock = patch.object(context, 'run', side_effect=self.fake)
        mock.start()
        self.addCleanup(mock.stop)

    def fake(self, tool, *args, **options):
        self.calls.append((tool, args, options))
        if tool == 'loginctl':
            return self.lock
        if tool == 'hyprctl':
            return json.dumps({'activewindow': self.client, 'clients': self.clients,
                               'monitors': [self.monitor], 'layers': {'Demo': {'levels': self.layers}}}[args[1]]).encode()
        return {'wl-paste': self.value, 'slurp': self.region, 'grim': self.image, 'bwrap': self.value}[tool]

    def result(self, *args, ok=False):
        output = io.StringIO()
        with redirect_stdout(output):
            context.main(args)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        result = json.loads(output.getvalue())
        self.assertEqual(set(result), {'ok', 'text', 'message'})
        self.assertIs(result['ok'], ok, result['message'])
        if not ok:
            self.assertEqual(result['text'], '')
            self.assertNotIn('Synthetic', result['message'])
        return result

    def tools(self):
        return [tool for tool, _, _ in self.calls]

    def test_primary_only_is_literal(self):
        self.value = '  <b>你好</b>\r\n"two"  '.encode()
        self.assertEqual(self.result('selection', ok=True)['text'], '<b>你好</b>\n"two"')
        self.assertEqual(self.tools(), ['loginctl', 'hyprctl', 'wl-paste', 'hyprctl', 'loginctl'])
        self.assertEqual(self.calls[2][1], ('--primary', '--no-newline', '--type', 'text/plain'))

    def test_no_implicit_mode_or_parameter_injection(self):
        for args in ([], ['desktop'], ['window', '-g'], ['selection', 'region']):
            self.result(*args)
        self.assertEqual(self.calls, [])

    def test_sensitive_or_missing_focus_never_reads(self):
        base = self.client
        for app in ('KeePassXC', 'kitty', 'firefox', 'org.gnome.TextEditor.fake', ''):
            self.client = base | {'class': app, 'initialClass': app}
            self.result('selection')
        for change in ({'initialClass': 'unknown'}, {'hidden': True}, {'mapped': False},
                       {'xwayland': True}, {'title': 'Synthetic PASSWORD'}, {'initialTitle': '.env.local'},
                       {'title': None}, {'workspace': {'id': -1}}):
            self.client = base | change
            self.result('window')
        for field in ('address', 'pid', 'monitor', 'at', 'size', 'workspace'):
            self.client = base.copy()
            del self.client[field]
            self.result('selection')
        self.client = {}
        self.result('region')
        self.assertLessEqual(set(self.tools()), {'hyprctl', 'loginctl'})

    def test_never_returns_raw_errors(self):
        for error in [FileNotFoundError('Synthetic'), subprocess.TimeoutExpired('Synthetic', 1),
                      ValueError('Synthetic')]:
            context.run.side_effect = error
            self.assertEqual(self.result('selection')['message'], context.UNAVAILABLE)

    def test_selection_invalid_or_too_large_is_not_truncated(self):
        for self.value in (b'\xff', b'\n', b'a\x00b', b'a\x1bb', 'a\u202eb'.encode(),
                           b'a' * 2001, ('🌐' * 1001).encode()):
            self.result('selection')
        self.value = ('🌐' * 1000).encode()
        self.result('selection', ok=True)

    def test_lock_before_or_after(self):
        for self.lock in (b'yes\n', b'', b'unknown'):
            self.result('window')
        self.assertEqual(set(self.tools()), {'loginctl'})
        self.lock = b'no'

        def lock(tool, *args, **options):
            if tool == 'wl-paste':
                self.lock = b'yes'
            return self.fake(tool, *args, **options)

        context.run.side_effect = lock
        self.assertEqual(self.result('selection')['message'], context.CHANGED)

    def test_ocr_uses_only_bounded_rectangle_and_isolated_stdin(self):
        self.result('window', ok=True)
        self.assertNotIn('slurp', self.tools())
        self.check_ocr('-10,5 40x20')
        self.calls.clear()
        self.image = b'P6\n10 12\n255\n' + bytes(10 * 12 * 3)
        self.result('region', ok=True)
        self.assertEqual(self.tools().count('slurp'), 1)
        self.check_ocr('-8,6 10x12')

    def check_ocr(self, geometry):
        grim, = [entry for entry in self.calls if entry[0] == 'grim']
        self.assertEqual(grim[1], ('-s', '1', '-g', geometry, '-t', 'ppm', '-'))
        self.assertLessEqual(grim[2]['limit'], len(self.image) + 64)
        _, args, options = next(entry for entry in self.calls if entry[0] == 'bwrap')
        self.assertIn('--unshare-all', args)
        self.assertIn('--clearenv', args)
        self.assertEqual(args[-5:], ('/usr/bin/tesseract', 'stdin', 'stdout', '-l', 'eng'))
        self.assertEqual(options['data'], self.image)
        self.assertNotIn('wl-paste', self.tools())

    def test_region_cannot_expand_outside_window_or_fall_back(self):
        for self.region in (b'', b'-11,5 1x1', b'0,4 1x1', b'0,5 31x1', b'0,5 1x21',
                            b'1,6 0x0', b'0,5 8x9; echo', b'0,5 8x9\n0,5 1x1'):
            self.result('region')
        for size in ([4000, 2000], [4097, 2], [0, 2], [True, 2], [4.1, 2]):
            self.client['size'] = size
            self.result('window')
        self.assertNotIn('grim', self.tools())

    def test_reject_cross_monitor_pixels(self):
        self.monitor['scale'] = 2
        self.result('window')
        self.monitor.update(scale=1, transform=1)
        self.result('window')
        self.assertNotIn('grim', self.tools())

    def test_never_ocr_invalid_frame(self):
        for self.image in (b'', b'Synthetic.txt\n', self.image[:-1], self.image + b'X',
                           self.image.replace(b'40 20', b'20 40')):
            self.result('window')
        self.assertNotIn('bwrap', self.tools())

    def test_reject_ambiguous_or_obscured_pixels(self):
        self.clients = []
        self.result('window')
        self.clients = [self.client, self.client | {'address': '0xdef', 'class': 'other'}]
        self.result('window')
        self.clients.pop()
        self.layers['3'].append({'x': 1, 'y': 6, 'w': 30, 'h': 30})
        self.result('window')
        self.layers['3'].clear()
        self.monitor['specialWorkspace']['id'] = -1
        self.result('window')
        self.assertNotIn('grim', self.tools())

    def test_focus_changes_while_choosing_or_capturing(self):
        def switch(tool, *args, **options):
            if tool == trigger:
                self.client['pid'] += 1
            return self.fake(tool, *args, **options)

        context.run.side_effect = switch
        for trigger, mode in [('slurp', 'region'), ('grim', 'window'), ('wl-paste', 'selection')]:
            self.calls.clear()
            self.assertEqual(self.result(mode)['message'], context.CHANGED)
            if trigger == 'slurp':
                self.assertNotIn('grim', self.tools())
            self.assertNotIn('bwrap', self.tools())


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux memfd and process limits')
class Limits(unittest.TestCase):
    def test_synthetic_child(self):
        def child(script, **kwargs):
            return context.run('python3', '-IB', '-c', script, limit=32, **kwargs)

        self.assertEqual(child('import sys; print(sys.stdin.read())', data=b'example'), b'example\n')
        with self.assertRaisesRegex(context.Refused, context.SMALLER):
            child("print('x' * 100000)")
        with self.assertRaisesRegex(context.Refused, context.UNAVAILABLE):
            child("raise ValueError('Synthetic')")
        with self.assertRaises(subprocess.TimeoutExpired):
            child('import time; time.sleep(5)', seconds=0.1)
