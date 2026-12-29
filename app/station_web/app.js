'use strict';
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const SONGS = { 'be-kind-rewind': 'Be Kind, Rewind', 'midnight-rental': 'Midnight Rental', 'saturday-static': 'Saturday Static', 'slow-tracking': 'Slow Tracking' };
const MAX = 102.4;
const ME = Math.random().toString(36).slice(2);          // so the station can tell two open windows apart
const keep = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* not saved */ } } };

async function api(path, body, raw) {
  const r = await fetch(path, body === undefined && !raw ? {} : { method: 'POST', headers: { 'X-Tape-Station': '1' }, body: raw || JSON.stringify(body) });
  const j = await r.json().catch(() => ({ error: 'The station gave an answer I could not read.' }));
  if (!r.ok || j.error && !('state' in j)) throw new Error(j.error || 'That did not work.');
  return j;
}

/* ---------------------------------------------------------------- sounds */
const fx = {};
for (const n of ['insert', 'eject', 'blip', 'tab', 'plug', 'done', 'oops']) fx[n] = new Audio(`/sfx/${n}.mp3`);
const beep = (n, v = .7) => { const a = fx[n].cloneNode(); a.volume = v; a.play().catch(() => {}); };
const juke = { a: $('jukeAudio'), on: keep.get('jukeOn', true), i: keep.get('jukeSong', 0) % 4, vol: keep.get('jukeVol', 35) };
juke.sync = () => {
  const key = Object.keys(SONGS)[juke.i];
  if (!juke.a.src.endsWith(key + '.mp3')) juke.a.src = `/music/${key}.mp3`;
  juke.a.volume = juke.vol / 100;
  $('jukeName').textContent = SONGS[key]; $('jukeBtn').textContent = juke.on ? '♪ On' : '♪ Off';
  $('jukeBtn').setAttribute('aria-pressed', juke.on); $('jukeVol').value = juke.vol;
  if (juke.on && !player.playing && !hearing) juke.a.play().catch(() => {}); else juke.a.pause();
  keep.set('jukeOn', juke.on); keep.set('jukeSong', juke.i); keep.set('jukeVol', juke.vol);
};
$('jukeBtn').onclick = () => { juke.on = !juke.on; juke.sync(); };
$('jukeNext').onclick = () => { juke.i = (juke.i + 1) % 4; juke.on = true; juke.sync(); };
$('jukeVol').oninput = e => { juke.vol = +e.target.value; juke.sync(); };
addEventListener('pointerdown', () => { if (juke.on && juke.a.paused) juke.sync(); }, { capture: true });   // in an ordinary browser, sound needs a first click

/* ---------------------------------------------------------------- the TV */
const cv = $('cv'), g = cv.getContext('2d');
const deckA = $('deckAudio');
const player = { id: null, name: '', info: null, frames: [], playing: false, loaded: false, ended: false, shown: -1, token: 0 };
let station = { phase: 'unplugged', label: '', progress: 0, tape: null }, seq = 0, hearing = false, lost = false, making = null;

