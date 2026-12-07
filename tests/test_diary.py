"""Run with .venv/Scripts/python.exe -m unittest discover -s tests -p test_diary.py."""
import hashlib
import sys
import runpy
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from diary import process
import numpy as np


def fixture(path):
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 2, 16000, 32000, 'NONE', ''))
        w.writeframes(b'\x01\x00' * 32000)


def stub(_):
    return dict(text='Prueba sintética.', generateMs=0, cold=True)


class DiaryTests(unittest.TestCase):
    def test_only_digital_silence_is_skipped(self):
        spans = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'backend/lab-worker.py'))['diary_spans']
        quiet = np.full(8000, 1 / 32768, dtype=np.float32)
        raw = np.r_[quiet, np.zeros(48000), quiet]
        parts = list(spans(raw))
        self.assertEqual(len(parts), 2)
        np.testing.assert_array_equal(np.concatenate(parts)[np.concatenate(parts) != 0], raw[raw != 0])
        self.assertFalse(list(spans(np.zeros(48000))))

    def test_failed_asr_then_renamed_duplicate(self):
        with tempfile.TemporaryDirectory() as root:
            inbox = Path(root) / 'inbox'
            inbox.mkdir()
            diary = Path(root) / 'vault' / 'Diario'
            src = inbox / 'uno.wav'
            fixture(src)
            expected = hashlib.sha256(src.read_bytes()).digest()

            def fail(_):
                raise RuntimeError('GPU no disponible')

            self.assertTrue(process(diary, inbox, fail)['errors'])
            self.assertFalse(list(diary.glob('*.md')))
            src.rename(inbox / 'dos.wav')
            report = process(diary, inbox, stub)
            self.assertFalse(report['errors'])
            self.assertEqual(len(report['completed']), 1)
            self.assertEqual(process(diary, inbox, stub), dict(completed=[], errors=[]))
            original, = diary.glob('*.wav')
            note, = diary.glob('*.md')
            self.assertEqual(hashlib.sha256(original.read_bytes()).digest(), expected)
            self.assertIn('![[Diario/' + original.name + ']]', note.read_text(encoding='utf8'))

    def test_damaged_input_does_not_block_pc(self):
        with tempfile.TemporaryDirectory() as root:
            inbox = Path(root) / 'inbox'
            inbox.mkdir()
            (inbox / 'broken.m4a').write_bytes(b'incomplete')
            diary = Path(root) / 'Diario'
            diary.mkdir()
            fixture(diary / 'pc.wav')
            report = process(diary, inbox, stub)
            self.assertTrue(report['errors'])
            self.assertFalse(list(diary.glob('*.m4a')))
            self.assertTrue((diary / 'pc.md').exists())
