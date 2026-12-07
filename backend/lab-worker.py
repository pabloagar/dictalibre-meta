"""Local-only worker: one task at a time; explicit GPU, no automatic CPU fallback."""
import sys, json, time, wave, math, os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['DO_NOT_TRACK'] = '1'
import numpy as np
from scipy.signal import resample_poly
pipe = None

def diary_spans(samples):
    """Skip runs of at least two seconds of digital zeros, preserving quiet speech."""
    frame = 1600  # 100 ms at the diary decoder's 16 kHz.
    whole = len(samples) // frame
    silent = np.all(samples[:whole * frame].reshape(whole, frame) == 0, axis=1)
    edges = np.flatnonzero(np.diff(np.r_[False, silent, False]))
    start = 0
    for left, right in edges.reshape(-1, 2):
        if right - left < 20:
            continue
        if left * frame > start:
            yield samples[start:(left + 2) * frame]
        start = (right - 2) * frame
    if np.any(samples[start:]):
        yield samples[start:]

def diary_paragraphs(chunks, soft=400, hard=800, pause=1.5, short=100):
    """Group timestamped Whisper chunks into paragraphs without touching their words.

    A paragraph closes after a sentence once it passes `soft` characters, at a
    pause of `pause` seconds if it already has `short` characters, and always
    before it would grow past `hard` characters.
    """
    paragraphs, current, last_end = [], '', None
    def close():
        nonlocal current
        if current.strip():
            paragraphs.append(current.strip())
        current = ''
    for start, end, text in chunks:
        size = len(current.strip())
        if size >= hard or (last_end is not None and start - last_end >= pause and size >= short):
            close()
        current += text
        last_end = end
        if len(current.strip()) >= soft and current.rstrip().endswith(('.', '?', '!', '…')):
            close()
    close()
    return paragraphs

def span_paragraphs(text, chunks):
    """Use chunk paragraphs only when they reproduce the span text word for word."""
    joined = ''.join(chunk[2] for chunk in chunks)
    if chunks and joined.split() == text.split():
        return diary_paragraphs(chunks)
    return [text.strip()] if text.strip() else []

def task(m):
    global pipe
    if m['command'] == 'prepare':
        start = time.perf_counter()
        with wave.open(m['input'], 'rb') as w:
            rate, channels = w.getframerate(), w.getnchannels()
            if w.getsampwidth() != 2: raise ValueError('PCM16 requerido')
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float32) / 32768
        raw = raw.reshape(-1, channels).mean(axis=1)
        if rate != 16000:
            divisor = math.gcd(rate, 16000)
            raw = resample_poly(raw, 16000//divisor, rate//divisor)
        encoded = np.clip(np.rint(raw*32768), -32768,32767).astype('<i2')
        with wave.open(m['output'],'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(encoded.tobytes())
        return {'prepareMs':(time.perf_counter()-start)*1000, 'sampleRate':16000}
    import openvino as ov
    import openvino_genai as genai
    core = ov.Core()
    device = core.get_property('GPU','FULL_DEVICE_NAME')
    if m['command'] == 'probe': return {'devices':core.available_devices,'gpu':device,'openvino':ov.__version__,'genai':genai.__version__}
    if m['beams'] != 1: raise ValueError('Beams > 1 no habilitado: fallo reproducido en runtime GPU.')
    load_start = time.perf_counter(); cold = pipe is None
    if cold: pipe = genai.WhisperPipeline(m['modelPath'], 'GPU', INFERENCE_PRECISION_HINT='f16')
    load_ms = (time.perf_counter()-load_start)*1000 if cold else 0
    with wave.open(m['input'],'rb') as w:
        raw = np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
    started = time.perf_counter()
    options = {'return_timestamps': True} if m.get('diary') else {}
    spans = diary_spans(raw) if m.get('diary') else (raw,)
    texts, paragraphs = [], []
    for span in spans:
        result = pipe.generate(span.tolist(), language='<|es|>', task='transcribe', num_beams=m['beams'], **options)
        texts.append(''.join(result.texts))
        if m.get('diary'):
            chunks = [(c.start_ts, c.end_ts, c.text) for c in (result.chunks or [])]
            paragraphs += span_paragraphs(texts[-1], chunks)
    extra = {'paragraphs': paragraphs} if m.get('diary') else {}
    return {'text':'\n'.join(texts), **extra, 'loadMs':load_ms, 'generateMs':(time.perf_counter()-started)*1000,
            'cold':cold, 'device':'GPU', 'deviceName':device, 'openvino':ov.__version__, 'genai':genai.__version__,
            'memoryBytes':None, 'precision':'FP16 weights; f16 inference hint'}

if __name__ == '__main__':
    for line in sys.stdin:
        try:
            message=json.loads(line)
            result=task(message)
            print(json.dumps({'id':message['id'],'result':result}, ensure_ascii=True),flush=True)
        except Exception as error:
            print(json.dumps({'id':message.get('id'), 'error':str(error)[:1000]}),flush=True)
