"""Publicación incremental del diario. La nota semanal confirma cada integración."""
import re
import tempfile
from functools import partial
from pathlib import Path

import diary_guias
from diary import ROOT, configuration, processing_lock
import kira_boveda as boveda
import kira_etapas as etapas
import kira_motor
from kira_piezas import CONTEXTO_SEMANA, ENLACE, PORTADA, aplicar
from kira_registro import Registro, guardar, ahora, huella

SECTIONS = ('Semanas', 'Conocimientos', 'Proyectos')


def source_links(text):
    return set(re.findall(r'\[\[(Diario/[^\]|\n]+?)(?:\.md)?(?:\|[^\]\n]*)?\]\]', text))


def cargar_notas(vault):
    notas = {}
    for seccion in SECTIONS:
        carpeta = vault / seccion
        if carpeta.resolve() != carpeta:
            raise ValueError('Carpeta de destino redirigida.')
        for p in carpeta.glob('*.md'):
            ruta = p.relative_to(vault).as_posix()
            if p.resolve() == p and boveda.ruta_valida(ruta):
                notas[ruta] = p.read_text(encoding='utf-8-sig')
    return notas


def destino_lectura(titulo, notas):
    nombre = re.sub(r'[<>:"/\\|?*#\[\]\x00-\x1f]', ' ', titulo).strip(' .')[:120].rstrip()
    if not nombre or not boveda.ruta_valida(f'Semanas/{nombre}.md'):
        nombre = 'Lectura'
    reservados = {k.casefold() for k in (*notas, PORTADA)}
    if re.fullmatch(r'\d{4}-\d\d-\d\d', nombre):
        nombre = 'Lectura ' + nombre
    ruta = f'Semanas/{nombre}.md'
    i = 2
    while ruta.casefold() in reservados:
        ruta = f'Semanas/{nombre} ({i}).md'
        i += 1
    return ruta


def publicar(vault, notas, cambios, semana):
    def verificar(ruta):
        p = vault / ruta
        if not boveda.ruta_valida(ruta) or p.resolve() != p:
            raise ValueError('Destino de escritura inválido.')
        actual = p.read_text(encoding='utf-8-sig') if p.exists() else None
        if actual != notas.get(ruta):
            raise RuntimeError('Una nota cambió durante el análisis. Reintenta para integrar su versión actual.')
    for ruta in notas.keys() | cambios.keys():
        verificar(ruta)
    for ruta in sorted(cambios, key=lambda r: r == semana):
        verificar(ruta)
        guardar(vault / ruta, cambios[ruta])
        notas[ruta] = cambios[ruta]


def referencias(texto, notas):
    return [dict(ruta=ruta, aporte='') for ruta in notas if ruta.startswith(('Proyectos/', 'Conocimientos/'))
            and any(x[2:-2].split('|')[0].removesuffix('.md') in (ruta[:-3], Path(ruta).stem)
                    for x in ENLACE.findall(texto))]


def proteger_sintesis(registro, notas, previas, semana):
    """Consulta la última versión integrada de los campos compartidos de esta semana."""
    recientes = {}
    for _, r in registro.registros():
        for p in r.get('piezas', []):
            tipo = p.get('original', p['tipo'])
            if p['nota'] == semana and tipo in ('semana_resumen', 'semana_hilo'):
                marca = r.get('integrado', '')
                if tipo not in recientes or recientes[tipo][0] < marca:
                    recientes[tipo] = (marca, p)
    salida = list(previas)
    props, cuerpo = boveda.leer_nota(notas.get(semana, ''))
    cabecera = cuerpo.partition('## Grabaciones')[0]
    contexto = CONTEXTO_SEMANA.search(cabecera)
    hilo = cabecera[contexto.end():].partition('\n## ')[0].strip() if contexto else None
    for tipo, (_, p) in recientes.items():
        actual = props.get('resumen') if tipo == 'semana_resumen' else hilo
        if p['tipo'] == 'respetada' or actual != p['texto']:
            salida = [x for x in salida if (x['nota'], x.get('original', x['tipo'])) != (semana, tipo)]
            salida.append(dict(p, tipo='respetada', original=tipo))
    return salida


def confirmar(vault, notas, registro, clave, operacion):
    # El registro permite terminar un lote aunque el proceso se cierre entre dos reemplazos.
    pendientes = {}
    for ruta, texto in operacion['cambios'].items():
        actual = notas.get(ruta)
        if actual == texto:
            continue
        if huella(actual) != operacion['versiones'][ruta]:
            raise RuntimeError('Una nota cambió durante el análisis. Revisa la integración pendiente.')
        pendientes[ruta] = texto
    publicar(vault, notas, pendientes, operacion['semana'])
    datos = operacion['registro']
    registro.actualizar(clave, **datos, transaccion=None, integrado=ahora())
    registro.anotar(operacion['evento'])
    return operacion['titulo']


