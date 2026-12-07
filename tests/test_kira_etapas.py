import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from datetime import datetime
from kira_etapas import escribir_y_revisar, integrar


class EtapasTests(unittest.TestCase):
    def setUp(self):
        self.f = dict(transcripcion='Armé un cubo.', fecha=datetime(2026, 12, 7))
        self.notas = {'Proyectos/A.md': '---\nresumen: Resumen breve\n---\nCONTENIDO-PRIVADO',
                      'Proyectos/B.md': 'OTRO-CONTENIDO'}
        self.llamadas = []
        self.citas = ['Armé un cubo.']

    def ejecutar(self, etapa, prompt):
        self.llamadas.append((etapa, prompt))
        if etapa == 'escribir':
            return dict(titulo='Cubo', relato=None, lectura_kira='Ensayo', cita_destacada=self.citas.pop(0))
        return dict(sin_respaldo=[], omisiones=[], confusas=[])

    def ciclo(self, **kw):
        return escribir_y_revisar(self.f, '', self.notas, ([], None), self.ejecutar, **kw)

    def test_una_sola_correccion_y_segunda_revision(self):
        self.citas.insert(0, 'Inventado')
        escrito, antes, despues = self.ciclo()
        self.assertTrue(antes)
        self.assertEqual(despues, [])
        self.assertEqual([e for e, _ in self.llamadas], ['escribir', 'revisar']*2)
        self.assertIn('Inventado', self.llamadas[2][1])

    def test_sin_observaciones_no_corrige(self):
        self.ciclo()
        self.assertEqual([e for e, _ in self.llamadas], ['escribir', 'revisar'])

    def test_prompt_escribir_no_carga_la_boveda(self):
        self.ciclo()
        self.assertIn('Resumen breve', self.llamadas[0][1])
        self.assertNotIn('CONTENIDO-PRIVADO', self.llamadas[0][1])

    def test_integrar_solo_notas_relacionadas(self):
        integrar(self.f, 'Ficha actual', dict(relacionadas=[dict(ruta='Proyectos/A.md')]), '', self.notas, self.ejecutar)
        self.assertIn('CONTENIDO-PRIVADO', self.llamadas[0][1])
        self.assertNotIn('OTRO-CONTENIDO', self.llamadas[0][1])

    def test_titulo_se_conserva_al_rehacer(self):
        self.assertEqual(self.ciclo(titulo='Título elegido')[0]['titulo'], 'Título elegido')
