import unittest
from native.local_draft import transcript, decode, lite_text


class LocalDraft(unittest.TestCase):
    def test_isolated_result(self):
        flags = dict(cloudCombined=False, delivery='none', error=None)
        item = dict(metadata=dict(linux=flags, rawResult='Original', result='Changed'))
        self.assertEqual(lite_text(dict(total=1, items=[item])), 'Original')
        for count in (0, 2):
            with self.assertRaises(ValueError):
                lite_text(dict(total=count, items=[item] * count))
        for change in [dict(cloudCombined=True), dict(delivery='insert'), dict(error='failed')]:
            with self.assertRaises(ValueError):
                lite_text(dict(total=1, items=[dict(metadata=dict(linux=flags | change, rawResult='Draft'))]))

    def test_parse(self):
        header = b'Loading audio file: /tmp/input.wav\nProcessing synthetic sample\n\n'
        self.assertEqual(transcript(header + b'Example draft.\n'), 'Example draft.')
        for raw in (b'error', header, header + b'a' * 4001, header + b'\0'):
            with self.assertRaises(ValueError):
                transcript(raw)

    def test_invalid_capture_and_provider_options(self):
        for pcm in (b'', bytes(16001), bytes(960002)):
            with self.assertRaises(ValueError):
                decode(pcm)
        with self.assertRaises(ValueError):
            decode(bytes(16000), '../other')
