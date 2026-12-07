"""Registro local de autoría, ejemplos y operaciones pendientes."""
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from kira_boveda import cita, leer_nota, seccion


def ahora():
    return datetime.now(timezone.utc).isoformat()


def huella(textos):
    return hashlib.sha256(json.dumps(textos, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def guardar(ruta, texto):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(dir=ruta.parent, delete=False, mode='w', encoding='utf-8') as f:
            temporal = Path(f.name)
            f.write(texto)
        os.replace(temporal, ruta)
    finally:
        if temporal:
            temporal.unlink(missing_ok=True)


def clave_segura(clave):
    if not re.fullmatch(r'[\w-]+', clave) or Path(clave).is_reserved():
        raise ValueError('Identificador de grabación inválido.')
    return clave


class Registro:
    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def textos_kira(cuerpo):
        relato = seccion(cuerpo, 'Relato')
        relato = re.split(r'^> \[!(?:kira|conexiones|palabras)\]', relato, maxsplit=1, flags=re.M)[0]
        relato = re.sub(r'^> \[!fuente\].*(?:\n>.*)*', '', relato, flags=re.M)
        m = re.search(r'^> \[!kira\][^\n]*\n((?:^>(?! \[!)[^\n]*(?:\n|$))*)', cuerpo, re.M)
        return dict(relato=relato.strip(), lectura_kira=re.sub(r'^> ?', '', m[1], flags=re.M).strip() if m else '')

    def archivo(self, clave):
        return self.carpeta / 'lecturas' / (clave_segura(clave) + '.json')

    def leer(self, clave):
        p = self.archivo(clave)
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}

    def actualizar(self, clave, **campos):
        guardar(self.archivo(clave), json.dumps({**self.leer(clave), **campos}, ensure_ascii=False, indent=2))

    def publicar(self, diario_id, ruta, textos):
        self.actualizar(diario_id, ruta=ruta, kira=textos, hash=huella(textos))

    def guardar_piezas(self, diario_id, piezas):
        self.actualizar(diario_id, piezas=piezas)

    def piezas(self, diario_id):
        return self.leer(diario_id).get('piezas', [])

    def registros(self):
        for p in sorted((self.carpeta / 'lecturas').glob('*.json')):
            yield p.stem, self.leer(p.stem)

    def corregidas(self, notas):
        cambios = []
        for clave, registro in self.registros():
            if registro.get('transaccion') or registro.get('ruta') not in notas:
                continue
            actual = self.textos_kira(notas[registro['ruta']])
            if huella(actual) != registro['hash']:
                historial = registro.get('correcciones', [])
                historial.append(dict(fecha=ahora(), kira=registro['kira'], pablo=actual))
                self.actualizar(clave, correcciones=historial, hash=huella(actual), propagar=True)
                cambios.append(clave)
        return cambios

    def ejemplos(self, notas, excluir=None, limite=15000):
        ultimas = []
        usadas = set()
        for clave, r in self.registros():
            if clave == excluir:
                usadas.add(r.get('ruta'))
            elif r.get('correcciones'):
                ultimas.append((r['correcciones'][-1]['fecha'], r['ruta'], r['correcciones'][-1]))
        candidatos = []
        par = None
        for _, ruta, c in sorted(ultimas, reverse=True):
            usadas.add(ruta)
            if par is None:
                par = dict(antes=c['kira'], despues=c['pablo'])
            t = c['pablo']
            candidatos.append('## Relato\n\n' + t['relato'] + '\n\n> [!kira] Lectura de Kira\n' + cita(t['lectura_kira']))
        for ruta, texto in sorted(notas.items()):
            props, _ = leer_nota(texto)
            if ruta not in usadas and props.get('ejemplo') is True and (not excluir or props.get('diario_id') != excluir):
                candidatos.append(texto)
        ejemplos = []
        for t in candidatos[:3]:
            if limite <= 0:
                break
            ejemplos.append(t[:limite])
            limite -= len(ejemplos[-1])
        return ejemplos, par

    def guardar_anterior(self, diario_id, texto):
        marca = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        guardar(self.carpeta / 'anteriores' / f'{clave_segura(diario_id)}-{marca}.md', texto)

    def anotar(self, evento):
        with (self.carpeta / 'revisiones.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(dict(evento, fecha=ahora()), ensure_ascii=False) + '\n')