async function load(id, name, play = true) {
  const token = ++player.token;
  stop(false);
  Object.assign(player, { id, name, loaded: false, ended: false, shown: -1, frames: [] });
  try {
    const info = await api(`/media/${id}/info`);
    const buf = await (await fetch(`/media/${id}/frames`)).arrayBuffer();
    if (token !== player.token) return;
    const v = new DataView(buf); let o = 0;
    while (o < buf.byteLength) { const n = v.getUint32(o, true); player.frames.push(new Blob([new Uint8Array(buf, o + 4, n)], { type: 'image/jpeg' })); o += 4 + n; }
    player.info = info; player.loaded = true; player.pics = new Map();
    deckA.src = `/media/${id}/audio?${Date.now()}`; deckA.currentTime = 0;
    if (play) start(); else draw(0);
  } catch (e) { if (token === player.token) { player.id = null; pop('No picture on this one', e.message, 'oops'); } }
}
async function pic(i) {
  let p = player.pics.get(i);
  if (!p) { player.pics.set(i, p = createImageBitmap(player.frames[i]).catch(() => null)); if (player.pics.size > 90) player.pics.delete(player.pics.keys().next().value); }
  return p;
}
async function draw(i) {
  const token = player.token; player.shown = i;
  const b = await pic(i);
  if (!b || token !== player.token || !player.loaded) return;
  g.save(); g.imageSmoothingEnabled = true; g.translate(0, 512); g.rotate(-Math.PI / 2); g.drawImage(b, 0, 0, 512, 640); g.restore();   // tapes store the picture on its side
  for (let k = 1; k < 4; k++) if (i + k < player.frames.length) pic(i + k);
}
function start() {
  if (!player.loaded) return;
  if (player.ended) { deckA.currentTime = 0; player.ended = false; }
  player.playing = true; hearing && hush(); juke.sync();
  deckA.play().catch(() => { player.playing = false; player.blocked = true; });
}
function pause() { player.playing = false; deckA.pause(); juke.sync(); }
function stop(sound = true) { player.playing = false; deckA.pause(); player.loaded = false; player.id = null; if (sound) juke.sync(); }
deckA.onended = () => { player.playing = false; player.ended = true; juke.sync(); };
const clock = s => { s = Math.max(0, Math.floor(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };

const noise = g.createImageData(160, 128), small = el('canvas', { width: 160, height: 128 }), sg = small.getContext('2d');
function fuzz(strength = 1) {
  for (let i = 0; i < noise.data.length; i += 4) { const v = Math.random() * 190 * strength; noise.data[i] = v; noise.data[i + 1] = v; noise.data[i + 2] = v * 1.08; noise.data[i + 3] = 255; }
  sg.putImageData(noise, 0, 0); g.imageSmoothingEnabled = false; g.drawImage(small, 0, 0, 640, 512);
}
const blue = (c = '#1420be') => { g.fillStyle = c; g.fillRect(0, 0, 640, 512); };
function osd(l = '', r = '', m = '', b = '', sub = '', blink = false) {
  const set = (id, t) => { if ($(id).textContent !== t) $(id).textContent = t; };
  set('osdL', l); set('osdR', r); set('osdB', b);
  if ($('osdM').dataset.k !== m + sub + blink) { $('osdM').dataset.k = m + sub + blink; $('osdM').replaceChildren(el('span', { textContent: m, className: blink ? 'blink' : '' }), ...(sub ? [el('small', { textContent: sub })] : [])); }
}
let lastFuzz = 0;
function tick(now) {
  requestAnimationFrame(tick);
  const s = station, calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const doFuzz = n => { if (now - lastFuzz > (calm ? 1e9 : 60)) { fuzz(n); lastFuzz = now; } };
  const pct = Math.round(s.progress * 100) + '%';
  if (lost) { blue(); osd('', '', 'NO SIGNAL', '', 'Close this window and open Tape Station again'); }
  else if (s.phase === 'recording') { doFuzz(.35); osd('● REC', pct, s.label.toUpperCase(), 'DO NOT PULL THE TAPE OUT'); }
  else if (player.loaded) {
    const d = player.info.count / player.info.fps, t = Math.min(deckA.currentTime, d);
    const i = Math.min(player.info.count - 1, Math.floor(t * player.info.fps));
    if (player.ended) { if (player.shown !== -2) { blue('#0b6f78'); player.shown = -2; } osd('STOP ■', clock(d), 'THE END', '', 'Press Play to watch it again'); }
    else {
      if (i !== player.shown) draw(i);
      osd(player.playing ? 'PLAY ▶' : 'PAUSE', clock(t), '', s.phase === 'backing' && player.id === 'now' ? `BACKING UP ${pct}` : making?.id === player.id ? 'PREVIEW' : '');
    }
    if (document.activeElement !== $('seek')) $('seek').value = 1000 * t / d;
  } else if (s.phase === 'reading') { doFuzz(1); osd('PLAY ▶', pct, 'READING TAPE', '', 'Leave it in for a moment'); }
  else {
    blue();
    if (s.phase === 'unplugged') osd('', '', 'PLUG IN THE STATION', '', 'You can still make tapes and watch your shelf');
    else if (s.phase === 'busy') osd('', '', 'STATION IN USE', '', 'Close the other program that is using it');
    else if (s.phase === 'starting') osd('', '', 'WARMING UP', '');
    else if (s.phase === 'empty') osd('STOP ■', '', 'INSERT TAPE', '', 'Label side up', true);
    else if (s.phase === 'backing') osd('', pct, 'BACKING UP', '', 'Leave the tape in');
    else if (s.tape?.blank) osd('STOP ■', '', 'BLANK TAPE', '', 'Make something and record it');
    else if (s.tape?.unfinished) osd('STOP ■', '', 'UNFINISHED RECORDING', '', 'Record on this tape again');
    else osd('STOP ■', '', (s.tape?.name || 'READY').toUpperCase(), '', 'Press Play');
  }
  $('tape').classList.toggle('spin', player.playing || ['reading', 'backing', 'recording'].includes(s.phase));
  $('tape').classList.toggle('fast', ['reading', 'recording'].includes(s.phase));
  $('kPlay').textContent = player.playing ? 'Pause' : 'Play';
  $('kPlay').disabled = !player.loaded && !canPlayTape() || s.phase === 'recording';
  $('kRew').disabled = $('kStop').disabled = $('seek').disabled = !player.loaded;
}
const canPlayTape = () => station.tape?.id && station.tape.playable !== false && !station.tape.blank;
$('kPlay').onclick = () => { beep('blip'); if (player.playing) pause(); else if (player.loaded) start(); else if (canPlayTape()) load(station.tape.id, station.tape.name); };
$('kRew').onclick = () => { beep('blip'); deckA.currentTime = 0; player.ended = false; player.shown = -1; };
$('kStop').onclick = () => { beep('blip'); stop(); };
$('seek').oninput = e => { if (player.loaded) { player.ended = false; deckA.currentTime = e.target.value / 1000 * player.info.count / player.info.fps; } };
$('seek').onchange = e => e.target.blur();
$('kRead').onclick = () => { beep('blip'); stop(); api('/api/reread', {}).catch(oops); };
addEventListener('keydown', e => { if (e.code === 'Space' && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName) && !$('ask').open) { e.preventDefault(); if (!$('kPlay').disabled) $('kPlay').click(); } });

/* ---------------------------------------------------------------- pop-ups */
let popT;
function pop(title, text = '', sound, ms = 4200) {
  $('popT').textContent = title; $('popP').textContent = text;
  const p = $('pop'); p.hidden = true; void p.offsetWidth; p.hidden = false;
  clearTimeout(popT); popT = setTimeout(() => { p.hidden = true; }, ms);
  if (sound) beep(sound, .8);
}
$('pop').onclick = () => { $('pop').hidden = true; };
const oops = e => pop('Hold on', e.message || String(e), 'oops', 8000);

/* ---------------------------------------------------------------- what the station tells us */
const on = {
  plugged() { pop('Station connected', 'Pop in a tape whenever you like.', 'plug'); },
  unplugged() { pop('Station unplugged', '', 'eject', 2600); },
  inserted() { stop(); making = null; pop('Tape in!', 'Let me see what is on it.', 'insert'); },
  playable() { load('now', 'New tape'); },
  ready(e) {
    if (e.blank) pop('A blank tape', 'Nothing on it yet. Make something and record it.', 'done');
    else if (e.tape.unfinished) pop('An unfinished recording', 'This tape came out before it was done, so it will not play. Record on it again and it will be fine.', 'oops', 9000);
    else if (e.known) { pop(e.tape.name, 'This one is already on your shelf.', null, 3000); if (e.tape.playable) load(e.tape.id, e.tape.name); }
  },
  backedup(e) { pop('Backed up', `“${e.tape.name}” is on your shelf now.`, 'done'); if (player.id === 'now') player.id = e.tape.id; shelf(); },
  removed(e) {
    if (e.recording) pop('The tape came out!', 'The recording is not finished, so this tape will not play right. Put it back and record again. Your old video is safe on the shelf.', 'oops', 12000);
    else if (e.early) pop('Tape out', 'I had not finished backing it up. Put it back in to try again.', 'eject', 6000);
    else pop('Tape out', '', 'eject', 1800);
    if (!making || player.id !== making.id) stop();
  },
  recorded(e) { making = null; $('made').hidden = true; pop('It’s a tape!', `“${e.tape.name}” is recorded and checked. Pop it in the TV.`, 'done', 7000); shelf(); load(e.tape.id, e.tape.name); },
  trouble(e) { pop('Hold on', e.text, 'oops', 10000); },
};
let misses = 0, first = true;
async function poll() {
  try {
    const r = await (await fetch(`/api/state?since=${seq}&me=${ME}`)).json();
    if (r.seq < seq) { seq = 0; }                      // the program was restarted
    misses = 0; lost = false; station = r.station;
    const ev = r.events.filter(e => e.seq > seq); seq = r.seq;
    if (first) { first = false; if (station.phase === 'ready' && canPlayTape()) load(station.tape.id, station.tape.name); if (['plugged', 'online'].includes(ev.at(-1)?.kind)) on.plugged(); }
    else for (const e of ev) on[e.kind]?.(e);
    show();
  } catch { if (++misses > 6) lost = true; }
  setTimeout(poll, 350);
}
function show() {
  const s = station, t = s.tape;
  $('tape').classList.toggle('in', !!t || s.phase === 'reading');
  $('tapeLabel').textContent = t?.name || '…';
  const words = { unplugged: 'NOT PLUGGED IN', busy: 'IN USE', starting: 'WARMING UP', empty: 'NO TAPE', reading: 'READING', backing: s.label.toUpperCase(), ready: t?.blank ? 'BLANK TAPE' : t?.protected ? 'READY · PROTECTED' : 'READY', recording: s.label.toUpperCase() };
  $('lcdText').textContent = words[s.phase] || ''; $('lcdBar').style.width = ['reading', 'backing', 'recording'].includes(s.phase) ? s.progress * 100 + '%' : '0';
  $('kTab').disabled = !(s.phase === 'ready' && t?.id); $('kTab').textContent = t?.protected ? 'Protected' : 'Protect'; $('kTab').setAttribute('aria-pressed', !!t?.protected);
  $('kRead').disabled = s.phase !== 'ready';
  const can = s.phase === 'ready';
  document.querySelectorAll('.rec').forEach(b => { if (b.id !== 'askGo') { b.disabled = !can || b.dataset.id === t?.id; b.title = can ? '' : 'Put a tape in first'; } });
  document.querySelectorAll('.case').forEach(c => c.classList.toggle('now', c.dataset.id === t?.id));
}
async function protect(id, state) { const t = await api('/api/protect', { id, on: state }); beep('tab'); if (station.tape?.id === id) station.tape.protected = t.protected; show(); }
$('kTab').onclick = () => protect(station.tape.id, !station.tape.protected).catch(oops);
let clockSet = keep.get('clock', false);
const setClock = () => { const c = $('clock'); c.classList.toggle('blink', !clockSet); c.textContent = clockSet ? new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M/i, '') : '12:00'; };
$('clock').onclick = () => { clockSet = !clockSet; keep.set('clock', clockSet); beep('blip'); setClock(); };
setClock(); setInterval(setClock, 5000);

