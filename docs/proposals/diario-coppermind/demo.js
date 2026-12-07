// Servidor simulado: permite ver y probar la pantalla sin micrófono, sin Obsidian y sin Kira.
// Para ver un estado fijo: index.html?estado=grabando (la lista está en ESTADOS, más abajo).
(function () {
  'use strict';
  const D = window.Diario;
  const NOTA = 'obsidian://open?vault=Coppermind&file=nota-de-ejemplo';
  const base = { ultimaNota: { fecha: '2026-12-07 03-17-00', enlace: NOTA }, interrumpida: null };
  const cortada = { id: 'corte-1', fecha: '2026-12-07 01-02-03' };
  let guias = [];
  const archivos = new Map();
  let serie = 0, reloj = 0, S = {};

  const guiaEjemplo = {
    id: 'ejemplo', archivo: 'guia_de_ejemplo.md', formato: 'Markdown', rotulo: 'Ejemplo', titulo: 'Una guía de ejemplo', meta: '5 a 10 min, o menos', original: false, soloOriginal: false,
    intro: [{ t: 'Agrega tu propia guía desde «Mis guías» para ver cómo queda.' }], frase: '«Lo primero que recuerdo es…»', hPreg: 'Preguntas para narrar',
    preguntas: [{ t: '¿En qué estabas trabajando en ese momento?' }, { t: '¿Qué fue lo más difícil, y qué te ayudó a seguir?' }, { t: '¿Qué cambió después?' }],
    mas: [{ h: 'Pistas para recordar', sub: '', pie: '', items: [{ b: 'Fotos.', t: 'Mira las de esos meses.' }, { b: 'Archivos.', t: 'Revisa qué proyectos tenías abiertos.' }] }],
  };
  guias = [guiaEjemplo];

  const poner = (x) => { S = x; vista.mostrar(S); };
  const parar = () => { clearInterval(reloj); clearTimeout(reloj); };
  const cada = (ms, f) => { parar(); reloj = setInterval(f, ms); };
  const luego = (ms, f) => { parar(); reloj = setTimeout(f, ms); };

  function grabar(guia, segundos = 0) {
    const t0 = Date.now() - segundos * 1000, niveles = D.trazo.inventar(1800);
    const ver = () => {
      const s = Math.min(1800, Math.floor((Date.now() - t0) / 1000));
      poner({ ...base, etapa: 'grabando', guia, toma: { segundos: s, niveles: niveles.slice(0, Math.ceil(s / 2)) } });
      if (s >= 1800) acciones.detener();
    };
    ver(); cada(200, ver);
  }
  function transcribir(toma, guia) {
    const t0 = Date.now();
    const ver = () => {
      const p = (Date.now() - t0) / 7000;
      if (p < 1) return poner({ ...base, etapa: 'transcribiendo', guia, toma, transcripcion: { avance: p, faltan: toma.segundos * 0.3 * (1 - p), espera: (Date.now() - t0) / 1000 } });
      parar();
      if (guia) guias = guias.map((g) => (g.id === guia.id ? { ...g, usada: true } : g));
      pendientes = true;
      poner({ ...base, etapa: 'nota', guia, nota: { fecha: new Date(), segundos: toma.segundos, enlace: NOTA } });
    };
    ver(); cada(150, ver);
  }
  let pendientes = true;

  const acciones = {
    grabar(guia) { poner({ ...base, etapa: 'preparando', guia }); luego(1400, () => grabar(guia)); },
    detener() { const { toma, guia } = S; const t = { ...toma, segundos: Math.max(1, toma.segundos) }; poner({ ...base, etapa: 'guardando', guia, toma: t }); luego(1500, () => transcribir(t, guia)); },
    reintentar() { transcribir(S.toma || { segundos: 857 }, null); },
    reconectar() { parar(); poner({ ...base, etapa: 'reposo' }); },
    recuperar() { const toma = { segundos: 312 }; poner({ ...base, etapa: 'guardando', toma }); luego(1500, () => transcribir(toma, null)); },
    descartar() { poner({ ...base, etapa: 'reposo' }); },
    revisar() {
      poner({ ...base, etapa: 'kira', kira: { fase: 'drive' } });
      luego(2000, () => {
        if (!pendientes) return poner({ ...base, etapa: 'listo', integradas: [] });
        let i = 0;
        const ver = () => {
          if (i > 8) { parar(); pendientes = false; return poner({ ...ESTADOS.listo }); }
          poner({ ...base, etapa: 'kira', kira: { fase: ['escribiendo', 'revisando', 'integrando'][i % 3], lectura: Math.floor(i / 3) + 1, total: 3 } }); i++;
        };
        ver(); cada(1000, ver);
      });
    },
    guias: {
      async listar() { return guias.slice(); },
      async agregar(guia, archivo, reemplazaA) {
        const id = reemplazaA || 'g' + ++serie;
        archivos.set(id, archivo);
        guias = [{ ...guia, id }, ...guias.filter((g) => g.id !== reemplazaA)];
      },
      async quitar(id) { guias = guias.filter((g) => g.id !== id); archivos.delete(id); },
      async original(id) { return URL.createObjectURL(archivos.get(id)); },
    },
  };

  const toma = { segundos: 857 };
  const ESTADOS = {
    reposo: { ...base, etapa: 'reposo' },
    'reposo-vacio': { etapa: 'reposo', ultimaNota: null, interrumpida: null },
    interrumpida: { ...base, etapa: 'reposo', interrumpida: cortada },
    preparando: { ...base, etapa: 'preparando' },
    grabando: { ...base, etapa: 'grabando', toma: { segundos: 758 } },
    'grabando-poco': { ...base, etapa: 'grabando', toma: { segundos: 1570 } },
    guardando: { ...base, etapa: 'guardando', toma },
    transcribiendo: { ...base, etapa: 'transcribiendo', toma, transcripcion: { avance: 0.36, faltan: 180 } },
    'transcribiendo-sin': { ...base, etapa: 'transcribiendo', toma, transcripcion: { avance: null, faltan: null, espera: 80 } },
    'transcribiendo-mas': { ...base, etapa: 'transcribiendo', toma, transcripcion: { avance: 0.94, demorada: true } },
    nota: { ...base, etapa: 'nota', nota: { fecha: '2026-12-07 03-17-00', segundos: 857, enlace: NOTA } },
    'nota-guia': { ...base, etapa: 'nota', guia: guiaEjemplo, nota: { fecha: '2026-12-07 03-17-00', segundos: 857, enlace: NOTA } },
    'kira-drive': { ...base, etapa: 'kira', kira: { fase: 'drive' } },
    kira: { ...base, etapa: 'kira', kira: { fase: 'escribiendo', lectura: 2, total: 3 } },
    'kira-revisa': { ...base, etapa: 'kira', kira: { fase: 'revisando', lectura: 2, total: 3 } },
    'kira-integra': { ...base, etapa: 'kira', kira: { fase: 'integrando', lectura: 2, total: 3 } },
    listo: { ...base, etapa: 'listo', enlace: NOTA, integradas: [{ titulo: 'Antes de la informática' }, { titulo: 'Primeros aprendizajes', observaciones: true }, { titulo: 'De los ejercicios a los problemas reales' }] },
    'listo-nada': { ...base, etapa: 'listo', integradas: [] },
    'error-transcripcion': { ...base, etapa: 'error', error: { tipo: 'transcripcion' }, toma },
    'error-kira': { ...base, etapa: 'error', error: { tipo: 'kira', detalle: 'Falta iniciar sesión. Inicia sesión en Kira y vuelve a revisar.' }, kira: { fase: 'escribiendo', lectura: 2, total: 3 } },
    'error-microfono': { ...base, etapa: 'error', error: { tipo: 'microfono' } },
    'error-conexion': { ...base, etapa: 'error', error: { tipo: 'conexion' } },
    'guia-preparando': { ...base, etapa: 'preparando', guia: guiaEjemplo },
    'guia-grabando': { ...base, etapa: 'grabando', guia: guiaEjemplo, toma: { segundos: 758 } },
    'guia-grabando-poco': { ...base, etapa: 'grabando', guia: guiaEjemplo, toma: { segundos: 1570 } },
  };

  const vista = D.crearVista(document.getElementById('diario'), acciones);
  poner(ESTADOS[new URLSearchParams(location.search).get('estado')] || ESTADOS.reposo);
  D.demo = { ESTADOS, poner, vista, grabar };
})();
