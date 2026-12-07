// Conecta la pantalla del diario (vista.js) con el servidor local y el micrófono.
// La captura y el envío de audio son los mismos de antes: worklet /capture.js, bloques PCM con su posición,
// /start, /chunk y /finish. Aquí solo se agregan el estado de la pantalla y la medición del reloj.
(function () {
  'use strict';
  const D = window.Diario;
  const VENTANA = 2; // segundos de audio por cada nivel del trazo

  // ---------- estado de la pantalla: función pura, probada en tests/diary-connection.test.mjs ----------
  const corriendo = (w) => !!w && (w.phase === 'organizing' || (w.phase === 'importing' && !!w.drive));

  function espera(c, L, ahora) {
    const e = (c.waited || 0) + Math.max(0, (ahora - (L.recibido || ahora)) / 1000);
    const r = c.reference;
    if (r == null) return { avance: null, faltan: null, espera: e, demorada: false };
    if (e >= r) L.demoradas[c.id] = true; // una vez demorada, no vuelve a contar hacia atrás
    if (L.demoradas[c.id]) return { avance: 0.97, faltan: null, espera: e, demorada: true };
    return { avance: Math.min(0.97, e / r), faltan: r - e, espera: e, demorada: false };
  }

  function armarEstado(srv, L, ahora) {
    const t = L.toma;
    const corte = (srv && srv.interrumpidas || []).find((x) => !t || x.id !== t.id) || null;
    const base = { ultimaNota: srv && srv.ultima || null, interrumpida: corte, guia: null };
    // 1. Lo tuyo primero: grabar y guardar.
    if (t) return { ...base, etapa: t.fase, guia: t.guia, toma: { segundos: t.segundos, niveles: t.niveles } };
    if (L.recuperando) return { ...base, etapa: 'guardando', interrumpida: null, toma: { segundos: L.recuperando.segundos || 0 } };
    // 2. Errores que impiden seguir.
    if (L.sinConexion || !srv) return { ...base, etapa: 'error', error: { tipo: 'conexion' } };
    if (L.error) return { ...base, etapa: 'error', error: L.error, guia: L.error.guia || null };
    const w = srv.week || {}, c = srv.capture, mia = L.ultima;
    // 3. La transcripción de la toma recién guardada, o de una pendiente al recargar.
    if (c && !c.ready && (!mia || c.id === mia.id)) {
      const toma = { segundos: c.duration || 0, niveles: mia && c.id === mia.id ? mia.niveles : undefined };
      const guia = mia && c.id === mia.id ? mia.guia : null;
      if (srv.error) return { ...base, etapa: 'error', error: { tipo: 'transcripcion' }, toma, guia };
      return { ...base, etapa: 'transcribiendo', toma, guia, transcripcion: espera(c, L, ahora) };
    }
    if (mia && c && c.ready && c.id === mia.id) {
      // Si Kira ya trabajaba cuando grabaste, su avance vuelve a mostrarse con la nota lista.
      if (!(L.kiraAntes && corriendo(w))) {
        return { ...base, etapa: 'nota', guia: mia.guia, nota: { fecha: c.id, segundos: c.duration, enlace: c.uri } };
      }
    }
    if (srv.error && L.vioKira) return { ...base, etapa: 'error', error: { tipo: 'transcripcion' } };
    // 4. Kira.
    if (corriendo(w)) return { ...base, etapa: 'kira', kira: w.phase === 'organizing' && w.kira ? w.kira : { fase: 'drive' } };
    if (L.vioKira && (w.ronda || 0) >= (L.ronda || 0)) {
      if (w.phase === 'done' && !w.detalle) return { ...base, etapa: 'listo', integradas: w.integradas || [], enlace: w.enlace || null };
      if (w.phase === 'done' || w.phase === 'error') return { ...base, etapa: 'error', error: { tipo: 'kira', detalle: w.detalle || '' }, kira: w.kira || null };
    }
    if (L.vioKira && (w.ronda || 0) < (L.ronda || 0)) return { ...base, etapa: 'kira', kira: { fase: 'drive' } };
    return { ...base, etapa: 'reposo' };
  }

  // Volumen de un bloque PCM16, igual que medidor.js: 0 a 1.
  function nivelDe(pcm) {
    let e = 0;
    for (let i = 0; i < pcm.length; i++) { const v = pcm[i] / 32768; e += v * v; }
    return pcm.length ? Math.min(1, Math.sqrt(e / pcm.length) * 7) : 0;
  }

  D.conexion = { armarEstado, nivelDe, corriendo };
  const raiz = document.getElementById('diario');
  if (!raiz || !D.crearVista) return; // pruebas automáticas

  // ---------- servidor ----------
  async function post(ruta, cuerpo) {
    const res = await fetch(ruta, { method: 'POST', body: cuerpo, signal: AbortSignal.timeout(15000) });
    let valor = {};
    try { valor = await res.json(); } catch (e) { /* respuesta vacía */ }
    if (!res.ok) throw Error(valor.error || 'No se pudo completar la operación.');
    return valor;
  }

  const L = { toma: null, ultima: null, error: null, sinConexion: false, vioKira: false, kiraAntes: false, ronda: 0, demoradas: {}, recibido: 0, recuperando: null };
  let srv = null, vista = null;

  function pintar() {
    const e = armarEstado(srv, L, performance.now());
    if (e.etapa === 'kira') L.vioKira = true;
    vista.mostrar(e);
  }

  let consultando = null;
  async function consultar() {
    if (consultando) return consultando;
    consultando = (async () => {
      try {
        const res = await fetch('/state', { signal: AbortSignal.timeout(8000), cache: 'no-store' });
        if (!res.ok) throw Error('sin respuesta');
        srv = await res.json();
        L.recibido = performance.now();
        L.sinConexion = false;
      } catch (e) {
        L.sinConexion = true;
      } finally {
        consultando = null;
      }
      pintar();
    })();
    return consultando;
  }

  // ---------- grabar: la misma captura y el mismo transporte del diario anterior ----------
  function soltar(take) {
    take.stream && take.stream.getTracks().forEach((track) => track.stop());
    if (take.ctx && take.ctx.state !== 'closed') take.ctx.close().catch(() => {});
  }

  function enviar(take) {
    if (!take.bloques.length) return;
    const cuerpo = new Blob(take.bloques);
    const desde = take.enviado;
    take.enviado += cuerpo.size;
    take.bloques = []; take.acumulado = 0;
    take.cadena = take.cadena.then(async () => {
      if (take.fallo) return;
      const ruta = '/chunk/' + take.id + '/' + desde;
      try {
        try { await post(ruta, cuerpo); } catch (e) { await post(ruta, cuerpo); }
      } catch (error) {
        take.fallo = true;
        terminarConFalla(take);
      }
    });
  }

  function terminarConFalla(take) {
    if (L.toma !== take) return;
    soltar(take);
    L.toma = null;
    L.sinConexion = true; // Lo que alcanzó a llegar aparece como audio interrumpido.
    pintar();
    consultar();
  }

  // Medición del reloj: tiempo real, tiempo del contexto de audio y muestras recibidas.
  function marcar(take, ahora) {
    const m = take.medicion;
    if (ahora - m.ultimaMarca < 5000) return;
    m.ultimaMarca = ahora;
    m.marcas.push([Math.round(ahora - m.t0), +(take.ctx.currentTime - m.ctx0).toFixed(3), take.muestras]);
  }

  function alBloque(take, pcm) {
    const ahora = performance.now(), m = take.medicion;
    if (m.t0 == null) { m.t0 = ahora; m.ctx0 = take.ctx.currentTime; m.ultimoBloque = ahora; }
    const hueco = ahora - m.ultimoBloque;
    if (hueco > 1000) m.huecos.push([Math.round(m.ultimoBloque - m.t0), Math.round(hueco)]);
    m.ultimoBloque = ahora;
    take.bloques.push(pcm); take.acumulado += pcm.byteLength;
    take.muestras += pcm.length;
    // Trazo: un nivel cada 2 segundos de audio grabado.
    take.suma += nivelDe(pcm) * pcm.length; take.cuenta += pcm.length;
    if (take.cuenta >= take.rate * VENTANA) { take.niveles.push(take.suma / take.cuenta); take.suma = take.cuenta = 0; }
    if (!take.conSenal && pcm.some((v) => v !== 0)) take.conSenal = true;
    take.segundos = take.muestras / take.rate; // el reloj es el audio realmente grabado
    if (take.fase === 'preparando' && (take.conSenal || take.muestras >= take.rate * 3)) take.fase = 'grabando';
    if (take.acumulado >= take.rate * 2) enviar(take);
    marcar(take, ahora);
    if (ahora - take.pintado >= 200) { take.pintado = ahora; pintar(); }
  }

  async function alDetenerse(take, data) {
    if (L.toma !== take) return;
    const m = take.medicion;
    m.detenido = performance.now();
    m.ctxFinal = take.ctx.currentTime;
    take.fase = 'guardando';
    pintar();
    enviar(take);
    soltar(take);
    await take.cadena;
    if (take.fallo) return;
    try {
      await post('/finish/' + take.id + '/' + (2 * data.samples));
    } catch (error) {
      take.fallo = true;
      return terminarConFalla(take);
    }
    m.guardado = performance.now();
    L.toma = null;
    L.ultima = { id: take.id, niveles: take.niveles, guia: take.guia };
    pintar();
    guardarMedicion(take, data).catch(() => {});
    consultar();
  }

  function guardarMedicion(take, data) {
    const m = take.medicion, s = (a, b) => (a != null && b != null ? +((b - a) / 1000).toFixed(3) : null);
    const resumen = {
      version: 'diario-reloj-v1', id: take.id, sampleRate: take.rate, worklet: data.samples, recibidas: take.muestras,
      limite: !!data.limit,
      audioSegundos: +(take.muestras / take.rate).toFixed(3),
      // Del primer bloque recibido a la llegada del aviso «stopped» del worklet.
      realSegundos: s(m.t0, m.detenido), contextoSegundos: m.ctxFinal != null && m.ctx0 != null ? +(m.ctxFinal - m.ctx0).toFixed(3) : null,
      // De pulsar «Detener» a recibir «stopped», y de ahí a la confirmación del servidor.
      detenerASoltar: s(m.pedido, m.detenido), soltarAGuardado: s(m.detenido, m.guardado),
      baseLatency: take.ctx.baseLatency ?? null, outputLatency: take.ctx.outputLatency ?? null,
      marcas: m.marcas, huecos: m.huecos, visibilidad: m.visibilidad, navegador: navigator.userAgent,
    };
    return post('/medicion/' + take.id, JSON.stringify(resumen));
  }

  async function grabar(guia) {
    if (L.toma || L.recuperando) return;
    L.kiraAntes = corriendo(srv && srv.week);
    Object.assign(L, { ultima: null, error: null, vioKira: L.kiraAntes });
    const take = {
      fase: 'preparando', guia: guia || null, segundos: 0, niveles: [], suma: 0, cuenta: 0, muestras: 0, conSenal: false, pintado: 0,
      cadena: Promise.resolve(), bloques: [], acumulado: 0, enviado: 0, fallo: false,
      medicion: { t0: null, ctx0: null, ultimaMarca: -Infinity, ultimoBloque: 0, marcas: [], huecos: [], visibilidad: [], pedido: null },
    };
    L.toma = take;
    pintar();
    try {
      take.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      take.ctx = new AudioContext();
      take.rate = take.ctx.sampleRate;
      await take.ctx.audioWorklet.addModule('/capture.js');
      const nodo = new AudioWorkletNode(take.ctx, 'dicta-capture', { processorOptions: { diary: true } });
      take.nodo = nodo;
      const fuente = take.ctx.createMediaStreamSource(take.stream);
      fuente.connect(nodo); nodo.connect(take.ctx.destination);
      await take.ctx.resume();
      take.id = (await post('/start/' + take.rate, JSON.stringify({ guia: guia && guia.id || null }))).id;
      nodo.port.onmessage = ({ data }) => {
        if (L.toma !== take) return;
        if (data.type === 'chunk') alBloque(take, data.pcm);
        if (data.type === 'stopped') alDetenerse(take, data);
      };
      nodo.port.postMessage({ type: 'start', id: 1 });
      take.stream.getAudioTracks()[0].onended = () => nodo.port.postMessage({ type: 'stop' });
    } catch (error) {
      soltar(take);
      if (L.toma !== take) return;
      L.toma = null;
      const permiso = error && (error.name === 'NotAllowedError' || error.name === 'SecurityError' || error.name === 'NotFoundError');
      if (permiso) L.error = { tipo: 'microfono', guia: take.guia };
      else L.sinConexion = true;
      pintar();
      consultar();
    }
  }

  document.addEventListener('visibilitychange', () => {
    const t = L.toma;
    if (t && t.medicion.t0 != null) t.medicion.visibilidad.push([Math.round(performance.now() - t.medicion.t0), document.visibilityState]);
  });
  window.addEventListener('beforeunload', (e) => { if (L.toma) { e.preventDefault(); e.returnValue = ''; } });

  // ---------- guías ----------
  function base64(buffer) {
    const bytes = new Uint8Array(buffer);
    let s = '';
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  const guias = {
    async listar() {
      const res = await fetch('/guias', { cache: 'no-store' });
      if (!res.ok) throw Error('No pude abrir tus guías.');
      return (await res.json()).guias;
    },
    async agregar(guia, archivo, reemplazaA) {
      if (archivo.size > 25 * 1024 * 1024) throw Error('El archivo es demasiado grande.');
      const contenido = base64(await archivo.arrayBuffer());
      await post('/guias/agregar', JSON.stringify({ guia, nombre: archivo.name, contenido, reemplaza: reemplazaA || null }));
    },
    async quitar(id) { await post('/guias/' + encodeURIComponent(id) + '/quitar'); },
    async original(id) { return '/guias/' + encodeURIComponent(id) + '/original'; },
  };

  // ---------- acciones de la pantalla ----------
  const acciones = {
    grabar,
    detener() {
      const t = L.toma;
      if (!t || t.fase !== 'grabando' || !t.nodo) return;
      t.medicion.pedido = performance.now();
      t.fase = 'guardando';
      pintar();
      t.nodo.port.postMessage({ type: 'stop' });
    },
    async revisar() {
      Object.assign(L, { ultima: null, error: null, vioKira: true, kiraAntes: false, ronda: ((srv && srv.week && srv.week.ronda) || 0) + 1 });
      pintar();
      try { await post('/week'); } catch (e) { L.sinConexion = true; }
      consultar();
    },
    async reintentar() {
      try { await post('/retry'); } catch (e) { L.sinConexion = true; }
      consultar();
    },
    reconectar() { consultar(); },
    async recuperar(id) {
      const x = (srv && srv.interrumpidas || []).find((i) => i.id === id);
      Object.assign(L, { recuperando: { segundos: x && x.segundos || 0 }, error: null, vioKira: false, kiraAntes: false });
      pintar();
      try {
        const { saved } = await post('/recover/' + id + '/0');
        L.ultima = { id: saved.replace(/\.wav$/, ''), niveles: undefined, guia: null };
      } catch (e) {
        L.sinConexion = true;
      }
      L.recuperando = null;
      consultar();
    },
    async descartar(id) {
      try { await post('/discard/' + id + '/0'); } catch (e) { L.sinConexion = true; }
      consultar();
    },
    guias,
  };

  vista = D.crearVista(raiz, acciones);
  consultar();
  // El estado se consulta cada 2 segundos; sin conexión se sigue intentando al mismo ritmo.
  setInterval(() => { if (!L.toma) consultar(); }, 2000);
  setInterval(() => { if (!L.toma && srv && srv.capture && !srv.capture.ready) pintar(); }, 1000);
})();
