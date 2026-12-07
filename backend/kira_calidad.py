"""Controles literales reproducibles, independientes del motor editorial."""
import re
import unicodedata


def normalizar(texto):
    texto = ' '.join(texto.casefold().split()).replace(' %', '%')
    while texto and unicodedata.category(texto[0]).startswith('P'):
        texto = texto[1:].lstrip()
    while texto and unicodedata.category(texto[-1]).startswith('P'):
        texto = texto[:-1].rstrip()
    return texto


def respaldada(cita, original):
    posicion = 0
    trozos = [normalizar(t) for t in re.split(r'\[(?:…|\.\.\.)\]|…', cita)]
    for trozo in filter(None, trozos):
        m = re.search(r'(?<!\w)' + re.escape(trozo) + r'(?!\w)', original[posicion:])
        if not m:
            return False
        posicion += m.end()
    return any(trozos)


def comprobar(transcripcion, escrito, permitidas=()):
    """`permitidas`: cifras que el relato puede usar sin estar en la transcripción, como la fecha de la grabación."""
    original = normalizar(transcripcion)
    relato = escrito['relato'] or ''
    citas = re.findall('«([^»]+)»', relato + '\n' + escrito['lectura_kira'])
    observaciones = [f'Cita sin respaldo literal: {c}' for c in citas + [escrito['cita_destacada']]
                     if not respaldada(c, original)]
    patron = r'\d+(?:[.,]\d+)?'
    cifras = {re.sub(r'\D', '', n) for n in re.findall(patron, original)}
    cifras.update(str(int(n)) for n in permitidas)
    cifras.update(str(n) for n in permitidas)
    for n in dict.fromkeys(re.findall(patron, relato)):
        if re.sub(r'\D', '', n) not in cifras:
            observaciones.append(f'Cifra sin respaldo: {n}')
    if escrito['relato'] is not None:
        parrafos = [normalizar(p) for p in re.split(r'\n\s*\n', relato.strip()) if p.strip()]
        if not parrafos:
            observaciones.append('El relato está vacío.')
        if len(parrafos) != len(set(parrafos)):
            observaciones.append('Hay un párrafo repetido.')
    return observaciones
