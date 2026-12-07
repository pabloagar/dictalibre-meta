"""Integración sobre copias en memoria. Ninguna operación escribe en disco."""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from kira_boveda import MESES, enlace_legible, escribir_nota, fecha_larga, leer_nota, lunes, ruta_valida, seccion

CONTEXTO_SEMANA = re.compile(r'^Del [^\n]* · \d+ grabaci[^\n]*', re.M)
PORTADA = 'Semanas/Cuaderno de portada.md'
ENLACE = re.compile(r'\[\[[^\]\n]+\]\]')


class PiezaInvalida(ValueError):
    pass


def bloque(texto):
    return re.compile(r'^' + re.escape(texto) + r'(?=\n|\Z)', re.M)


def sustituir(texto, antes, despues):
    if not antes or len(list(bloque(antes).finditer(texto))) != 1:
        raise PiezaInvalida('La pieza que se debe reemplazar es ambigua o cambió.')
    return bloque(antes).sub(lambda _: despues, texto, count=1)


def poner_seccion(texto, nombre, contenido):
    patron = re.compile(r'(^## ' + re.escape(nombre) + r'[ \t]*$).*?(?=^#{1,2} |\Z)', re.M | re.S)
    nuevo = f'## {nombre}\n\n{contenido.strip()}\n\n'
    if patron.search(texto):
        return patron.sub(lambda _: nuevo, texto, count=1).rstrip() + '\n'
    # Las conexiones son el pie de la ficha.
    antes, sep, despues = texto.partition('> [!conexiones]')
    return (antes.rstrip() + '\n\n' + nuevo + sep + despues).strip() + '\n'


def contenido_seccion(texto, nombre):
    return seccion(texto, nombre).split('> [!conexiones]')[0].strip()


def editar_seccion(texto, nombre, contenido):
    antes, sep, pie = texto.partition('> [!conexiones]')
    return poner_seccion(antes, nombre, contenido).rstrip() + ('\n\n' + sep + pie if sep else '\n')


def conectar(texto, destinos):
    m = re.search(r'^> \[!conexiones\][^\n]*(?:\n>(?! \[!)[^\n]*)*', texto, re.M)
    actual = m[0] if m else '> [!conexiones] Conectado con'
    nuevo = actual
    for destino in destinos:
        nombre = destino.removesuffix('.md')
        if not re.search(r'\[\[' + re.escape(nombre) + r'(?:\.md)?(?:\|[^\]]*)?\]\]', nuevo):
            nuevo += f'\n> - {enlace_legible(nombre)}'
    if m:
        return texto[:m.start()] + nuevo + texto[m.end():]
    return texto.rstrip() + '\n\n' + nuevo + '\n'


def fecha_texto(texto):
    iso = re.search(r'\b(\d{4}-\d\d-\d\d)(?:[T_ ](\d\d)[:-](\d\d))?', texto)
    if iso:
        return datetime.fromisoformat(iso[1] + 'T' + (iso[2] or '00') + ':' + (iso[3] or '00'))
    m = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{4})', texto)
    if m:
        dia, mes, ano = map(int, m.groups())
    else:
        m = re.search(r'\b(\d{1,2}) de (' + '|'.join(MESES) + r') de (\d{4})', texto, re.I)
        if not m:
            return None
        dia, mes, ano = int(m[1]), MESES.index(m[2].lower()) + 1, int(m[3])
    hora = re.search(r'\b(\d\d):(\d\d)\b', texto)
    return datetime(ano, mes, dia, *(map(int, hora.groups()) if hora else (0, 0)))


def periodo(inicio, fin):
    if inicio.month == fin.month:
        primero = str(inicio.day)
    elif inicio.year == fin.year:
        primero = f'{inicio.day} de {MESES[inicio.month-1]}'
    else:
        primero = fecha_larga(inicio)
    return f'Del {primero} al {fecha_larga(fin)}'


