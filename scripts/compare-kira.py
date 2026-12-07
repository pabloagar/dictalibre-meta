"""Comparación editorial A/B. La bóveda se abre únicamente para lectura."""
import argparse
import json
import secrets
import sys
import tempfile
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from diary import locations
from diary_week import cargar_notas
from kira_boveda import armar_lectura, buscar_lectura, fuente
from kira_etapas import escribir_y_revisar
from kira_motor import ejecutar as llamar_motor
from kira_registro import Registro, clave_segura, guardar


def comparar(diary, estado, ids, ejecutar=llamar_motor):
    if estado.resolve().is_relative_to(diary.parent.resolve()):
        raise ValueError('La comparación debe guardarse fuera de la bóveda.')
    registro = Registro(estado)
    notas = cargar_notas(diary.parent)
    guia = (diary.parent / 'AGENTS.md').read_text(encoding='utf-8-sig')
    salida = estado / 'comparacion'
    salida.mkdir(exist_ok=True)

    def cargar(nombre):
        p = salida / nombre
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}

    clave_ab, resumen = cargar('clave.json'), cargar('resumen.json')
    for clave in ids:
        clave_segura(clave)
        if clave in clave_ab or any((salida / f'{clave}-{l}.md').exists() for l in 'AB'):
            raise ValueError('Ya existen resultados para esta grabación.')
        fuente_md = diary / f'{clave}.md'
        f = fuente(clave, fuente_md.read_text(encoding='utf-8-sig'))
        ruta = buscar_lectura(notas, clave)
        muestras = registro.ejemplos({k: v for k, v in notas.items() if k != ruta}, clave)
        letras = ['A', 'B']
        secrets.SystemRandom().shuffle(letras)
        resultados = {}
        resumen[clave] = {}
        clave_ab[clave] = {}
        for motor, letra in zip(('codex', 'claude'), letras):
            config = dict(kira_modelos=dict(escribir=motor, revisar=motor))
            with tempfile.TemporaryDirectory(dir=estado) as tmp:
                llamar = partial(ejecutar, config=config, tmp=Path(tmp))
                escrito, antes, despues = escribir_y_revisar(f, guia, notas, muestras, llamar)
            resultados[letra] = armar_lectura(f, escrito, [], 'con observaciones' if despues else 'ok')
            resumen[clave][motor] = dict(antes=antes, despues=despues)
            clave_ab[clave][letra] = motor
        for letra, texto in resultados.items():
            guardar(salida / f'{clave}-{letra}.md', texto)
        guardar(salida / 'clave.json', json.dumps(clave_ab, ensure_ascii=False, indent=2))
        guardar(salida / 'resumen.json', json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('diario_id', nargs='+')
    args = parser.parse_args()
    diary, _ = locations()
    comparar(diary, ROOT / 'data/local/kira', args.diario_id)
