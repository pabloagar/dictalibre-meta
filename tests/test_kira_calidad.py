import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import kira_calidad

T = 'Conté un 40% de fichas azules. Después pinté una caja.'

class CalidadTests(unittest.TestCase):
    def test_todo_bien(self):
        e = dict(relato='Contó el 40 % … «Pinté una caja.»', lectura_kira='Sí.', cita_destacada='Pinté una caja.')
        self.assertEqual(kira_calidad.comprobar(T, e), [])

    def test_quote_with_ellipsis_and_percent(self):
        e = dict(relato='«Conté un 40% […] azules.»', lectura_kira='', cita_destacada='Después […] caja.')
        self.assertEqual(kira_calidad.comprobar(T, e), [])

    def test_fecha_de_la_grabacion_no_es_cifra_ajena(self):
        e = dict(relato='Lo contó el 7 de diciembre de 2026, a las 03:17.', lectura_kira='', cita_destacada='Pinté una caja.')
        self.assertTrue(kira_calidad.comprobar(T, e))
        self.assertEqual(kira_calidad.comprobar(T, e, (7, 12, 2026, '03', '17')), [])

    def test_cita_inventada_y_cifra_ajena(self):
        e = dict(relato='«Nunca usé Excel.» Fue el 55 %.', lectura_kira='', cita_destacada='Algo que no dijo.')
        obs = kira_calidad.comprobar(T, e)
        self.assertEqual(len(obs), 3)
        self.assertTrue(any('55' in o for o in obs))

    def test_parrafo_repetido(self):
        e = dict(relato='Uno.\n\nUno.', lectura_kira='', cita_destacada='Pinté una caja.')
        self.assertTrue(kira_calidad.comprobar(T, e))
