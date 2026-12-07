"""Lectura estructurada de las notas y formato de las fichas del diario."""
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from diary import CAPTURE_ID

MESES = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
PRESENTACION = 'Presentación del archivo'
# «Cómo trabaja Kira» lleva la regla de privacidad (omitir datos de pacientes): va a todas las etapas.
TRABAJO = 'Cómo trabaja Kira'
EDITORIAL = ('Criterio para leer una grabación', 'Cómo escribir el relato y la lectura', PRESENTACION, TRABAJO)
ARCHIVO = ('La lógica del archivo', 'Las cuatro áreas de Inicio', PRESENTACION, TRABAJO)
RUTA = re.compile(r'(Semanas|Proyectos|Conocimientos)/[^.<>:"/\\|?*\x00-\x1f][^<>:"/\\|?*\x00-\x1f]*\.md')


def ruta_valida(ruta):
    return bool(RUTA.fullmatch(ruta)) and not Path(ruta).is_reserved()


def leer_nota(texto):
    m = re.match(r'^---\r?\n(.*?)^---[ \t]*\r?(?:\n|$)', texto, re.S | re.M)
    if not m:
        return {}, texto
    props = yaml.safe_load(m[1]) or {}
    if not isinstance(props, dict):
        raise ValueError('Propiedades inválidas.')
    return props, texto[m.end():]


def escribir_nota(props, cuerpo):
    if not props:
        return cuerpo
    campos = []
    for clave, valor in props.items():
        inline = clave == 'cssclasses' and isinstance(valor, list)
        if inline:
            campos.append('cssclasses: ' + yaml.safe_dump(valor, default_flow_style=True, allow_unicode=True).strip())
        else:
            campos.append(yaml.safe_dump({clave: valor}, sort_keys=False, allow_unicode=True, width=10000).rstrip())
    return '---\n' + '\n'.join(campos) + '\n---\n\n' + cuerpo.lstrip('\n')


def seccion(texto, encabezado):
    m = re.search(r'^## '+ re.escape(encabezado) + r'[ \t]*\r?\n(.*?)(?=^#{1,2} |\Z)', texto, re.M | re.S)
    return m[1].strip() if m else ''


def reglas(agents, etapa):
    partes = []
    for nombre in ARCHIVO if etapa == 'integrar' else EDITORIAL:
        contenido = seccion(agents, nombre)
        if contenido:
            partes.append(f'## {nombre}\n{contenido}')
    return '\n\n'.join(partes)


def indice(notas):
    semanas = sorted(k for k in notas if re.fullmatch(r'Semanas/\d{4}-\d\d-\d\d\.md', k))[-2:]
    fichas = sorted(k for k in notas if k.startswith(('Proyectos/', 'Conocimientos/')))
    lineas = []
    for ruta in fichas + semanas:
        p, _ = leer_nota(notas[ruta])
        lineas.append(' · '.join(map(str, (ruta, p.get('titulo', Path(ruta).stem),
                                           p.get('aliases', []), p.get('resumen', '')))))
    return '\n'.join(lineas)


def lunes(fecha):
    if fecha.tzinfo is not None:
        fecha = fecha.astimezone(ZoneInfo('America/Santiago'))
    return (fecha.date() - timedelta(days=fecha.weekday())).isoformat()


def fuente(nombre, texto):
    props, cuerpo = leer_nota(texto)
    clave = Path(nombre).stem
    if props.get('diario_id', clave) != clave:
        raise ValueError('El identificador no coincide con la fuente.')
    fecha = datetime.strptime(clave[:19], '%Y-%m-%d_%H-%M-%S')
    audio = re.search(r'!\[\[Diario/[^\]\n]+\]\]', cuerpo)
    transcripcion = re.sub(r'^> ?', '', seccion(cuerpo, 'Transcripción'), flags=re.M)
    return dict(diario_id=clave, fecha=fecha, duracion_segundos=props.get('duracion_segundos', 0),
                origen='PC' if CAPTURE_ID.fullmatch(clave.removesuffix('_recuperado')) else 'celular',
                audio=audio[0] if audio else '', transcripcion=transcripcion)


def buscar_lectura(notas, diario_id):
    for ruta, texto in notas.items():
        if not ruta.startswith('Semanas/'):
            continue
        props, cuerpo = leer_nota(texto)
        if props.get('tipo') == 'lectura' and (props.get('diario_id') == diario_id or
                (not props.get('diario_id') and re.search(r'!\[\[Diario/' + re.escape(diario_id) + r'\.\w+\]\]', cuerpo))):
            return ruta
    return None


def fecha_larga(fecha):
    return f'{fecha.day} de {MESES[fecha.month-1]} de {fecha.year}'


def contexto_lectura(f):
    fecha = f['fecha']
    minutos, segundos = divmod(int(f['duracion_segundos'] + 0.5), 60)
    duracion = (f'{minutos} min ' if minutos else '') + f'{segundos} s'
    return f"{fecha_larga(fecha)} · {fecha:%H:%M} · {duracion} · grabado en el {f['origen']}"


def cita(texto):
    return '\n'.join(('> ' + linea).rstrip() for linea in texto.splitlines())


FUENTE = '> [!fuente] Escrito por Kira a partir de tus palabras. No reemplaza la transcripción, que está completa más abajo.'


def enlace_legible(ruta):
    """`[[ruta|Nombre legible]]`, como piden las conexiones de AGENTS.md."""
    ruta = ruta.removesuffix('.md')
    nombre = ruta.rsplit('/', 1)[-1]
    m = re.fullmatch(r'Semanas/(\d{4})-(\d\d)-(\d\d)', ruta)
    if m:
        nombre = f'Semana del {int(m[3])} de {MESES[int(m[2]) - 1]} de {m[1]}'
    return f'[[{ruta}|{nombre}]]'


def armar_lectura(fuente, escrito, conexiones, revision):
    clave = fuente['diario_id']
    titulo = escrito['titulo']
    props = dict(tipo='lectura', titulo=titulo, diario_id=clave, fecha=fuente['fecha'].isoformat(),
                 duracion_segundos=fuente['duracion_segundos'], origen=fuente['origen'],
                 cssclasses=['coppermind', 'coppermind-portada', 'coppermind-lectura'], revision_kira=revision)
    partes = ['> [!miga]\n> [[Mi diario]]', '# ' + titulo, contexto_lectura(fuente), fuente['audio']]
    palabras = f'Mis palabras\n> ![[Diario/{clave}#Transcripción]]'
    if escrito['relato'] is None:
        partes.append('> [!palabras] ' + palabras)
    else:
        partes.extend(['## Relato', FUENTE, escrito['relato']])
    partes.append('> [!kira] Lectura de Kira\n' + cita(escrito['lectura_kira']))
    # Las conexiones son solo enlaces: lo que aporta cada nota ya lo cuentan el relato y la integración.
    enlaces = [f'> - {enlace_legible(ruta)}' for ruta, _ in conexiones]
    partes.append('\n'.join(['> [!conexiones] Conectado con', *enlaces]))
    if escrito['relato'] is not None:
        partes.append('> [!palabras]- ' + palabras)
    return escribir_nota(props, '\n\n'.join(filter(None, partes)) + '\n')
