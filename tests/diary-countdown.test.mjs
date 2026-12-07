import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

test('el diario actualiza la espera local y abre la nota solo tras confirmación', async () => {
  const source = await readFile(new URL('../apps/diary/diary.js', import.meta.url), 'utf8');
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {replaceChildren() {}});
    return elements.get(id);
  }
  let now = 0, requests = 0, online = true;
  const intervals = new Map();
  const state = {week: {}, partials: [], last: [], capture: {waited: 5, reference: 28.64}};
  await runInNewContext('(async () => {' + source + '\n})()', {
    document: {getElementById: element},
    window: {addEventListener() {}},
    performance: {now: () => now},
    setInterval: (callback, ms) => intervals.set(ms, callback),
    fetch: async () => {
      requests++;
      return {ok: online, json: async () => state};
    },
  });
  const queue = element('queue');
  const link = element('open-note');
  const tick = intervals.get(1000), poll = intervals.get(5000);
  assert.match(queue.textContent, /estimado: 24 s/);
  now += 1000;
  tick();
  assert.match(queue.textContent, /estimado: 23 s/);
  now += 24000;
  tick();
  assert.match(queue.textContent, /más de lo estimado · 30 s/);
  assert.equal(link.hidden, true);
  assert.equal(requests, 1);

  state.capture = {waited: 59, reference: null};
  await poll();
  now += 2000;
  tick();
  assert.match(queue.textContent, /1 min 1 s de espera. Aún sin referencia/);
  online = false;
  await poll();
  tick();
  assert.match(queue.textContent, /Esperando conexión/);
  online = true;
  state.capture = {ready: true, waited: 62, duration: 30, uri: 'obsidian://test'};
  await poll();
  tick();
  assert.match(queue.textContent, /Nota lista en 1 min 2 s/);
  assert.equal(link.hidden, false);
  assert.equal(link.href, state.capture.uri);
});
