import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from datetime import datetime
from unittest.mock import Mock
import json
import tempfile

from diary_week import organize
from kira_boveda import leer_nota, escribir_nota
from kira_motor import MotorError


class OrganizeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.vault = Path(temp.name)
        self.diary = self.vault / 'Diario'
        self.work = self.diary / '.trabajo'
        self.work.mkdir(parents=True)
        self.estado = self.vault / 'registro'
        (self.vault / 'AGENTS.md').write_text('# Guía', encoding='utf-8')
        self.clave = self.agregar('01-00-00')
        self.week = self.vault / 'Semanas/2026-12-07.md'
        self.calls = []
        self.eventos = []
        self.fallo = None

    def agregar(self, hora):
        clave = '2026-12-07_' + hora + '_abc'
        (self.diary / (clave + '.md')).write_text(f'![[Diario/{clave}.wav]]\n## Transcripción\n> Pinté un cubo.', encoding='utf-8')
        return clave

    def motor(self, etapa, prompt):
        self.calls.append(etapa)
        if self.fallo:
            self.fallo(etapa)
        if etapa == 'escribir':
            return dict(titulo='Ensayo de color', relato='Un cubo azul.', lectura_kira='Un ensayo.',
                        cita_destacada='Pinté un cubo.', temas='Color', nuevas=[], relacionadas=[])
        if etapa == 'revisar':
            return dict(sin_respaldo=[], omisiones=[], confusas=[])
        dato = json.loads(prompt.split('\n', 2)[2])
        hora = datetime.fromisoformat(dato['fecha']).strftime('%H:%M')
        hito = 'Ajuste manual' if 'Corrección verde' in dato['lectura'] else 'Ensayo ' + hora
        return dict(semana=dict(resumen='Color', hilo='Hilo.', linea=hora + ' Color'),
                    creaciones=[dict(ruta='Proyectos/P.md', nueva=dict(proposito='Color', estado='Activo', inicio='2026'),
                                     hito=dict(texto='- **2026.** ' + hito, antes_de=None), completa=None)],
                    conocimientos=[], portada=dict(destacado=None, fragmento=None), resumen='Listo.')

    def ciclo(self, motor=None):
        return organize(self.diary, self.work, self.estado, motor or self.motor, self.eventos.append)

    def lectura(self):
        return next(p for p in self.week.parent.glob('*.md') if 'tipo: lectura' in p.read_text(encoding='utf-8'))

    def test_flujo_completo_publica_lectura_y_enlace(self):
        self.assertEqual(self.ciclo()[0], 1)
        self.assertIn(f'[[Diario/{self.clave}|Transcripción]]', self.week.read_text(encoding='utf-8'))
        self.assertIn('revision_kira: ok', self.lectura().read_text(encoding='utf-8'))
        self.assertTrue(any('revisando' in t for t in self.eventos))

    def test_resume_after_failed_integration(self):
        def fallar(etapa):
            if etapa == 'integrar':
                raise MotorError('simulado')
        self.fallo = fallar
        self.assertEqual(self.ciclo()[0], 0)
        original = self.lectura()
        self.assertFalse(self.week.exists())
        self.calls.clear()
        self.fallo = None
        self.assertEqual(self.ciclo()[0], 1)
        self.assertEqual(self.calls, ['integrar'])
        self.assertEqual(self.lectura(), original)

    def test_two_sources_same_week(self):
        otra = self.agregar('02-30-00')
        self.assertEqual(self.ciclo()[0], 2)
        texto = self.week.read_text(encoding='utf-8')
        self.assertLess(texto.index(self.clave), texto.index(otra))
        self.assertEqual(len(list(self.week.parent.glob('Ensayo*.md'))), 2)

    def test_correction_then_new_source(self):
        self.ciclo()
        p = self.lectura()
        p.write_text(p.read_text(encoding='utf-8').replace('Un cubo azul.', 'Corrección verde.'), encoding='utf-8')
        self.agregar('02-30-00')
        self.calls.clear()
        self.ciclo()
        self.assertEqual(self.calls, ['integrar', 'escribir', 'revisar', 'integrar'])
        self.assertIn('Ajuste manual', (self.vault / 'Proyectos/P.md').read_text(encoding='utf-8'))

    def test_rehacer_quita_la_marca_y_guarda_anterior(self):
        self.ciclo()
        p = self.lectura()
        props, cuerpo = leer_nota(p.read_text(encoding='utf-8'))
        p.write_text(escribir_nota(dict(props, rehacer=True), cuerpo), encoding='utf-8')
        self.ciclo()
        actual, _ = leer_nota(p.read_text(encoding='utf-8'))
        self.assertNotIn('rehacer', actual)
        self.assertEqual(actual['titulo'], props['titulo'])
        self.assertEqual(len(list((self.estado / 'anteriores').glob(self.clave + '-*.md'))), 1)

    def test_conflicting_edit_retained(self):
        self.week.parent.mkdir()
        self.week.write_text('Anterior', encoding='utf-8')
        def editar(etapa):
            if etapa == 'integrar':
                self.week.write_text('Cambio manual', encoding='utf-8')
        self.fallo = editar
        cantidad, mensaje = self.ciclo()
        self.assertEqual(cantidad, 0)
        self.assertIn('cambió', mensaje)
        self.assertEqual(self.week.read_text(encoding='utf-8'), 'Cambio manual')

    def test_validate_before_applying(self):
        def mal(etapa, prompt):
            resultado = self.motor(etapa, prompt)
            if etapa == 'integrar':
                resultado['creaciones'][0]['ruta'] = 'Proyectos/../AGENTS.md'
            return resultado
        self.assertEqual(self.ciclo(mal)[0], 0)
        self.assertFalse(self.week.exists())
        self.assertEqual((self.vault / 'AGENTS.md').read_text(encoding='utf-8'), '# Guía')

    def test_already_linked_skips_model(self):
        self.week.parent.mkdir()
        self.week.write_text(f'[[Diario/{self.clave}.md|fuente]]', encoding='utf-8')
        model = Mock()
        self.assertIn('ya están integradas', self.ciclo(model)[1])
        model.assert_not_called()

    def test_falla_una_fuente_sigue_la_otra(self):
        self.agregar('02-30-00')
        def fallar(etapa):
            if len(self.calls) == 1:
                raise MotorError('fallo simulado')
        self.fallo = fallar
        cantidad, mensaje = self.ciclo()
        self.assertEqual(cantidad, 1)
        self.assertIn('1 grabación quedó pendiente', mensaje)

    def test_corte_antes_de_publicar_semana_reanuda_piezas(self):
        from unittest.mock import patch
        from kira_registro import guardar
        def corte(ruta, texto):
            if ruta == self.week:
                raise OSError('Interrupción simulada')
            guardar(ruta, texto)
        with patch('diary_week.guardar', side_effect=corte):
            self.assertEqual(self.ciclo()[0], 0)
        self.calls.clear()
        self.assertEqual(self.ciclo()[0], 1)
        self.assertEqual(self.calls, [])
        r = json.loads((self.estado / 'lecturas' / (self.clave + '.json')).read_text(encoding='utf-8'))
        self.assertIn('hito', [p['tipo'] for p in r['piezas']])
        self.assertEqual((self.vault / 'Proyectos/P.md').read_text(encoding='utf-8').count('Ensayo 01:00'), 1)

    def test_sintesis_editada_sobrevive_a_grabacion_nueva(self):
        self.ciclo()
        s = self.week.read_text(encoding='utf-8').replace('Hilo.', 'Hilo manual.')
        self.week.write_text(s, encoding='utf-8')
        self.agregar('02-00-00')
        self.assertEqual(self.ciclo()[0], 1)
        self.assertIn('Hilo manual.', self.week.read_text(encoding='utf-8'))

    def test_agregar_parrafo_al_hilo_cuenta_como_edicion(self):
        self.ciclo()
        original = self.week.read_text(encoding='utf-8')
        self.week.write_text(original.replace('Hilo.', 'Hilo.\n\nAporte manual.'), encoding='utf-8')
        self.agregar('02-00-00')
        self.assertEqual(self.ciclo()[0], 1)
        self.assertIn('Aporte manual.', self.week.read_text(encoding='utf-8'))
