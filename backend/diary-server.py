"""Serve the recorder exclusively on loopback. python diary.py handles the ASR queue."""
import base64
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import uuid
import wave
from datetime import datetime
from functools import lru_cache
from urllib.parse import quote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import diary_guias as guias
from diary import CAPTURE_ID, ROOT, configuration, locations
from diary_week import organize

PORT = int(os.environ.get('DICTA_DIARY_PORT', 8791))
HOST = f'127.0.0.1:{PORT}'
ASSETS = {'/': ('apps/diary/index.html', 'text/html; charset=utf-8'),
          '/favicon.ico': ('apps/diary/coppermind.ico', 'image/x-icon'),
          '/tokens.css': ('apps/diary/tokens.css', 'text/css; charset=utf-8'),
          '/diario.css': ('apps/diary/diario.css', 'text/css; charset=utf-8'),
          **{f'/{name}.js': (f'apps/diary/{name}.js', 'text/javascript; charset=utf-8')
             for name in ('fechas', 'lector', 'trazo', 'medidor', 'vista', 'conexion')},
          '/capture.js': ('apps/mobile/capture-worklet.js', 'text/javascript')}
# Transición: mientras exista la pantalla anterior, el servidor nuevo también la sirve.
if (ROOT / 'apps/diary/diary.js').is_file():
    ASSETS['/diary.js'] = ('apps/diary/diary.js', 'text/javascript')
# La página se puede enmarcar a sí misma solo para mostrar una guía guardada tal cual.
PAGE_POLICY = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self'; "
               "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
GUIDE_POLICY = {'HTML': "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'",
                'PDF': "frame-ancestors 'self'"}  # el visor de PDF del navegador no funciona con sandbox
LARGE_BODY = 36 * 1024 * 1024  # una guía de hasta 25 MB en base64
mutex = threading.Lock()
last_error = ''
week = dict(phase='idle', message='', ronda=0, drive=False, kira=None, integradas=[], enlace=None, detalle='')
build = hashlib.sha256(b''.join((ROOT / f).read_bytes() for f in
    [v[0] for v in ASSETS.values()] + ['backend/diary-server.py', 'backend/diary.py', 'backend/diary_guias.py',
                                      'backend/lab-worker.py',
                                      'backend/diary_week.py', *sorted((ROOT / 'backend').glob('kira_*.py')),
                                      *sorted((ROOT / 'backend/kira-esquemas').glob('*.json')),
                                      'scripts/Start-DiaryWeek.ps1'])).hexdigest()[:12]


@lru_cache(maxsize=64)
def note_times(note, modified_ns, size=None):
    # Include the modification time and size in the cache key to respect edits in Obsidian.
    with note.open('rb') as stream:
        header = stream.read(768).decode('utf-8-sig', errors='ignore').partition('\n---')[0]
    fields = dict(line.split(': ', 1) for line in header.splitlines() if ': ' in line)
    try:
        length, wait = float(fields['duracion_segundos']), float(fields['espera_desde_guardado_segundos'])
        if all(math.isfinite(value) and value >= 0 for value in (length, wait)):
            return length, wait
    except (ValueError, KeyError):
        pass
    return None, None


def latest_capture(folder):
    captures = sorted((p for p in folder.glob('*.wav') if CAPTURE_ID.fullmatch(p.stem.removesuffix('_recuperado'))),
                      key=lambda p: p.stat().st_mtime_ns, reverse=True)
    if not captures:
        return None
    source = captures[0]
    note = source.with_suffix('.md')
    if note.is_file():
        duration, waited = note_times(note, note.stat().st_mtime_ns, note.stat().st_size)
        if duration is None:
            with wave.open(str(source), 'rb') as audio:
                duration = audio.getnframes() / audio.getframerate()
        return dict(id=source.stem, ready=True, duration=duration, waited=waited, uri=obsidian_uri(note))
    with wave.open(str(source), 'rb') as audio:
        duration = audio.getnframes() / audio.getframerate()
    comparable = []
    for older in captures[1:13]:
        old_note = older.with_suffix('.md')
        if old_note.is_file():
            length, waited = note_times(old_note, old_note.stat().st_mtime_ns, old_note.stat().st_size)
            if length and 0.75 * duration <= length <= 1.25 * duration and waited and waited > 0:
                comparable.append(waited)
    reference = statistics.median(comparable) if comparable else None
    synthetic = False
    if reference is None and 20 <= duration <= 40:
        try:
            sample = json.loads((folder / '.trabajo' / 'referencia-30s.json').read_text(encoding='utf-8-sig'))
            if isinstance(sample, list) and sample and all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in sample):
                reference = statistics.median(sample)
                synthetic = True
        except (OSError, ValueError, TypeError):
            pass
    return dict(id=source.stem, ready=False, duration=duration, waited=max(0, time.time()-source.stat().st_mtime),
                reference=reference, synthetic=synthetic)


