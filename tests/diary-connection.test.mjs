import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

// conexion.js arma el estado de la pantalla a partir de /state y de lo que pasa en esta ventana.
const source = await readFile(new URL('../apps/diary/conexion.js', import.meta.url), 'utf8');
const window = {Diario: {}};
runInNewContext(source, {window, document: {getElementById: () => null}});
const {nivelDe} = window.Diario.conexion;
// El resultado viene de otro contexto de vm: se copia para comparar por valor.
const armarEstado = (...a) => JSON.parse(JSON.stringify(window.Diario.conexion.armarEstado(...a)));

const local = (x = {}) => ({toma: null, ultima: null, error: null, sinConexion: false, vioKira: false, kiraAntes: false,
  ronda: 0, demoradas: {}, recibido: 0, recuperando: null, ...x});
const servidor = (x = {}) => ({interrumpidas: [], ultima: {fecha: '2026-12-07_03-17-35', enlace: 'obsidian://open?path=x'},
  capture: null, error: '', week: {phase: 'idle', ronda: 0}, ...x});
const ID = '2026-12-07_03-17-35_c8a1010f1881484c9748f0e284fbfbdb_48000';

test('la toma propia gana a todo y el reloj es el audio grabado', () => {
  const toma = {fase: 'grabando', id: ID, segundos: 856.92, niveles: [0.2], guia: {id: 'g1', titulo: 'Guía'}};
  const e = armarEstado(servidor({week: {phase: 'organizing', kira: {fase: 'escribiendo', lectura: 1, total: 2}}}), local({toma}), 0);
  assert.equal(e.etapa, 'grabando');
  assert.equal(e.toma.segundos, 856.92);
  assert.equal(e.guia.id, 'g1');
  assert.equal(armarEstado(null, local({toma}), 0).etapa, 'grabando');
});

test('sin servidor se espera la conexión; el micrófono bloqueado conserva la guía', () => {
  assert.deepEqual(armarEstado(null, local(), 0).error, {tipo: 'conexion'});
  const e = armarEstado(servidor(), local({error: {tipo: 'microfono', guia: {id: 'g1'}}}), 0);
  assert.equal(e.error.tipo, 'microfono');
  assert.equal(e.guia.id, 'g1');
});

test('la espera cuenta hacia atrás y, una vez demorada, no vuelve a contar', () => {
  const L = local({ultima: {id: ID, niveles: [0.5], guia: null}, recibido: 1000});
  const srv = servidor({capture: {id: ID, ready: false, duration: 856.92, waited: 10, reference: 250}});
  let e = armarEstado(srv, L, 1000);
  assert.equal(e.etapa, 'transcribiendo');
  assert.equal(Math.round(e.transcripcion.faltan), 240);
  assert.deepEqual(e.toma.niveles, [0.5]);
  e = armarEstado(srv, L, 1000 + 241000);
  assert.equal(e.transcripcion.demorada, true);
  srv.capture.reference = 900; // otra referencia no vuelve atrás
  assert.equal(armarEstado(srv, L, 1000).transcripcion.demorada, true);
  srv.capture.reference = null;
  delete L.demoradas[ID];
  e = armarEstado(srv, L, 1000);
  assert.equal(e.transcripcion.faltan, null);
  assert.equal(e.transcripcion.espera, 10);
});

test('al recargar en plena transcripción se retoma, y un fallo pide reintentar', () => {
  const srv = servidor({capture: {id: ID, ready: false, duration: 30, waited: 5, reference: null}});
  assert.equal(armarEstado(srv, local(), 0).etapa, 'transcribiendo');
  srv.error = 'Quedó audio pendiente.';
  const e = armarEstado(srv, local(), 0);
  assert.equal(e.error.tipo, 'transcripcion');
  assert.equal(e.toma.segundos, 30);
});

test('la nota lista se mantiene aunque Kira parta sola después', () => {
  const L = local({ultima: {id: ID, niveles: [], guia: {id: 'g1', titulo: 'Guía'}}});
  const srv = servidor({capture: {id: ID, ready: true, duration: 856.92, uri: 'obsidian://open?path=n'},
    week: {phase: 'organizing', kira: {fase: 'escribiendo', lectura: 1, total: 1}, ronda: 3}});
  const e = armarEstado(srv, L, 0);
  assert.equal(e.etapa, 'nota');
  assert.equal(e.nota.enlace, 'obsidian://open?path=n');
  assert.equal(e.guia.titulo, 'Guía');
  // Si Kira ya trabajaba cuando grabaste, su avance vuelve con la nota lista.
  assert.equal(armarEstado(srv, {...L, kiraAntes: true}, 0).etapa, 'kira');
});

test('Kira trabajando, terminada y con error', () => {
  const kira = {fase: 'revisando', lectura: 2, total: 3};
  let srv = servidor({week: {phase: 'organizing', kira, ronda: 4}});
  assert.deepEqual(armarEstado(srv, local(), 0).kira, kira);
  srv = servidor({week: {phase: 'importing', drive: true, ronda: 4}});
  assert.deepEqual(armarEstado(srv, local(), 0).kira, {fase: 'drive'});
  // Una transcripción local del PC no es Kira.
  srv = servidor({week: {phase: 'importing', drive: false, ronda: 4}});
  assert.equal(armarEstado(srv, local(), 0).etapa, 'reposo');
  const integradas = [{titulo: 'Antes de la informática', observaciones: false}];
  srv = servidor({week: {phase: 'done', ronda: 4, integradas, enlace: 'obsidian://open?path=s'}});
  assert.equal(armarEstado(srv, local(), 0).etapa, 'reposo', 'al abrir la página no se repite un resultado viejo');
  const e = armarEstado(srv, local({vioKira: true}), 0);
  assert.equal(e.etapa, 'listo');
  assert.deepEqual(e.integradas, integradas);
  srv.week.detalle = 'Inicia sesión en Codex con tu cuenta de ChatGPT y pulsa Revisar ahora.';
  assert.equal(armarEstado(srv, local({vioKira: true}), 0).error.tipo, 'kira');
});

test('«Revisar ahora» no muestra el resultado de la ronda anterior', () => {
  const srv = servidor({week: {phase: 'done', ronda: 4, integradas: []}});
  const L = local({vioKira: true, ronda: 5});
  assert.equal(armarEstado(srv, L, 0).etapa, 'kira');
  srv.week = {phase: 'done', ronda: 5, integradas: []};
  assert.equal(armarEstado(srv, L, 0).etapa, 'listo');
});

test('el audio interrumpido solo aparece fuera de la toma que lo produce', () => {
  const corte = {id: ID, fecha: '2026-12-07_01-02-03', segundos: 365};
  const srv = servidor({interrumpidas: [corte]});
  assert.deepEqual(armarEstado(srv, local(), 0).interrumpida, corte);
  assert.equal(armarEstado(srv, local({toma: {fase: 'grabando', id: ID, segundos: 1}}), 0).interrumpida, null);
  assert.equal(armarEstado(srv, local({recuperando: {segundos: 365}}), 0).etapa, 'guardando');
});

test('el nivel del trazo sigue la fórmula de medidor.js', () => {
  assert.equal(nivelDe(new Int16Array(10)), 0);
  assert.equal(nivelDe(new Int16Array(10).fill(32767)), 1);
  assert.ok(Math.abs(nivelDe(new Int16Array(100).fill(1638)) - 0.35) < 0.001);
});
