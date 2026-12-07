// Mide el volumen del micrófono para dibujar el trazo. No graba ni guarda audio.
// Uso: const medidor = Diario.crearMedidor(stream); ... medidor.niveles ... medidor.cerrar();
(function () {
  'use strict';
  function crearMedidor(stream) {
    const ctx = new AudioContext();
    const analizador = ctx.createAnalyser();
    analizador.fftSize = 1024;
    const fuente = ctx.createMediaStreamSource(stream);
    fuente.connect(analizador); // sin conectar a la salida: no se escucha en los parlantes
    const datos = new Float32Array(analizador.fftSize);
    const niveles = [];
    let suma = 0, n = 0, desde = performance.now(), hubo = false;
    const id = setInterval(() => {
      analizador.getFloatTimeDomainData(datos);
      let e = 0;
      for (const v of datos) e += v * v;
      const rms = Math.sqrt(e / datos.length);
      if (rms > 0) hubo = true;
      suma += Math.min(1, rms * 7);
      n++;
      if (performance.now() - desde >= 2000) { niveles.push(suma / n); suma = n = 0; desde += 2000; }
    }, 100);
    return {
      niveles,
      get haySenal() { return hubo; }, // sirve para pasar de «preparando» a «grabando»
      cerrar() { clearInterval(id); fuente.disconnect(); return ctx.close(); },
    };
  }
  window.Diario = Object.assign(window.Diario || {}, { crearMedidor });
})();
