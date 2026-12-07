"""On-demand local diary processing on Windows. Only complete originals get notes."""
import argparse
import hashlib
import json
import msvcrt
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import diary_guias

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'models' / 'whisper-large-v3-fp16-ov'
FORMATS = {'.wav', '.m4a', '.mp3', '.webm', '.ogg', '.aac', '.flac', '.3gp', '.mp4'}
CAPTURE_ID = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_[a-f0-9]{32}_\d{4,6}')


def configuration():
    config = Path(os.environ.get('DICTA_DIARY_CONFIG', ROOT / 'data/local/diary.json'))
    return json.loads(config.read_text(encoding='utf-8-sig'))


def locations():
    cfg = configuration()
    vault = Path(cfg['vault'])
    if not (vault / 'AGENTS.md').is_file():
        raise ValueError('No se encuentra la bóveda configurada.')
    return vault / 'Diario', Path(cfg['inbox'])


@contextmanager
def processing_lock(work):
    with (work / 'processing.lock').open('a+b') as lock:
        deadline = time.monotonic() + 7200
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Procesamiento del diario ocupado.')
                time.sleep(1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def decode(source, target):
    # Limit demuxers to audio containers. Use an argument vector even for external filenames.
    subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-xerror', '-y',
                    '-format_whitelist', 'mov,mp3,wav,flac,aac,ogg,matroska,webm',
                    '-i', str(source), '-map', '0:a:0', '-ac', '1', '-ar', '16000',
                    '-c:a', 'pcm_s16le', str(target)], check=True, capture_output=True)


def import_audio(source, diary, tmp):
    before = source.stat()
    local = tmp / ('incoming' + source.suffix.lower())
    shutil.copyfile(source, local)
    after = source.stat()
    if before.st_size != local.stat().st_size or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('El audio se está sincronizando.')
    with local.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if any(diary.glob('*_' + digest + '.*')):
        return
    decode(local, tmp / 'validated.wav')
    # The filesystem modification time is a fallback for recordings without creation metadata.
    date = datetime.fromtimestamp(before.st_mtime).astimezone()
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format_tags=creation_time',
                            '-of', 'json', str(local)], capture_output=True, check=True)
    recorded = json.loads(probe.stdout).get('format', {}).get('tags', {}).get('creation_time')
    if recorded:
        try:
            date = datetime.fromisoformat(recorded).astimezone()
        except ValueError:
            pass
    local.rename(diary / (date.strftime('%Y-%m-%d_%H-%M-%S_') + digest + local.suffix))


def guide_of(diary, sidecar):
    try:
        gid = json.loads(sidecar.read_text(encoding='utf-8')).get('id')
    except (OSError, ValueError, AttributeError):
        return None
    return diary_guias.cargar(diary, gid)


def transcribe(source, tmp, engine):
    started = time.perf_counter()
    derived = tmp / 'prepared.wav'
    decode(source, derived)
    with wave.open(str(derived), 'rb') as wav:
        duration = wav.getnframes() / wav.getframerate()
    if duration <= 0:
        raise ValueError('El archivo no contiene muestras.')
    result = engine(dict(command='transcribe', input=str(derived), modelPath=str(MODEL), beams=1, diary=True))
    if result.get('paragraphs'):
        # Paragraphs come from Whisper's own timestamped chunks; the words are not changed.
        quoted = '\n>\n'.join('> ' + paragraph for paragraph in result['paragraphs'])
    else:
        quoted = '\n'.join('> ' + line for line in result['text'].strip().splitlines())
    if not quoted:
        quoted = '> [Sin voz reconocida]'
    elapsed = time.perf_counter() - started
    wait_field = guide_fields = ''
    sidecar = None
    if source.suffix == '.wav' and CAPTURE_ID.fullmatch(source.stem.removesuffix('_recuperado')):
        wait_field = f'espera_desde_guardado_segundos: {max(0, time.time() - source.stat().st_mtime):.3f}\n'
        sidecar = source.parent / '.trabajo' / (source.stem.removesuffix('_recuperado') + '.guia')
        guide = guide_of(source.parent, sidecar)
        if guide:
            # Solo el nombre de la guía: sus preguntas nunca entran en la transcripción.
            guide_fields = f'guia: {json.dumps(guide["titulo"], ensure_ascii=False)}\nguia_id: "{guide["id"]}"\n'
    note = (f'---\ndiario_id: "{source.stem}"\nmodelo: "whisper-large-v3"\n'
            f'duracion_segundos: {duration:.3f}\nprocesamiento_segundos: {elapsed:.3f}\n{wait_field}{guide_fields}---\n\n'
            f'![[Diario/{source.name}]]\n\n## Transcripción\n\n{quoted}\n')
    partial = tmp / 'note.md'
    partial.write_text(note, encoding='utf-8')
    partial.rename(source.with_suffix('.md'))
    if sidecar:
        sidecar.unlink(missing_ok=True)
    return dict(seconds=round(duration, 3), processingSeconds=round(elapsed, 3),
                generateMs=result['generateMs'], cold=result['cold'])


def process(diary, inbox=None, engine=None):
    work = diary / '.trabajo'
    work.mkdir(parents=True, exist_ok=True)
    metrics, errors = [], []
    with processing_lock(work), tempfile.TemporaryDirectory(dir=work) as temp:
        tmp = Path(temp)
        if inbox is not None:
            if not inbox.is_dir():
                errors.append('Carpeta de Drive no disponible.')
            else:
                for source in sorted(inbox.iterdir()):
                    if source.is_file() and source.suffix.lower() in FORMATS:
                        try:
                            import_audio(source, diary, tmp)
                        except (OSError, ValueError, subprocess.SubprocessError) as err:
                            errors.append(f'Importación pendiente ({type(err).__name__}).')
        for source in sorted(diary.iterdir()):
            if source.suffix.lower() not in FORMATS or source.with_suffix('.md').exists():
                continue
            if engine is None:
                engine = runpy.run_path(str(ROOT / 'backend/lab-worker.py'))['task']
            try:
                metrics.append(transcribe(source, tmp, engine))
            except Exception as err:
                errors.append(f'Transcripción pendiente ({type(err).__name__}: {str(err)[:160]}).')
    return dict(completed=metrics, errors=errors)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--import-drive', action='store_true')
    args = parser.parse_args()
    diary_dir, inbox_dir = locations()
    report = process(diary_dir, inbox_dir if args.import_drive else None)
    print(json.dumps(report, ensure_ascii=True), flush=True)
    sys.exit(1 if report['errors'] else 0)
