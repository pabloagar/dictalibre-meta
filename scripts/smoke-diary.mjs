// Windows integration test. Uses only a synthetic Chrome microphone and a temporary vault.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, mkdir, readFile, readdir, utimes, writeFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import WebSocket from 'ws';

const root = fileURLToPath(new URL('../', import.meta.url));
const temp = await mkdtemp(path.join(os.tmpdir(), 'dicta-diary-smoke-'));
const vault = path.join(temp,'vault');
await mkdir(vault);
await writeFile(path.join(vault,'AGENTS.md'),'Bóveda sintética. Al organizar las notas de Diario, crea Semanas/prueba.md con una síntesis fiel y menciona el aprendizaje concreto. Informa el resultado.');
const config = path.join(temp,'config.json');
await writeFile(config, JSON.stringify({vault, inbox:temp}));
const port = Number(process.env.DIARY_TEST_PORT || 18791);
const origin = 'http://127.0.0.1:' + port;
const python = path.join(root,'.venv/Scripts/python.exe');
const server = spawn(python,['backend/diary-server.py'],{cwd:root, windowsHide:true,
  env:{...process.env,DICTA_DIARY_CONFIG:config,DICTA_DIARY_PORT:String(port)}});
let chrome, socket;
async function until(fn, seconds=30) {
  const end = Date.now()+seconds*1000;
  let last;
  do {
    try { const value = await fn(); if (value) return value; } catch (error) { last=error; }
    await delay(250);
  } while (Date.now()<end);
  throw Error('Timeout: ' + (last?.message || 'condition'));
}
try {
  await until(async () => (await (await fetch(origin+'/state')).json()).service);
  assert.equal((await fetch(origin+'/retry',{method:'POST'})).status,403);
  const chromePath = [process.env.CHROME_PATH, 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(f => f && existsSync(f));
  const profile = path.join(temp,'chrome');
  chrome = spawn(chromePath, ['--headless=new','--disable-gpu','--no-first-run','--disable-background-networking',
    '--remote-debugging-port=0','--user-data-dir='+profile,'--use-fake-device-for-media-stream',
    '--use-fake-ui-for-media-stream','--autoplay-policy=no-user-gesture-required',origin], {windowsHide:true,stdio:'ignore'});
  const debugPort = await until(async () => (await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);
  const page = await until(async () => (await (await fetch('http://127.0.0.1:'+debugPort+'/json/list')).json()).find(p=>p.type==='page' && p.url.startsWith(origin)));
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok,fail)=>{socket.once('open',ok);socket.once('error',fail);});
  let seq=0;
  async function evaluate(expression) {
    const id=++seq;
    const reply = new Promise((ok,fail)=>{
      const handler = raw => {
        const m=JSON.parse(raw);
        if (m.id!==id) return;
        socket.off('message',handler);
        m.result?.exceptionDetails ? fail(Error(m.result.exceptionDetails.text)) : ok(m.result?.result?.value);
      };
      socket.on('message',handler);
    });
    socket.send(JSON.stringify({id,method:'Runtime.evaluate',params:{expression,returnByValue:true,userGesture:true}}));
    return reply;
  }
  await until(()=>evaluate('!document.querySelector("#record").disabled'));
  const weekStarted = Date.now();
  await evaluate('document.querySelector("#week").click()');
  await until(()=>evaluate('document.querySelector("#week-status").textContent.includes("No hay reflexiones")'));
  const emptyWeekMs = Date.now() - weekStarted;
  if (process.argv.includes('--live-kira')) {
    await writeFile(path.join(vault,'Diario','sintetica.md'),'## Transcripción\n\n> Aprendí a verificar una copia de archivo comparando su SHA-256.\n');
    await evaluate('document.querySelector("#week").click()');
    const result = await until(async () => {
      const {week} = await (await fetch(origin+'/state')).json();
      return ['done','error'].includes(week.phase) && week.message !== 'No hay reflexiones listas en Diario.' && week;
    },360);
    assert.equal(result.phase,'done',result.message);
    assert.match(await readFile(path.join(vault,'Semanas','prueba.md'),'utf8'),/SHA.?256/i);
    await until(()=>evaluate('!document.querySelector("#week").disabled'));
    await evaluate('document.querySelector("#week").click()');
    await until(()=>evaluate('document.querySelector("#week-status").textContent.includes("ya están integradas")'));
    console.log(JSON.stringify({liveKira:true, seconds:result.seconds,synthetic:true}));
  }
  await evaluate('document.querySelector("#record").click()');
  await until(()=>evaluate('document.querySelector("#message").textContent.includes("Grabando")'));
  await delay(3500);
  await evaluate('document.querySelector("#record").click()');
  await until(()=>evaluate('document.querySelector("#message").textContent.includes("guardado")'));
  const dir=path.join(vault,'Diario');
  const orig=(await readdir(dir)).find(x=>x.endsWith('.wav'));
  const wav=await readFile(path.join(dir,orig));
  assert.equal(wav.readUInt32LE(40),wav.length-44);
  const seconds=wav.readUInt32LE(40)/wav.readUInt32LE(28);
  assert.ok(seconds>=2 && seconds<9);
  const note=await until(async()=> (await readdir(dir)).find(x=>x===orig.replace(/\.wav$/,'.md')),300);
  assert.ok((await readFile(path.join(dir,note),'utf8')).includes('![[Diario/'+orig+']]'));
  await until(()=>evaluate('!document.querySelector("#open-note").hidden && document.querySelector("#queue").textContent.includes("Nota lista en")'));
  const href = await evaluate('document.querySelector("#open-note").href');
  assert.equal(new URL(href).searchParams.get('path'), path.join(dir,note));
  const send = (url,body) => fetch(origin+url,{method:'POST',headers:{Origin:origin},body});
  const {id} = await (await send('/start/16000')).json();
  const block = Buffer.alloc(32000);
  assert.ok((await send('/chunk/'+id+'/0',block)).ok);
  assert.ok((await send('/chunk/'+id+'/0',block)).ok);
  assert.equal((await send('/finish/'+id+'/64000')).status,400);
  const expired = new Date(Date.now()-20000);
  await utimes(path.join(dir,'.trabajo',id+'.pcm'),expired,expired);
  const {saved} = await (await send('/recover/'+id+'/0')).json();
  assert.ok(saved.endsWith('_recuperado.wav'));
  assert.deepEqual((await readFile(path.join(dir,saved))).subarray(44),block);
  await until(async()=> (await readdir(dir)).includes(saved.replace(/\.wav$/,'.md')),300);
  console.log(JSON.stringify({synthetic:true,seconds,emptyWeekMs,originals:2,recoveredPcmMatches:true}));
} finally {
  socket?.close();
  chrome?.kill();
  server.kill();
}
