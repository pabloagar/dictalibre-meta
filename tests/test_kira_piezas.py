import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from datetime import datetime
from kira_piezas import aplicar, PiezaInvalida

L = 'Semanas/Ensayo.md'
P = 'Proyectos/P.md'
S = 'Semanas/2026-12-07.md'
C = 'Semanas/Cuaderno de portada.md'


class PiezasTests(unittest.TestCase):
    def setUp(self):
        self.f = dict(diario_id='ID', fecha=datetime(2026, 12, 7, 1, 39))
        self.notas = {L: '# Ensayo', P: '# P\n\n## Historia\n\n- **2020.** Otra [[Lectura]].\n'}
        self.hito = '- **2021.** Prueba [[Semanas/Ensayo]].'
        self.op = dict(ruta=P, nueva=None, hito=dict(texto=self.hito, antes_de=None), completa=None)
        self.ops = dict(semana=dict(resumen='Síntesis', hilo='Un hilo.', linea='01:39 · Ensayo'),
                        creaciones=[self.op], conocimientos=[], portada=dict(destacado=None, fragmento=None))

    def integrar(self, previas=(), vigentes=()):
        cambios, piezas = aplicar(self.notas, L, self.f, self.ops, previas, set(vigentes))
        self.notas.update(cambios)
        return piezas

    def test_inserta_sin_duplicar_y_es_idempotente(self):
        piezas = self.integrar()
        antes = self.notas.copy()
        self.integrar(piezas, [p['texto'] for p in piezas])
        self.assertEqual(antes, self.notas)
        self.assertEqual(self.notas[P].count(self.hito), 1)
        self.assertEqual(self.notas[S].count('[[Diario/ID|Transcripción]]'), 1)

    def test_rehacer_borra_solo_piezas_propias(self):
        piezas = self.integrar()
        self.ops['creaciones'] = []
        self.integrar(piezas, [p['texto'] for p in piezas])
        self.assertIn('Otra [[Lectura]]', self.notas[P])
        self.assertNotIn(self.hito, self.notas[P])

    def test_pieza_editada_por_pablo_se_respeta(self):
        piezas = self.integrar()
        self.notas[P] = self.notas[P].replace(self.hito, '- **2021.** Cambio manual.')
        nuevas = self.integrar(piezas, [p['texto'] for p in piezas if p['tipo'] != 'hito'])
        self.assertIn('Cambio manual.', self.notas[P])
        self.assertNotIn(self.hito, self.notas[P])
        self.assertIn('respetada', [p['tipo'] for p in nuevas])

    def test_rechaza_borrar_historia(self):
        self.op['completa'] = dict(anterior='- **2020.** Otra [[Lectura]].', nueva='- **2020.** Reescrita.')
        with self.assertRaises(PiezaInvalida):
            self.integrar()

    def test_grabaciones_en_orden_y_contexto_recalculado(self):
        self.notas[S] = '# Semana\n\n## Grabaciones\n\n> [!grabaciones]\n> - 00:07 [[Diario/A|Transcripción]]\n> - 03:17 [[Diario/B|Transcripción]]\n'
        self.integrar()
        s = self.notas[S]
        self.assertLess(s.index('00:07'), s.index('01:39'))
        self.assertLess(s.index('01:39'), s.index('03:17'))
        self.assertIn('3 grabaciones', s)

    def test_crea_semana_y_encabezado_faltante(self):
        self.f['fecha'] = datetime(2026, 12, 14)
        self.notas[P] = '# Proyecto\n\nTexto propio.'
        self.integrar()
        self.assertIn('Semanas/2026-12-14.md', self.notas)
        self.assertIn('## Historia', self.notas[P])
        self.assertIn('Texto propio.', self.notas[P])

    def test_destacado_solo_si_es_mas_reciente(self):
        viejo = '## Destacado\n\n> [!destacado] 07/12/2026 · 01:00\n> Anterior.\n'
        self.notas[C] = viejo
        self.f['fecha'] = datetime(2026, 12, 6)
        self.ops['portada']['destacado'] = '> [!destacado] Otro'
        self.integrar()
        self.assertEqual(self.notas[C], viejo)

    def portada_con(self, n):
        filas = ''.join(f'> - **Rótulo {i}** [[X{i}|Uno]] Línea {i}.\n' for i in range(n))
        self.notas[C] = '## Destacado\n\n## Fragmentos\n\n> [!fragmentos]\n' + filas
        self.ops['portada']['fragmento'] = dict(sale='Rótulo inexistente', linea='> - **Nuevo** [[Y|Dos]] Nueva.')

    def test_fragmento_con_sale_desconocido_se_agrega_si_hay_espacio(self):
        self.portada_con(3)
        self.integrar()
        self.assertIn('**Nuevo**', self.notas[C])
        self.assertIn('**Rótulo 2**', self.notas[C])
        self.assertIn('Un hilo.', self.notas[S])          # el resto de la integración sigue

    def test_fragmento_con_sale_desconocido_y_portada_llena_se_omite(self):
        self.portada_con(4)
        antes = self.notas[C]
        self.integrar()
        self.assertEqual(self.notas[C], antes)
        self.assertIn(self.hito, self.notas[P])

    def test_biblioteca_anterior_conserva_aparicion_y_enlaces(self):
        ruta = 'Conocimientos/Paleta.md'
        self.notas[ruta] = ('# Paleta\n\nUna idea temprana.\n\n## Cómo fue apareciendo\n\n'
                            '08/12/2026 · Ensayo [[Otra]].\n')
        self.ops['conocimientos'] = [dict(ruta=ruta, nueva=None, aparicion='07/12/2026 · Primer ensayo.',
                                          idea_actual='Una idea más precisa.')]
        self.integrar()
        texto = self.notas[ruta]
        self.assertIn('Una idea más precisa.', texto)
        self.assertLess(texto.index('Primer ensayo'), texto.index('Ensayo [[Otra]]'))
        self.assertIn('2 grabaciones', texto)

    def test_retirar_ampliacion_restaura_hito_anterior(self):
        original = '- **2020.** Otra [[Lectura]].'
        ampliado = original + ' También se midió el color.'
        self.op.update(hito=None, completa=dict(anterior=original, nueva=ampliado))
        ps = self.integrar()
        self.assertIn(ampliado, self.notas[P])
        self.ops['creaciones'] = []
        self.integrar(ps, [p['texto'] for p in ps])
        self.assertIn(original, self.notas[P])
        self.assertNotIn(ampliado, self.notas[P])

    def test_rehacer_sin_registro_respeta_linea_historica(self):
        self.notas[S] = '# Semana\n\n## Grabaciones\n\n> [!grabaciones]\n> - 01:39 [[Diario/ID.md|Texto original]]\n'
        self.integrar()
        self.assertEqual(self.notas[S].count('[[Diario/ID'), 1)
        self.assertIn('Texto original', self.notas[S])
