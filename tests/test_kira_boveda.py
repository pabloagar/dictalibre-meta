import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from datetime import datetime
import kira_boveda

class BovedaTests(unittest.TestCase):
    def test_week_of_sunday_night(self):
        self.assertEqual(kira_boveda.lunes(datetime(2026, 12, 13, 23, 30)), '2026-12-07')
        self.assertEqual(kira_boveda.lunes(datetime(2026, 12, 7, 0, 5)), '2026-12-07')

    def test_contexto_lectura(self):
        f = dict(fecha=datetime(2026, 12, 7, 1, 39), duracion_segundos=622.293, origen='celular')
        self.assertEqual(kira_boveda.contexto_lectura(f), '7 de diciembre de 2026 · 01:39 · 10 min 22 s · grabado en el celular')
        f.update(duracion_segundos=28.5, origen='PC')
        self.assertTrue(kira_boveda.contexto_lectura(f).endswith('· 29 s · grabado en el PC'))

    def test_reglas_por_etapa(self):
        agents = '# X\n\n## La lógica del archivo\nL\n\n## Cómo escribir el relato y la lectura\nE\n\n## Otra\nO\n'
        self.assertIn('E', kira_boveda.reglas(agents, 'escribir'))
        self.assertNotIn('O', kira_boveda.reglas(agents, 'escribir'))
        self.assertIn('L', kira_boveda.reglas(agents, 'integrar'))

    def test_enlace_legible(self):
        self.assertEqual(kira_boveda.enlace_legible('Semanas/2026-12-07.md'),
                         '[[Semanas/2026-12-07|Semana del 7 de diciembre de 2026]]')
        self.assertEqual(kira_boveda.enlace_legible('Proyectos/Paleta azul.md'), '[[Proyectos/Paleta azul|Paleta azul]]')

    def test_privacidad_llega_a_todas_las_etapas(self):
        agents = '## Cómo trabaja Kira\nOmite los datos identificables de pacientes.\n\n## Otra\nO\n'
        for etapa in ('escribir', 'revisar', 'integrar'):
            self.assertIn('pacientes', kira_boveda.reglas(agents, etapa))

    def test_buscar_lectura_antigua_por_audio(self):
        notas = {'Semanas/Vieja.md': '---\ntipo: lectura\n---\n![[Diario/2026-12-07_01-00-00_abc.m4a]]\n'}
        self.assertEqual(kira_boveda.buscar_lectura(notas, '2026-12-07_01-00-00_abc'), 'Semanas/Vieja.md')

    def ficha(self, relato):
        f = kira_boveda.fuente('2026-12-07_01-39-00_a', '---\nduracion_segundos: 30\n---\n![[Diario/prueba.wav]]\n## Transcripción\n> Hola')
        return kira_boveda.armar_lectura(f, dict(titulo='Título', relato=relato, lectura_kira='Comentario'), [], 'ok')

    def test_armar_lectura_sin_relato(self):
        ficha = self.ficha(None)
        self.assertLess(ficha.index('> [!palabras] Mis palabras'), ficha.index('> [!kira]'))
        self.assertNotIn('## Relato', ficha)

    def test_armar_lectura_con_relato(self):
        ficha = self.ficha('Un relato.')
        props, cuerpo = kira_boveda.leer_nota(ficha)
        marcas = ['[[Mi diario]]', '# Título', '01:39', '![[Diario/', '## Relato', '[!fuente]',
                  '[!kira] Lectura de Kira', '[!conexiones] Conectado con', '[!palabras]- Mis palabras']
        offsets = [cuerpo.index(m) for m in marcas]
        self.assertEqual(offsets, sorted(offsets))
        self.assertEqual(props['diario_id'], '2026-12-07_01-39-00_a')
        self.assertEqual(props['revision_kira'], 'ok')
        self.assertIn('coppermind-lectura', props['cssclasses'])

    def test_lunes_desde_utc(self):
        from datetime import timezone
        self.assertEqual(kira_boveda.lunes(datetime(2026, 12, 14, 1, tzinfo=timezone.utc)), '2026-12-07')
