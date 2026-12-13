import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from native import voices


class VoiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(voices, 'ROOT', Path(tmp.name)))
        for path in voices.pair('default'):
            path.write_bytes(b'original')
        hashes = [hashlib.sha256(b).hexdigest() for b in (b'model', b'config')]
        self.enterContext(patch.dict(voices.VOICES, {'cori': ('GB', *hashes)}))

    def test_install_requires_selection_and_keeps_original(self):
        with patch.object(voices, 'urlopen', side_effect=[io.BytesIO(b'model'),io.BytesIO(b'config')]):
            self.assertEqual(voices.run('download', 'cori')['active'], 'default')
        self.assertEqual(voices.run('select','cori')['active'], 'cori')
        self.assertEqual(voices.run('select','default')['active'], 'default')
        self.assertEqual(voices.model('default').read_bytes(), b'original')

    def test_invalid_pair_or_name_never_selected(self):
        with patch.object(voices, 'urlopen', side_effect=[io.BytesIO(b'model'),io.BytesIO(b'wrong')]):
            with self.assertRaises(ValueError):
                voices.run('download','cori')
        self.assertFalse(voices.model('cori').exists())
        for name in ('../bad','cori','ryan'):
            with self.assertRaises(ValueError):
                voices.run('select',name)
        self.assertEqual(voices.selected(), 'default')
