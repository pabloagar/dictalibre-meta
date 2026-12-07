"""Serve the recorder exclusively on loopback. python diary.py handles the ASR queue."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
import wave
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from diary import ROOT, locations

PORT = int(os.environ.get('DICTA_DIARY_PORT', 8791))
HOST = f'127.0.0.1:{PORT}'
ASSETS = {'/': ('apps/diary/index.html', 'text/html; charset=utf-8'),
          '/diary.js': ('apps/diary/diary.js', 'text/javascript'),
          '/capture.js': ('apps/mobile/capture-worklet.js', 'text/javascript')}
ID = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_[a-f0-9]{32}_\d{4,6}')
mutex = threading.Lock()
last_error = ''
build = hashlib.sha256(b''.join((ROOT / f).read_bytes() for f in
    [v[0] for v in ASSETS.values()] + ['backend/diary-server.py', 'backend/diary.py', 'backend/lab-worker.py'])).hexdigest()[:12]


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
                return self.reply(200, dict(service='dicta-diario', build=build, partials=partials, last=notes[-1:] or [],
                    pending=sum(1 for p in diary.glob('*.wav') if not p.with_suffix('.md').exists()), error=last_error))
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
        if len(parts) != 3 or not ID.fullmatch(parts[1]):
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
