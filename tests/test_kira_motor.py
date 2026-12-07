import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import json
import subprocess
import tempfile
from unittest.mock import patch

import kira_motor


class MotorTests(unittest.TestCase):
    def test_validar_detecta_errores(self):
        esquema = kira_motor.ESQUEMAS['revisar']
        self.assertEqual(kira_motor.validar(dict(sin_respaldo=[], omisiones=[], confusas=[]), esquema), [])
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[]), esquema))            # faltan claves
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[1], omisiones=[], confusas=[]), esquema))
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[], omisiones=[], confusas=[], extra=1), esquema))

    def test_codex_reintenta_una_vez_y_falla(self):
        llamadas = []
        def correr(cmd, **kw):
            llamadas.append(cmd)
            Path(cmd[cmd.index('-ResultFile') + 1]).write_text('{"mal": 1}', encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0)
        with tempfile.TemporaryDirectory() as t, self.assertRaisesRegex(kira_motor.MotorError, 'revisar'):
            kira_motor.ejecutar('revisar', 'texto', {}, Path(t), correr)
        self.assertEqual(len(llamadas), 2)
        self.assertIn('revisar.json', llamadas[0][llamadas[0].index('-Schema') + 1])

    def test_codex_sin_sesion(self):
        correr = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 7)
        with tempfile.TemporaryDirectory() as t, self.assertRaisesRegex(kira_motor.MotorError, 'Inicia sesión'):
            kira_motor.ejecutar('escribir', 'x', {}, Path(t), correr)

    def test_claude_extrae_json_de_result(self):
        valido = dict(sin_respaldo=[], omisiones=['una'], confusas=[])
        def correr(cmd, **kw):
            salida = json.dumps(dict(result='Aquí va:\n' + json.dumps(valido)))
            return subprocess.CompletedProcess(cmd, 0, stdout=salida.encode())
        config = dict(kira_modelos=dict(revisar='claude'))
        with tempfile.TemporaryDirectory() as t, patch('kira_motor.shutil.which', return_value='claude'):
            self.assertEqual(kira_motor.ejecutar('revisar', 'x', config, Path(t), correr), valido)
