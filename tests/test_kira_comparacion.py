import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import hashlib
import json
import runpy
import tempfile

comparar = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/compare-kira.py'))['comparar']


class ComparacionTests(unittest.TestCase):
    def test_comparacion_ciega_no_modifica_boveda(self):
        with tempfile.TemporaryDirectory() as carpeta:
            vault = Path(carpeta) / 'vault'
            diario = vault / 'Diario'
            diario.mkdir(parents=True)
            (vault / 'AGENTS.md').write_text('# Guía', encoding='utf-8')
            ids = ['2026-12-07_01-00-00_a', '2026-12-07_02-00-00_b']
            for clave in ids:
                (diario / (clave + '.md')).write_text('## Transcripción\n> Armé un cubo.', encoding='utf-8')
            def hashes():
                return {p.relative_to(vault): hashlib.sha256(p.read_bytes()).digest()
                        for p in vault.rglob('*') if p.is_file()}
            original = hashes()
            llamadas = []
            def motor(etapa, prompt, config, tmp):
                llamadas.append((etapa, config['kira_modelos'][etapa]))
                if etapa == 'escribir':
                    return dict(titulo='Un cubo', relato=None, lectura_kira='Una prueba.', cita_destacada='Armé un cubo.',
                                relacionadas=[], nuevas=[], temas='Cubos')
                return dict(sin_respaldo=[], omisiones=[], confusas=[])
            estado = Path(carpeta) / 'estado'
            comparar(diario, estado, ids, ejecutar=motor)
            salida = estado / 'comparacion'
            clave_ab = json.loads((salida / 'clave.json').read_text(encoding='utf-8'))
            resumen = json.loads((salida / 'resumen.json').read_text(encoding='utf-8'))
            for clave in ids:
                self.assertEqual(set(clave_ab[clave].values()), {'codex', 'claude'})
                self.assertEqual(set(resumen[clave]), {'codex', 'claude'})
                for letra in 'AB':
                    texto = (salida / f'{clave}-{letra}.md').read_text(encoding='utf-8')
                    self.assertIn('Una prueba.', texto)
                    self.assertNotIn('claude', texto)
            self.assertEqual(len(llamadas), 8)
            self.assertEqual(hashes(), original)