def obsidian_uri(path):
    return 'obsidian://open?path=' + quote(str(path), safe='')


def latest_note(folder):
    # El nombre empieza con la fecha de la grabación, así que el último en orden es el más reciente.
    notes = sorted(p for p in folder.glob('*.md') if re.match(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_', p.name))
    return dict(fecha=notes[-1].stem[:19], enlace=obsidian_uri(notes[-1])) if notes else None


def interrupted(folder):
    takes = []
    for p in sorted(folder.glob('*.pcm')):
        info = p.stat()
        if CAPTURE_ID.fullmatch(p.stem) and info.st_size and time.time() - info.st_mtime > 10:
            rate = int(p.stem.rsplit('_', 1)[1])
            takes.append(dict(id=p.stem, fecha=p.stem[:19], segundos=round(info.st_size / 2 / rate, 1)))
    return takes


def short_detail(text):
    """Una frase corta para Pablo, nunca un mensaje técnico."""
    text = str(text or '').strip()
    if 'Drive' in text and 'disponible' in text:
        return 'No encontré la carpeta de Drive. Abre Google Drive en el PC.'
    text = text.split(': ', 1)[-1].split('; ')[0]
    text = text.split(' — ', 1)[-1].strip()
    if not text or len(text) > 160 or re.search(r'[A-Z][a-z]+Error|Traceback|\(|\)', text):
        return 'Revisa la conexión y vuelve a revisar.'
    return text if text.endswith('.') else text + '.'


def week_status(phase, message, start, **extra):
    with mutex:
        week.update(phase=phase, message=message, seconds=round(time.monotonic() - start, 2), **extra)


pending_jobs = set()
worker_running = False


def reviewed_today():
    marker = work / 'ultima-revision-drive.txt'
    try:
        return marker.read_text(encoding='ascii').strip() == datetime.now().date().isoformat()
    except FileNotFoundError:
        return False


def run_batch(jobs):
    global last_error
    if jobs == {'daily'} and reviewed_today():
        return
    include_drive = bool(jobs & {'manual', 'daily'})
    start = time.monotonic()
    message = 'Revisando Drive y transcribiendo los audios pendientes…' if include_drive else 'Revisando las grabaciones del PC…'
    with mutex:
        ronda = week.get('ronda', 0) + 1
    # La pantalla distingue una revisión nueva de la anterior por su número de ronda.
    week_status('importing', message, start, ronda=ronda, drive=include_drive, kira=None, integradas=[],
                enlace=None, detalle='')
    args = [sys.executable, str(ROOT / 'backend/diary.py')]
    if include_drive:
        args.append('--import-drive')
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    report = json.loads(result.stdout)
    errors = report['errors']
    warning = ' Hay archivos pendientes. Pulsa Revisar ahora para reintentar.' if errors else ''
    with mutex:
        last_error = 'Quedó audio pendiente. Usa Reintentar transcripción.' if any(
            error.startswith('Transcripción pendiente') for error in errors) else ''
    if include_drive and not errors:
        (work / 'ultima-revision-drive.txt').write_text(datetime.now().date().isoformat(), encoding='ascii')
    count = 0
    result = {}
    if not any(diary.glob('*.md')):
        summary = 'No hay reflexiones listas en Diario.'
    elif include_drive or options.get('automatic_kira'):
        week_status('organizing', 'Kira está revisando las reflexiones pendientes…' + warning, start)
        count, summary = organize(diary, work, resultado=result, avisar=lambda t: week_status(
            'organizing', t + warning, start, kira=result.get('kira')))
    else:
        summary = 'Transcripción lista.'
    failed = [e for e in errors if not e.startswith('Transcripción pendiente')]
    detail = short_detail((result.get('errores') or failed or [''])[0]) if result.get('errores') or failed else ''
    semana = result.get('semana')
    week_status('error' if errors else 'done', summary + warning, start, detalle=detail,
                integradas=result.get('integradas', []),
                enlace=obsidian_uri(diary.parent / semana) if semana else None)
    if count and options.get('notify_windows'):
        try:
            subprocess.Popen(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                              '-File', str(ROOT / 'scripts/Notify-Diary.ps1'), '-Count', str(count)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            pass  # El resultado también está en la ventana del diario.


def drain_jobs():
    global worker_running
    while True:
        with mutex:
            if not pending_jobs:
                worker_running = False
                return
            jobs = pending_jobs.copy()
            pending_jobs.clear()
        start = time.monotonic()
        try:
            run_batch(jobs)
        except RuntimeError as error:
            week_status('error', str(error), start, detalle=short_detail(error))
        except (OSError, ValueError, KeyError, TypeError) as error:
            week_status('error', 'Revisa la conexión y pulsa Revisar ahora. ' + type(error).__name__, start,
                        detalle='Revisa la conexión y vuelve a revisar.')


def queue(job='local'):
    # El llamador mantiene mutex. Una llegada durante Kira se atiende en la siguiente vuelta.
    global worker_running
    if job == 'daily' and reviewed_today():
        return
    pending_jobs.add(job)
    if not worker_running:
        worker_running = True
        week.update(phase='importing', message='Revisión en cola…', seconds=0, drive=job in ('manual', 'daily'))
        threading.Thread(target=drain_jobs, daemon=True).start()


def daily_reviews():
    # Solo el reloj se comprueba durante el día. Drive se consulta en la ventana de revisión.
    first = True
    last_request = None
    while True:
        now = datetime.now()
        if last_request != now.date() and (first or now.hour >= 9):
            last_request = now.date()
            first = False
            if not reviewed_today():
                # Drive para escritorio puede tardar en montar la carpeta tras iniciar sesión.
                for _ in range(10):
                    if inbox.is_dir():
                        break
                    time.sleep(30)
                with mutex:
                    if not reviewed_today():
                        queue('daily')
        time.sleep(60)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data, mime='application/json', policy=PAGE_POLICY):
        if mime == 'application/json':
            data = json.dumps(data).encode()
        self.send_response(status)
        for k, v in {'Content-Type': mime, 'Content-Length': str(len(data)), 'Cache-Control': 'no-store',
                     'Content-Security-Policy': policy, 'X-Content-Type-Options': 'nosniff',
                     'Referrer-Policy': 'no-referrer'}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def valid(self, post=False):
        return (self.headers.get('Host') == HOST and
                (not post or self.headers.get('Origin') == 'http://' + HOST))

    def do_GET(self):
        if not self.valid():
            return self.reply(403, {})
        if self.path in ASSETS:
            path, mime = ASSETS[self.path]
            return self.reply(200, (ROOT / path).read_bytes(), mime)
        if self.path == '/state':
            with mutex:
                takes = interrupted(work)
                notes = sorted(p.name for p in diary.glob('*.md'))
                try:
                    capture = latest_capture(diary)
                except (OSError, EOFError, wave.Error):
                    capture = None
                return self.reply(200, dict(service='dicta-diario', build=build, partials=[t['id'] for t in takes],
                    interrumpidas=takes, last=notes[-1:] or [], ultima=latest_note(diary),
                    pending=sum(1 for p in diary.glob('*.wav') if not p.with_suffix('.md').exists()),
                    capture=capture, error=last_error, week=week))
        if self.path == '/guias':
            with mutex:
                return self.reply(200, {'guias': guias.listar(diary)})
        parts = self.path.strip('/').split('/')
        if len(parts) == 3 and parts[0] == 'guias' and parts[2] == 'original':
            with mutex:
                found = guias.original(diary, parts[1])
                body = found and found[0].read_bytes()
            if found:
                # El original se muestra como documento: un HTML nunca ejecuta scripts ni carga nada de internet.
                return self.reply(200, body, found[1], GUIDE_POLICY['PDF' if found[1] == guias.MIME['PDF'] else 'HTML'])
        self.reply(404, {})

    def do_POST(self):
        if not self.valid(post=True):
            return self.reply(403, {})
        try:
            size = int(self.headers.get('Content-Length', 0))
            limit = LARGE_BODY if self.path == '/guias/agregar' else 512*1024
            if not 0 <= size <= limit:
                raise ValueError('Bloque demasiado grande.')
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError('Bloque incompleto.')
            with mutex:
                result = self.action(data)
        except (ValueError, FileNotFoundError, wave.Error, AttributeError) as err:
            return self.reply(400, {'error': str(err)})
        except OSError:
            return self.reply(500, {'error': 'Error al guardar en disco. Comprueba espacio y permisos.'})
        self.reply(200, result)

    def action(self, data):
        global last_error
        parts = self.path.strip('/').split('/')
        if parts == ['week']:
            queue('manual')
            return week.copy()
        if parts == ['retry']:
            last_error = ''  # La pantalla vuelve a «Transcribiendo» mientras se reintenta.
            queue()
            return {}
        if parts == ['guias', 'agregar']:
            request = json.loads(data)
            content = base64.b64decode(request.get('contenido') or '', validate=True)
            return guias.agregar(diary, request.get('guia'), request.get('nombre') or '', content, request.get('reemplaza'))
        if len(parts) == 3 and parts[0] == 'guias' and parts[2] == 'quitar':
            guias.quitar(diary, parts[1], work)
            return {}
        if len(parts) == 2 and parts[0] == 'start':
            rate = int(parts[1])
            if not 8000 <= rate <= 192000:
                raise ValueError('Frecuencia incompatible.')
            guide = None
            if data:
                gid = json.loads(data).get('guia')
                guide = guias.cargar(diary, gid) if gid else None
                if gid and not guide:
                    raise ValueError('La guía ya no está.')
            stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S_')
            key = f'{stamp}{uuid.uuid4().hex}_{rate}'
            (work / (key + '.pcm')).touch(exist_ok=False)
            if guide:
                # diary.py lo anota en la nota de la grabación; Kira lo recibe aparte.
                (work / (key + '.guia')).write_text(json.dumps({'id': guide['id']}), encoding='utf-8')
            return {'id': key}
        if len(parts) == 2 and parts[0] == 'medicion' and CAPTURE_ID.fullmatch(parts[1]):
            # Solo tiempos y conteos de muestras: nada de audio ni de texto.
            folder = work / 'mediciones'
            folder.mkdir(exist_ok=True)
            (folder / (parts[1] + '.json')).write_text(json.dumps(json.loads(data), ensure_ascii=False), encoding='utf-8')
            return {}
        if len(parts) != 3 or not CAPTURE_ID.fullmatch(parts[1]):
            raise ValueError('Solicitud desconocida.')
        action, key, value = parts
        rate = int(key.rsplit('_', 1)[1])
        partial = work / (key + '.pcm')
        target = diary / (key + '.wav')
        sidecar = work / (key + '.guia')
        if action == 'finish' and target.is_file():
            return {'saved': target.name}
        if action == 'discard':
            if time.time() - partial.stat().st_mtime < 10:
                raise ValueError('La toma aún está activa.')
            partial.unlink()
            sidecar.unlink(missing_ok=True)
            return {}
        offset = int(value)
        size = partial.stat().st_size
        if action == 'chunk':
            if not data or len(data)%2 or offset < 0 or offset > size or offset+len(data) > rate*2*1800:
                raise ValueError('Secuencia o longitud de audio inválida.')
            if offset == size:
                with partial.open('ab') as stream:
                    stream.write(data)
            else:
                with partial.open('rb') as stream:
                    stream.seek(offset)
                    if stream.read(len(data)) != data:
                        raise ValueError('Bloque repetido distinto.')
            return {}
        if action not in ('finish', 'recover') or not size or size % 2:
            raise ValueError('Toma incompleta.')
        if action == 'finish' and offset != size:
            raise ValueError('Faltan muestras. Se conserva el parcial.')
        if action == 'recover' and time.time()-partial.stat().st_mtime < 10:
            raise ValueError('La toma aún está activa.')
        if action == 'recover':
            target = diary / (key + '_recuperado.wav')
        tmp = work / (key + '.tmp')
        with wave.open(str(tmp), 'wb') as wav, partial.open('rb') as pcm:
            wav.setparams((1, 2, rate, size//2, 'NONE', 'not compressed'))
            while chunk := pcm.read(1024*1024):
                wav.writeframesraw(chunk)
        os.replace(tmp, target)
        partial.unlink()
        if sidecar.is_file():
            try:
                guias.marcar_usada(diary, json.loads(sidecar.read_text(encoding='utf-8')).get('id'))
            except (OSError, ValueError):
                pass  # La grabación ya está guardada; la marca «usada» no la pone en riesgo.
        queue()
        return {'saved': target.name}


if __name__ == '__main__':
    options = configuration()
    diary, inbox = locations()
    work = diary / '.trabajo'
    work.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    if options.get('daily_review'):
        threading.Thread(target=daily_reviews, daemon=True).start()
    with mutex:
        if (any(not p.with_suffix('.md').exists() for p in diary.glob('*.wav'))
                or options.get('automatic_kira') and any(diary.glob('*.md'))):
            queue()
    server.serve_forever()
