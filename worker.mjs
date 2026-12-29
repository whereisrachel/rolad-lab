// Helper PC: lends its cores to the ROLAD lab. Takes pieces of tests (one game each) from the hub on the Oracle server, runs them
// with this copy of the lab, sends results back. When there are no test pieces, it finds library lines and uploads them.
// Only runs the lab's own scripts (allow-list below) on input data; it never runs code sent over the network.
// node worker.mjs [--slots N] [--name NAME] [--nolib]      (settings also read from worker.json)
import fs from 'fs'; import os from 'os'; import path from 'path'; import { spawn, execSync } from 'child_process';
import { codeVer } from './src/remote.mjs';
const a = process.argv.slice(2); const f = (k, d) => { const i = a.indexOf('--' + k); return i >= 0 ? a[i + 1] : d; };
const CFG = fs.existsSync('worker.json') ? JSON.parse(fs.readFileSync('worker.json', 'utf8')) : {};
const HUB = f('hub', '') || CFG.hub || (fs.existsSync('data/hub.json') ? JSON.parse(fs.readFileSync('data/hub.json', 'utf8')).url : null);
if (!HUB) { console.error('No hub address: put {"hub": "http://IP:8080/<token>"} in worker.json'); process.exit(1); }
const SLOTS = +f('slots', CFG.slots || Math.max(1, os.cpus().length - 2)), NAME = f('name', CFG.name || os.hostname()), LIB = !a.includes('--nolib') && CFG.library !== false;
const MAXMIN = +f('maxmin', 0), IDLEEXIT = +f('idleexit', 0), NOPULL = a.includes('--nopull'); /* cloud runners (GitHub): stop claiming after MAXMIN minutes, leave after IDLEEXIT idle minutes, never git pull */
const ALLOW = new Set(['deepw.mjs', 'oppturn.mjs', 'robust.mjs', 'poolscan.mjs', 'secondturn.mjs', 'fullgame.mjs', 'pivots.mjs', 'cardprobe.mjs']); /* poolscan chunks and going-second games too (Nov 23) */ const VER = codeVer(); const START = Date.now();
const log = (s) => console.log(new Date().toLocaleTimeString() + ' ' + s);
log(`ROLAD helper "${NAME}": ${SLOTS} cores, code ${VER}, hub ${HUB.replace(/\/[^/]+$/, '/…')}${LIB ? ', library lines when idle' : ''}`);
const hub = async (p, opt = {}) => { const r = await fetch(HUB + p, { ...opt, signal: AbortSignal.timeout(120000) }); if (!r.ok) throw new Error('hub HTTP ' + r.status); return r.json(); };
const safe = (p) => { const n = path.normalize(p).replace(/\\/g, '/'); if (n.startsWith('..') || path.isAbsolute(n) || !/^(decks|data|lines)\//.test(n)) throw new Error('bad path ' + p); return n; };
const KIDS = new Set(); let track = (p) => { KIDS.add(p); p.on('close', () => KIDS.delete(p)); return p; };
// games run at low priority, so the helper PC stays usable while it helps (Windows: 'Below normal'/'Low'); it only takes CPU nobody else wants
const track0 = track; track = (p) => { try { os.setPriority(p.pid, os.constants.priority.PRIORITY_LOW); } catch {} return track0(p); };
const run = (script, args, ms) => new Promise(ok => { const p = track(spawn(process.execPath, ['--no-warnings', '--max-old-space-size=2500', script, typeof args === 'string' ? args : JSON.stringify(args)], { stdio: ['ignore', 'pipe', 'ignore'] }));
  let o = ''; p.stdout.on('data', b => o += b); const t = setTimeout(() => p.kill(), ms); p.on('close', (code) => { clearTimeout(t); ok({ code, stdout: o }); }); });
let pieces = 0, busy = 0, done = 0, libDone = 0, stop = false;
async function doTask(t) {
  // One bounded research shard. All games and inference run on the existing Arm host.
  if (t.script === 'research-v1' && process.arch === 'arm64' &&
      ['oracle-rolad-lab', 'oracle-rolad-lab-695057'].includes(NAME)) {
    const index = t.args?.index;
    const role = NAME === 'oracle-rolad-lab' ? 'opponent' : 'tactics';
    const dir = path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache'), 'rolad-arm-v1');
    const finish = stdout => hub('/done', {method:'POST',body:JSON.stringify({id:t.id,by:NAME,stdout})});
    if (!Number.isInteger(index) || index < 0 || index >= 2048 ||
        typeof t.id !== 'string' || !/^[a-f0-9]{32}$/.test(t.id) || t.files || t.outputs ||
        Date.now() >= Date.UTC(2027,0,1) || !fs.existsSync(path.join(dir,'ready'))) return finish('scope');
    try {
      const ticket = path.join(dir,'research-v1');
      fs.mkdirSync(ticket,{recursive:true,mode:0o700});
      const bucket = Math.floor(Date.now()/900000);
      const all = fs.readdirSync(ticket);
      if (all.length>=1152 || all.filter(s=>s.startsWith('slot-'+bucket+'-')).length>=2) return finish('limit');
      fs.writeFileSync(path.join(ticket,'probe-'+index),'',{flag:'wx',mode:0o600});
      fs.writeFileSync(path.join(ticket,'slot-'+bucket+'-'+index),'',{flag:'wx',mode:0o600});
    } catch {return finish('duplicate');}
    const output = await new Promise(resolve => {
      const child = track(spawn('timeout',['-k','5s','480s',path.join(dir,'env/bin/python'),'-B',
        path.resolve('arm/research.py'),String(index),role],{cwd:dir,stdio:['ignore','pipe','ignore'],
        env:{PATH:process.env.PATH, HOME:os.homedir(), OPENBLAS_NUM_THREADS:'1',OMP_NUM_THREADS:'1',
          MKL_NUM_THREADS:'1',PYTHONNOUSERSITE:'1',ROLAD_RUN:dir+'/rt/run',RESEARCH_FIXTURE:dir+'/fixed.pt',
          ROLAD_HT_DAY:t.args?.handtrapDay===new Date().toISOString().slice(0,10)?t.args.handtrapDay:'',
          PYTHONPATH:[dir+'/code/verified',dir+'/code/port',dir+'/rt/ygo-agent',dir+'/rt/ygo-agent/ygoenv'].join(':')}}));
      let out='';
      child.stdout.on('data',b=>{out=(out+b).slice(-16000);});
      child.on('error',()=>resolve('launch'));
      child.on('close',code=>{
        const row=out.split('\n').find(s=>s.startsWith('RESEARCH '));
        resolve(code===0 && row && row.length<11500 ? row.slice(9) : 'invalid-'+code);
      });
    });
    return finish(output);
  }

  // Two bounded windows of simulated games with PC-side inference. No listener.
  if (t.script === 'split-games' && process.arch === 'arm64' &&
      ['oracle-rolad-lab', 'oracle-rolad-lab-695057'].includes(NAME)) {
    const index = t.args?.index;
    const dir = path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache'), 'rolad-arm-v1');
    const finish = stdout => hub('/done', { method:'POST', body:JSON.stringify({id:t.id,by:NAME,stdout}) });
    if (!Number.isInteger(index) || index < 0 || index >= 16 ||
        typeof t.id !== 'string' || !/^[a-f0-9]{32}$/.test(t.id) ||
        t.files || t.outputs || Date.now() > Date.UTC(2026,11,28) ||
        !fs.existsSync(path.join(dir,'ready'))) return finish('scope');
    try { fs.writeFileSync(path.join(dir, 'split-' + index), '', {flag:'wx',mode:0o600}); }
    catch { return finish('duplicate'); }
    const child = track(spawn('timeout', ['-k','3s','180s',path.join(dir,'env/bin/python'),'-B',
      path.resolve('arm/split_games.py'),String(index)], {cwd:dir, stdio:['pipe','pipe','ignore'],
      env:{PATH:process.env.PATH, HOME:os.homedir(), OPENBLAS_NUM_THREADS:'1', OMP_NUM_THREADS:'1',
        MKL_NUM_THREADS:'1', PYTHONNOUSERSITE:'1', ROLAD_RUN:dir+'/rt/run',
        PYTHONPATH:[dir+'/code/verified',dir+'/code/port',dir+'/rt/ygo-agent',dir+'/rt/ygo-agent/ygoenv'].join(':')}}));
    child.stdin.on('error', () => {});
    const exit = new Promise(resolve => {child.on('close',resolve);child.on('error',()=>resolve(99));});
    let i = 0, bytes = 0, polls = 0;
    const deadline = Date.now()+175000;
    try {
      const call = async (p, body) => {
        const r = await fetch(HUB+p, {method:body?'POST':'GET',redirect:'error',
          body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(5000)});
        if (!r.ok) throw Error();
        let data = '';
        for await (const b of r.body) {data+=Buffer.from(b).toString(); if(data.length>2048) throw Error();}
        return JSON.parse(data);
      };
      const lines = (await import('node:readline')).createInterface({input:child.stdout});
      for await (const line of lines) {
        if (!line.startsWith('FRAME ')) continue;
        const [,seq,moves,games,us,z] = line.split(' ');
        bytes += z.length;
        if (+seq!==i || i>128 || z.length>95000 || bytes>6200000 || Date.now()>deadline) throw Error();
        await call('/done',{id:t.id+'f'+i,by:NAME,stdout:JSON.stringify([i,+moves,+games,+us,z])});
        if (i===128) {i++;continue;}
        const key=t.id+'a'+i;
        const until=Math.min(deadline,Date.now()+(i===0?45000:10000));
        while (true) {
          if (Date.now()>until || ++polls>3600) throw Error();
          const row=(await call('/results?ids='+key)).results[0];
          if (row) {
            if (row.id!==key || typeof row.stdout!=='string' ||
                !/^[A-Za-z0-9+/]{54}==$/.test(row.stdout)) throw Error();
            child.stdin.write(row.stdout+'\n'); break;
          }
          await new Promise(r=>setTimeout(r, i===0?65:13));
        }
        i++;
      }
      if (await exit !== 0 || i!==129) throw Error();
      return finish('complete');
    } catch {
      child.kill(); return finish('stopped-'+i);
    }
  }

  // Fixed, single-use public-model trials on the two existing Oracle hosts only.
  if (t.script === 'native-games' && process.arch === 'arm64' &&
      ['oracle-rolad-lab', 'oracle-rolad-lab-695057'].includes(NAME)) {
    const n = t.args?.index;
    const windowCount = t.args?.windows;
    const dir = path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache'), 'rolad-arm-v1');
    const finish = obj => hub('/done', { method: 'POST', body: JSON.stringify({
      id:t.id, by:NAME, stdout:JSON.stringify(obj)
    }) });
    if (!Number.isInteger(n) || n < 0 || n >= 12 || ![1,4].includes(windowCount) ||
        t.files || t.outputs || Date.now() > Date.UTC(2026,11,28)) return finish({error:'scope'});
    fs.mkdirSync(dir, {recursive:true,mode:0o700});
    const ticket = path.join(dir, 'attempt-' + n);
    try { fs.writeFileSync(ticket, '', {flag:'wx',mode:0o600}); }
    catch { return finish({error:'duplicate'}); }
    const start = Date.now();
    const cold = !fs.existsSync(path.join(dir,'ready'));
    const result = await new Promise(resolve => {
      const child = track(spawn('timeout', ['-k','8s','1200s','bash','arm/build.sh', String(n), String(windowCount)],
        {stdio:['ignore','pipe','pipe']}));
      let line = '', err = '';
      child.stdout.on('data', b => { line=(line+b).slice(-26000); });
      child.stderr.on('data', b => { err=(err+b).slice(-4000); });
      child.on('error', () => resolve({error:'launch'}));
      child.on('close', code => {
        if (code===0) {
          const row=line.split('\n').find(s=>s.startsWith('NATIVE '));
          if(row) try { return resolve({data:JSON.parse(row.slice(7))}); } catch {}
        }
        const stageFile=path.join(dir,'stage');
        let stage=fs.existsSync(stageFile) ? fs.readFileSync(stageFile,'utf8').trim() : 'initial';
        if(!['dependencies','extract','compiler','python','sources','compile','check','ready'].includes(stage)) stage='unknown';
        const reason = ['not found','No space left','unrecognized','Permission denied','No matching distribution',
          'Failed to connect','undefined symbol','out of memory','checksum','error:','drift','ModuleNotFoundError',
          'SHA256','No such file','Connection timed out','timed out','Killed'].find(s=>err.includes(s));
        resolve({error:'trial failed',code,stage,reason:reason||'unspecified'});
      });
    });
    return finish({...result,cold,start,end:Date.now(),index:n});
  }
  // Finite matched evaluation only. No file inputs, outputs or arbitrary commands.
  if (t.script === 'paired-audit.mjs' && NAME.startsWith('oracle-rolad-lab')) {
    try {
      const args = JSON.stringify(t.args);
      if (!args || args.length > 512 || t.files || t.outputs) throw Error('bad audit input');
      const result = await run('paired-audit.mjs', args, 30000);
      if (result.code !== 0 || result.stdout.length > 32000) throw Error('bad audit output');
      return await hub('/done', {method:'POST', body:JSON.stringify({id:t.id, by:NAME, stdout:result.stdout})});
    } catch {
      return hub('/done', {method:'POST', body:JSON.stringify({id:t.id, reject:true})});
    }
  }
  if (!ALLOW.has(t.script)) return hub('/done', { method: 'POST', body: JSON.stringify({ id: t.id, reject: true }) });
  try { for (const [p, c] of Object.entries(t.files || {})) { const n = safe(p); fs.mkdirSync(path.dirname(n), { recursive: true }); fs.writeFileSync(n, c); }
    for (const o of t.outputs || []) { const n = safe(o); fs.mkdirSync(path.dirname(n), { recursive: true }); }
    const r = await run(t.script, t.args, Math.max(30, 1.5 * (+t.est || 0) + 10) * 60000); const outputs = {};
    for (const o of t.outputs || []) { const n = safe(o); if (fs.existsSync(n)) { outputs[o] = fs.readFileSync(n, 'utf8'); fs.unlinkSync(n); } }
    await hub('/done', { method: 'POST', body: JSON.stringify({ id: t.id, stdout: r.stdout.slice(-200000), outputs, by: NAME }) }); done++;
  } catch (e) { try { await hub('/done', { method: 'POST', body: JSON.stringify({ id: t.id, reject: true }) }); } catch {} log('piece failed: ' + e.message); } }
// idle work (no test pieces waiting):
//  3 of 4: play the opponent's turn into a stored library board (random board, deck and hand) and upload the result: the training
//          data the lab learns its own scoring from (what end boards actually survive);
//  1 of 4: one hand-trap-aware library line (robust.mjs) on a common start, one core.
let idleN = 0, evDone = 0; const tagOf = (slotI) => 'helper-' + NAME.replace(/[^\w-]/g, '').slice(0, 20) + '-s' + slotI;
async function doRobustLine(slotI) { const tag = tagOf(slotI); const before = new Set(fs.existsSync('data/lib-L2-vand3') ? fs.readdirSync('data/lib-L2-vand3') : []);
  await new Promise(ok => { const p = track(spawn(process.execPath, ['--no-warnings', 'libbuild.mjs', '--deck', 'decks/L2-vand3.ydk', '--min', process.env.HELPER_MIN || '2', '--par', '1', '--hands', '1', '--tag', tag, '--robust-only'], { stdio: 'ignore', env: { ...process.env, ROBUST_PAR: '1' } })); p.on('close', ok); });
  for (const fn of fs.readdirSync('data/lib-L2-vand3').filter(x => x.endsWith('.json') && !before.has(x) && x.startsWith(tag))) {
    try { const x = JSON.parse(fs.readFileSync(`data/lib-L2-vand3/${fn}`, 'utf8')); await hub('/put-line', { method: 'POST', body: JSON.stringify(x) }); libDone++; } catch (e) { log('upload failed: ' + e.message); } } }
async function doSurvival(slotI) { const dir = 'data/lib-L2-vand3'; if (!fs.existsSync(dir)) return new Promise(r => setTimeout(r, 30000));
  const files = fs.readdirSync(dir).filter(x => x.endsWith('.json') && !x.startsWith('seq-')); if (!files.length) return new Promise(r => setTimeout(r, 30000));
  // most idle turns go to the lines that matter (hand-designed and evolved ones), the rest to the wider library for the learning data
  const top = files.filter(x => /^(designed|evo)-/.test(x)); const pickFrom = top.length && Math.random() < 0.6 ? top : files; const fn = pickFrom[Math.floor(Math.random() * pickFrom.length)]; let x; try { x = JSON.parse(fs.readFileSync(`${dir}/${fn}`, 'utf8')); } catch { return; }
  if (!x.raw || !x.order || !x.extra) return; const OPPS = ['o_ss_panama', 'o_elfnote', 'o_despia', 'o_angelechy'].filter(o => fs.existsSync(`decks/${o}.ydk`)); const opp = OPPS.length ? OPPS[Math.floor(Math.random() * OPPS.length)] : 'o_ss', seed = 1 + Math.floor(Math.random() * 1e6);
  const r = await run('oppturn.mjs', { line: `${dir}/${fn}`, opp: `decks/${opp}.ydk`, minutes: 0.5, hands: 1, oppSeed: seed, choke: false }, 20 * 60000);
  const m = /OPPTURN (.*)/.exec(r.stdout); if (!m) return; const z = JSON.parse(m[1]); if (!z.t1) return;
  try { await hub('/put-eval', { method: 'POST', body: JSON.stringify({ id: `${NAME.replace(/[^\w-]/g, '')}-${Date.now().toString(36)}-${slotI}`, list: 'L2-vand3', line: fn.replace('.json', ''), opp, seed, ver: VER, t1: z.t1, margin: z.margin, ourBoardLeft: z.ourBoardLeft, theirBoard: z.theirBoard, otk: z.otk, ourAfterT1: z.ourAfterT1, by: NAME }) }); evDone++; } catch (e) { log('upload failed: ' + e.message); } }
// idle work is kept short (one opponent turn, about 1-2 min) so test pieces from the PC get a free core quickly; the slow hand-trap lines are left to the Oracle servers
async function doLibrary(slotI) { idleN++; await doSurvival(slotI); }
let lastTask = 0, idleBusy = 0;
// --busyfile: tells a builder running beside this helper (Oracle servers) when test pieces are running, so it frees the cores
const BUSYF = f('busyfile', ''); if (BUSYF) setInterval(() => { try { fs.writeFileSync(BUSYF, JSON.stringify({ at: Date.now(), busy: pieces, last: lastTask })); } catch {} }, 2000);
// per-helper core caps the lab can change without touching the helper PC (helper/caps.json on main, read every 5 min; {"name": cores})
let CAP = SLOTS; async function readCap() { try { const r = await fetch('https://raw.githubusercontent.com/whereisrachel/rolad-lab/main/helper/caps.json', { signal: AbortSignal.timeout(20000) }); if (r.ok) { const j = await r.json(); const has = Object.prototype.hasOwnProperty.call(j, NAME); const c = +j[NAME]; const n = has && c >= 0 ? Math.min(SLOTS, c) : SLOTS; /* 0 = this helper takes no work */ if (n !== CAP) log(`cores in use: ${n} of ${SLOTS}`); CAP = n; } } catch {} }
await readCap(); setInterval(readCap, 5 * 60000);
async function slot(i) {
  while (!stop) {
    if (i >= CAP) { if (MAXMIN && Date.now() - START > MAXMIN * 60000) break; await new Promise(r => setTimeout(r, 15000)); continue; }
    if (MAXMIN && Date.now() - START > MAXMIN * 60000) break; if (IDLEEXIT && Date.now() - Math.max(lastTask, START) > IDLEEXIT * 60000 && !busy) break;
    let t = null; try { const r = await hub(`/claim?worker=${encodeURIComponent(NAME + (NAME.startsWith("oracle-rolad-lab") ? "-p5" : ""))}&n=1&slots=${CAP}&busy=${busy}&ver=${VER}${MAXMIN ? `&left=${Math.max(1, Math.floor(MAXMIN + 8 - (Date.now() - START) / 60000))}` : ''}`); t = (r.tasks || [])[0]; } catch { await new Promise(r => setTimeout(r, 30000)); continue; }
    // while the PC is sending test pieces (one came in the last 10 min), at most a quarter of the cores do idle work, so pieces are taken at once
    if (t) lastTask = Date.now(); const pcActive = Date.now() - lastTask < 10 * 60000;
    if (!t && pcActive && idleBusy >= Math.max(1, Math.floor(SLOTS / 4))) { await new Promise(r => setTimeout(r, 3000)); continue; }
    busy++; try { if (t) { pieces++; try { await doTask(t); } finally { pieces--; } } else if (LIB) { idleBusy++; try { await doLibrary(i); } finally { idleBusy--; } } else await new Promise(r => setTimeout(r, 15000)); } finally { busy--; }
  } }
// keep a copy of the shared library (the helper steers toward hands the library has seen least, and re-solves common starts)
let since = ''; async function pullLibrary() { try { const arr = await hub('/all?since=' + encodeURIComponent(since)); for (const x of arr) { if (!x.list || !x.id) continue; const d = `data/lib-${x.list}`; fs.mkdirSync(d, { recursive: true }); fs.writeFileSync(`${d}/${x.id}.json`, JSON.stringify(x)); if ((x.when || '') > since) since = x.when; } log(`library copy: ${arr.length} new lines`); } catch (e) { log('library pull failed: ' + e.message); } }
if (LIB) { await pullLibrary(); setInterval(pullLibrary, 30 * 60000); }
setInterval(() => log(`${done} test pieces done, ${evDone} opponent turns played for the learning data, ${libDone} library lines uploaded, ${busy}/${SLOTS} cores busy`), 10 * 60000);
// new code: check GitHub every 30 min; if there is an update, finish the current work and restart (the .bat starts it again)
if (!NOPULL) setInterval(() => { try { const before = execSync('git rev-parse HEAD').toString().trim(); execSync('git fetch -q origin', { stdio: 'ignore' }); execSync('git reset -q --hard origin/vm', { stdio: 'ignore' }); /* a helper keeps no work of its own in tracked files: take the lab's version exactly (Nov 23: files the lab sends with test pieces blocked git pull) */ const after = execSync('git rev-parse HEAD').toString().trim();
  if (before !== after) { log('lab update downloaded: restarting now (unfinished pieces go back to the queue)'); stop = true; for (const p of KIDS) { try { p.kill(); } catch {} } if (process.platform === 'win32') for (const p of KIDS) { try { execSync(`taskkill /pid ${p.pid} /T /F`, { stdio: 'ignore' }); } catch {} } setTimeout(() => process.exit(3), 3000); } } catch {} }, 30 * 60000);
await Promise.all(Array.from({ length: SLOTS }, (_, i) => slot(i)));
log(`helper leaving: ${done} test pieces done in ${((Date.now() - START) / 60000).toFixed(0)} min`); process.exit(0);
