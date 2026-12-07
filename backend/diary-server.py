"""Serve the recorder exclusively on loopback. python diary.py handles the ASR queue."""
import hashlib
import json
import math
import os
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

from diary import CAPTURE_ID, ROOT, locations
from diary_week import organize

PORT = int(os.environ.get('DICTA_DIARY_PORT', 8791))
HOST = f'127.0.0.1:{PORT}'
ASSETS = {'/': ('apps/diary/index.html', 'text/html; charset=utf-8'),
          '/favicon.ico': ('apps/diary/coppermind.ico', 'image/x-icon'),
          '/diary.js': ('apps/diary/diary.js', 'text/javascript'),
          '/capture.js': ('apps/mobile/capture-worklet.js', 'text/javascript')}
mutex = threading.Lock()
last_error = ''
week = dict(phase='idle', message='')
build = hashlib.sha256(b''.join((ROOT / f).read_bytes() for f in
    [v[0] for v in ASSETS.values()] + ['backend/diary-server.py', 'backend/diary.py', 'backend/lab-worker.py',
                                      'backend/diary_week.py', 'backend/diary-week-schema.json',
                                      'scripts/Start-DiaryWeek.ps1'])).hexdigest()[:12]


@lru_cache(maxsize=64)
def note_times(note, modified_ns):
    # Include the modification time in the cache key to respect edits in Obsidian.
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
        duration, waited = note_times(note, note.stat().st_mtime_ns)
        return dict(ready=True, duration=duration, waited=waited,
                    uri='obsidian://open?path=' + quote(str(note), safe=''))
    with wave.open(str(source), 'rb') as audio:
        duration = audio.getnframes() / audio.getframerate()
    comparable = []
    for older in captures[1:13]:
        old_note = older.with_suffix('.md')
        if old_note.is_file():
            length, waited = note_times(old_note, old_note.stat().st_mtime_ns)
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
    return dict(ready=False, duration=duration, waited=max(0, time.time()-source.stat().st_mtime),
                reference=reference, synthetic=synthetic)


def week_status(phase, message, start):
    with mutex:
        week.update(phase=phase, message=message, seconds=round(time.monotonic() - start, 2))


def process_week():
    start = time.monotonic()
    try:
        imported = subprocess.run([sys.executable, str(ROOT / 'backend/diary.py'), '--import-drive'],
                                  stdin=subprocess.DEVNULL, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        report = json.loads(imported.stdout)
        warning = ' Hay audio pendiente. Comprueba Drive y vuelve a intentarlo.' if report['errors'] else ''
        if not any(diary.glob('*.md')):
            week_status('error' if warning else 'done', 'No hay reflexiones listas en Diario.' + warning, start)
            return
        week_status('organizing', 'Kira está organizando tus notas en Coppermind…' + warning, start)
        summary = organize(diary, work)
        week_status('done', summary + warning, start)
    except RuntimeError as error:
        week_status('error', str(error), start)
    except (OSError, ValueError, KeyError, TypeError) as error:
        week_status('error', 'No se pudo procesar la semana. Revisa la carpeta de entrada y la instalación del diario. '
                    + type(error).__name__, start)


def queue():
    def run():
        global last_error
        result = subprocess.run([sys.executable, str(ROOT / 'backend/diary.py')],
                                creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
        with mutex:
            last_error = 'Quedó audio pendiente. Usa Reintentar transcripción.' if result.returncode else ''
    threading.Thread(target=run, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data, mime='application/json'):
        if mime == 'application/json':
            data = json.dumps(data).encode()
        self.send_response(status)
        for k, v in {'Content-Type': mime, 'Content-Length': str(len(data)), 'Cache-Control': 'no-store',
                     'Content-Security-Policy': "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
                     'X-Content-Type-Options': 'nosniff'}.items():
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
                partials = [p.stem for p in work.glob('*.pcm') if p.stat().st_size and time.time()-p.stat().st_mtime > 10]
                notes = sorted(p.name for p in diary.glob('*.md'))
                try:
                    capture = latest_capture(diary)
                except (OSError, EOFError, wave.Error):
                    capture = None
                return self.reply(200, dict(service='dicta-diario', build=build, partials=partials, last=notes[-1:] or [],
                    pending=sum(1 for p in diary.glob('*.wav') if not p.with_suffix('.md').exists()),
                    capture=capture, error=last_error, week=week))
        self.reply(404, {})

    def do_POST(self):
        if not self.valid(post=True):
            return self.reply(403, {})
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 <= size <= 512*1024:
                raise ValueError('Bloque demasiado grande.')
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError('Bloque incompleto.')
            with mutex:
                result = self.action(data)
        except (ValueError, FileNotFoundError, wave.Error) as err:
            return self.reply(400, {'error': str(err)})
        except OSError:
            return self.reply(500, {'error': 'Error al guardar en disco. Comprueba espacio y permisos.'})
        self.reply(200, result)

    def action(self, data):
        parts = self.path.strip('/').split('/')
        if parts == ['week']:
            if week['phase'] not in ('importing', 'organizing'):
                week.update(phase='importing', message='Revisando Drive y transcribiendo los audios pendientes…', seconds=0)
                threading.Thread(target=process_week, daemon=True).start()
            return week.copy()
        if parts == ['retry']:
            queue()
            return {}
        if len(parts) == 2 and parts[0] == 'start':
            rate = int(parts[1])
            if not 8000 <= rate <= 192000:
                raise ValueError('Frecuencia incompatible.')
            stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S_')
            key = f'{stamp}{uuid.uuid4().hex}_{rate}'
            (work / (key + '.pcm')).touch(exist_ok=False)
            return {'id': key}
        if len(parts) != 3 or not CAPTURE_ID.fullmatch(parts[1]):
            raise ValueError('Solicitud desconocida.')
        action, key, value = parts
        rate = int(key.rsplit('_', 1)[1])
        partial = work / (key + '.pcm')
        target = diary / (key + '.wav')
        if action == 'finish' and target.is_file():
            return {'saved': target.name}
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
        queue()
        return {'saved': target.name}


if __name__ == '__main__':
    diary, _ = locations()
    work = diary / '.trabajo'
    work.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    if any(not p.with_suffix('.md').exists() for p in diary.glob('*.wav')):
        queue()
    server.serve_forever()
