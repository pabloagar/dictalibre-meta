"""Adaptadores de las CLI: solo las respuestas estructuradas llegan al diario."""
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARPETA = ROOT / 'backend/kira-esquemas'
ESQUEMAS = {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in CARPETA.glob('*.json')}


class MotorError(RuntimeError):
    pass


def validar(respuesta, esquema, ruta='$'):
    tipos = {'object': dict, 'array': list, 'string': str, 'null': type(None)}
    esperados = esquema['type']
    if isinstance(esperados, str):
        esperados = [esperados]
    if not isinstance(respuesta, tuple(tipos[t] for t in esperados)):
        return [f'{ruta}: tipo incorrecto']
    errores = []
    if 'enum' in esquema and respuesta not in esquema['enum']:
        errores.append(f'{ruta}: valor desconocido')
    if isinstance(respuesta, dict):
        props = esquema.get('properties', {})
        for k in esquema.get('required', []):
            if k not in respuesta:
                errores.append(f'{ruta}: falta {k}')
        for k, v in respuesta.items():
            if k in props:
                errores.extend(validar(v, props[k], f'{ruta}.{k}'))
            elif esquema.get('additionalProperties') is False:
                errores.append(f'{ruta}: sobra {k}')
    if isinstance(respuesta, list):
        for i, v in enumerate(respuesta):
            errores.extend(validar(v, esquema['items'], f'{ruta}[{i}]'))
    return errores


def ejecutar(etapa, prompt, config, tmp, correr=subprocess.run):
    motor = config.get('kira_modelos', {}).get(etapa, 'codex')
    esquema = ESQUEMAS[etapa]
    entrada, salida = tmp / 'entrada.txt', tmp / 'resultado.json'
    if motor == 'codex':
        entrada.write_text(prompt, encoding='utf-8')
        cmd = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
               '-File', str(ROOT / 'scripts/Start-DiaryWeek.ps1'), '-InputFile', str(entrada),
               '-ResultFile', str(salida), '-Schema', str(CARPETA / f'{etapa}.json')]
        opciones = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    elif motor == 'claude':
        cli = shutil.which('claude')
        if not cli:
            raise MotorError('Instala Claude Code e inicia sesión para usar Claude en Kira.')
        # Verificar -p, --tools "", --output-format json y --strict-mcp-config con la CLI instalada.
        cmd = [cli, '-p', '--tools', '', '--strict-mcp-config', '--output-format', 'json']
        opciones = dict(input=(prompt + '\nResponde solo con JSON según este esquema:\n'
                               + json.dumps(esquema)).encode('utf-8'), stdout=subprocess.PIPE,
                        env={k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')})
    else:
        raise MotorError(f'Motor desconocido en la etapa {etapa}.')
    for _ in range(2):
        salida.unlink(missing_ok=True)
        job = correr(cmd, cwd=tmp, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **opciones)
        if motor == 'codex' and job.returncode == 7:
            raise MotorError('Inicia sesión en Codex con tu cuenta de ChatGPT y pulsa Revisar ahora.')
        if job.returncode:
            if motor == 'codex':
                raise MotorError(f'Codex no completó la etapa {etapa}. Comprueba internet y la sesión de ChatGPT.')
            raise MotorError(f'Claude no completó la etapa {etapa}.')
        try:
            if motor == 'codex':
                respuesta = json.loads(salida.read_text(encoding='utf-8-sig'))
            else:
                contenido = json.loads(job.stdout)['result']
                respuesta, _ = json.JSONDecoder().raw_decode(contenido[contenido.index('{'):])
            if not validar(respuesta, esquema):
                return respuesta
        except (ValueError, KeyError, TypeError, AttributeError, FileNotFoundError):
            continue
    raise MotorError(f'Kira no devolvió una respuesta válida en la etapa {etapa}.')
