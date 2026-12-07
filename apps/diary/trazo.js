// Dibuja la voz como letra manuscrita. Cada número es el volumen (0 a 1) de 2 segundos de audio.
(function () {
  'use strict';
  const POR_RENGLON = 150; // 5 minutos
  const SILENCIO = 0.06;

  // Respaldo cuando no hay volúmenes guardados (por ejemplo, al recargar la página).
  function inventar(segundos) {
    let x = 7;
    const azar = () => { x = (x * 16807) % 2147483647; return x / 2147483647; };
    const out = [];
    let faltan = 8;
    for (let i = 0; i < Math.ceil(segundos / 2); i++) {
      if (faltan-- <= 0) { out.push(0); faltan = 5 + Math.floor(azar() * 13); } else out.push(0.12 + azar() ** 2 * 0.88);
    }
    return out;
  }

  // Devuelve dos trazos para un viewBox de 1000 x 48: la tinta y las mismas palabras como barras.
  function dibujar(niveles) {
    const paso = 1000 / POR_RENGLON;
    const tinta = [], barras = [];
    let ini = -1, arriba = true;
    const cerrar = (fin) => { if (ini >= 0) barras.push(`M${(ini * paso).toFixed(0)} 24h${Math.max(5, (fin - ini) * paso - 3).toFixed(0)}v8h-${Math.max(5, (fin - ini) * paso - 3).toFixed(0)}z`); ini = -1; };
    niveles.forEach((n, i) => {
      if (n < SILENCIO) return cerrar(i);
      const x = i * paso;
      if (ini < 0) { ini = i; arriba = true; tinta.push(`M${x.toFixed(1)} 28`); }
      const alto = (4 + 14 * Math.min(1, n)) * (arriba ? -1 : 0.4);
      tinta.push(`S${(x + 2).toFixed(1)} ${(28 + alto).toFixed(1)} ${(x + paso).toFixed(1)} ${(28 + alto * 0.35).toFixed(1)}`);
      arriba = !arriba;
    });
    cerrar(niveles.length);
    return { tinta: tinta.join(''), palabras: barras.join('') };
  }

  const renglon = (niveles, i) => niveles.slice(i * POR_RENGLON, (i + 1) * POR_RENGLON);

  // Los 30 minutos en una sola línea: cada trazo resume 12 segundos.
  function resumir(niveles) {
    const out = [];
    for (let i = 0; i < niveles.length; i += 6) {
      const g = niveles.slice(i, i + 6);
      out.push(g.filter((n) => n < SILENCIO).length * 2 > g.length ? 0 : g.reduce((x, y) => x + y, 0) / g.length);
    }
    return out;
  }

  window.Diario = Object.assign(window.Diario || {}, { trazo: { inventar, dibujar, renglon, resumir } });
})();
