const $ = id => document.getElementById(id);
let active, busy = false;
let submittingWeek = false, weekRunning = false;
let pendingCapture;

function formatTime(seconds) {
  const rounded = Math.round(seconds);
  return rounded < 60 ? rounded + ' s' : Math.floor(rounded / 60) + ' min ' + rounded % 60 + ' s';
}

function remainingLabel() {
  const {take, receivedAt} = pendingCapture;
  const elapsed = take.waited + (performance.now() - receivedAt) / 1000;
  if (take.reference == null) {
    return 'Transcribiendo · ' + formatTime(elapsed) + ' de espera. Aún sin referencia para esta duración.';
  }
  const remaining = Math.ceil(take.reference - elapsed);
  if (remaining <= 0) {
    return 'La nota está tardando más de lo estimado · ' + formatTime(elapsed) + ' de espera.';
  }
  return 'Transcribiendo · tiempo restante estimado: ' + formatTime(remaining) + '.';
}

function renderCapture(state) {
  const take = state.capture;
  pendingCapture = null;
  $('queue').title = '';
  const link = $('open-note');
  link.hidden = true;
  if (state.error) return state.error;
  if (active) return '';
  if (take?.ready) {
    link.href = take.uri;
    link.hidden = false;
    return take.waited == null ? 'Última grabación lista.' :
      'Grabaste ' + formatTime(take.duration) + '. Nota lista en ' + formatTime(take.waited) + ' desde el guardado.';
  }
  if (take) {
    pendingCapture = {take, receivedAt: performance.now()};
    if (take.reference != null) {
      $('queue').title = take.synthetic ? 'Referencia de una prueba de 30 s en este PC.' : 'Referencia de tus grabaciones de duración similar.';
    }
    return remainingLabel();
  }
  return state.pending ? 'Transcripción local pendiente…' :
    state.last.length ? 'Última nota en Coppermind: ' + state.last[0].split('_').slice(0,2).join(' ') : '';
}

function renderWeek(state) {
  weekRunning = ['importing', 'organizing'].includes(state.phase);
  $('week').disabled = Boolean(active) || submittingWeek || weekRunning;
  $('week-status').textContent = state.message;
}

async function post(path, body) {
  const res = await fetch(path, { method: 'POST', body, signal: AbortSignal.timeout(15000) });
  const value = await res.json();
  if (!res.ok) throw Error(value.error || 'No se pudo completar la operación.');
  return value;
}
async function refresh() {
  const res = await fetch('/state');
  if (!res.ok) throw Error('El diario local no responde.');
  const state = await res.json();
  renderWeek(state.week);
  $('queue').textContent = renderCapture(state);
  $('retry').hidden = !state.error;
  $('partials').replaceChildren();
  for (const id of state.partials.filter(id => id !== active?.id)) {
    const button = document.createElement('button');
    button.textContent = 'Recuperar audio interrumpido ' + id.split('_').slice(0,2).join(' ');
    button.onclick = async () => {
      button.disabled = true;
      try { await post('/recover/' + id + '/0'); await refresh(); }
      catch (error) { $('message').textContent = error.message; }
    };
    $('partials').append(button);
  }
}

function release(take) {
  take.stream?.getTracks().forEach(track => track.stop());
  if (take.ctx && take.ctx.state !== 'closed') take.ctx.close().catch(() => {});
}
function reset(take, message) {
  if (active !== take) return;
  active = null; busy = false;
  $('week').disabled = submittingWeek || weekRunning;
  release(take);
  $('record').textContent = 'Grabar';
  $('record').disabled = false;
  $('message').textContent = message;
  refresh().catch(() => {});
}

function flush(take) {
  if (!take.blocks.length) return;
  const body = new Blob(take.blocks);
  const offset = take.queued;
  take.queued += body.size;
  take.blocks = []; take.buffered = 0;
  take.chain = take.chain.then(async () => {
    if (take.failed) return;
    const url = '/chunk/' + take.id + '/' + offset;
    try {
      try { await post(url, body); } catch { await post(url, body); }
    } catch (error) {
      take.failed = true;
      reset(take, error.message + ' Los bloques guardados se pueden recuperar.');
    }
  });
}
async function start() {
  const take = { chain: Promise.resolve(), blocks: [], buffered: 0, queued: 0 };
  active = take; busy = true;
  pendingCapture = null;
  $('open-note').hidden = true;
  $('queue').textContent = '';
  $('week').disabled = true;
  $('record').disabled = true;
  try {
    take.stream = await navigator.mediaDevices.getUserMedia({ audio: {channelCount:1} });
    take.ctx = new AudioContext();
    await take.ctx.audioWorklet.addModule('/capture.js');
    const node = new AudioWorkletNode(take.ctx, 'dicta-capture', {processorOptions:{diary:true}});
    take.node = node;
    const source = take.ctx.createMediaStreamSource(take.stream);
    source.connect(node); node.connect(take.ctx.destination);
    await take.ctx.resume();
    take.id = (await post('/start/' + take.ctx.sampleRate)).id;
    node.port.onmessage = async ({data}) => {
      if (active !== take) return;
      if (data.type === 'started') {
        take.started = Date.now();
        $('message').textContent = 'Grabando en este PC.';
      }
      if (data.type === 'chunk') {
        take.blocks.push(data.pcm); take.buffered += data.pcm.byteLength;
        if (take.buffered >= take.ctx.sampleRate * 2) flush(take);
      }
      if (data.type === 'stopped') {
        busy = true; $('record').disabled = true;
        flush(take);
        release(take);
        await take.chain;
        if (take.failed) return;
        try {
          await post('/finish/' + take.id + '/' + (2 * data.samples));
          reset(take, 'Audio guardado en Coppermind.');
        } catch (error) { reset(take, error.message); }
      }
    };
    node.port.postMessage({type:'start', id:1});
    take.stream.getAudioTracks()[0].onended = () => node.port.postMessage({type:'stop'});
    $('clock').textContent = '00:00';
    $('message').textContent = 'Esperando señal del micrófono…';
    $('record').textContent = 'Detener'; $('record').disabled = false; busy = false;
  } catch (error) { reset(take, error.message); }
}
$('record').onclick = () => {
  if (busy) return;
  if (!active) return start();
  busy = true; $('record').disabled = true; $('message').textContent = 'Guardando audio…';
  active.node.port.postMessage({type:'stop'});
};
$('retry').onclick = () => post('/retry').then(refresh).catch(error => { $('message').textContent = error.message; });
$('week').onclick = async () => {
  if (active || submittingWeek || weekRunning) return;
  submittingWeek = true;
  $('week').disabled = true;
  try {
    renderWeek(await post('/week'));
  } catch (error) {
    $('week-status').textContent = error.message;
  } finally {
    submittingWeek = false;
    $('week').disabled = Boolean(active) || weekRunning;
  }
};
setInterval(() => {
  if (!active?.started) return;
  const seconds = Math.floor((Date.now() - active.started) / 1000);
  $('clock').textContent = [Math.floor(seconds / 60), seconds % 60].map(n => String(n).padStart(2,'0')).join(':');
}, 500);
setInterval(() => {
  if (pendingCapture) $('queue').textContent = remainingLabel();
}, 1000);
window.addEventListener('beforeunload', e => { if (active) { e.preventDefault(); e.returnValue = ''; } });
await refresh();
$('record').disabled = false;
setInterval(() => refresh().catch(() => {
  if (pendingCapture) {
    pendingCapture = null;
    $('queue').textContent = 'Esperando conexión con el diario…';
  }
}), 5000);
