// La pantalla del diario. No graba, no transcribe ni habla con el servidor:
// recibe un estado con vista.mostrar(estado) y avisa lo que haces llamando a las acciones.
// El detalle del estado y de las acciones está en ENCARGO_CODEX.md.
(function () {
  'use strict';
  const { fechas: F, trazo: T } = window.Diario;
  const LIMITE = 1800, AVISO = 1500; // 30 y 25 minutos

  // ---------- armado de elementos (el texto siempre entra como texto, nunca como HTML) ----------
  function el(tipo, props, ...hijos) {
    const [tag, ...clases] = tipo.split('.');
    const n = document.createElement(tag || 'div');
    if (clases.length) n.className = clases.join(' ');
    for (const [k, v] of Object.entries(props || {})) {
      if (v === false || v == null) continue;
      if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? '' : v);
    }
    n.append(...hijos.flat(Infinity).filter((h) => h != null && h !== false && h !== ''));
    return n;
  }
  const SVG = 'http://www.w3.org/2000/svg';
  function svg(tag, props, ...hijos) {
    const n = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(props)) n.setAttribute(k, v);
    n.append(...hijos);
    return n;
  }
  const DIBUJOS = { mic: 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3', check: 'M5 12.5l4.5 4.5L19 7.5' };
  const icono = (n, t, grosor = 1.8) => svg('svg', { viewBox: '0 0 24 24', width: t, height: t, fill: 'none', stroke: 'currentColor', 'stroke-width': grosor, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' }, svg('path', { d: DIBUJOS[n] }));
  const boton = (clases, texto, alPulsar, ic) => el('button.boton.' + clases, { type: 'button', onclick: alPulsar, disabled: !alPulsar }, ic, texto);
  const sub = (t) => el('p.sub', null, t);
  const pastilla = (tono, t) => el('p.pastilla.' + tono, null, t);
  const renglon = (...h) => el('div.renglon', null, ...h);
  const vacios = (n) => Array.from({ length: Math.max(0, n) }, () => renglon());
  const cuadro = () => el('span.cuadro', { 'aria-hidden': 'true' });
  const late = () => el('span.late', { 'aria-hidden': 'true' });
  const marcaLista = (t) => el('span.marca-lista.al-final', null, icono('check', 20, 2.2), t);
  const obsidian = (enlace, clases) => (/^obsidian:/i.test(enlace || '') ? el('a.' + clases, { href: enlace }, 'Abrir en Obsidian') : null);

  function reloj() {
    const c = [0, 1, 2, 3].map(() => el('span'));
    const nodo = el('div.reloj', { role: 'timer', 'aria-label': 'Tiempo de la toma' }, c[0], c[1], el('span.dos-puntos', null, ':'), c[2], c[3]);
    return { nodo, poner(s) {
      const t = String(Math.floor(s / 60)).padStart(2, '0') + String(Math.floor(s % 60)).padStart(2, '0');
      c.forEach((x, i) => { if (x.textContent !== t[i]) x.textContent = t[i]; });
    } };
  }

  // ---------- la voz escrita ----------
  function lineaVoz() {
    const tinta = svg('path', { class: 'tinta', d: '' }), palabras = svg('path', { class: 'palabras', d: '' });
    const lienzo = (p) => svg('svg', { viewBox: '0 0 1000 48', preserveAspectRatio: 'none', 'aria-hidden': 'true' }, p);
    const sT = lienzo(tinta), sP = lienzo(palabras), cur = el('span.cursor', { 'aria-hidden': 'true' });
    cur.hidden = true;
    let largo = -1;
    return { nodo: el('div.voz', { 'aria-hidden': 'true' }, sT, sP, cur), cur,
      // desde/hasta: parte con tinta; antes de «desde» ya son palabras (0 a 1)
      poner(niveles, desde, hasta) {
        if (niveles.length !== largo) { const d = T.dibujar(niveles); tinta.setAttribute('d', d.tinta); palabras.setAttribute('d', d.palabras); largo = niveles.length; }
        sT.style.clipPath = `inset(0 ${(100 - hasta * 100).toFixed(2)}% 0 ${(desde * 100).toFixed(2)}%)`;
        sP.style.clipPath = `inset(0 ${(100 - desde * 100).toFixed(2)}% 0 0)`;
      } };
  }
  const entre = (x) => Math.min(1, Math.max(0, x));
  const nivelesDe = (toma) => (toma.niveles && toma.niveles.length ? toma.niveles : (toma._inventados && toma._inventados.length >= toma.segundos / 2 ? toma._inventados : (toma._inventados = T.inventar(toma.segundos))));

  // Seis renglones de 5 minutos.
  function hojaVoz({ minutos, cursor, vibra } = {}) {
    const ls = Array.from({ length: 6 }, lineaVoz);
    const nodo = ls.map((l, i) => renglon(l.nodo, minutos && el('span.minutos', null, `${(i + 1) * 5} min`)));
    if (vibra) ls.forEach((l) => l.nodo.classList.add('vibra'));
    return { nodo, poner(toma, avance = 0) {
      const niveles = nivelesDe(toma);
      ls.forEach((l, i) => {
        const hasta = entre((toma.segundos - 300 * i) / 300);
        l.poner(T.renglon(niveles, i), entre((avance * toma.segundos - 300 * i) / 300), hasta);
        if (cursor) { l.cur.hidden = !(toma.segundos >= 300 * i && toma.segundos < 300 * (i + 1)); l.cur.style.left = hasta * 100 + '%'; }
      });
    } };
  }

  // ---------- textos ----------
  function textoEspera(t) {
    if (t.demorada) return 'Está tardando más de lo estimado';
    if (t.faltan == null) return t.espera ? `Llevas ${F.duracion(t.espera)} esperando` : 'Empezando…';
    if (t.faltan >= 90) return `Faltan unos ${Math.round(t.faltan / 60)} min`;
    return t.faltan >= 45 ? 'Falta cerca de 1 min' : 'Faltan unos segundos';
  }
  const FASES = ['escribiendo', 'revisando', 'integrando'];
  const textoKira = (k) => (k.fase === 'drive' ? 'Revisando Drive y transcribiendo…' : `${F.mayuscula(k.fase)} la lectura ${k.lectura} de ${k.total}…`);

  function crearVista(raiz, acciones, zonaAnuncio = document.getElementById('anuncio')) {
    let E = { etapa: 'conectando' };
    let clave = '', actualizar = null, primera = true;
    // Lo que solo le importa a la pantalla:
    const L = { pantalla: null, guias: [], abierta: null, nueva: null, archivo: null, malo: false, quitar: false, descartar: false, mas: false, error: '', url: null, version: 0 };

    const refrescar = () => { L.version++; pintar(); };
    const ir = (pantalla, x) => { Object.assign(L, { pantalla, malo: false, quitar: false, error: '' }, x); soltarUrl(); refrescar(); window.scrollTo(0, 0); };
    const soltarUrl = () => { if (L.url && L.url.startsWith('blob:')) URL.revokeObjectURL(L.url); L.url = null; };
    const grabar = (guia) => () => { Object.assign(L, { pantalla: null, mas: false, descartar: false }); acciones.grabar(guia || null); window.scrollTo(0, 0); };
    const otra = () => boton('secundario.medio', 'Grabar otra', grabar(null), icono('mic', 20));
    const usarGuia = () => boton('secundario.medio', 'Usar una guía', abrirGuias);
    const revisar = (conGuia) => el('div.ayuda', null, boton('secundario', 'Revisar ahora', () => acciones.revisar()), el('span', null, 'Kira busca grabaciones nuevas y las integra.'), conGuia && boton('secundario', 'Usar una guía', abrirGuias));

    async function abrirGuias() {
      try { L.guias = await acciones.guias.listar(); ir('guias'); } catch (e) { ir('guias', { error: 'No pude abrir tus guías. Prueba de nuevo.' }); }
    }

    // ---------- pantallas del flujo ----------
    const P = {
      conectando: () => ({ titulo: 'Abriendo el diario…', hoja: vacios(6) }),

      reposo: () => ({
        titulo: 'Graba tu reflexión.', sub: sub('Hasta 30 minutos por toma.'), anuncio: 'Listo para grabar',
        control: [boton('principal.gigante', 'Grabar', grabar(null), icono('mic', 28)), usarGuia()],
        hoja: [E.ultimaNota ? el('div.renglon.envuelve', null, el('span.manuscrito', null, `Última nota: ${F.corta(E.ultimaNota.fecha)}`), el('span.al-final', null, obsidian(E.ultimaNota.enlace, 'enlace'))) : renglon(), vacios(5)],
        fuera: [E.interrumpida && interrumpida(E.interrumpida), revisar()],
      }),

      preparando: () => {
        const l = lineaVoz(); l.cur.hidden = false;
        return { titulo: 'Esperando señal del micrófono…', sub: sub('Si el navegador pregunta, permite el micrófono.'), control: boton('gigante', 'Preparando…'), hoja: [renglon(l.nodo), vacios(5)] };
      },

      grabando: () => {
        const tarde = E.toma.segundos >= AVISO, r = reloj(), h = hojaVoz({ minutos: true, cursor: true });
        return {
          titulo: ['Grabando', late()], anuncio: tarde ? 'Queda poco. A los 30 minutos la toma se guarda sola.' : 'Grabando',
          sub: tarde ? pastilla('aviso', 'Queda poco. A los 30 minutos la toma se guarda sola.') : sub('La hoja completa son 30 minutos.'),
          control: [boton('principal.gigante', 'Detener', () => acciones.detener(), cuadro()), r.nodo], hoja: h.nodo,
          actualizar: () => { r.poner(E.toma.segundos); h.poner(E.toma); },
        };
      },

      guardando: () => {
        const h = hojaVoz({ vibra: true });
        return { titulo: 'Guardando audio…', sub: sub('En un momento puedes volver a grabar.'), control: boton('gigante', 'Grabar', null, icono('mic', 28)), hoja: h.nodo, actualizar: () => h.poner(E.toma || { segundos: 0 }) };
      },

      transcribiendo: () => {
        const p = pastilla('proceso', ''), h = hojaVoz({ vibra: E.transcripcion.avance == null });
        return { titulo: 'Transcribiendo', sub: p, control: otra(), hoja: h.nodo, actualizar: () => { p.textContent = textoEspera(E.transcripcion); h.poner(E.toma || { segundos: 0 }, E.transcripcion.avance || 0); } };
      },

      nota: () => {
        const dur = `Grabaste ${F.duracion(E.nota.segundos)}.`;
        return {
          titulo: 'La nota está lista.', sub: sub(dur), anuncio: `${dur} La nota está lista.`, control: [obsidian(E.nota.enlace, 'boton.principal.medio'), otra()],
          hoja: [renglon(el('span.manuscrito', null, F.mayuscula(F.larga(E.nota.fecha))), marcaLista('Lista')), E.guia ? renglon(el('span.detalle', null, `Con la guía «${E.guia.titulo}»`)) : renglon(), vacios(4)],
          fuera: [revisar(true)],
        };
      },

      kira: () => {
        if (E.kira.fase === 'drive') {
          const l = lineaVoz(); l.cur.hidden = false; l.cur.classList.add('proceso');
          return { titulo: textoKira(E.kira), sub: pastilla('proceso', 'Kira busca lo que grabaste desde el celular.'), control: otra(), hoja: [renglon(l.nodo), vacios(5)] };
        }
        return { titulo: textoKira(E.kira), sub: pastilla('proceso', 'Kira está trabajando'), control: otra(), hoja: lecturas(E.kira) };
      },

      listo: () => {
        const n = E.integradas || [];
        if (!n.length) return { titulo: 'Todas las reflexiones ya están integradas', sub: sub('No hay grabaciones nuevas.'), control: otra(), hoja: vacios(6), fuera: [revisar(true)] };
        return {
          titulo: 'Listo en Coppermind', sub: sub(n.length === 1 ? 'Kira integró una grabación.' : `Kira integró ${n.length} grabaciones.`), control: [obsidian(E.enlace, 'boton.principal.medio'), otra()],
          hoja: [n.map((x) => el('div.renglon.envuelve', null, el('span.manuscrito', null, x.titulo), x.observaciones && el('span.observada.al-final', null, 'con observaciones'))), vacios(6 - n.length)], fuera: [revisar(true)],
        };
      },

      error: () => ERRORES[E.error.tipo](),
    };

    const ERRORES = {
      transcripcion: () => {
        const h = hojaVoz();
        return { titulo: 'Falta transcribir esta nota.', sub: pastilla('aviso', E.toma ? `El audio de ${F.duracion(E.toma.segundos)} está guardado.` : 'El audio está guardado.'),
          control: [boton('principal.medio', 'Reintentar transcripción', () => acciones.reintentar()), otra()], hoja: h.nodo, actualizar: () => h.poner(E.toma || { segundos: 0 }) };
      },
      kira: () => ({ titulo: 'Kira no pudo terminar.', sub: pastilla('aviso', `${E.error.detalle || 'Vuelve a revisar en un momento.'} Tu nota sigue guardada.`),
        control: [boton('principal.medio', 'Revisar ahora', () => acciones.revisar()), otra()], hoja: E.kira && E.kira.fase !== 'drive' ? lecturas(E.kira, true) : vacios(6) }),
      microfono: () => ({ titulo: 'El micrófono está bloqueado.', sub: pastilla('aviso', 'El navegador no deja usarlo. Para permitirlo:'), control: boton('principal.medio', 'Probar de nuevo', grabar(E.guia)),
        hoja: [el('ol', { role: 'list' }, ['Haz clic en el ícono a la izquierda de la dirección.', 'En «Micrófono», elige «Permitir».', 'Vuelve aquí y prueba de nuevo.'].map((t, i) => el('li.renglon', null, el('span.num', { 'aria-hidden': 'true' }, `${i + 1}.`), el('span.paso', null, t)))), vacios(3)] }),
      conexion: () => ({ titulo: 'Esperando conexión con el diario…', sub: pastilla('aviso', 'Se vuelve a intentar solo. Si sigue así, abre de nuevo el diario en tu PC.'), control: boton('principal.medio', 'Probar ahora', () => acciones.reconectar()), hoja: vacios(6) }),
    };

    function lecturas(k, falla) {
      const paso = (k.lectura - 1) * 3 + FASES.indexOf(k.fase);
      return [Array.from({ length: k.total }, (_, r) => renglon(
        el('span.lectura-n', null, `Lectura ${r + 1}`),
        el('span.tramos', { 'aria-hidden': 'true' }, [0, 1, 2].map((i) => el('span' + (r * 3 + i < paso ? '.hecho' : r * 3 + i === paso ? '.ahora' : '')))),
        el('span.lectura-t', null, r + 1 < k.lectura ? 'Integrada' : r + 1 > k.lectura ? 'En espera' : falla ? 'Pendiente' : `${F.mayuscula(k.fase)}…`))), vacios(6 - k.total)];
    }

    function interrumpida(x) {
      if (L.descartar) {
        return el('section.caja-aviso', { 'aria-label': 'Audio interrumpido' }, el('p', null, `¿Descartar la grabación del ${F.larga(x.fecha)}? No se puede deshacer.`),
          el('div.acciones', null, conFoco(boton('secundario.chico', 'Conservar', () => { L.descartar = false; refrescar(); })), boton('texto.chico', 'Sí, descartar', () => { L.descartar = false; acciones.descartar(x.id); })));
      }
      return el('section.caja-aviso', { 'aria-label': 'Audio interrumpido' }, el('p', null, `Una grabación se cortó el ${F.frase(x.fecha)}. Puedes recuperar lo que alcanzó a guardarse.`),
        el('div.acciones', null, boton('secundario.chico', 'Recuperar', () => acciones.recuperar(x.id)), boton('texto.chico', 'Descartar', () => { L.descartar = true; refrescar(); })));
    }
    const conFoco = (n) => { n.dataset.foco = ''; return n; };

    // ---------- guías ----------
    const G = {
      guias: () => {
        const entrada = el('input.archivo', { id: 'archivo', type: 'file', multiple: true, accept: '.html,.htm,.docx,.pdf,.md,.txt', onchange: (ev) => { const a = Array.from(ev.target.files); ev.target.value = ''; recibir(a); } });
        const zona = el('section.subir', { 'aria-label': 'Agregar una guía',
          ondragover: (ev) => { ev.preventDefault(); zona.classList.add('encima'); }, ondragleave: () => zona.classList.remove('encima'),
          ondrop: (ev) => { ev.preventDefault(); zona.classList.remove('encima'); recibir(Array.from(ev.dataTransfer.files)); } },
        entrada, el('label.boton.principal.medio', { for: 'archivo' }, 'Agregar guía'), el('p', null, 'O arrastra aquí uno o varios archivos. Sirven HTML, Word, PDF, Markdown y texto.'));
        return { volver: () => ir(null), cuerpo: [
          el('div.grupo', null, el('h2.titulo', null, 'Mis guías'), sub('Elige una para leerla mientras grabas.')), zona,
          L.malo && pastilla('aviso', 'No pude abrir ese archivo. Prueba con HTML, Word, PDF, Markdown o texto.'), L.error && pastilla('aviso', L.error),
          L.guias.length ? el('ul.renglones', { role: 'list' }, L.guias.map((g) => el('li.guia-fila', null, el('div', null, el('h3', null, g.titulo), el('span.detalle', null, [g.rotulo, g.formato].filter(Boolean).join(', ')),
            g.usada && el('span.usada', null, icono('check', 18, 2.2), 'Ya grabaste con esta guía')), boton('secundario.chico', 'Leer', () => leer(g)))))
            : !L.error && sub('Todavía no hay guías. Agrega la primera y quedará guardada aquí.')] };
      },

      revisar: () => {
        const n = L.nueva, fila = (k, v) => renglon(el('span.crece', null, k), el('span.cuenta', null, String(v)));
        const opcion = (id, t, val) => el('label.opcion', { for: id }, el('input', { type: 'radio', id, name: 'modo', checked: n.original === val, onchange: () => { n.original = val; } }), t);
        const repetida = L.guias.find((g) => g.archivo === n.archivo);
        const guardar = (reemplaza) => async () => {
          try { await acciones.guias.agregar(n, L.archivo, reemplaza || null); await abrirGuias(); } catch (e) { L.error = 'No pude guardar la guía. Prueba de nuevo.'; refrescar(); }
        };
        return { cuerpo: [
          el('div.grupo', null, sub('Revisa cómo quedó'), n.rotulo && el('p.rotulo', null, n.rotulo), el('h2.titulo', null, n.titulo), el('p.detalle', null, n.archivo)),
          !n.soloOriginal && el('div.renglones', null, fila(n.hPreg, n.preguntas.length), n.mas.map((s) => fila(s.h, s.items.length)), n.frase && fila('Frase para empezar', 'Sí')),
          n.soloOriginal ? pastilla('proceso', 'Este archivo se mostrará tal cual.') : !n.sinOriginal && el('fieldset', null, el('legend', null, 'Cómo mostrarla'), opcion('m-diario', 'Con el estilo del diario', false), opcion('m-original', 'Tal cual, como el archivo original', true)),
          repetida && pastilla('aviso', 'Ya tienes una guía con este nombre de archivo.'), L.error && pastilla('aviso', L.error),
          el('div.acciones', null, repetida ? [boton('principal.medio', 'Reemplazar', guardar(repetida.id)), boton('secundario.medio', 'Guardar las dos', guardar())] : boton('principal.medio', 'Guardar guía', guardar()), boton('texto.medio', 'Cancelar', () => ir('guias'))),
          sub('El archivo original también queda guardado.')] };
      },

      leer: () => {
        const g = L.abierta;
        return { volver: abrirGuias, cuerpo: [
          el('div.grupo', null, g.rotulo && el('p.rotulo', null, g.rotulo), el('h2.titulo', null, g.titulo), g.meta && sub(g.meta)),
          !g.original && g.intro.length > 0 && el('div.seccion', null, g.intro.map((x) => el('p.intro', null, x.t))),
          el('div.acciones', null, boton('principal.gigante', 'Grabar con esta guía', grabar(g), icono('mic', 26))),
          g.original ? talCual(g) : [g.frase && el('div.grupo', null, sub('Una forma de empezar'), el('p.frase', null, g.frase)), el('section.seccion', null, el('h3', null, g.hPreg), preguntas(g)), mas(g)]],
        fuera: [L.error && pastilla('aviso', L.error), L.quitar ? el('section.caja-aviso', null, el('p', null, '¿Quitar esta guía? Tus grabaciones no se tocan.'), el('div.acciones', null,
          conFoco(boton('secundario.chico', 'Conservar', () => { L.quitar = false; refrescar(); })),
          boton('texto.chico', 'Sí, quitar', async () => { try { await acciones.guias.quitar(g.id); await abrirGuias(); } catch (e) { L.error = 'No pude quitar la guía. Prueba de nuevo.'; refrescar(); } })))
          : el('div', null, boton('texto.chico', 'Quitar de Mis guías', () => { L.quitar = true; refrescar(); }))] };
      },
    };
    const preguntas = (g, grandes) => el('ul.preguntas' + (grandes ? '.grandes' : ''), { role: 'list' }, g.preguntas.map((q) => el('li', null, q.t)));
    const mas = (g) => g.mas.map((s) => el('section.seccion', null, el('div', null, el('h3', null, s.h), s.sub && el('p.detalle', null, s.sub)), el('ul.pistas', { role: 'list' }, s.items.map((x) => el('li', null, x.b && el('strong', null, x.b + ' '), x.t))), s.pie && el('p.detalle', null, s.pie)));

    const leer = (g) => ir('leer', { abierta: g });
    // HTML: sin scripts (sandbox). PDF: lo muestra el visor del navegador, que no funciona dentro de un sandbox.
    function talCual(g) {
      const marco = el('iframe.original', { title: g.titulo, sandbox: g.formato === 'PDF' ? null : '' });
      Promise.resolve(L.url || acciones.guias.original(g.id)).then((u) => { L.url = u; marco.src = u; }, () => marco.replaceWith(pastilla('aviso', 'No pude abrir el archivo original.')));
      return marco;
    }

    async function recibir(archivos) {
      if (!archivos.length) return;
      const buenas = []; let malo = false;
      for (const a of archivos) {
        try { const g = await window.Diario.leerGuia(a); if (g) buenas.push([g, a]); else malo = true; } catch (e) { malo = true; }
      }
      if (buenas.length === 1 && !malo) return ir('revisar', { nueva: buenas[0][0], archivo: buenas[0][1] });
      let error = '';
      for (const [g, a] of buenas) { try { await acciones.guias.agregar(g, a, null); } catch (e) { error = 'Alguna guía no se pudo guardar. Prueba de nuevo.'; } }
      await abrirGuias();
      if (malo || error) { Object.assign(L, { malo, error }); refrescar(); }
    }

    // ---------- grabar con la guía a la vista ----------
    function conGuia(g) {
      const tarde = E.etapa === 'grabando' && E.toma.segundos >= AVISO;
      let franja, act = null, anuncio = 'Esperando señal del micrófono';
      if (E.etapa === 'preparando') franja = [boton('gigante', 'Preparando…'), sub('Esperando señal del micrófono…')];
      else {
        const r = reloj(), l = lineaVoz(); l.cur.hidden = false;
        franja = [boton('principal', 'Detener', () => acciones.detener(), cuadro()), el('div', null, el('div.grabando', null, late(), 'Grabando'), r.nodo), el('div.tira', null, l.nodo, '30 min'), tarde && pastilla('aviso', 'Queda poco. A los 30 minutos la toma se guarda sola.')];
        anuncio = tarde ? 'Queda poco. A los 30 minutos la toma se guarda sola.' : 'Grabando';
        act = () => { const a = entre(E.toma.segundos / LIMITE); r.poner(E.toma.segundos); l.poner(T.resumir(nivelesDe(E.toma)), 0, a); l.cur.style.left = a * 100 + '%'; };
      }
      const extra = el('div.extra', null, mas(g));
      const signo = el('span', { 'aria-hidden': 'true' }), texto = document.createTextNode('');
      const alternar = el('button.ver-mas', { type: 'button', onclick: () => { L.mas = !L.mas; poner(); } }, signo, texto);
      const poner = () => { extra.hidden = !L.mas; signo.textContent = L.mas ? '−' : '+'; texto.data = L.mas ? 'Ver solo las preguntas' : 'Ver más preguntas y pistas'; alternar.setAttribute('aria-expanded', L.mas); };
      poner();
      return { anuncio, actualizar: act, cuerpo: [el('div.franja', null, franja), el('h2.guia-titulo', null, g.titulo), g.original ? talCual(g) : [preguntas(g, true), g.mas.length > 0 && [alternar, extra]]] };
    }

    // ---------- pintar ----------
    const calcularClave = () => JSON.stringify([L.pantalla, L.version, E.etapa, E.etapa === 'grabando' && E.toma.segundos >= AVISO, E.guia && E.guia.id, E.error, E.kira, E.integradas, E.nota, E.ultimaNota, E.interrumpida,
      E.etapa === 'transcribiendo' && E.transcripcion.avance == null]);

    function pintar() {
      const k = calcularClave();
      if (k !== clave) {
        const antesGuia = clave && E.guia && L.pantalla === null && raiz.querySelector('.franja');
        const desplazado = window.scrollY;
        clave = k;
        const enCurso = E.guia && (E.etapa === 'preparando' || E.etapa === 'grabando');
        const x = L.pantalla ? G[L.pantalla]() : enCurso ? conGuia(E.guia) : P[E.etapa]();
        const cuerpo = x.cuerpo || [el('div.grupo', null, el('h2.titulo', null, x.titulo), x.sub), x.control && el('div.control', null, x.control), el('div.renglones', null, x.hoja)];
        const cabeza = el('header.cabeza', null, el('div', null, el('div.marca', null, 'COPPERMIND'), el('h1', null, 'Diario')),
          x.volver ? boton('texto.chico', 'Volver', x.volver) : !x.cuerpo && el('span.hoy', null, F.hoy(new Date())));
        const fuera = (x.fuera || []).filter(Boolean);
        const teniaFoco = !primera && (raiz.contains(document.activeElement) || document.activeElement === document.body);
        raiz.replaceChildren(el('div.pantalla', null, el('main.hoja', null, cabeza, cuerpo), fuera.length > 0 && el('aside.fuera', null, fuera)));
        if (antesGuia && enCurso) window.scrollTo(0, desplazado); // no pierdas la pregunta que estabas leyendo
        if (teniaFoco) { const f = raiz.querySelector('[data-foco]') || raiz.querySelector('main .principal:not(label):not(:disabled)') || raiz.querySelector('main .boton:not(:disabled), main .archivo'); if (f) f.focus({ preventScroll: true }); }
        primera = false;
        actualizar = x.actualizar || null;
        const t = x.anuncio || (typeof x.titulo === 'string' ? x.titulo : (raiz.querySelector('h2') || {}).textContent || '');
        if (zonaAnuncio && zonaAnuncio.textContent !== t) zonaAnuncio.textContent = t;
      }
      if (actualizar) actualizar();
    }

    return {
      // Reemplaza el estado completo. Puedes llamarla varias veces por segundo.
      mostrar(estado) {
        // Una toma nueva o un error siempre cierra las guías; un proceso de fondo no las interrumpe.
        if (estado.etapa === 'preparando' || estado.etapa === 'grabando' || (estado.etapa === 'error' && E.etapa !== 'error')) L.pantalla = null;
        if (!estado.interrumpida) L.descartar = false;
        E = estado;
        pintar();
      },
      abrirGuias,
    };
  }

  window.Diario.crearVista = crearVista;
})();
