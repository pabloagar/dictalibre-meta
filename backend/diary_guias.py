"""Guías del diario: cada una en Diario/Guías/<id>/ con su archivo original y guia.json.

Kira y la transcripción solo leen la raíz de Diario/, así que una guía nunca se confunde con una grabación.
"""
import json
import os
import re
import shutil
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

CARPETA = 'Guías'
ID = re.compile(r'g[0-9a-f]{16}')
FORMATOS = {'.html': 'HTML', '.htm': 'HTML', '.docx': 'Word', '.pdf': 'PDF', '.md': 'Markdown', '.txt': 'Texto'}
MIME = {'HTML': 'text/html; charset=utf-8', 'PDF': 'application/pdf'}
RESERVADOS = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
TEXTOS = ('rotulo', 'titulo', 'meta', 'frase', 'hPreg')
MAXIMO_ARCHIVO = 25 * 1024 * 1024


def carpeta(diary):
    return Path(diary) / CARPETA


def limpiar_nombre(nombre):
    """Solo el nombre, sin rutas ni caracteres que Windows rechaza. Devuelve None si el formato no sirve."""
    nombre = unicodedata.normalize('NFC', str(nombre)).replace('\\', '/').rsplit('/', 1)[-1]
    nombre = re.sub(r'[\x00-\x1f<>:"|?*]', '', nombre).strip(' .')
    raiz, ext = os.path.splitext(nombre)
    ext = ext.lower()
    if ext not in FORMATOS:
        return None
    raiz = re.sub(r'\s+', ' ', raiz).strip(' .')[:120] or 'guia'
    if raiz.split('.')[0].upper() in RESERVADOS:
        raiz = '_' + raiz
    return raiz + ext


def _dentro(base, ruta):
    base, ruta = Path(base).resolve(), Path(ruta).resolve()
    return ruta != base and base in ruta.parents


def _texto(v, largo=2000):
    return v[:largo] if isinstance(v, str) else ''


def _items(lista, claves, largo=300):
    if not isinstance(lista, list):
        return []
    return [{k: _texto(x.get(k)) for k in claves if isinstance(x.get(k), str)} for x in lista[:largo] if isinstance(x, dict)]


def depurar(guia, archivo, formato):
    """Conserva solo los campos que entrega lector.js. El texto se muestra siempre como texto."""
    if not isinstance(guia, dict) or not _texto(guia.get('titulo')).strip():
        raise ValueError('La guía no tiene título.')
    limpia = {k: _texto(guia.get(k)) for k in TEXTOS}
    limpia.update(archivo=archivo, formato=formato,
                  original=bool(guia.get('original')), soloOriginal=bool(guia.get('soloOriginal')),
                  sinOriginal=formato not in MIME,
                  intro=_items(guia.get('intro'), ('t',)), preguntas=_items(guia.get('preguntas'), ('t',)),
                  mas=[{'h': _texto(s.get('h')), 'sub': _texto(s.get('sub')), 'pie': _texto(s.get('pie')),
                        'items': _items(s.get('items'), ('b', 't'))}
                       for s in (guia.get('mas') if isinstance(guia.get('mas'), list) else [])[:20] if isinstance(s, dict)])
    if limpia['sinOriginal']:
        limpia['original'] = limpia['soloOriginal'] = False
    return limpia


def cargar(diary, gid):
    if not isinstance(gid, str) or not ID.fullmatch(gid):
        return None
    try:
        datos = json.loads((carpeta(diary) / gid / 'guia.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return datos if isinstance(datos, dict) and datos.get('id') == gid else None


def listar(diary):
    base = carpeta(diary)
    if not base.is_dir():
        return []
    guias = [g for p in base.iterdir() if p.is_dir() and (g := cargar(diary, p.name))]
    return sorted(guias, key=lambda g: (g.get('orden', 0), g.get('agregada', '')), reverse=True)


def _escribir_json(ruta, datos):
    tmp = ruta.with_name(ruta.name + '.tmp')
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, ruta)


def agregar(diary, guia, nombre, contenido, reemplaza=None):
    archivo = limpiar_nombre(nombre)
    if not archivo:
        raise ValueError('Formato de guía no admitido.')
    if not contenido or len(contenido) > MAXIMO_ARCHIVO:
        raise ValueError('El archivo de la guía está vacío o es demasiado grande.')
    formato = FORMATOS[Path(archivo).suffix]
    datos = depurar(guia, archivo, formato)
    anterior = cargar(diary, reemplaza) if reemplaza else None
    if reemplaza and not anterior:
        raise ValueError('La guía que se iba a reemplazar ya no está.')
    gid = anterior['id'] if anterior else 'g' + uuid.uuid4().hex[:16]
    destino = carpeta(diary) / gid
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / archivo
    if not _dentro(carpeta(diary), ruta) or ruta.name == 'guia.json':
        raise ValueError('Nombre de archivo inválido.')
    tmp = destino / (archivo + '.tmp')
    tmp.write_bytes(contenido)
    os.replace(tmp, ruta)
    # «orden» sube siempre: el reloj de Windows puede repetir la misma hora en dos guardados seguidos.
    orden = max((g.get('orden', 0) for g in listar(diary)), default=0) + 1
    datos.update(id=gid, usada=bool(anterior and anterior.get('usada')), orden=orden,
                 agregada=datetime.now().astimezone().isoformat(timespec='microseconds'))
    _escribir_json(destino / 'guia.json', datos)
    if anterior and anterior.get('archivo') != archivo:
        viejo = destino / anterior['archivo']
        if _dentro(destino, viejo) and viejo.is_file():
            viejo.unlink()
    return datos


def quitar(diary, gid, trabajo):
    """La guía sale de Mis guías. Su carpeta se guarda en .trabajo; las grabaciones no se tocan."""
    if not cargar(diary, gid):
        raise ValueError('La guía ya no está.')
    papelera = Path(trabajo) / 'guias-quitadas'
    papelera.mkdir(parents=True, exist_ok=True)
    destino = papelera / (gid + datetime.now().strftime('_%Y%m%d-%H%M%S'))
    shutil.move(str(carpeta(diary) / gid), str(destino))


def original(diary, gid):
    """Ruta y tipo del archivo original, solo para HTML y PDF."""
    datos = cargar(diary, gid)
    if not datos or datos.get('formato') not in MIME:
        return None
    ruta = carpeta(diary) / gid / datos['archivo']
    if not _dentro(carpeta(diary) / gid, ruta) or not ruta.is_file():
        return None
    return ruta, MIME[datos['formato']]


def marcar_usada(diary, gid):
    datos = cargar(diary, gid)
    if datos and not datos.get('usada'):
        datos['usada'] = True
        _escribir_json(carpeta(diary) / gid / 'guia.json', datos)
    return datos