def _exito(resultado, operacion, titulo):
    # La pantalla muestra cada lectura integrada y si quedó con observaciones.
    observada = titulo.endswith(' (con observaciones)')
    resultado['integradas'].append(dict(titulo=titulo.removesuffix(' (con observaciones)'), observaciones=observada))
    resultado['semana'] = operacion.get('semana') or resultado.get('semana')
    return titulo


def organize(diary, work, estado=None, ejecutar=None, avisar=None, resultado=None):
    registro = Registro(estado if estado is not None else ROOT / 'data/local/kira')
    with processing_lock(work), tempfile.TemporaryDirectory(dir=registro.carpeta) as temp:
        config = configuration() if ejecutar is None else {}
        motor = ejecutar or partial(kira_motor.ejecutar, config=config, tmp=Path(temp))
        return _organizar(diary, registro, motor, config.get('kira_modelos', {}), avisar, resultado)


def _organizar(diary, registro, motor, motores, avisar, resultado=None):
    res = resultado if resultado is not None else {}
    res.update(integradas=[], errores=[], semana=None, kira=None)
    vault = diary.parent
    notas = cargar_notas(vault)
    agents = (vault / 'AGENTS.md').read_text(encoding='utf-8-sig')
    fuentes = {p.stem: p for p in sorted(diary.glob('*.md')) if p == p.resolve()}
    enlaces = source_links('\n'.join(t for r, t in notas.items() if r.startswith('Semanas/')
                                     and boveda.leer_nota(t)[0].get('tipo') != 'lectura'))
    exitos, errores = [], {}
    recuperadas = set()
    for clave, r in registro.registros():
        if r.get('transaccion'):
            try:
                exitos.append(_exito(res, r['transaccion'], confirmar(vault, notas, registro, clave, r['transaccion'])))
                recuperadas.add(clave)
            except (RuntimeError, OSError, ValueError) as error:
                errores[clave] = f'integrar — {error}'
    registro.corregidas(notas)
    propagar = [k for k, r in registro.registros() if r.get('propagar')]
    lecturas = {k: boveda.buscar_lectura(notas, k) for k in fuentes}
    rehacer = [k for k, r in lecturas.items() if r and boveda.leer_nota(notas[r])[0].get('rehacer') is True]
    tareas = [('propagar', k) for k in propagar] + [('rehacer', k) for k in rehacer]
    tareas += [('pendiente', k) for k in fuentes if 'Diario/' + k not in enlaces and k not in propagar + rehacer]
    if tareas and avisar:
        res['kira'] = dict(fase='escribiendo', lectura=1, total=len(tareas))
        avisar(f'Kira está empezando la lectura 1 de {len(tareas)}…')
    for i, (accion, clave) in enumerate(tareas, 1):
        if clave in errores or clave in recuperadas:
            continue
        etapa = 'integrar'

        def ejecutar(nombre, prompt):
            nonlocal etapa
            etapa = nombre
            if avisar:
                verbo = {'escribir': 'escribiendo', 'revisar': 'revisando', 'integrar': 'integrando'}[nombre]
                res['kira'] = dict(fase=verbo, lectura=i, total=len(tareas))
                avisar(f'Kira está {verbo} la lectura {i} de {len(tareas)}…')
            return motor(nombre, prompt)

        try:
            if clave not in fuentes:
                raise ValueError('Falta la transcripción original.')
            archivo = fuentes[clave]
            original = archivo.read_text(encoding='utf-8-sig')
            f = boveda.fuente(clave, original)
            # La guía que Pablo tuvo a la vista viaja aparte: nunca como parte de la grabación.
            guia = diary_guias.cargar(diary, boveda.leer_nota(original)[0].get('guia_id'))
            semana = f"Semanas/{boveda.lunes(f['fecha'])}.md"
            ruta = lecturas.get(clave)
            registro_actual = registro.leer(clave)
            escrito = registro_actual.get('escrito', {})
            antes = registro_actual.get('antes', [])
            despues = registro_actual.get('despues', [])
            vista = notas.copy()
            if not ruta or accion == 'rehacer':
                anterior = notas.get(ruta, '')
                props, _ = boveda.leer_nota(anterior)
                titulo = props.get('titulo', Path(ruta).stem) if ruta else None
                if anterior:
                    registro.guardar_anterior(clave, anterior)
                escrito, antes, despues = etapas.escribir_y_revisar(f, agents, notas,
                    registro.ejemplos({k: v for k, v in notas.items() if k != ruta}, clave), ejecutar, titulo, guia=guia)
                ruta = ruta or destino_lectura(escrito['titulo'], notas)
                conexiones = [(r['ruta'], r['aporte']) for r in escrito['relacionadas'] if r['ruta'] in notas]
                ficha = boveda.armar_lectura(f, escrito, conexiones, 'con observaciones' if despues else 'ok')
                if anterior:
                    nuevos, cuerpo = boveda.leer_nota(ficha)
                    prev = re.search(r'^> \[!conexiones\][^\n]*(?:\n>(?! \[!)[^\n]*)*', anterior, re.M)
                    if prev:
                        cuerpo = re.sub(r'^> \[!conexiones\][^\n]*(?:\n>(?! \[!)[^\n]*)*', lambda _: prev[0], cuerpo, count=1, flags=re.M)
                    props.pop('rehacer', None)
                    ficha = boveda.escribir_nota({**props, **nuevos}, cuerpo)
                else:
                    publicar(vault, notas, {ruta: ficha}, semana)
                    registro.publicar(clave, ruta, registro.textos_kira(ficha))
                    registro.actualizar(clave, escrito=escrito, antes=antes, despues=despues)
                vista[ruta] = ficha
            else:
                # Una lectura ya publicada manda sobre el borrador guardado.
                actuales = referencias(notas[ruta], notas)
                escrito = dict(escrito, relacionadas=actuales)
                if accion == 'propagar':
                    escrito = dict(relacionadas=actuales)
            ops = etapas.integrar(f, vista[ruta], escrito, agents, vista, ejecutar)
            previas = proteger_sintesis(registro, notas, registro.piezas(clave), semana)
            vigentes = {p['texto'] for p in previas if p['tipo'] != 'respetada' and
                        (p['texto'] in notas.get(p['nota'], '') or
                         boveda.leer_nota(notas.get(p['nota'], ''))[0].get('resumen') == p['texto'])}
            cambios, piezas = aplicar(vista, ruta, f, ops, previas, vigentes)
            cambios[ruta] = cambios.get(ruta, vista[ruta])
            final = cambios.get(semana, vista.get(semana, ''))
            anteriores = source_links(vista.get(semana, ''))
            nuevas_fuentes = source_links(final) - anteriores
            if nuevas_fuentes - {'Diario/' + clave}:
                raise ValueError('La línea semanal vincula una fuente ajena.')
            if 'Diario/' + clave not in source_links(final):
                raise RuntimeError('Kira no vinculó la grabación a la semana.')
            if archivo.read_text(encoding='utf-8-sig') != original:
                raise RuntimeError('Una nota cambió durante el análisis. Reintenta la integración.')
            publicar(vault, notas, {}, semana)
            datos = dict(ruta=ruta, piezas=piezas, propagar=False, escrito=escrito, antes=antes, despues=despues)
            if accion == 'rehacer' or not registro.leer(clave).get('ruta'):
                textos = registro.textos_kira(cambios[ruta])
                datos.update(kira=textos, hash=huella(textos))
            evento = dict(diario_id=clave, motores={e: motores.get(e, 'codex') for e in ('escribir', 'revisar', 'integrar')},
                          antes=antes, despues=despues, corregido=bool(antes), accion=accion,
                          respetadas=[p for p in piezas if p['tipo'] == 'respetada'])
            titulo = boveda.leer_nota(cambios[ruta])[0].get('titulo', Path(ruta).stem)
            operacion = dict(cambios=cambios, versiones={k: huella(notas.get(k)) for k in cambios},
                             semana=semana, registro=datos, evento=evento,
                             titulo=titulo + (' (con observaciones)' if despues else ''))
            registro.actualizar(clave, transaccion=operacion)
            exitos.append(_exito(res, operacion, confirmar(vault, notas, registro, clave, operacion)))
        except (RuntimeError, OSError, ValueError) as error:
            errores[clave] = f'{etapa} — {error}'
            registro.anotar(dict(diario_id=clave, etapa=etapa, error=str(error)))
            notas = cargar_notas(vault)
    res['errores'] = list(errores.values())
    mensaje = ['Semana guardada en Coppermind.', *exitos] if exitos else []
    if errores:
        prefijo = '1 grabación quedó pendiente' if len(errores) == 1 else f'{len(errores)} grabaciones quedaron pendientes'
        mensaje.append(prefijo + ': ' + '; '.join(errores.values()))
    return len(exitos), '\n'.join(mensaje) or 'Todas las reflexiones ya están integradas en Coppermind.'
