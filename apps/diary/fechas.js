// Fechas y duraciones en español de Chile, sin formatos técnicos.
(function () {
  'use strict';
  const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];
  const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
  const dos = (n) => String(n).padStart(2, '0');

  // Acepta Date, ISO («2026-12-07T01:02:03») y el nombre de archivo actual («2026-12-07 01-02-03»).
  // Sin zona horaria, la hora se entiende como local: así el día de la semana no se corre.
  function leer(v) {
    if (v instanceof Date) return v;
    const t = String(v);
    const m = t.match(/(\d{4})-(\d{2})-(\d{2})[T _](\d{2})[:-](\d{2})(?:[:-](\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?/);
    if (!m) return new Date(NaN);
    if (m[7]) return new Date(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6] || '00'}${m[7]}`);
    return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0));
  }
  const hora = (d) => `${dos(d.getHours())}:${dos(d.getMinutes())}`;
  const dia = (d) => `${DIAS[d.getDay()]} ${d.getDate()} de ${MESES[d.getMonth()]}`;
  const con = (f) => (v) => { const d = leer(v); return isNaN(d) ? '' : f(d); };
  const mayuscula = (t) => t.charAt(0).toUpperCase() + t.slice(1);

  // «14 min 17 s», «5 min», «45 s»
  function duracion(seg) {
    const s = Math.max(0, Math.round(seg)), m = Math.floor(s / 60), r = s % 60;
    return [m ? `${m} min` : '', r || !m ? `${r} s` : ''].filter(Boolean).join(' ');
  }

  window.Diario = Object.assign(window.Diario || {}, {
    fechas: {
      leer, duracion, mayuscula,
      hoy: con((d) => mayuscula(dia(d))), // «Lunes 7 de diciembre»
      larga: con((d) => `${dia(d)}, ${hora(d)}`), // «lunes 7 de diciembre, 01:02»
      frase: con((d) => `${dia(d)} a las ${hora(d)}`), // «lunes 7 de diciembre a las 01:02»
      corta: con((d) => `${DIAS[d.getDay()]} ${d.getDate()}, ${hora(d)}`), // «lunes 7, 03:17»
    },
  });
})();
