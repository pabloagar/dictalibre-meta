"""Run with .venv/Scripts/python.exe -m unittest discover -s tests -p test_diary.py."""
import hashlib
import json
import os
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
    def test_recording_wait_and_open_link(self):
        server = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'backend/diary-server.py'))
        status = server['latest_capture']
        with tempfile.TemporaryDirectory() as root:
            diary = Path(root)
            work = diary / '.trabajo'
            work.mkdir()
            def record(index, stamp):
                path = diary / f'2026-12-06_12-00-00_{index:032x}_16000.wav'
                with wave.open(str(path), 'wb') as wav:
                    wav.setparams((1, 2, 16000, 0, 'NONE', ''))
                    wav.writeframes(bytes(16000 * 2 * 30))
                os.utime(path, (stamp, stamp))
                return path
            wav = record(1, 1)
            self.assertIsNone(status(diary)['reference'])
            (work / 'referencia-30s.json').write_text(json.dumps([16, 19, 18]))
            self.assertEqual(status(diary)['reference'], 18)
            self.assertTrue(status(diary)['synthetic'])
            note = wav.with_suffix('.md')
            note.write_text('Texto anterior sin mediciones', encoding='utf8')
            self.assertTrue(status(diary)['ready'])
            self.assertIsNone(status(diary)['waited'])
            note.write_text('---\nduracion_segundos: 30\nespera_desde_guardado_segundos: 24.1\n---\n', encoding='utf8')
            self.assertEqual(status(diary)['waited'], 24.1)
            self.assertTrue(status(diary)['uri'].endswith(note.name))
            record(2, 2)
            self.assertEqual(status(diary)['reference'], 24.1)
            self.assertFalse(status(diary)['synthetic'])

    def test_only_digital_silence_is_skipped(self):
        spans = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'backend/lab-worker.py'))['diary_spans']
        quiet = np.full(8000, 1 / 32768, dtype=np.float32)
        raw = np.r_[quiet, np.zeros(48000), quiet]
        parts = list(spans(raw))
        self.assertEqual(len(parts), 2)
        np.testing.assert_array_equal(np.concatenate(parts)[np.concatenate(parts) != 0], raw[raw != 0])
        self.assertFalse(list(spans(np.zeros(48000))))

    def test_paragraphs_keep_every_word(self):
        worker = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'backend/lab-worker.py'))
        paragraphs = worker['diary_paragraphs']
        sentence = ' Una frase de prueba que dura bastante.'
        chunks = [(i * 3.0, i * 3.0 + 2.5, sentence) for i in range(12)]
        chunks += [(i * 3.0, i * 3.0 + 2.5, sentence) for i in range(12, 16)]
        chunks.append((52.0, 54.0, ' Después de una pausa larga.'))
        result = paragraphs(chunks)
        self.assertGreater(len(result), 1)
        self.assertEqual(' '.join(result).split(), ''.join(c[2] for c in chunks).split())
        self.assertEqual(result[-1], 'Después de una pausa larga.')
        self.assertTrue(all(p == p.strip() and p for p in result))
        # Una pausa no corta un párrafo todavía corto.
        self.assertEqual(paragraphs([(0, 1, ' Hola.'), (5, 6, ' Sigo.')]), ['Hola. Sigo.'])
        # Sin puntuación, el límite duro evita un bloque interminable.
        long = paragraphs([(i, i + 1, ' palabra sin cierre') for i in range(100)])
        self.assertGreater(len(long), 1)
        self.assertTrue(all(len(p) < 900 for p in long))
        # Si los fragmentos no reproducen el texto completo, se conserva el texto.
        self.assertEqual(worker['span_paragraphs'](' Texto entero.', [(0, 1, ' Otro.')]), ['Texto entero.'])
        self.assertEqual(worker['span_paragraphs'](' Hola. Sigo.', [(0, 1, ' Hola.'), (1, 2, ' Sigo.')]),
                         ['Hola. Sigo.'])
        self.assertEqual(worker['span_paragraphs']('  ', []), [])

    def test_note_separates_paragraphs(self):
        with tempfile.TemporaryDirectory() as root:
            diary = Path(root) / 'Diario'
            diary.mkdir()
            fixture(diary / 'parrafos.wav')
            def engine(_):
                return dict(text='Uno. Dos.', paragraphs=['Uno.', 'Dos.'], generateMs=0, cold=True)
            process(diary, engine=engine)
            note = (diary / 'parrafos.md').read_text(encoding='utf-8')
            self.assertIn('## Transcripción\n\n> Uno.\n>\n> Dos.\n', note)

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
