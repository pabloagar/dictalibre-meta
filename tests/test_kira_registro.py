import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import tempfile

from kira_registro import Registro


def lectura(relato, comentario, conexion='[[Tema]]'):
    return f'## Relato\n\n> [!fuente] Fuente\n\n{relato}\n\n> [!kira] Lectura de Kira\n> {comentario}\n\n> [!conexiones] Conectado con\n> {conexion}\n'


class RegistroTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Registro(Path(tmp.name))
        self.ruta = 'Semanas/L.md'
        self.a = lectura('Borrador', 'Idea')
        self.b = lectura('Revisión humana', 'Idea')
        self.r.publicar('id1', self.ruta, self.r.textos_kira(self.a))

    def test_correccion_detectada_una_vez(self):
        self.assertEqual(self.r.corregidas({self.ruta: lectura('Borrador', 'Idea', '[[Otra]]')}), [])
        self.assertEqual(self.r.corregidas({self.ruta: self.b}), ['id1'])
        self.assertEqual(self.r.corregidas({self.ruta: self.b}), [])

    def test_ejemplos_prioriza_correcciones_y_respeta_limite(self):
        marca = '---\nejemplo: true\n---\n'
        notas = {self.ruta: self.b, 'Semanas/A.md': marca + self.a, 'Semanas/B.md': marca + 'z'*20000}
        self.r.corregidas(notas)
        textos, par = self.r.ejemplos(notas, None)
        self.assertIn('Revisión humana', textos[0])
        self.assertEqual(par, {'antes': self.r.textos_kira(self.a), 'despues': self.r.textos_kira(self.b)})
        self.assertLessEqual(sum(map(len, textos)), 15000)
        self.assertNotIn('Revisión humana', ''.join(self.r.ejemplos(notas, 'id1')[0]))

    def test_piezas_se_conservan_al_republicar(self):
        piezas = [dict(nota='Proyectos/P.md', tipo='hito', texto='Se instaló.')]
        self.r.guardar_piezas('id1', piezas)
        self.r.publicar('id1', self.ruta, self.r.textos_kira(self.b))
        self.assertEqual(self.r.piezas('id1'), piezas)

    def test_correccion_sigue_siendo_ejemplo_tras_rehacer(self):
        self.r.corregidas({self.ruta: self.b})
        self.r.publicar('id1', self.ruta, self.r.textos_kira(self.a))
        self.assertIn('Revisión humana', self.r.ejemplos({self.ruta: self.a}, None)[0][0])