/* ---------------------------------------------------------------- recording */
function record(id, name) {
  const t = station.tape;
  if (station.phase !== 'ready' || !t) return oops(new Error('Put a tape in first.'));
  if (t.protected && t.id) return oops(new Error(`“${t.name}” is protected. If you really want to record over it, press Protected on the deck first.`));
  const fp = t.fp;
  $('askOldN').textContent = t.name; $('askNewN').textContent = name;
  $('askOld').src = t.id ? `/media/${t.id}/thumb` : ''; $('askNew').src = `/media/${id}/thumb`;
  $('askP').textContent = (t.id ? 'What’s on it now is backed up on your shelf, so you can always put it back.' : t.blank ? 'This tape is blank.' : t.unfinished ? 'What’s on it is an unfinished recording.' : 'What’s on it now will be replaced.')
    + ' Leave the tape in until it’s done.';
  $('ask').returnValue = 'no'; $('ask').showModal();
  $('ask').onclose = async () => {
    if ($('ask').returnValue !== 'yes') return;
    try { stop(false); await api('/api/record', { id, over: fp }); juke.sync(); } catch (e) { oops(e); }
  };
}

/* ---------------------------------------------------------------- the shelf */
async function shelf() {
  const list = await api('/api/library').catch(() => []);
  $('count').textContent = list.length ? `(${list.length})` : '';
  $('cases').replaceChildren(...(list.length ? list.map(t => {
    const img = el('img', { src: t.playable ? `/media/${t.id}/thumb` : '', alt: '', loading: 'lazy' });
    const art = el('button', { className: 'art', disabled: !t.playable, onclick: () => { beep('blip'); making = null; load(t.id, t.name); } }, img);
    art.setAttribute('aria-label', `Play ${t.name}`);
    const nm = el('input', { value: t.name, maxLength: 60, title: 'Click to rename', spellcheck: false, onkeydown: e => { if (e.key === 'Enter') e.target.blur(); },
      onchange: async e => { try { const r = await api('/api/rename', { id: t.id, name: e.target.value }); e.target.value = t.name = r.name; } catch (x) { oops(x); } } });
    nm.setAttribute('aria-label', 'Tape name');
    const rec = el('button', { className: 'rec', textContent: 'Record', onclick: () => record(t.id, t.name) }); rec.dataset.id = t.id;
    const c = el('div', { className: 'case' }, art, el('div', { className: 'bands' }), nm, el('p', { textContent: `${t.seconds ? clock(t.seconds) : 'Can’t be played here'} · ${t.made ? 'made by you' : 'backup'}` }), rec);
    c.dataset.id = t.id; return c;
  }) : [el('p', { textContent: 'Your shelf is empty. Put a tape in, or make one.' })]));
  show();
}
function tab(which) { for (const [b, p] of [['tabMake', 'make'], ['tabShelf', 'shelf']]) { const me = p === which; $(b).setAttribute('aria-selected', me); $(p).hidden = !me; } if (which === 'shelf') shelf(); }
$('tabMake').onclick = () => { beep('blip'); tab('make'); }; $('tabShelf').onclick = () => { beep('blip'); tab('shelf'); };
$('folder').onclick = () => api('/api/folder', {}).catch(oops);

