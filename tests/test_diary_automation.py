import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
sys.path.insert(0, str(BACKEND))


class AutomationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        spec = importlib.util.spec_from_file_location('diary_server', BACKEND / 'diary-server.py')
        self.server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.server)
        self.server.diary = Path(tmp.name) / 'Diario'
        self.server.work = self.server.diary / '.trabajo'
        self.server.work.mkdir(parents=True)
        self.server.inbox = Path(tmp.name)
        self.server.options = {'automatic_kira': True, 'notify_windows': True}

    def test_daily_manual_and_local_arrival_during_analysis(self):
        s = self.server
        notes = []
        def transcribe(args, **kwargs):
            notes.append('--import-drive' in args)
            (s.diary / 'entrada.md').write_text('Prueba')
            return Mock(stdout=json.dumps({'errors': []}))

        def organize(diary, work, avisar, resultado=None):
            avisar('Etapa de prueba')
            self.assertIn('Etapa de prueba', s.week['message'])
            if len(notes) == 1:
                with s.mutex:
                    s.queue('local')  # Nueva toma guardada mientras Kira trabaja.
            return (1, 'Integrada') if len(notes) == 1 else (0, 'Ya integrada')

        with patch.object(s.subprocess, 'run', side_effect=transcribe), patch.object(s, 'organize', side_effect=organize), patch.object(s.subprocess, 'Popen') as notify:
            s.worker_running = True
            s.pending_jobs.update(('daily', 'local'))
            s.drain_jobs()
            self.assertEqual(notes, [True, False])
            self.assertFalse(s.worker_running)
            self.assertTrue(s.reviewed_today())
            s.queue('daily')
            self.assertFalse(s.pending_jobs)
            s.run_batch({'manual'})
            self.assertEqual(notes, [True, False, True])
            notify.assert_called_once()

    def test_no_audio_skips_kira(self):
        s = self.server
        with patch.object(s.subprocess, 'run', return_value=Mock(stdout='{"errors":[]}')), patch.object(s, 'organize') as model:
            s.run_batch({'daily'})
            self.assertEqual(s.week['phase'], 'done')
            self.assertTrue(s.reviewed_today())
            model.assert_not_called()

    def test_daily_clock_at_login_then_next_morning(self):
        s = self.server
        clock = [datetime(2026, 12, 7, 15), datetime(2026, 12, 7, 16),
                 datetime(2026, 12, 8, 8), datetime(2026, 12, 8, 9)]
        with patch.object(s, 'datetime') as local, patch.object(s.time, 'sleep'), patch.object(s, 'queue') as enqueue:
            local.now.side_effect = clock
            with self.assertRaises(StopIteration):
                s.daily_reviews()
            self.assertEqual(enqueue.call_count, 2)
