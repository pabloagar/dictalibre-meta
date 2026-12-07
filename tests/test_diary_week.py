import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from diary_week import organize


class WeekTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        vault = Path(temp.name)
        self.week = vault / 'Semanas' / 'semana.md'
        self.week.parent.mkdir()
        self.week.write_text('Nota anterior', encoding='utf-8')
        self.diary = vault / 'Diario'
        self.work = self.diary / '.trabajo'
        self.work.mkdir(parents=True)
        (vault / 'AGENTS.md').write_text('Bóveda de prueba', encoding='utf-8')
        (self.diary / 'reflexion.md').write_text('Aprendí a verificar archivos.', encoding='utf-8')

    def run_with(self, entries, during=None):
        def reply(cmd, **kwargs):
            if during:
                during()
            result = Path(cmd[cmd.index('-ResultFile') + 1])
            result.write_text(json.dumps(dict(resumen='Listo.', archivos=entries)), encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0)
        with patch('diary_week.subprocess.run', side_effect=reply):
            return organize(self.diary, self.work)

    def test_conflicting_edit_retained(self):
        edit = dict(ruta='Semanas/semana.md', contenido='Nota anterior [[Diario/reflexion]]')
        with self.assertRaisesRegex(RuntimeError, 'cambió'):
            self.run_with([edit], lambda: self.week.write_text('Cambio manual', encoding='utf-8'))
        self.assertEqual(self.week.read_text(encoding='utf-8'), 'Cambio manual')

    def test_validate_before_applying(self):
        edit = dict(ruta='Semanas/semana.md', contenido='[[Diario/reflexion]]')
        with self.assertRaises(ValueError):
            self.run_with([edit, dict(ruta='Semanas/../AGENTS.md', contenido='X')])
        with self.assertRaisesRegex(RuntimeError, 'vinculó'):
            self.run_with([dict(ruta='Semanas/semana.md', contenido='Sin fuente')])
        self.assertEqual(self.week.read_text(encoding='utf-8'), 'Nota anterior')

    def test_already_linked_skips_model(self):
        self.week.write_text('[[Diario/reflexion.md|fuente]]', encoding='utf-8')
        with patch('diary_week.subprocess.run') as runner:
            count, message = organize(self.diary, self.work)
            self.assertEqual(count, 0)
            self.assertIn('ya están integradas', message)
            runner.assert_not_called()
