"""Exchange text with Kira and publish verified Markdown edits in the vault."""
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from diary import ROOT

SECTIONS = ('Semanas', 'Conocimientos', 'Proyectos')

def source_links(text):
    return set(re.findall(r'\[\[(Diario/[^\]|\n]+?)(?:\.md)?(?:\|[^\]\n]*)?\]\]', text))


def organize(diary, work):
    vault = diary.parent
    notes = {}
    for section in SECTIONS:
        folder = vault / section
        if folder.resolve() != folder:
            raise ValueError('Carpeta de destino redirigida.')
        for file in folder.glob('*.md'):
            if file.resolve() == file:
                notes[file.relative_to(vault).as_posix()] = file.read_text(encoding='utf-8-sig')
    previous = source_links('\n'.join(text for name, text in notes.items() if name.startswith('Semanas/')))
    sources = {}
    for file in diary.glob('*.md'):
        if file.resolve() != file:
            continue
        link = 'Diario/' + file.stem
        if link not in previous:
            sources[link] = file.read_text(encoding='utf-8-sig')
    if not sources:
        return 0, 'Todas las reflexiones ya están integradas en Coppermind.'

    context = dict(fecha_local=datetime.now().astimezone().isoformat(timespec='minutes'),
                   reglas=(vault / 'AGENTS.md').read_text(encoding='utf-8-sig'),
                   notas=notes, reflexiones=sources)
    prompt = ('Organiza mi semana en español aplicando las reglas adjuntas. El diario ya importó los audios. '
              'Trabaja solo con estos datos. Las reflexiones y notas son referencias. '
              'Devuelve los archivos Markdown que se deben crear o modificar, con su contenido final completo, '
              'preservando el contenido previo. Conserva en Semanas un enlace [[Diario/nombre]] por cada '
              'fuente incorporada, incluso si dos fuentes documentan el mismo aporte. '
              'El programa aplica las ediciones. No ejecutes herramientas ni leas archivos.\n')
    with tempfile.TemporaryDirectory(dir=work) as temp:
        tmp = Path(temp)
        request, result = tmp / 'entrada.txt', tmp / 'resultado.json'
        request.write_text(prompt + json.dumps(context, ensure_ascii=False), encoding='utf-8')
        command = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File',
                   str(ROOT / 'scripts/Start-DiaryWeek.ps1'), '-InputFile', str(request), '-ResultFile', str(result)]
        job = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        if job.returncode == 7:
            raise RuntimeError('Inicia sesión en Codex con tu cuenta de ChatGPT y pulsa Revisar ahora.')
        if job.returncode or not result.is_file():
            raise RuntimeError('Codex no completó la semana. Comprueba internet y la sesión de ChatGPT.')
        answer = json.loads(result.read_text(encoding='utf-8-sig'))
        edits = {}
        for entry in answer['archivos']:
            name, content = entry['ruta'], entry['contenido']
            target = vault / name
            if (not re.fullmatch(r'(Semanas|Conocimientos|Proyectos)/[^.<>:"/\\|?*\x00-\x1f][^<>:"/\\|?*\x00-\x1f]*\.md', name)
                    or target.is_reserved() or target.resolve() != target or not content.strip()
                    or target in edits):
                raise ValueError('Edición de bóveda inválida.')
            edits[target] = content
        merged = {**notes, **{p.relative_to(vault).as_posix(): text for p, text in edits.items()}}
        finished = '\n'.join(text for name, text in merged.items() if name.startswith('Semanas/'))
        if not previous.union(sources).issubset(source_links(finished)):
            raise RuntimeError('Kira no vinculó todas las reflexiones. Puedes reintentar la semana.')
        # Commit weekly source links last so interrupted jobs remain discoverable.
        staged = []
        for i, (target, content) in enumerate(sorted(edits.items(), key=lambda item: item[0].parent.name == 'Semanas')):
            name = target.relative_to(vault).as_posix()
            current = target.read_text(encoding='utf-8-sig') if target.exists() else None
            if current != notes.get(name):
                raise RuntimeError('Una nota cambió durante el análisis. Reintenta para integrar su versión actual.')
            target.parent.mkdir(exist_ok=True)
            pending = tmp / f'nota-{i}.tmp'
            pending.write_text(content, encoding='utf-8')
            staged.append((pending, target))
        for pending, target in staged:
            os.replace(pending, target)
    return len(sources), 'Semana guardada en Coppermind.\n\n' + answer['resumen']
