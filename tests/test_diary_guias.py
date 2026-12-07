"""Guías del diario y sus rutas en el servidor. Solo datos sintéticos."""
import base64
import http.client
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
sys.path.insert(0, str(BACKEND))
import diary_guias as guias
import kira_etapas

GUIA = {'titulo': 'Sesión de prueba', 'rotulo': 'Prueba', 'frase': '«Lo primero que recuerdo de esa sala es el olor a café»',
        'hPreg': 'Preguntas', 'preguntas': [{'t': '¿Qué estabas haciendo cuando todo empezó a cambiar?'}],
        'mas': [{'h': 'Pistas', 'items': [{'b': 'Fotos.', 't': 'Mira las de esos meses, por corroborar.'}]}],
        'intro': [], 'original': False, 'soloOriginal': False, '<script>': 'x'}


class GuideStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.diary = Path(tmp.name) / 'Diario'
        self.work = self.diary / '.trabajo'
        self.work.mkdir(parents=True)

    def test_clean_names_never_leave_the_folder(self):
        self.assertEqual(guias.limpiar_nombre('../../Windows/system32/x.html'), 'x.html')
        self.assertEqual(guias.limpiar_nombre('C:\\temp\\..\\guía 4.PDF'), 'guía 4.pdf')
        self.assertEqual(guias.limpiar_nombre('CON.txt'), '_CON.txt')
        self.assertEqual(guias.limpiar_nombre('a<b>:c?.md'), 'abc.md')
        self.assertEqual(guias.limpiar_nombre('...md'), None)
        self.assertIsNone(guias.limpiar_nombre('programa.exe'))
        self.assertIsNone(guias.cargar(self.diary, '../.trabajo'))

    def test_add_replace_use_and_remove(self):
        g = guias.agregar(self.diary, GUIA, 'Sesion_04.html', b'<h1>Hola</h1>')
        self.assertRegex(g['id'], guias.ID)
        self.assertNotIn('<script>', g)
        self.assertEqual(g['formato'], 'HTML')
        self.assertFalse(g['usada'])
        self.assertEqual((self.diary / 'Guías' / g['id'] / 'Sesion_04.html').read_bytes(), b'<h1>Hola</h1>')
        self.assertTrue(guias.marcar_usada(self.diary, g['id'])['usada'])
        nueva = guias.agregar(self.diary, GUIA, 'Sesion_04 v2.html', b'<h1>Otra</h1>', reemplaza=g['id'])
        self.assertEqual(nueva['id'], g['id'])
        self.assertTrue(nueva['usada'], 'las grabaciones hechas con la versión anterior siguen contando')
        self.assertFalse((self.diary / 'Guías' / g['id'] / 'Sesion_04.html').exists())
        dos = guias.agregar(self.diary, GUIA, 'Notas.md', b'# Notas\n- una')
        self.assertTrue(dos['sinOriginal'])
        self.assertIsNone(guias.original(self.diary, dos['id']), 'Markdown no se muestra tal cual')
        self.assertEqual([x['id'] for x in guias.listar(self.diary)], [dos['id'], g['id']])
        guias.quitar(self.diary, g['id'], self.work)
        self.assertEqual([x['id'] for x in guias.listar(self.diary)], [dos['id']])
        self.assertEqual(len(list((self.work / 'guias-quitadas').iterdir())), 1)
        with self.assertRaises(ValueError):
            guias.agregar(self.diary, {'titulo': ''}, 'x.md', b'#')

    def test_kira_flags_guide_sentences_attributed_to_pablo(self):
        fecha = datetime(2026, 12, 7, 3, 17)
        fuente = {'fecha': fecha, 'transcripcion': 'Hoy hablé del consultorio y de las solicitudes.'}
        escrito = {'titulo': 'Prueba', 'relato': 'Pablo dijo: Lo primero que recuerdo de esa sala es el olor a café.',
                   'lectura_kira': 'Habló del consultorio.', 'cita_destacada': ''}
        prompts = []

        def ejecutar(etapa, prompt):
            prompts.append(prompt)
            return {'sin_respaldo': [], 'omisiones': [], 'confusas': []}
        obs = kira_etapas.revisar(fuente, escrito, 'Sin reglas.', ejecutar, GUIA)
        self.assertTrue(any('viene de la guía' in o for o in obs))
        self.assertIn('guia_de_preguntas_no_dicha_por_pablo', prompts[0])
        sin_guia = kira_etapas.revisar(fuente, escrito, 'Sin reglas.', ejecutar)
        self.assertFalse(any('viene de la guía' in o for o in sin_guia))


class GuideServerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        spec = importlib.util.spec_from_file_location('diary_server_guias', BACKEND / 'diary-server.py')
        s = self.server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s)
        s.diary = Path(tmp.name) / 'Diario'
        s.work = s.diary / '.trabajo'
        s.work.mkdir(parents=True)
        s.options = {}
        self.http = s.ThreadingHTTPServer(('127.0.0.1', 0), s.Handler)
        self.port = self.http.server_address[1]
        s.HOST = f'127.0.0.1:{self.port}'
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def request(self, method, path, body=None, origin=True, host=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        headers = {'Host': host or self.server.HOST}
        if origin:
            headers['Origin'] = 'http://' + self.server.HOST
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data

    def add(self, name, content, guide=GUIA):
        body = json.dumps({'guia': guide, 'nombre': name, 'contenido': base64.b64encode(content).decode(), 'reemplaza': None})
        return self.request('POST', '/guias/agregar', body)

    def test_other_sites_cannot_change_anything(self):
        body = json.dumps({'guia': GUIA, 'nombre': 'x.html', 'contenido': 'aA=='})
        self.assertEqual(self.request('POST', '/guias/agregar', body, origin=False)[0].status, 403)
        self.assertEqual(self.request('POST', '/start/48000', origin=False)[0].status, 403)
        self.assertEqual(self.request('GET', '/guias', host='evil.example:80')[0].status, 403)
        self.assertEqual(self.request('POST', '/discard/x/0', origin=False)[0].status, 403)

    def test_html_original_is_sandboxed_and_pdf_is_not(self):
        r, data = self.add('../../malo.html', b'<script>alert(1)</script><p>Hola</p>')
        self.assertEqual(r.status, 200)
        g = json.loads(data)
        self.assertEqual(g['archivo'], 'malo.html')
        r, data = self.request('GET', f"/guias/{g['id']}/original")
        self.assertEqual(r.status, 200)
        self.assertTrue(r.getheader('Content-Security-Policy').startswith('sandbox;'))
        self.assertIn("default-src 'none'", r.getheader('Content-Security-Policy'))
        self.assertEqual(r.getheader('X-Content-Type-Options'), 'nosniff')
        pdf = json.loads(self.add('g.pdf', b'%PDF-1.4 sintetico')[1])
        r, _ = self.request('GET', f"/guias/{pdf['id']}/original")
        self.assertEqual(r.getheader('Content-Type'), 'application/pdf')
        self.assertNotIn('sandbox', r.getheader('Content-Security-Policy'))
        self.assertEqual(self.request('GET', '/guias/..%2F..%2Fx/original')[0].status, 404)
        listed = json.loads(self.request('GET', '/guias')[1])['guias']
        self.assertEqual({x['id'] for x in listed}, {g['id'], pdf['id']})
        self.assertEqual(self.request('POST', f"/guias/{pdf['id']}/quitar")[0].status, 200)
        self.assertEqual(len(json.loads(self.request('GET', '/guias')[1])['guias']), 1)

    def test_recording_with_guide_marks_it_used_and_discard_only_removes_that_take(self):
        g = json.loads(self.add('g.html', b'<h1>G</h1>')[1])
        with patch.object(self.server, 'queue'):
            key = json.loads(self.request('POST', '/start/16000', json.dumps({'guia': g['id']}))[1])['id']
            self.assertEqual(json.loads((self.server.work / (key + '.guia')).read_text())['id'], g['id'])
            self.assertEqual(self.request('POST', f'/chunk/{key}/0', b'\x01\x00' * 100)[0].status, 200)
            self.assertEqual(self.request('POST', f'/finish/{key}/200')[0].status, 200)
        self.assertTrue(guias.cargar(self.server.diary, g['id'])['usada'])
        self.assertEqual(self.request('POST', '/start/16000', json.dumps({'guia': 'g0000000000000000'}))[0].status, 400)
        with patch.object(self.server, 'queue'):
            keep = json.loads(self.request('POST', '/start/16000')[1])['id']
            drop = json.loads(self.request('POST', '/start/16000')[1])['id']
        for k in (keep, drop):
            self.request('POST', f'/chunk/{k}/0', b'\x01\x00' * 100)
        self.assertEqual(self.request('POST', f'/discard/{drop}/0')[0].status, 400, 'una toma activa no se descarta')
        old = time.time() - 30
        for k in (keep, drop):
            os.utime(self.server.work / (k + '.pcm'), (old, old))
        state = json.loads(self.request('GET', '/state')[1])
        self.assertEqual({t['id'] for t in state['interrumpidas']}, {keep, drop})
        self.assertEqual(self.request('POST', f'/discard/{drop}/0')[0].status, 200)
        self.assertTrue((self.server.work / (keep + '.pcm')).exists())
        self.assertFalse((self.server.work / (drop + '.pcm')).exists())

    def test_page_and_measurement(self):
        r, data = self.request('GET', '/')
        if b'/diary.js' in data:
            # Transición: la pantalla anterior sigue en uso hasta activar la nueva.
            self.assertEqual(self.request('GET', '/diary.js')[0].status, 200)
        else:
            self.assertIn(b'conexion.js', data)
        self.assertNotIn(b'demo.js', data)
        self.assertIn("style-src 'self'", r.getheader('Content-Security-Policy'))
        self.assertEqual(self.request('GET', '/demo.js')[0].status, 404)
        for asset in ('tokens.css', 'diario.css', 'fechas.js', 'lector.js', 'trazo.js', 'medidor.js', 'vista.js', 'conexion.js'):
            self.assertEqual(self.request('GET', '/' + asset)[0].status, 200, asset)
        key = '2026-12-07_03-17-35_' + '0' * 32 + '_48000'
        self.assertEqual(self.request('POST', f'/medicion/{key}', json.dumps({'audioSegundos': 1}))[0].status, 200)
        self.assertEqual(json.loads((self.server.work / 'mediciones' / (key + '.json')).read_text()), {'audioSegundos': 1})
        self.assertEqual(self.request('POST', '/medicion/../x', '{}')[0].status, 400)


if __name__ == '__main__':
    unittest.main()
