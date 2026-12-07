(function () {
'use strict';
// Lee una guía (HTML, Word, Markdown o texto) y separa título, preguntas, pistas y frase inicial.
// Solo toma el texto: nunca inserta el HTML del archivo en la página.
const limpio = (s) => (s || '').replace(/\s+/g, ' ').trim();
const abreCita = (t) => /^[«“"]/.test(t) && t.length > 20;

function bloquesHTML(txt) {
  const doc = new DOMParser().parseFromString(txt, 'text/html');
  doc.querySelectorAll('script,style,nav,footer,template,noscript').forEach((n) => n.remove());
  const out = [];
  doc.body.querySelectorAll('h1,h2,h3,h4,p,li').forEach((n) => {
    if (n.tagName === 'P' && n.closest('li')) return;
    const t = limpio(n.textContent);
    if (!t) return;
    if (n.tagName === 'H1') return out.push({ k: 'h1', t });
    if (/^H[2-4]$/.test(n.tagName)) return out.push({ k: 'h', t });
    const caja = n.closest('section,article');
    const s = n.firstElementChild;
    const b = s && /^(STRONG|B)$/.test(s.tagName) && n.textContent.trim().startsWith(s.textContent.trim()) ? limpio(s.textContent) : '';
    out.push({ k: n.tagName === 'LI' ? 'li' : 'p', b, t: b && b !== t ? limpio(t.slice(b.length)) : t, suelto: !!caja && !caja.querySelector('h1,h2,h3,h4') });
  });
  if (!out.some((b) => b.k === 'h1') && limpio(doc.title)) out.unshift({ k: 'h1', t: limpio(doc.title) });
  return out;
}

function bloquesTexto(txt) {
  const out = [];
  const sinMarcas = (s) => limpio(s.replace(/\*\*|__|`/g, ''));
  let parrafo = [];
  const cierra = () => { if (parrafo.length) out.push({ k: 'p', b: '', t: sinMarcas(parrafo.join(' ')) }); parrafo = []; };
  for (const l of txt.replace(/^﻿/, '').replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, '').split(/\r?\n/)) {
    let m;
    if (!l.trim()) { cierra(); continue; }
    if ((m = l.match(/^(#{1,6})\s+(.+)/))) { cierra(); out.push({ k: m[1].length === 1 ? 'h1' : 'h', t: sinMarcas(m[2]) }); continue; }
    if ((m = l.match(/^\s*(?:[-*+•]|\d+[.)])\s+(.+)/))) {
      cierra();
      const n = m[1].match(/^\*\*(.+?)\*\*\s*(.+)/);
      out.push({ k: 'li', b: n ? sinMarcas(n[1]) : '', t: sinMarcas(n ? n[2] : m[1]) });
      continue;
    }
    if (/\?\s*$/.test(l)) { cierra(); out.push({ k: 'p', b: '', t: sinMarcas(l) }); continue; }
    parrafo.push(l);
  }
  cierra();
  return out;
}

function armarGuia(bloques, archivo, formato) {
  const g = { archivo, formato, original: false, rotulo: '', titulo: '', meta: '', intro: [], frase: '', hPreg: 'Preguntas', preguntas: [], mas: [] };
  const antes = [], cuerpo = [], sueltos = [], secs = [];
  let cur = null;
  for (const b of bloques) {
    if (b.k === 'h1' && !g.titulo) { g.titulo = b.t; antes.push(...cuerpo.splice(0)); continue; }
    if (b.k === 'h' || b.k === 'h1') { cur = { h: b.t, sub: '', items: [], pie: '' }; secs.push(cur); continue; }
    if (b.suelto) sueltos.push(b); else (cur ? cur.items : cuerpo).push(b);
  }
  if (antes.length && antes[0].t.length < 50) g.rotulo = antes[0].t.replace(/^coppermind\s*[\/·|:-]\s*/i, '');
  const citas = [...sueltos, ...cuerpo, ...secs.flatMap((s) => s.items)].filter((b) => b.k === 'p' && abreCita(b.t));
  if (citas.length) g.frase = citas[0].t;
  const noCita = (b) => b.t !== g.frase;
  for (const s of secs) {
    s.items = s.items.filter(noCita);
    if (s.items.some((b) => b.k === 'li')) {
      if (s.items[0].k === 'p' && s.items[0].t.length < 60) s.sub = s.items.shift().t;
      s.pie = s.items.filter((b) => b.k === 'p').map((b) => b.t).join(' ');
      s.items = s.items.filter((b) => b.k === 'li');
    } else if (s.items.some((b) => b.b)) {
      s.pie = s.items.filter((b) => !b.b).map((b) => b.t).join(' ');
      s.items = s.items.filter((b) => b.b);
    }
  }
  const llenas = secs.filter((s) => s.items.length);
  const esPreg = (b) => b.t.includes('?');
  let intro = cuerpo.filter(noCita);
  let p = llenas.find((s) => s.items.filter(esPreg).length * 2 > s.items.length);
  if (!p && intro.some(esPreg)) { p = { h: 'Preguntas', items: intro.filter(esPreg) }; intro = intro.filter((b) => !esPreg(b)); }
  if (!p) p = llenas[0];
  if (!p && intro.length) { p = { h: 'Para hablar', items: intro }; intro = []; }
  if (p) { g.hPreg = p.h; g.preguntas = p.items.map((b) => ({ t: (b.b ? b.b + ' ' : '') + b.t })); }
  if (intro.length > 1 && intro[0].t.length < 110) g.meta = intro.shift().t;
  g.intro = intro.map((b) => ({ t: (b.b ? b.b + ' ' : '') + b.t }));
  g.mas = llenas.filter((s) => s !== p).map((s) => ({ h: s.h, sub: s.sub, pie: s.pie, items: s.items.map((b) => ({ b: b.b || '', t: b.t })) }));
  if (!g.titulo) g.titulo = archivo.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
  return g;
}

// ---------- Word: un .docx es un zip con XML. Se abre con lo que ya trae el navegador ----------
async function xmlDeDocx(buf) {
  const v = new DataView(buf);
  let fin = buf.byteLength - 22;
  while (fin >= 0 && v.getUint32(fin, true) !== 0x06054b50) fin--;
  if (fin < 0) throw new Error('No es un archivo de Word');
  let p = v.getUint32(fin + 16, true);
  for (let i = v.getUint16(fin + 10, true); i > 0; i--) {
    const largoNombre = v.getUint16(p + 28, true);
    const nombre = new TextDecoder().decode(new Uint8Array(buf, p + 46, largoNombre));
    if (nombre === 'word/document.xml') {
      const metodo = v.getUint16(p + 10, true), largo = v.getUint32(p + 20, true), local = v.getUint32(p + 42, true);
      const ini = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
      const datos = new Blob([new Uint8Array(buf, ini, largo)]);
      if (metodo === 0) return datos.text();
      return new Response(datos.stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();
    }
    p += 46 + largoNombre + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
  }
  throw new Error('El archivo de Word no tiene texto');
}

async function bloquesDocx(buf) {
  const W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main';
  const doc = new DOMParser().parseFromString(await xmlDeDocx(buf), 'application/xml');
  const hijos = (n, t) => Array.from(n.getElementsByTagNameNS(W, t));
  const out = [];
  for (const p of hijos(doc, 'p')) {
    const t = limpio(hijos(p, 't').map((x) => x.textContent).join(''));
    if (!t) continue;
    const estilo = hijos(p, 'pStyle')[0];
    const e = estilo ? estilo.getAttributeNS(W, 'val') : '';
    if (/^(Title|Ttulo|Puesto|Heading1|Ttulo1)$/i.test(e)) { out.push({ k: out.some((b) => b.k === 'h1') ? 'h' : 'h1', t }); continue; }
    if (/^(Heading|Ttulo)[2-6]$/i.test(e)) { out.push({ k: 'h', t }); continue; }
    let b = '';
    for (const r of hijos(p, 'r')) {
      const n = hijos(r, 'b')[0];
      if (!n || /^(0|false)$/.test(n.getAttributeNS(W, 'val') || '')) break;
      b += hijos(r, 't').map((x) => x.textContent).join('');
    }
    b = limpio(b);
    if (b === t) b = '';
    out.push({ k: hijos(p, 'numPr').length || /^(List|Prrafodelista)/i.test(e) ? 'li' : 'p', b, t: b ? limpio(t.slice(b.length)) : t });
  }
  return out;
}

const FORMATOS = { html: 'HTML', htm: 'HTML', md: 'Markdown', markdown: 'Markdown', txt: 'Texto', docx: 'Word', pdf: 'PDF' };

// Recibe un File. Devuelve la guía, o null si el formato no sirve.
// original: se muestra tal cual. soloOriginal: no hay otra forma de mostrarla.
async function leerGuia(archivo) {
  const formato = FORMATOS[archivo.name.split('.').pop().toLowerCase()];
  if (!formato) return null;
  let bloques = [];
  if (formato === 'HTML') bloques = bloquesHTML(await archivo.text());
  else if (formato === 'Word') bloques = await bloquesDocx(await archivo.arrayBuffer());
  else if (formato !== 'PDF') bloques = bloquesTexto(await archivo.text());
  const g = armarGuia(bloques, archivo.name, formato);
  const conOriginal = formato === 'HTML' || formato === 'PDF'; // el navegador no puede mostrar los demás tal cual
  if (!conOriginal && !g.preguntas.length) return null;
  g.soloOriginal = !g.preguntas.length;
  g.original = g.soloOriginal;
  g.sinOriginal = !conOriginal;
  return g;
}

window.Diario = Object.assign(window.Diario || {}, { leerGuia });
})();