/* ---------------------------------------------------------------- making a tape */
const clips = [], tunes = [];
let busy = 0;
const len = c => c.kind === 'video' ? Math.max(0, c.end - c.start) : c.seconds;
const total = () => clips.reduce((a, c) => a + len(c), 0) || (clips.length ? 0 : musicLen());
function musicLen() { const v = $('song').value; if (!v) return 0; const f = tunes.find(t => t.id === v); return Math.min(35, f ? Math.max(0, f.duration - ($('mStart').value || 0)) : 30); }
function songs(pickId) {
  const now = pickId ?? $('song').value;
  $('song').replaceChildren(el('option', { value: '', textContent: 'No music' }),
    ...(tunes.length ? [el('optgroup', { label: 'Yours' }, ...tunes.map(t => el('option', { value: t.id, textContent: t.name })))] : []),
    el('optgroup', { label: '8-bit' }, ...Object.entries(SONGS).map(([k, v]) => el('option', { value: k, textContent: v }))));
  $('song').value = now; gauge();
}
function hush() { hearing = false; tryA.pause(); $('hear').textContent = 'Listen'; }
const tryA = new Audio(); tryA.onended = () => { hush(); juke.sync(); };
$('hear').onclick = () => {
  const v = $('song').value;
  if (hearing) { hush(); juke.sync(); return; }
  tryA.src = v in SONGS ? `/music/${v}.mp3` : `/upload/${v}/file`; tryA.volume = $('mVol').value / 100;
  tryA.currentTime = v in SONGS ? 0 : +$('mStart').value || 0; hearing = true; if (player.playing) pause(); juke.sync(); $('hear').textContent = 'Stop'; tryA.play().catch(() => hush());
};
$('song').onchange = () => { if (hearing) { hush(); juke.sync(); } gauge(); };
$('mVol').oninput = () => { tryA.volume = $('mVol').value / 100; }; $('mStart').oninput = () => gauge();
function gauge() {
  const s = total(), v = $('song').value, over = s > MAX + .05;
  $('used').style.width = Math.min(100, s / MAX * 100) + '%'; $('used').classList.toggle('over', over);
  $('gaugeText').textContent = busy ? 'Loading your files…' : !s ? 'A tape holds up to 1:42. Under 35 seconds looks best.'
    : over ? `${clock(s)} is too long. Take off ${Math.ceil(s - MAX)} seconds.`
      : `${clock(s)} of 1:42. ` + (s <= 35.05 ? 'Best picture.' : s <= 51.2 ? 'Good picture, a little softer.' : 'Softer picture and choppier motion.');
  $('hear').disabled = !v; $('musicMix').hidden = !v; $('mStartL').hidden = v in SONGS;
  $('go').disabled = !!busy || !s || over || s < 1 || $('go').classList.contains('working');
}
function rows() {
  $('clips').replaceChildren(...clips.map((c, i) => {
    const n = (label, key, max, step = .5) => { const inp = el('input', { type: 'number', min: 0, max, step, value: +(+c[key]).toFixed(1) }); inp.onchange = () => { let v = parseFloat(inp.value); if (!isFinite(v)) v = c[key]; v = Math.min(max, Math.max(0, v)); if (key === 'seconds') v = Math.max(.5, v); if (key === 'end') v = Math.max(v, c.start + .5); if (key === 'start') v = Math.min(v, c.end - .5); c[key] = Math.max(0, v); inp.value = +c[key].toFixed(1); gauge(); }; return el('label', {}, label + ' ', inp, ' s'); };
    const p = c.kind === 'title' ? el('div', { className: 'pic', textContent: c.text || 'TITLE' }) : el('img', { className: 'pic', src: `/upload/${c.file}/thumb`, alt: '' });
    const what = el('div', { className: 'what' });
    if (c.kind === 'title') {
      p.style.background = { blue: '#141ebe', black: '#0c0c0e', sunset: '#e24e2c', teal: '#0a6e70' }[c.ink];
      const t = el('textarea', { value: c.text, rows: 2, maxLength: 140, placeholder: 'Type your title', oninput: () => { c.text = t.value; p.textContent = c.text || 'TITLE'; } }); t.setAttribute('aria-label', 'Title text');
      const k = el('select', { onchange: () => { c.ink = k.value; rows(); } }, ...[['blue', 'Blue screen'], ['black', 'Black'], ['sunset', 'Sunset'], ['teal', 'Teal']].map(([v, l]) => el('option', { value: v, textContent: l }))); k.value = c.ink; k.setAttribute('aria-label', 'Title color');
      what.append(t, el('div', { className: 'row' }, k, n('Show for', 'seconds', MAX)));
    } else {
      what.append(el('b', { textContent: c.name, title: c.name }));
      if (c.kind === 'image') what.append(n('Show for', 'seconds', MAX));
      else { const r = el('div', { className: 'row' }, n('From', 'start', c.duration, .1), n('to', 'end', c.duration, .1)); if (c.sound) { const m = el('input', { type: 'checkbox', checked: !c.mute, onchange: () => { c.mute = !m.checked; } }); r.append(el('label', {}, m, 'Sound')); } what.append(r); }
    }
    const move = d => { const [x] = clips.splice(i, 1); clips.splice(i + d, 0, x); beep('blip', .4); rows(); };
    const b = (t, l, f, dis) => { const x = el('button', { textContent: t, title: l, disabled: !!dis, onclick: f }); x.setAttribute('aria-label', `${l}: ${c.name || c.text || 'title'}`); return x; };
    return el('li', {}, p, what, el('div', { className: 'order' }, b('▲', 'Move earlier', () => move(-1), !i), b('▼', 'Move later', () => move(1), i === clips.length - 1), b('✕', 'Remove', () => { clips.splice(i, 1); rows(); })));
  }));
  gauge();
}
async function add(files) {
  tab('make');
  for (const f of files) {
    busy++; gauge();
    try {
      const r = await api('/api/upload?name=' + encodeURIComponent(f.name), undefined, f);
      if (r.kind === 'audio') { tunes.push(r); songs(r.id); }
      else {
        const room = Math.max(1, MAX - total());
        clips.push(r.kind === 'image' ? { kind: 'image', file: r.id, name: r.name, seconds: 4 } : { kind: 'video', file: r.id, name: r.name, start: 0, end: Math.min(r.duration, room, clips.length ? 1e9 : 35), duration: r.duration, sound: r.sound });
        if (!$('name').value) $('name').value = r.name.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ').slice(0, 40);
      }
    } catch (e) { oops(e); }
    busy--; rows();
  }
}
$('pick').onclick = () => $('files').click(); $('files').onchange = e => { add([...e.target.files]); e.target.value = ''; };
$('addTitle').onclick = () => { beep('blip'); clips.push({ kind: 'title', text: '', ink: 'blue', seconds: 3 }); rows(); $('clips').lastChild.querySelector('textarea').focus(); };
let over = 0; const drag = d => { over = Math.max(0, over + d); $('drop').classList.toggle('over', over > 0); };
addEventListener('dragenter', e => { e.preventDefault(); drag(1); }); addEventListener('dragleave', () => drag(-1)); addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); over = 0; drag(0); if (e.dataTransfer.files.length) add([...e.dataTransfer.files]); });
$('go').onclick = async () => {
  const v = $('song').value, go = $('go');
  if (hearing) hush();
  go.classList.add('working'); go.style.setProperty('--p', '0%'); go.textContent = 'Getting ready'; gauge(); $('made').hidden = true; beep('blip');
  try {
    const { job } = await api('/api/make', { name: $('name').value, seconds: musicLen(), fit: $('fill').checked ? 'crop' : 'fit', zoom: $('zoom').checked, vhs: $('vhs').checked, fade: $('fade').checked ? 1 : 0,
      clips: clips.map(({ kind, file, start, end, seconds, text, ink, mute }) => ({ kind, file, start, end, seconds, text, ink, mute })),
      music: v ? { [v in SONGS ? 'song' : 'file']: v, volume: $('mVol').value / 100, clips: $('cVol').value / 100, start: v in SONGS ? 0 : +$('mStart').value || 0 } : null });
    for (;;) {
      await new Promise(r => setTimeout(r, 250));
      const j = await api('/api/job/' + job);
      go.style.setProperty('--p', j.progress * 100 + '%'); go.textContent = `${j.label}  ${Math.round(j.progress * 100)}%`;
      if (j.state === 'error') throw new Error(j.error);
      if (j.state === 'done') {
        const t = j.result.tape; making = t; $('recMade').dataset.id = ''; $('madeText').textContent = `“${t.name}” is playing on the TV now.`; $('made').hidden = false; $('made').scrollIntoView({ block: 'nearest' });
        beep('done'); if (station.phase !== 'recording') load(t.id, t.name); shelf(); break;
      }
    }
  } catch (e) { oops(e); }
  go.classList.remove('working'); go.textContent = 'Make my tape'; gauge(); juke.sync();
};
$('recMade').onclick = () => making ? record(making.id, making.name) : oops(new Error('Make the tape again, or record it from My tapes.'));

addEventListener('pagehide', () => navigator.sendBeacon('/api/bye?me=' + ME, '{}'));
songs(''); rows(); juke.sync(); shelf(); poll(); requestAnimationFrame(tick);