def aplicar(notas, lectura, fuente, ops, previas, vigentes):
    docs = dict(notas)
    piezas = []
    bloqueadas = set()
    retiradas = {}
    inicio = date.fromisoformat(lunes(fuente['fecha']))
    semana = f'Semanas/{inicio}.md'
    if lectura == semana or not ruta_valida(lectura) or lectura not in docs:
        raise PiezaInvalida('Ruta de lectura inválida.')

    def registrar(ruta, tipo, texto):
        piezas.append(dict(nota=ruta, tipo=tipo, texto=texto))

    def permitir_retiro(ruta, texto):
        retiradas.setdefault(ruta, []).append(texto)

    # Un bloque manual deja una marca persistente. Nunca se reclama como propio.
    for p in previas:
        ruta, tipo, original = p['nota'], p['tipo'], p['texto']
        if not ruta_valida(ruta):
            raise PiezaInvalida('Ruta previa inválida.')
        if tipo == 'respetada':
            piezas.append(p)
            bloqueadas.add((ruta, p.get('original')))
            continue
        texto = docs.get(ruta, '')
        props, cuerpo = leer_nota(texto)
        presente = props.get('resumen') == original if tipo == 'semana_resumen' else bool(bloque(original).search(cuerpo))
        if original not in vigentes or not presente:
            bloqueadas.add((ruta, tipo))
            piezas.append(dict(p, tipo='respetada', original=tipo))
        elif tipo == 'destacado' and ruta == PORTADA and not ops['portada']['destacado']:
            # El destacado desaparece si la nueva versión retira su propia pieza.
            docs[ruta] = sustituir(texto, original, '')
            permitir_retiro(ruta, original)
        elif tipo not in ('semana_resumen', 'semana_hilo', 'idea', 'destacado'):
            docs[ruta] = sustituir(texto, original, p.get('anterior', ''))
            permitir_retiro(ruta, original)

    destinos = []
    usados = set()
    for carpeta, operaciones in [('Proyectos', ops['creaciones']), ('Conocimientos', ops['conocimientos'])]:
        for op in operaciones:
            ruta = op['ruta']
            if not ruta_valida(ruta) or not ruta.startswith(carpeta + '/') or ruta.casefold() in usados:
                raise PiezaInvalida('Destino inválido o repetido.')
            usados.add(ruta.casefold())
            destinos.append(ruta)
            titulo = Path(ruta).stem
            nueva = op['nueva']
            if ruta not in docs:
                if not nueva:
                    raise PiezaInvalida('Falta el contenido de la ficha nueva.')
                proyecto = carpeta == 'Proyectos'
                area = 'Mis creaciones' if proyecto else 'Mi biblioteca'
                props = dict(tipo='proyecto' if proyecto else 'conocimiento', titulo=titulo,
                             cssclasses=['coppermind', 'coppermind-portada'])
                cuerpo = f'> [!miga]\n> [[{area}]]\n\n# {titulo}\n\n'
                if proyecto:
                    props.update(estado=nueva['estado'], resumen=nueva['proposito'])
                    cuerpo += f"Creación · {nueva['inicio']} · {nueva['estado']}\n\n{nueva['proposito']}"
                else:
                    cuerpo += 'Biblioteca · aparece en 0 grabaciones\n\n' + nueva['idea']
                docs[ruta] = escribir_nota(props, cuerpo)
            texto = docs[ruta]
            if carpeta == 'Proyectos':
                historia = contenido_seccion(texto, 'Historia').splitlines()
                cambio = op['completa']
                if cambio and (ruta, 'hito') not in bloqueadas:
                    anterior, nueva = cambio['anterior'], cambio['nueva']
                    if historia.count(anterior) != 1 or set(ENLACE.findall(anterior)) - set(ENLACE.findall(nueva)):
                        raise PiezaInvalida('El hito cambió o perdió enlaces.')
                    historia[historia.index(anterior)] = nueva
                    piezas.append(dict(nota=ruta, tipo='hito', texto=nueva, anterior=anterior))
                    permitir_retiro(ruta, anterior)
                hito = op['hito']
                if hito and (ruta, 'hito') not in bloqueadas and hito['texto'] not in historia:
                    posicion = next((i for i, h in enumerate(historia) if hito['antes_de'] and h.startswith(hito['antes_de'])), len(historia))
                    historia.insert(posicion, hito['texto'])
                    registrar(ruta, 'hito', hito['texto'])
                docs[ruta] = editar_seccion(texto, 'Historia', '\n'.join(h for h in historia if h.strip()))
            else:
                nombre = 'Cómo fue apareciendo'
                apariciones = [p for p in re.split(r'\n\s*\n', contenido_seccion(texto, nombre)) if p]
                aparicion = op['aparicion'].strip()
                if aparicion and (ruta, 'aparicion') not in bloqueadas and aparicion not in apariciones:
                    fecha = fecha_texto(aparicion) or fuente['fecha']
                    pos = next((i for i, p in enumerate(apariciones) if (fecha_texto(p) or datetime.min) > fecha), len(apariciones))
                    apariciones.insert(pos, aparicion)
                    registrar(ruta, 'aparicion', aparicion)
                texto = editar_seccion(texto, nombre, '\n\n'.join(apariciones))
                cabecera, sep, resto = texto.partition('## ' + nombre)
                contexto = re.search(r'^Biblioteca · [^\n]+', cabecera, re.M)
                if not contexto:
                    encabezado = re.search(r'^# [^\n]+', cabecera, re.M)
                    if encabezado:
                        pos = encabezado.end()
                        cabecera = cabecera[:pos] + '\n\nBiblioteca · aparece en 0 grabaciones' + cabecera[pos:]
                        contexto = re.search(r'^Biblioteca · [^\n]+', cabecera, re.M)
                if contexto:
                    fechas = [f for p in apariciones if (f := fecha_texto(p))]
                    nuevo = f'Biblioteca · aparece en {len(apariciones)} grabaciones'
                    if fechas:
                        nuevo += ', desde el ' + fecha_larga(min(fechas))
                    idea = cabecera[contexto.end():].strip().split('\n\n')[0]
                    cola = cabecera[contexto.end():]
                    if op['idea_actual'] and (ruta, 'idea') not in bloqueadas and idea:
                        cola = sustituir(cola, idea, op['idea_actual'])
                        registrar(ruta, 'idea', op['idea_actual'])
                    cabecera = cabecera[:contexto.start()] + nuevo + cola
                docs[ruta] = cabecera + sep + resto
            docs[ruta] = conectar(docs[ruta], [lectura])

    valor = ops['semana']
    if not all(valor[k].strip() for k in ('resumen', 'hilo', 'linea')) or '\n' in valor['linea']:
        raise PiezaInvalida('La integración semanal necesita resumen, hilo y una línea por grabación.')
    props, cuerpo = leer_nota(docs.get(semana, f'> [!miga]\n> [[Mi trayectoria]]\n\n# Semana del {fecha_larga(inicio)}\n'))
    if semana not in notas:
        props.update(tipo='semana', cssclasses=['coppermind', 'coppermind-portada'])
    if (semana, 'semana_resumen') not in bloqueadas:
        props['resumen'] = valor['resumen']
        registrar(semana, 'semana_resumen', valor['resumen'])
    seccion_actual = contenido_seccion(cuerpo, 'Grabaciones')
    cab, etiqueta, resto = seccion_actual.partition('> [!grabaciones]')
    filas = resto.splitlines() if etiqueta else []
    rotulo = '> [!grabaciones]' + (filas.pop(0) if filas else '')
    filas = [linea for linea in filas if linea.strip()]
    enlace = f"[[Diario/{fuente['diario_id']}|Transcripción]]"
    linea = '> - ' + re.sub(r'^(?:>\s*)?(?:-\s*)?', '', valor['linea'].strip())
    if enlace not in linea:
        linea += ' ' + enlace
    patron_fuente = re.compile(r'\[\[Diario/' + re.escape(fuente['diario_id']) + r'(?:\.md)?(?:\|[^\]]*)?\]\]')
    if (semana, 'semana_linea') not in bloqueadas and not any(patron_fuente.search(f) for f in filas):
        hora = fuente['fecha'].strftime('%H:%M')
        pos = next((i for i, f in enumerate(filas) if (m := re.search(r'\b\d\d:\d\d\b', f)) and m[0] > hora), len(filas))
        filas.insert(pos, linea)
        registrar(semana, 'semana_linea', linea)
    cuerpo = editar_seccion(cuerpo, 'Grabaciones', '\n'.join([cab.rstrip(), rotulo, *filas]).strip())
    cab, sep, resto = cuerpo.partition('## Grabaciones')
    ctx = CONTEXTO_SEMANA.search(cab)
    conteo = sum(bool(re.search(r'\[\[Diario/|^>\s*[-*] ', f)) for f in filas)
    contexto = periodo(inicio, inicio + timedelta(days=6)) + f" · {conteo} " + ('grabación' if conteo == 1 else 'grabaciones')
    if ctx:
        # El primer bloque tras el contexto es la síntesis; preservar otros encabezados.
        hilo, division, extra = cab[ctx.end():].partition('\n## ')
        prefijo = cab[:ctx.start()]
    else:
        prefijo, hilo, division, extra = cab.rstrip() + '\n\n', '', '', ''
    if (semana, 'semana_hilo') not in bloqueadas:
        hilo = valor['hilo']
        registrar(semana, 'semana_hilo', hilo)
    cuerpo = prefijo + contexto + '\n\n' + hilo.strip() + division + extra + '\n\n' + sep + resto
    docs[semana] = escribir_nota(props, conectar(cuerpo, [lectura, *destinos]))
    docs[lectura] = conectar(docs[lectura], [semana, *destinos])

    portada = docs.get(PORTADA, '# Cuaderno de portada\n')
    destacado = ops['portada']['destacado']
    actual = contenido_seccion(portada, 'Destacado')
    if destacado and (PORTADA, 'destacado') not in bloqueadas:
        meta, _ = leer_nota(portada)
        fecha = fecha_texto(str(meta.get('fecha_destacado', ''))) or fecha_texto(actual)
        if not fecha:
            for enlace_actual in ENLACE.findall(actual):
                destino = enlace_actual[2:-2].split('|')[0].removesuffix('.md')
                ficha = notas.get(destino + '.md', notas.get('Semanas/' + destino + '.md', ''))
                fecha = fecha_texto(str(leer_nota(ficha)[0].get('fecha', '')))
                if fecha:
                    break
        propio = any(p['tipo'] == 'destacado' and p['texto'] == actual for p in previas)
        if not actual or propio or (fecha and fuente['fecha'] > fecha):
            if actual:
                permitir_retiro(PORTADA, actual)
            portada = editar_seccion(portada, 'Destacado', destacado)
            meta, cuerpo = leer_nota(portada)
            meta['fecha_destacado'] = fuente['fecha'].isoformat()
            portada = escribir_nota(meta, cuerpo)
            registrar(PORTADA, 'destacado', destacado)
    fragmento = ops['portada']['fragmento']
    if fragmento and (PORTADA, 'fragmento') not in bloqueadas:
        filas = contenido_seccion(portada, 'Fragmentos').splitlines()
        nueva, sale = fragmento['linea'], fragmento['sale']
        posiciones = [i for i, f in enumerate(filas) if sale and sale in f]
        ocupadas = len([f for f in filas if f.strip().startswith('> -')])
        # Un fragmento dudoso nunca bloquea la integración: si no se identifica el que sale,
        # se agrega solo cuando hay espacio y, si no lo hay, la portada queda como estaba.
        cabe = len(posiciones) == 1 or ocupadas < 4
        if nueva not in filas and cabe:
            if len(posiciones) == 1:
                anterior = filas[posiciones[0]]
                permitir_retiro(PORTADA, anterior)
                filas[posiciones[0]] = nueva
            else:
                filas.append(nueva)
            portada = editar_seccion(portada, 'Fragmentos', '\n'.join(filas))
            pieza = dict(nota=PORTADA, tipo='fragmento', texto=nueva)
            if len(posiciones) == 1:
                pieza['anterior'] = anterior
            piezas.append(pieza)
    if destacado or fragmento:
        if portada != '# Cuaderno de portada\n':
            docs[PORTADA] = portada

    cambios = {k: v for k, v in docs.items() if v != notas.get(k)}
    for ruta, nuevo in cambios.items():
        antes = notas.get(ruta, '')
        for retirado in retiradas.get(ruta, []):
            antes = antes.replace(retirado, '', 1)
        perdidos = set(ENLACE.findall(antes)) - set(ENLACE.findall(nuevo))
        historia = [h for h in contenido_seccion(antes, 'Historia').splitlines() if h.startswith('- **')]
        apariciones = [p for p in re.split(r'\n\s*\n', contenido_seccion(antes, 'Cómo fue apareciendo')) if p]
        if perdidos or any(p not in nuevo for p in historia + apariciones):
            raise PiezaInvalida('La operación perdería historia o enlaces.')
    return cambios, piezas
