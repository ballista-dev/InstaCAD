// Viewer page: talks to the InstaCAD server (token, /api/model, event stream, selection, export, history) and
// connects the page controls (ui.js) to the 3D view (scene.js).
import { controls, controlState, setGroup, selectTab, orientCube } from './ui.js';
import { Viewer } from './scene.js';
import * as THREE from 'three';
import { poseMatrices } from './joints.js';

const $ = (id) => document.getElementById(id);

// R2: the token comes once in the URL; keep it in memory only and take it out of the address bar.
const params = new URLSearchParams(location.search);
const token = params.get('t');
if (token) history.replaceState(null, '', location.pathname);

const page = { generation: 0, scene: null, selection: null, agent: null, connected: false, history: null,
  selectionSeq: -1, errorSeq: -1,
  // 005: slider values, the selected joint, the parts the last moved slider moves, a Save pose in flight.
  preview: {}, joint: null, moving: [], saving: false,
  explode: 0, // 014: percent
  hiddenRefs: new Set() }; // 006 R6: hidden references, kept for the page session across rebuilds

const viewer = new Viewer($('viewport'), {
  onPick: (sel) => postSelection(sel),
  onCursor: (p) => {
    // 014 R5: no cursor position while exploded (the parts are not at their model place).
    $('cursor').textContent = p && !exploded() ? `X ${p.x.toFixed(1)}  Y ${p.y.toFixed(1)}  Z ${p.z.toFixed(1)} mm` : '';
  },
  onZoom: (pct) => { $('zoom-label').textContent = `${pct}%`; },
  onViewChanged: (v) => setGroup('view', v, { silent: true }),
  onOrient: orientCube,
  onMeasure: showMeasure,
  onPlacement: (name, placement, kind) => (kind === 'reference'
    ? sendWrite('reference', { name, ...placement }) // 006 R7: writes only that REFERENCES entry
    : sendWrite('placement', { part: name, ...placement })),
});
viewer.measureLabel = $('measure-label');
viewer.hiddenRefs = page.hiddenRefs;
viewer.pickMode = controlState.pick;

// ---- server calls ----

function api(path, body) {
  const init = { headers: { 'X-InstaCAD-Token': token ?? '' }, cache: 'no-store' };
  if (body !== undefined) {
    init.method = 'POST';
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  return fetch(path, init);
}

async function loadModel() {
  let data;
  try {
    const r = await api('/api/model');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    data = await r.json();
  } catch (e) {
    return;
  }
  // R5: a response older than the scene on screen is ignored (responses can arrive out of order).
  if (data.generation < page.generation) return;
  page.agent = data.agent;
  updateAgentStatus();
  let newScene = false;
  if (data.scene && data.generation > page.generation) {
    newScene = true;
    const unsaved = poseDirty() ? { ...page.preview } : null;
    const first = !page.scene;
    const otherModel = page.scene?.model_path !== data.scene.model_path;
    if (otherModel && page.explode) setExplode(0); // 014 R3: a different model starts unexploded
    page.scene = data.scene;
    page.generation = data.generation;
    viewer.setScene(data.scene, { fit: first });
    showScene(data.scene, first);
    showParams(data.scene);
    showPrintChecks(data.scene);
    showJoints(data.scene, unsaved);
    page.bomGroup = null; // 013 R3: a new scene clears the BOM line highlight
    showBom(data.scene);
    if (otherModel) {
      // Another model's tree must never drive this one: node ids such as n1 repeat across models.
      page.history = null;
      showHistory(null);
      loadHistory();
    }
  }
  // Selection and error carry their own sequence number: an answer that left the server before a later pick or
  // error must not undo it (a pick's POST answer can arrive before an older /api/model answer).
  if (data.error_seq >= page.errorSeq) {
    page.errorSeq = data.error_seq;
    showError(data.last_error);
  }
  if (data.selection_seq >= page.selectionSeq) {
    page.selectionSeq = data.selection_seq;
    setSelection(data.selection);
  } else if (newScene) setSelection(page.selection);
}

function connectEvents() {
  const es = new EventSource(`/api/events?t=${encodeURIComponent(token)}`);
  es.onopen = () => { page.connected = true; updateAgentStatus(); loadModel(); loadHistory(); };
  es.onerror = () => { page.connected = false; updateAgentStatus(); };
  es.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    // 003 R10: history has its own version, separate from the scene generation.
    if (ev.type === 'history') {
      if (ev.version > (page.history?.version ?? -1)) loadHistory();
      return;
    }
    // A newer generation means a new scene; an error event keeps the generation but changes the banner.
    if (ev.generation > page.generation || ev.type === 'error') loadModel();
  };
}

// ---- top bar, tree, banners ----

function updateAgentStatus() {
  const el = $('agent-status');
  el.dataset.state = page.connected ? 'connected' : 'waiting';
  $('agent-status-text').textContent = page.connected
    ? `Agent connected${page.agent ? ` · ${page.agent}` : ''}`
    : (token ? 'Agent disconnected' : 'Not connected');
}

function showScene(scene, first) {
  const path = scene.model_path.replaceAll('\\', '/');
  const cut = path.lastIndexOf('/');
  $('file-dir').textContent = path.slice(0, cut + 1).split('/').slice(-2).join('/');
  $('file-base').textContent = path.slice(cut + 1);
  $('file-name').title = scene.model_path;
  const rev = $('file-rev');
  rev.textContent = `rev ${scene.revision.slice(0, 6)}`;
  rev.title = `revision ${scene.revision}, generation ${scene.generation}`;
  rev.hidden = false;
  $('viewport').setAttribute('aria-label', `3D view: ${path.slice(cut + 1)}, ${scene.parts.length} part${scene.parts.length === 1 ? '' : 's'}`);
  $('export').disabled = false;
  buildTree(scene);
  // A history move started on this page is not the agent's work (003).
  const by = scene.source === 'viewer' ? 'Model updated' : 'Model updated by the agent';
  if (!first) notice(`${by} · rev ${scene.revision.slice(0, 6)}`);
}

let noticeTimer;
function notice(text) {
  const n = $('notice');
  n.textContent = text;
  n.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { n.hidden = true; }, 6000);
}

function showError(err) {
  const b = $('error-banner');
  if (!err) { b.hidden = true; b.textContent = ''; return; }
  const line = err.line ? ` (line ${err.line})` : '';
  b.textContent = `Build failed: ${err.model_path} · ${err.code}${line}: ${err.message}`;
  b.hidden = false;
}

function buildTree(scene) {
  const list = $('parts-list');
  list.replaceChildren();
  for (const part of scene.parts) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tree-item';
    b.dataset.part = part.name;
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.background = part.color;
    chip.setAttribute('aria-hidden', 'true');
    const note = document.createElement('span');
    note.className = 'note';
    b.append(chip, part.name, note);
    b.addEventListener('click', () => {
      if (b.getAttribute('aria-disabled') === 'true') return;
      if (page.isolated && !page.isolated.parts.includes(part.name)) endIsolate(); // 021 R8: a hidden part
      postSelection({ kind: 'part', part: part.name, index: null });
    });
    list.append(b);
  }
  $('parts-empty').hidden = scene.parts.length > 0;
  $('parts-count').textContent = String(scene.parts.length);
  buildReferences(scene);
}

const EYE = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6C3.9 8.4 2 12 2 12s3.5 7 10 7a9.6 9.6 0 0 0 5.4-1.6"/></svg>';

function setEye(eye, name) {
  const hidden = page.hiddenRefs.has(name);
  eye.setAttribute('aria-pressed', String(hidden));
  eye.setAttribute('aria-label', `${hidden ? 'Show' : 'Hide'} ${name}`);
  eye.title = eye.getAttribute('aria-label');
  eye.innerHTML = hidden ? EYE_OFF : EYE;
}

/** The References section (006 R6): one row per reference, a button that selects it and an eye button. */
function buildReferences(scene) {
  const refs = scene.references ?? [];
  const list = $('refs-list');
  list.replaceChildren();
  for (const r of refs) {
    const row = document.createElement('div');
    row.className = 'ref-row';
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tree-item';
    b.dataset.ref = r.name;
    const note = document.createElement('span');
    note.className = 'note';
    note.textContent = r.error ? r.error.code : (r.kind ?? '').toUpperCase();
    if (r.error) b.title = r.error.message;
    b.append(r.name, note);
    b.addEventListener('click', () => {
      endIsolate(); // 021 R8: references are hidden while a pair is isolated
      postSelection({ kind: 'reference', name: r.name });
    });
    const eye = document.createElement('button');
    eye.type = 'button';
    eye.className = 'btn sm icon eye';
    eye.dataset.ref = r.name;
    setEye(eye, r.name);
    eye.addEventListener('click', () => {
      if (page.hiddenRefs.has(r.name)) page.hiddenRefs.delete(r.name); else page.hiddenRefs.add(r.name);
      setEye(eye, r.name);
      viewer.setReferenceVisible(r.name, !page.hiddenRefs.has(r.name));
      setSelection(page.selection); // a hidden reference shows no highlight
    });
    row.append(b, eye);
    list.append(row);
  }
  $('refs-empty').hidden = refs.length > 0;
  $('refs-count').textContent = refs.length ? String(refs.length) : '';
}

// Arrow keys move between parts in the tree (R15).
$('parts-list').addEventListener('keydown', (e) => {
  const items = [...$('parts-list').querySelectorAll('.tree-item')];
  const i = items.indexOf(document.activeElement);
  if (i < 0) return;
  const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  items[Math.min(items.length - 1, Math.max(0, next))].focus();
});

// ---- selection (R8, R9, R13) ----

async function postSelection(sel) {
  if (!page.scene) return;
  if (!sel && !page.selection) return;
  const r = await api('/api/selection', { ...(sel ?? { kind: null }), generation: page.generation });
  if (r.status === 409) {
    await loadModel();
    notice('The model changed while you picked. Pick again.');
    return;
  }
  if (!r.ok) return;
  const out = await r.json();
  if (out.seq >= page.selectionSeq) {
    page.selectionSeq = out.seq;
    setSelection(out);
  }
}

const fmt = (v, d = 1) => Number(v).toFixed(d);
const AXES = ['X', 'Y', 'Z'];

function normalText(n) {
  const i = n.findIndex((c) => Math.abs(Math.abs(c) - 1) < 1e-6);
  if (i >= 0) return `${n[i] > 0 ? '+' : '-'}${AXES[i]}`;
  return `(${n.map((c) => fmt(c, 3)).join(', ')})`;
}

export function hintText(sel) {
  const h = sel.hints;
  if (sel.kind === 'part') {
    return `${h.bbox.size.map((v) => fmt(v)).join(' × ')} mm · volume ${fmt(h.volume, 0)} mm³`;
  }
  if (sel.kind === 'reference') {
    const size = h.bbox ? `${h.bbox.size.map((v) => fmt(v)).join(' × ')} mm · ` : '';
    return `${size}${h.triangles ?? '?'} triangles · ${h.closed ? 'closed' : 'open'} · ${h.file}`;
  }
  if (sel.kind === 'face') {
    const size = h.size.filter((v) => v > 1e-6).sort((a, b) => a - b).slice(-2).map((v) => fmt(v)).join(' × ');
    const bits = [h.type];
    if (h.normal) bits.push(`normal ${normalText(h.normal)}`);
    if (h.radius != null) bits.push(`r ${fmt(h.radius, 2)} mm`);
    bits.push(`${size} mm`, `area ${fmt(h.area, 0)} mm²`);
    return bits.join(' · ');
  }
  const bits = [h.type];
  if (h.radius != null) bits.push(`r ${fmt(h.radius, 2)} mm`);
  bits.push(`length ${fmt(h.length, 2)} mm`);
  return bits.join(' · ');
}

function setSelection(sel) {
  page.selection = sel && sel.kind ? sel : null;
  const s = page.selection;
  const current = s && !s.stale && s.generation === page.generation;
  viewer.showSelection(current ? s : null); // R9: no highlight for a selection from an older build

  const card = $('selection-card');
  card.hidden = !s;
  if (s) {
    const what = s.kind === 'part' ? `part ${s.part}` : s.kind === 'reference' ? `reference ${s.name}` : `${s.kind} of ${s.part}`;
    card.dataset.stale = String(!current);
    $('sel-title').textContent = current ? `Selected: ${what}` : `From an older build: ${what}`;
    $('sel-hints').textContent = hintText(s);
    $('sel-kind').textContent = s.kind;
    card.querySelector('.sel-help').firstChild.textContent = current
      ? 'Ask your agent about "this '
      : s.poseStale
        ? 'The pose preview moved the parts, so this pick is stale. Save or reset the pose, then pick again, or ask your agent about "this '
        : 'The model was rebuilt, so this pick is stale. Pick again, or ask your agent about "this ';
  }
  treeNotes();
  for (const b of document.querySelectorAll('#refs-list .tree-item')) {
    if (current && s.kind === 'reference' && b.dataset.ref === s.name) b.setAttribute('aria-current', 'true');
    else b.removeAttribute('aria-current');
  }
  if (current && s.kind === 'reference') showReferenceTab(s.name);
  else showPartTab(current ? s.part : null);
  applyGizmo();
  bomHighlight(current ? s : null);
}

/** The note at the right of each Parts row: the picked face or edge, else "moving" (005 R7). */
function treeNotes() {
  const s = page.selection;
  const current = s && !s.stale && s.generation === page.generation;
  for (const b of document.querySelectorAll('#parts-list .tree-item')) {
    const mine = current && b.dataset.part === s.part;
    if (mine) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    b.querySelector('.note').textContent = mine && s.kind !== 'part' ? `1 ${s.kind}`
      : page.moving.includes(b.dataset.part) ? 'moving'
        : page.scene?.parts.find((p) => p.name === b.dataset.part)?.standard ?? ''; // 007 R7, e.g. "SG90"
  }
}

function showReferenceTab(name) {
  const r = page.scene?.references?.find((q) => q.name === name);
  if (!r) return showPartTab(null);
  const rows = [['Name', r.name], ['Kind', 'Reference (shown only, not exported or printed)'], ['File', r.file]];
  if (r.bbox) rows.push(['Size', `${r.bbox.size.map((v) => fmt(v, 2)).join(' × ')} mm`]);
  if (r.triangles != null) rows.push(['Triangles', String(r.triangles)], ['Closed', r.closed ? 'Yes' : 'No']);
  if (r.error) rows.push(['Error', `${r.error.code}: ${r.error.message}`]);
  const dl = document.createElement('dl');
  dl.className = 'facts';
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.dataset.field = k.toLowerCase();
    dd.append(v);
    dl.append(dt, dd);
  }
  const h = document.createElement('h2');
  h.textContent = 'Reference';
  $('part-info').replaceChildren(h, dl, placementFields(r.name, null, 'reference'));
}

const MASS_SOURCE = { volume: 'from volume', catalog: 'catalog', override: 'set in the file' };
function massText(part) {
  if (part.mass_g == null) return `unknown: ${part.mass_note}`;
  const upper = part.mass_source === 'volume' && part.kind === 'printed' ? ' (upper bound)' : '';
  return `${fmt(part.mass_g, 1)} g, ${MASS_SOURCE[part.mass_source]}${upper}`;
}

const centerText = (c) => `(${c.map((v) => fmt(v, 1)).join(', ')}) mm`;
const printText = (ps) => `${ps.infill_percent} % infill, ${ps.wall_mm} mm walls`;

/** 020 R7: the model center of mass; during a pose preview, from the part centers moved by the preview. */
function modelCenter() {
  const scene = page.scene;
  const known = scene.parts.filter((p) => p.mass_used_g != null && p.center_of_mass);
  const left = scene.parts.length - known.length;
  if (!poseDirty()) return { c: scene.center_of_mass, left, preview: false };
  const c = new THREE.Vector3();
  let m = 0;
  for (const p of known) {
    const v = new THREE.Vector3(...p.center_of_mass);
    if (page.previewMats?.[p.name]) v.applyMatrix4(page.previewMats[p.name]);
    c.addScaledVector(v, p.mass_used_g);
    m += p.mass_used_g;
  }
  return { c: m > 0 ? c.divideScalar(m).toArray() : null, left, preview: true };
}

/** 020 R7: the Model list under the empty text, when no part is selected. */
function modelFacts() {
  const scene = page.scene;
  const unknown = scene.mass_unknown?.length ?? 0;
  const rows = [['Mass', `${fmt(scene.mass_total_g ?? 0, 1)} g, solid${unknown ? ` + ${unknown} part${unknown === 1 ? '' : 's'} with unknown mass` : ''}`]];
  if (scene.print_settings && scene.parts.some((p) => p.printed_mass_g != null)) {
    rows.push(['Estimated mass', `${fmt(scene.mass_used_total_g, 1)} g, estimate (printed parts at ${printText(scene.print_settings)}; other parts as known)`]);
  }
  const { c, left, preview } = modelCenter();
  rows.push(['Center of mass', c
    ? `${centerText(c)}, estimate${left ? `, ${left} part${left === 1 ? '' : 's'} left out` : ''}${preview ? ' (preview pose)' : ''}`
    : 'unknown: no part has a known mass']);
  const dl = document.createElement('dl');
  dl.className = 'facts';
  dl.id = 'model-facts';
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.dataset.field = k.toLowerCase();
    dd.textContent = v;
    dl.append(dt, dd);
  }
  const h = document.createElement('h2');
  h.textContent = 'Model';
  return [h, dl];
}

function showPartTab(name) {
  const box = $('part-info');
  const part = name && page.scene?.parts.find((p) => p.name === name);
  if (!part) {
    box.innerHTML = '<p class="empty">Select a part to see its details.</p>';
    if (page.scene) box.append(...modelFacts());
    return;
  }
  const rows = [
    ['Name', part.name],
    ['Color', part.color],
    ['Size', `${part.bbox.size.map((v) => fmt(v, 2)).join(' × ')} mm`],
    ['Volume', `${fmt(part.volume, 2)} mm³`],
    ['Solids', String(part.solids)],
    ['Valid', part.valid ? 'Yes' : 'No'],
    ['Closed', part.closed ? 'Yes' : 'No'],
  ];
  // 007 R7, and 012 R7: kind (PART_INFO can mark a standard part as printed), material and mass in words.
  if (part.standard && part.kind !== 'printed') rows.splice(1, 0, ['Kind', `Standard part (not printed) · ${part.standard}`]);
  else if (part.kind) rows.splice(1, 0, ['Kind', part.kind === 'bought' ? 'Bought' : 'Printed']);
  if (part.kind) {
    rows.push(['Material', part.material ?? '—']);
    rows.push(['Mass', massText(part)]);
  }
  // 020 R6: the center of this build, and the printed mass estimate of a printed part.
  if ('center_of_mass' in part) rows.push(['Center of mass', part.center_of_mass ? centerText(part.center_of_mass) : 'unknown']);
  if (part.printed_mass_note) {
    rows.push(['Printed mass', part.printed_mass_g != null && page.scene.print_settings
      ? `${fmt(part.printed_mass_g, 1)} g, estimate (${printText(page.scene.print_settings)})`
      : part.printed_mass_note]);
  }
  const dl = document.createElement('dl');
  dl.className = 'facts';
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.dataset.field = k.toLowerCase();
    if (k === 'Color') {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.style.background = v;
      chip.setAttribute('aria-hidden', 'true');
      dd.append(chip);
    }
    dd.append(v);
    dl.append(dt, dd);
  }
  const h = document.createElement('h2');
  h.textContent = 'Part';
  box.replaceChildren(h, dl, placementFields(part.name, jointLock(part.name)));
}

// ---- edits that write the model file (spec 004 R8, R10, R11) ----

const IDENTITY = { move: [0, 0, 0], rotate: [0, 0, 0], scale: [1, 1, 1] };
const GIZMO_TOOLS = ['move', 'rotate', 'scale'];
const numText = (v, float) => (float && Number.isInteger(v) ? v.toFixed(1) : String(Math.round(v * 1e4) / 1e4));

/** Commit on Enter or on leaving the field, once per value: Enter and the blur after it send one request. */
function onCommit(input, commit) {
  input.dataset.committed = input.value;
  const run = () => { if (input.value !== input.dataset.committed) commit(); };
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); run(); } });
  input.addEventListener('blur', run);
  input.addEventListener('input', () => setFieldError(input, ''));
}

function setFieldError(input, text) {
  const msg = document.getElementById(input.getAttribute('aria-describedby'));
  if (!msg || (msg.classList.contains('warn') && !text)) return;
  msg.classList.remove('warn');
  msg.textContent = text;
  if (text) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid');
}

/** A number from a field, or an error text. */
function readNumber(input, { int = false, min, max, positive = false } = {}) {
  const v = input.value.trim() === '' ? NaN : Number(input.value);
  if (!Number.isFinite(v)) return { error: 'Enter a number.' };
  if (int && !Number.isInteger(v)) return { error: 'Enter a whole number.' };
  if (positive && !(v > 0)) return { error: 'Must be more than 0.' };
  if (min != null && v < min) return { error: `Must be at least ${min}.` };
  if (max != null && v > max) return { error: `Must be at most ${max}.` };
  return { value: v };
}

function message(id) {
  const msg = document.createElement('p');
  msg.className = 'field-msg';
  msg.id = id;
  msg.setAttribute('aria-live', 'polite');
  return msg;
}

function baseName(path) { return path.replaceAll('\\', '/').split('/').pop(); }

function showParams(scene) {
  const list = $('params-list');
  list.replaceChildren();
  const order = scene?.param_order ?? [];
  $('params-empty').hidden = order.length > 0;
  $('params-empty').textContent = scene ? 'This model has no PARAMS.' : 'No model loaded.';
  $('params-note').hidden = !order.length;
  if (scene) $('params-file').textContent = baseName(scene.model_path);
  // The fields show the file values; the shown build may have used the agent's overrides (R8).
  const file = scene?.file_params ?? scene?.params ?? {};
  const trial = order.filter((k) => JSON.stringify(scene.params[k]) !== JSON.stringify(file[k]));
  $('params-trial').hidden = !trial.length;
  $('params-trial').textContent = trial.length
    ? `Trial values from the agent: ${trial.map((k) => `${k} = ${JSON.stringify(scene.params[k])}`).join(', ')}. Edits save the file values.`
    : '';
  const warnings = new Map((scene?.warnings ?? []).map((w) => [w.key, w.message]));
  order.forEach((key, i) => {
    const m = scene.params_meta?.[key] ?? {};
    const type = scene.param_types?.[key];
    const value = file[key];
    const id = `p-${i}`;
    const label = document.createElement('label');
    label.htmlFor = id;
    label.textContent = m.label ?? key;
    const ctl = document.createElement('div');
    ctl.className = 'field-ctl';
    let input;
    const send = (v) => sendWrite('params', { values: { [key]: v } });
    if (m.choices) {
      input = document.createElement('select');
      const at = m.choices.findIndex((c) => c === value);
      if (at < 0) input.append(new Option(String(value), '', true, true)); // a file value outside the choices
      m.choices.forEach((c, j) => input.append(new Option(String(c), String(j), false, j === at)));
      input.addEventListener('change', () => { if (input.value !== '') send(m.choices[Number(input.value)]); });
    } else if (type === 'bool') {
      input = document.createElement('input');
      input.type = 'checkbox';
      input.checked = value;
      input.addEventListener('change', () => send(input.checked));
    } else if (type === 'str') {
      input = document.createElement('input');
      input.type = 'text';
      input.value = value;
      onCommit(input, () => { input.dataset.committed = input.value; send(input.value); });
    } else {
      input = document.createElement('input');
      input.type = 'number';
      input.step = m.step ?? (type === 'int' ? 1 : 'any');
      if (m.min != null) input.min = m.min;
      if (m.max != null) input.max = m.max;
      input.value = numText(value, type === 'float');
      onCommit(input, () => {
        const r = readNumber(input, { int: type === 'int', min: m.min, max: m.max });
        if (r.error) { setFieldError(input, r.error); return; }
        input.dataset.committed = input.value;
        send(r.value);
      });
    }
    input.id = id;
    input.classList.add('field');
    input.setAttribute('aria-describedby', `${id}-msg`);
    ctl.append(input);
    const unit = m.unit ?? (type === 'float' ? 'mm' : '');
    if (unit && !m.choices && type !== 'bool' && type !== 'str') {
      const u = document.createElement('span');
      u.className = 'unit';
      u.textContent = unit;
      ctl.append(u);
    }
    const msg = message(`${id}-msg`);
    if (warnings.has(key)) { msg.textContent = warnings.get(key); msg.classList.add('warn'); }
    // One row per key: the wide grid ignores the row box; the narrow pane stacks label over input (mock L1).
    const row = document.createElement('div');
    row.className = 'field-row';
    if (unit && !m.choices && type !== 'bool' && type !== 'str') label.dataset.unit = unit;
    row.append(label, ctl, msg);
    list.append(row);
  });
}

// ---- 008: Print checks in the Params tab (R4, Tier 1) ----

const PASS_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#2f8f3a" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="m5 12 5 5 9-10"/></svg>';
const WARN_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#b45309" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="M12 8v5M12 17h.01"/><circle cx="12" cy="12" r="9"/></svg>';
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const listNames = (rows) => rows.map((r) => r.name).join(', ');

/** Three lines: valid closed solids, fits the bed (with its size), bought parts not printed (030 R2: a standard
 * part shows its catalog name, a part marked bought in PART_INFO its own name). */
const NOTHING_TO_PRINT = 'Nothing to print: every part is bought';

export function printCheckLines(checks) {
  const printed = checks.parts.filter((p) => p.printed);
  const std = checks.parts.filter((p) => !p.printed);
  const bed = checks.bed.map(bedNum).join(' × ');
  const bad = printed.filter((p) => !p.valid || !p.closed);
  const no = printed.filter((p) => p.fits_bed === 'no');
  const rotated = printed.filter((p) => p.fits_bed === 'rotated');
  const lines = [];
  if (!printed.length) lines.push(['warn', NOTHING_TO_PRINT]);
  else if (bad.length) lines.push(['warn', `Not a valid closed solid: ${listNames(bad)}`]);
  else lines.push(['pass', printed.length === 1 ? `${printed[0].name} is a valid closed solid`
    : `All ${printed.length} parts are valid closed solids`]);
  if (no.length) lines.push(['warn', `Does not fit the bed (${bed} mm): ${listNames(no)}`]);
  else if (rotated.length) lines.push(['warn', `Fits the bed (${bed} mm) only when rotated: ${listNames(rotated)}`]);
  else lines.push(['pass', `Each part fits the bed (${bed} mm)`]);
  if (std.length) {
    const kinds = [...new Set(std.map((p) => p.standard ?? p.name))].join(', ');
    const what = std.every((p) => p.standard) ? ['part is a standard part', 'parts are standard parts']
      : ['part is bought', 'parts are bought'];
    lines.push(['warn', `${plural(std.length, ...what)} (${kinds}, not printed)`]);
  } else lines.push(['pass', 'No standard parts: every part is printed']);
  return lines;
}

function showPrintChecks(scene) {
  const sec = $('print-checks');
  const checks = scene?.checks;
  sec.hidden = !checks;
  showChecksTab(checks);
  showInterference(scene);
  updateSlicer();
  if (!checks) return;
  const list = $('pc-list');
  list.replaceChildren();
  for (const [status, text] of printCheckLines(checks)) {
    const li = document.createElement('li');
    li.dataset.status = status;
    li.innerHTML = status === 'pass' ? PASS_ICON : WARN_ICON;
    const span = document.createElement('span');
    span.textContent = text;
    li.append(span);
    list.append(li);
  }
}

// ---- 008: the Checks tab, Edit bed and Send to slicer (R4, R6, Tier 2) ----

const bedNum = (v) => String(Math.round(v * 100) / 100);
const bedText = (bed) => `${bed.map(bedNum).join(' × ')} mm`;
const BED_INPUTS = ['bed-x', 'bed-y', 'bed-z'];

function checkDetail(p) {
  if (!p.printed) return p.standard ? `Standard part (${p.standard}), not printed` : 'Bought part, not printed';
  const solid = p.valid && p.closed ? 'Valid closed solid' : !p.valid ? 'Not a valid solid' : 'Not closed';
  const fits = { yes: 'fits the bed', rotated: 'fits the bed only when rotated', no: 'does not fit the bed' }[p.fits_bed];
  return [solid, fits, `${p.size.map((v) => fmt(v)).join(' × ')} mm`].join(' · ');
}

/** One row per part with each check, then the bed size and Edit bed. */
function showChecksTab(checks) {
  $('checks-empty').hidden = !!checks;
  $('checks-empty').textContent = page.scene ? 'This build has no print checks.' : 'No model loaded.';
  $('checks').hidden = !checks;
  $('bed').hidden = !checks;
  if (!checks) return;
  const list = $('checks-list');
  list.replaceChildren();
  for (const p of checks.parts) {
    const pass = p.printed && p.valid && p.closed && p.fits_bed === 'yes';
    const li = document.createElement('li');
    li.dataset.part = p.name;
    li.dataset.status = pass ? 'pass' : 'warn';
    li.innerHTML = pass ? PASS_ICON : WARN_ICON;
    const text = document.createElement('span');
    text.className = 'ck-text';
    const name = document.createElement('span');
    name.className = 'ck-name';
    name.textContent = p.name;
    const detail = document.createElement('span');
    detail.className = 'ck-detail';
    detail.textContent = checkDetail(p);
    text.append(name, detail);
    li.append(text);
    list.append(li);
  }
  $('bed-size').textContent = bedText(checks.bed);
}

// ---- 021: the Interference section; a pair row isolates the pair (R6–R9) ----

const ISOLATE_REASON = 'Show all parts to move a part.';
const pairKey = (parts) => [...parts].sort().join('|'); // unordered: a and b is b and a ('|' is not in a part name)
const pairRow = (key) => [...$('if-list').querySelectorAll('.if-row')].find((b) => b.dataset.key === key) ?? null;
const mm3 = (v) => (v < 0.01 ? '< 0.01' : fmt(v, 2));

function ifItem(status, name, detail) {
  const text = document.createElement('span');
  text.className = 'ck-text';
  if (name) {
    const n = document.createElement('span');
    n.className = 'ck-name';
    n.textContent = name;
    text.append(n);
  }
  const d = document.createElement('span');
  d.className = 'ck-detail';
  d.textContent = detail;
  text.append(d);
  const li = document.createElement('li');
  li.dataset.status = status;
  return { li, icon: status === 'pass' ? PASS_ICON : WARN_ICON, text };
}

/** R6: the rows of this scene's check. R8: an isolated pair stays isolated when it is still in the list. */
function showInterference(scene) {
  const it = scene?.interference;
  $('interference').hidden = !scene;
  const list = $('if-list');
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.key ?? null : null;
  list.replaceChildren();
  const pairs = it?.pairs ?? [];
  const add = (status, name, detail) => {
    const { li, icon, text } = ifItem(status, name, detail);
    li.innerHTML = icon;
    li.append(text);
    list.append(li);
  };
  if (scene && !it) add('warn', null, 'No interference check for this build.');
  else if (it?.skipped) add('warn', null, it.skipped);
  else if (it) {
    if (it.failed.length) add('warn', null, 'The check is incomplete');
    if (it.part_warnings.length) add('warn', null, 'Some shared volumes may be wrong');
    pairs.forEach((p, i) => {
      const { li, icon, text } = ifItem('warn', `${p.parts[0]} and ${p.parts[1]}`, `${mm3(p.volume_mm3)} mm³ shared`);
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'if-row';
      b.dataset.key = pairKey(p.parts);
      b.dataset.index = String(i);
      b.setAttribute('aria-pressed', 'false');
      b.innerHTML = icon;
      b.append(text);
      if (!p.mesh) {
        const why = document.createElement('span');
        why.className = 'vh';
        why.id = `if-why-${i}`;
        why.textContent = `Shared-volume mesh not available: ${p.mesh_note ?? 'unknown'}`;
        li.append(why);
      }
      b.addEventListener('click', () => pairClick(b));
      li.append(b);
      list.append(li);
    });
    for (const f of it.failed) add('warn', `${f.parts[0]} and ${f.parts[1]}`, `Not checked: ${f.message}`);
    for (const w of it.part_warnings) add('warn', null, w);
    if (!pairs.length && !it.failed.length && !it.part_warnings.length) add('pass', null, 'No parts overlap');
  }
  const iso = page.isolated;
  if (iso) {
    const still = scene?.model_path === iso.model && pairs.find((p) => pairKey(p.parts) === iso.key && p.mesh);
    if (still) viewer.isolate(still.parts, still.mesh);
    else endIsolate();
    if (!still && (focused !== null || document.activeElement === document.body)) $('if-title').focus();
  }
  markPairs();
  if (focused !== null && document.activeElement === document.body) pairRow(focused)?.focus();
}

/** aria-pressed, the "Showing" line and the R9 locks for every pair row. */
function markPairs() {
  const iso = page.isolated;
  const lock = poseDirty() || exploded();
  for (const b of $('if-list').querySelectorAll('.if-row')) {
    b.setAttribute('aria-pressed', String(!!iso && b.dataset.key === iso.key));
    const noMesh = !page.scene.interference.pairs[Number(b.dataset.index)].mesh;
    const why = lock ? 'if-lock' : noMesh ? `if-why-${b.dataset.index}` : null;
    if (why) {
      b.setAttribute('aria-disabled', 'true');
      b.setAttribute('aria-describedby', why);
      b.title = $(why).textContent;
    } else {
      b.removeAttribute('aria-disabled');
      b.removeAttribute('aria-describedby');
      b.title = '';
    }
  }
  $('if-showing').hidden = !iso;
  $('if-showing-text').textContent = iso ? `Showing ${iso.parts[0]} and ${iso.parts[1]}.` : '';
}

function pairClick(b) {
  if (b.getAttribute('aria-disabled') === 'true') return;
  if (page.isolated?.key === b.dataset.key) { endIsolate(); return; }
  const p = page.scene.interference.pairs[Number(b.dataset.index)];
  page.isolated = { model: page.scene.model_path, key: b.dataset.key, parts: p.parts };
  viewer.isolate(p.parts, p.mesh);
  markPairs();
  applyGizmo();
}

/** R8: back to every part, reference and overlay as before. focus: after Show all, to the pair's row (or the
 * heading when the row is gone). */
function endIsolate({ focus = false } = {}) {
  const iso = page.isolated;
  if (!iso) return;
  page.isolated = null;
  viewer.clearIsolate();
  markPairs();
  setSelection(page.selection); // the highlight again, also one lost while hidden (code review 3); runs applyGizmo
  if (focus) (pairRow(iso.key) ?? $('if-title')).focus();
}

$('if-show-all').addEventListener('click', () => endIsolate({ focus: true }));
// R8: leaving the Checks tab by any route (click, arrow keys, Home/End, code) ends the isolation.
new MutationObserver(() => { if ($('panel-checks').hidden) endIsolate(); })
  .observe($('panel-checks'), { attributes: true, attributeFilter: ['hidden'] });

function openBedForm(open) {
  const form = $('bed-form');
  form.hidden = !open;
  $('edit-bed').setAttribute('aria-expanded', String(open));
  $('bed-msg').textContent = '';
  for (const id of BED_INPUTS) $(id).removeAttribute('aria-invalid');
  if (open) {
    const bed = page.scene?.checks?.bed ?? [256, 256, 256];
    BED_INPUTS.forEach((id, i) => { $(id).value = bedNum(bed[i]); });
    $('bed-x').focus();
  } else $('edit-bed').focus(); // R6: focus goes back to Edit bed
}

let bedSaving = false;
async function saveBed() {
  if (bedSaving || !page.scene) return;
  const msg = $('bed-msg');
  const bed = [];
  for (const [i, id] of BED_INPUTS.entries()) {
    const r = readNumber($(id), { min: 10, max: 2000 });
    if (r.error) {
      $(id).setAttribute('aria-invalid', 'true');
      msg.textContent = `${AXES[i]}: ${r.error}`;
      $(id).focus();
      return;
    }
    $(id).removeAttribute('aria-invalid');
    bed.push(r.value);
  }
  bedSaving = true;
  $('bed-save').disabled = true;
  let why = null;
  try {
    const r = await api('/api/printer', { bed, generation: page.generation });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) why = 'The model changed before the bed was saved. Nothing was written. Try again.';
    else if (out.error) why = `Bed not saved: ${out.error.message ?? out.error}`;
    else if (!r.ok) why = `Bed not saved: HTTP ${r.status}`;
  } catch (e) {
    why = 'Bed not saved: the InstaCAD server did not answer.';
  } finally {
    bedSaving = false;
    $('bed-save').disabled = false;
  }
  await loadModel();
  if (why) { msg.textContent = why; return; }
  openBedForm(false);
  notice(`Bed saved: ${bedText(bed)}. The checks were run again.`);
}

$('edit-bed').addEventListener('click', () => openBedForm($('bed-form').hidden));
$('bed-cancel').addEventListener('click', () => openBedForm(false));
$('bed-form').addEventListener('submit', (e) => { e.preventDefault(); saveBed(); });
$('bed-form').addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  e.preventDefault(); // the page's Esc (clear the selection) does not also run
  openBedForm(false);
});
for (const id of BED_INPUTS) $(id).addEventListener('input', () => { $(id).removeAttribute('aria-invalid'); $('bed-msg').textContent = ''; });

let slicerBusy = false;
/** Send to slicer is off, with the reason, when there is nothing to print or a pose preview is unsaved (005 R8). */
function updateSlicer() {
  const b = $('slicer');
  const checks = page.scene?.checks;
  const why = !page.scene ? 'No model loaded'
    : slicerBusy ? 'Sending to the slicer…'
      : poseDirty() ? POSE_REASON
        : !checks ? 'No print checks for this build'
          : !checks.parts.some((p) => p.printed) ? NOTHING_TO_PRINT : '';
  b.disabled = !!why;
  b.title = why || 'Export the printed parts to one 3MF and open it in the slicer';
}

async function sendToSlicer() {
  if ($('slicer').disabled) return;
  slicerBusy = true;
  updateSlicer();
  notice('Exporting 3MF for the slicer…');
  let text;
  try {
    const r = await api('/api/slicer', { generation: page.generation });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) { text = 'The model changed. Send to slicer again.'; loadModel(); }
    else if (out.error) {
      const code = out.error.code ?? out.error;
      text = code === 'stale_revision'
        ? 'Not sent: the model file changed since this scene was built (stale_revision). The slicer was not started. Rebuild first.'
        : `Not sent: ${code}: ${out.error.message ?? ''}`;
    } else if (!r.ok) text = `Not sent: HTTP ${r.status}`;
    else if (!out.path || !out.slicer) text = 'Not sent: the InstaCAD server gave no 3MF path or slicer.';
    else text = `Sent ${out.path} to ${out.slicer}. Use the slicer's arrange before printing.`;
  } catch (e) {
    text = 'Not sent: the InstaCAD server did not answer.';
  } finally {
    slicerBusy = false;
    updateSlicer();
  }
  notice(text);
}
$('slicer').addEventListener('click', sendToSlicer);

/** Part tab: move, rotate and scale of the selected part, the keyboard route for the gizmo (R10). */
function placementFields(name, locked = null, kind = 'placement') {
  // 006 R7: a reference has the same fields; they write its REFERENCES entry.
  const pl = { ...IDENTITY, ...((kind === 'reference' ? page.scene.reference_defs : page.scene.placements)?.[name] ?? {}) };
  const sec = document.createElement('section');
  sec.className = 'placement';
  sec.setAttribute('aria-labelledby', 'placement-title');
  const h = document.createElement('h2');
  h.id = 'placement-title';
  h.textContent = 'Placement';
  const grid = document.createElement('div');
  grid.className = 'place-grid';
  for (const [field, title, unit] of [['move', 'Move', 'mm'], ['rotate', 'Rotate', '°'], ['scale', 'Scale', '']]) {
    const rowName = document.createElement('span');
    rowName.className = 'row-name';
    rowName.textContent = unit ? `${title} (${unit})` : title;
    rowName.setAttribute('aria-hidden', 'true');
    grid.append(rowName);
    const inputs = AXES.map((axis, i) => {
      const label = document.createElement('label');
      const hidden = document.createElement('span');
      hidden.className = 'vh';
      hidden.textContent = `${title} `;
      const input = document.createElement('input');
      input.type = 'number';
      input.step = field === 'scale' ? '0.1' : '1';
      input.className = 'field';
      input.id = `pl-${field}-${axis.toLowerCase()}`;
      input.value = String(pl[field][i]); // the exact number, so a commit of another axis keeps it
      input.setAttribute('aria-describedby', `pl-${field}-msg`);
      label.append(hidden, axis, input);
      grid.append(label);
      return input;
    });
    for (const input of inputs) {
      onCommit(input, () => {
        const read = inputs.map((x) => readNumber(x, { positive: field === 'scale' }));
        const bad = read.findIndex((r) => r.error);
        if (bad >= 0) { setFieldError(inputs[bad], `${title} ${AXES[bad]}: ${read[bad].error}`); return; }
        for (const x of inputs) x.dataset.committed = x.value;
        const values = read.map((r) => r.value);
        if (kind === 'reference') sendWrite('reference', { name, [field]: values });
        else sendWrite('placement', { part: name, [field]: values });
      });
    }
    grid.append(message(`pl-${field}-msg`));
  }
  sec.append(h, grid);
  if (locked) {
    // 005 R10: a part in a joint keeps its placement; the agent's set_placement still works.
    for (const input of grid.querySelectorAll('input')) input.disabled = true;
    const why = document.createElement('p');
    why.className = 'hint';
    why.id = 'placement-locked';
    why.textContent = locked;
    sec.append(why);
  }
  return sec;
}

let writeChain = Promise.resolve();
/** POST a write (one at a time). After a 409 or a failure the page shows the server scene again (R11).
 * The edit belongs to the scene shown when the user made it: a queued edit is dropped if that scene changed. */
function sendWrite(kind, body) {
  const at = { generation: page.generation, model: page.scene?.model_path };
  writeChain = writeChain.then(() => doWrite(kind, body, at));
  return writeChain;
}

async function doWrite(kind, body, at) {
  if (!page.scene) return;
  if (page.generation !== at.generation || page.scene.model_path !== at.model) {
    notice('The model changed before this edit was saved. Nothing was written. Try again.');
    showParams(page.scene);
    setSelection(page.selection);
    return;
  }
  const prev = page.selection && !page.selection.stale && page.selection.generation === page.generation
    ? page.selection : null;
  let ok = false;
  let why = null;
  let wrote = null; // the generation this write published
  try {
    const r = await api(`/api/${kind}`, { ...body, generation: at.generation });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) why = 'The model changed before this edit was saved. Nothing was written. Try again.';
    // Without `head` nothing was written; a failed build after a write shows in the error banner instead.
    else if (out.error && !out.head) why = `Not saved: ${out.error.code ?? out.error}: ${out.error.message ?? ''}`;
    else { ok = !out.error; wrote = out.generation ?? null; }
  } catch (e) {
    why = 'Not saved: the InstaCAD server did not answer.';
  }
  await loadModel();
  if (why) notice(why); // after loadModel, so its "Model updated" notice does not hide this one
  loadHistory();
  // Keep working on the same part: a rebuild makes the old pick stale (002 R9). Only while the server still holds
  // that pick (stale is fine) and shows its model file: a switch to another model clears it, so A -> B -> A does not
  // bring it back, and a same-file rebuild meanwhile keeps it (030 R3, review rounds 1 and 2). The page must show
  // at least the scene this write published, or the new pick would be refused as stale.
  const cur = page.selection;
  const held = prev && cur && cur.kind === prev.kind && cur.model_path === prev.model_path
    && (cur.kind === 'reference' ? cur.name === prev.name : cur.part === prev.part && cur.index === prev.index);
  const same = held && wrote != null && page.generation >= wrote && page.scene?.model_path === prev.model_path;
  if (ok && same && prev.kind === 'reference' && page.scene.references?.some((r) => r.name === prev.name)) {
    await postSelection({ kind: 'reference', name: prev.name });
  } else if (ok && same && (kind === 'placement' || prev.kind === 'part') && page.scene.parts.some((p) => p.name === prev.part)) {
    await postSelection({ kind: prev.kind, part: prev.part, index: prev.index });
  } else if (!ok) {
    showParams(page.scene);
    setSelection(page.selection); // puts a gizmo preview back to the server's placement
  }
}

function currentPart() {
  const s = page.selection;
  return s && !s.stale && s.generation === page.generation ? s.part : null;
}

/** A current, shown reference selection (006 R7), or null. */
function currentReference() {
  const s = page.selection;
  if (!s || s.stale || s.generation !== page.generation || s.kind !== 'reference') return null;
  const r = page.scene?.references?.find((q) => q.name === s.name);
  return r?.center && !page.hiddenRefs.has(r.name) ? r : null;
}

/** Move, Rotate and Scale need a current part or reference (R9, 006 R7); the gizmo follows the tool, the
 * selection and Snap. */
function applyGizmo() {
  const ref = currentReference();
  const part = ref ? null : currentPart();
  const why = exploded() ? EXPLODE_REASON : poseDirty() ? POSE_REASON : page.isolated ? ISOLATE_REASON
    : ref ? null : !part ? 'Select a part first' : jointLock(part);
  for (const v of GIZMO_TOOLS) {
    const b = document.querySelector(`[data-group="tool"] [data-value="${v}"]`);
    if (!why) { b.removeAttribute('aria-disabled'); b.title = ''; } else { b.setAttribute('aria-disabled', 'true'); b.title = why; }
  }
  const mode = !why && GIZMO_TOOLS.includes(controlState.tool) ? controlState.tool : null;
  if (ref) viewer.setGizmo(mode, ref.name, ref.placement, ref.center, controlState.snap, 'reference');
  else viewer.setGizmo(mode, part, page.scene?.placements?.[part], page.scene?.centers?.[part], controlState.snap);
  if (mode && part) document.querySelector(`#parts-list .tree-item[data-part="${CSS.escape(part)}"] .note`).textContent = 'moving';
  $('snap').textContent = { rotate: 'Snap 15°', scale: 'Snap 0.1' }[controlState.tool] ?? 'Snap 1 mm';
}

// ---- joints: the Joints section, Joint preview and the Joints tab (spec 005) ----

const POSE_REASON = 'Save or reset the pose first';
const jointDefs = () => page.scene?.joint_defs ?? {};
const numJ = (v) => String(Math.round(v * 1000) / 1000);
const jointValueText = (j, v) => (j.type === 'hinge' ? `${numJ(v)}°` : `${numJ(v)} mm`);
const jointRowText = (j, v) => (j.type === 'fixed' ? 'fixed' : `${j.type} · ${jointValueText(j, v)}`);

/** The shown scene used joint overrides from the agent: Save pose can write them as they are. */
function poseTrial() {
  const defs = jointDefs();
  return Object.entries(page.scene?.joints ?? {}).some(([n, v]) => defs[n] && v !== defs[n].value);
}

/** R8: a slider differs from the shown scene's effective value. */
function poseDirty() {
  const shown = page.scene?.joints ?? {};
  return Object.keys(page.preview).some((n) => page.preview[n] !== shown[n]);
}

/** R10: why the gizmo and placement fields are off for this part, or null. */
function jointLock(part) {
  const defs = Object.entries(jointDefs());
  const moved = defs.find(([, j]) => j.child === part);
  if (moved) return `This part moves with joint ${moved[0]}. Change the joint, or ask the agent.`;
  const parent = defs.find(([, j]) => j.parent === part);
  return parent ? `This part is in joint ${parent[0]}. Ask the agent to move it.` : null;
}

/** A new scene: the preview starts at its effective values (R9); `unsaved` is the old preview if it had changes. */
function showJoints(scene, unsaved) {
  page.preview = { ...(scene.joints ?? {}) };
  page.moving = [];
  if (!(page.joint in jointDefs())) page.joint = null;
  if (unsaved && Object.keys({ ...unsaved, ...page.preview }).some((n) => unsaved[n] !== page.preview[n])) {
    notice('Pose preview reset: the model changed');
  }
  const defs = jointDefs();
  const names = Object.keys(defs);
  const list = $('joints-list');
  list.replaceChildren();
  for (const name of names) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tree-item';
    b.dataset.joint = name;
    const note = document.createElement('span');
    note.className = 'note';
    note.textContent = jointRowText(defs[name], scene.joints?.[name]);
    b.append(name, note);
    b.addEventListener('click', () => selectJoint(name));
    list.append(b);
  }
  $('joints-empty').hidden = names.length > 0;
  $('joints-count').textContent = names.length ? String(names.length) : '';

  const movable = names.filter((n) => defs[n].type !== 'fixed');
  $('joint-preview').hidden = movable.length === 0;
  const trial = movable.filter((n) => scene.joints[n] !== defs[n].value);
  $('jp-trial').hidden = !trial.length;
  $('jp-trial').textContent = trial.length
    ? `Trial values from the agent: ${trial.map((n) => `${n} = ${numJ(scene.joints[n])}`).join(', ')}. Save pose saves the shown values.`
    : '';
  const sliders = $('jp-list');
  sliders.replaceChildren();
  movable.forEach((name, i) => {
    const j = defs[name];
    const item = document.createElement('div');
    item.className = 'jp-item';
    const row = document.createElement('div');
    row.className = 'jp-row';
    const label = document.createElement('label');
    label.htmlFor = `jp-${i}`;
    label.textContent = name;
    const value = document.createElement('span');
    value.className = 'jp-value';
    value.setAttribute('aria-hidden', 'true'); // the slider says it in aria-valuetext
    row.append(label, value);
    const input = document.createElement('input');
    input.type = 'range';
    input.id = `jp-${i}`;
    input.dataset.joint = name;
    input.min = j.min;
    input.max = j.max;
    input.step = 1;
    input.addEventListener('input', () => movePreview(name, Number(input.value)));
    item.append(row, input);
    sliders.append(item);
  });
  showJointTab();
  updatePreview();
}

function selectJoint(name) {
  page.joint = name;
  showJointTab();
  updatePreview();
}

function movePreview(name, value) {
  endIsolate(); // 021 R8: the start of a joint preview ends the isolation
  const first = !poseDirty();
  page.preview[name] = value;
  page.moving = jointDefs()[name].moves;
  // R8: the shown parts move away from the scene the selection was made in.
  if (first && poseDirty() && page.selection && !page.selection.stale) {
    page.selection = { ...page.selection, stale: true, poseStale: true };
    setSelection(page.selection);
  }
  updatePreview();
}

/** Sliders, rows, the axis line, the part matrices and the R8 locks, from page.preview. */
function updatePreview() {
  const defs = jointDefs();
  const dirty = poseDirty();
  for (const input of $('jp-list').querySelectorAll('input')) {
    const name = input.dataset.joint;
    const v = page.preview[name];
    if (Number(input.value) !== v) input.value = v;
    const unit = defs[name].type === 'hinge' ? 'degrees' : 'mm';
    input.setAttribute('aria-valuetext', `${numJ(v)} ${unit}`);
    input.disabled = page.saving; // R9: read-only while Save pose runs
    input.closest('.jp-item').querySelector('.jp-value').textContent = jointValueText(defs[name], v);
  }
  for (const b of $('joints-list').querySelectorAll('.tree-item')) {
    if (b.dataset.joint === page.joint) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
  }
  if (page.scene) {
    const names = page.scene.parts.map((p) => p.name);
    const preview = Object.keys(defs).length ? poseMatrices(names, defs, page.preview) : {};
    const mats = {};
    for (const n of names) {
      if (!preview[n]) continue;
      const shown = new THREE.Matrix4().set(...page.scene.poses[n].flat());
      mats[n] = new THREE.Matrix4().fromArray(preview[n]).multiply(shown.invert()); // F_preview · F⁻¹
    }
    viewer.setPartMatrices(mats);
    page.previewMats = mats;
    if ($('model-facts')) showPartTab(null); // 020 R7: the center follows the preview pose
    const j = defs[page.joint];
    if (j && j.type !== 'fixed') {
      const fp = new THREE.Matrix4().fromArray(preview[j.parent]);
      viewer.showJointAxis(new THREE.Vector3(...j.origin).applyMatrix4(fp), new THREE.Vector3(...j.axis).transformDirection(fp));
    } else viewer.showJointAxis(null);
  }
  $('jp-unsaved').hidden = !dirty;
  $('pose-status').hidden = !dirty;
  for (const [id, on] of [['save-pose', dirty || poseTrial()], ['reset-pose', dirty]]) {
    if (on && !page.saving) $(id).removeAttribute('aria-disabled'); else $(id).setAttribute('aria-disabled', 'true');
  }
  // R8: Pick (canvas and tree), Measure, the gizmo and Export are off until the pose is saved or reset.
  viewer.pickLocked = dirty;
  if (dirty && controlState.tool !== 'select') setGroup('tool', 'select');
  const lock = (el, on) => {
    if (on) { el.setAttribute('aria-disabled', 'true'); el.title = POSE_REASON; }
    else if (el.title === POSE_REASON) { el.removeAttribute('aria-disabled'); el.title = ''; }
  };
  for (const el of document.querySelectorAll('[data-group="pick"] button, #parts-list .tree-item')) lock(el, dirty);
  lockMeasure();
  $('pick-select').disabled = dirty;
  $('pick-select').title = dirty ? POSE_REASON : '';
  $('export').disabled = !page.scene || dirty;
  $('export').title = dirty ? POSE_REASON : '';
  updateSlicer();
  treeNotes();
  markPairs(); // 021 R9: the pair rows are off while the preview differs from the scene
  applyGizmo();
}

function showJointTab() {
  const box = $('joint-info');
  const defs = jointDefs();
  const has = Object.keys(defs).length > 0;
  $('pose-actions').hidden = !has;
  $('pose-note').hidden = !has;
  const j = defs[page.joint];
  if (!j) {
    box.innerHTML = `<p class="empty">${has ? 'Select a joint in the Joints list to see its fields.' : 'No joints in this model.'}</p>`;
    return;
  }
  const vec = (v) => `(${v.map((c) => numJ(c)).join(', ')})`;
  const rows = [['Name', page.joint], ['Type', j.type], ['Parent', j.parent], ['Child', j.child]];
  if (j.type !== 'fixed') {
    rows.push(['Origin', `${vec(j.origin)} mm`], ['Axis', vec(j.axis)],
      ['Range', `${jointValueText(j, j.min)} to ${jointValueText(j, j.max)}`], ['File value', jointValueText(j, j.value)]);
  }
  rows.push(['Moves', j.moves.join(', ')]);
  const dl = document.createElement('dl');
  dl.className = 'facts';
  for (const [k, v] of rows) {
    const dt = document.createElement('dt');
    dt.textContent = k;
    const dd = document.createElement('dd');
    dd.textContent = v;
    dl.append(dt, dd);
  }
  const h = document.createElement('h2');
  h.textContent = 'Joint';
  box.replaceChildren(h, dl);
}

async function savePose() {
  if (!(poseDirty() || poseTrial()) || page.saving) return;
  const values = { ...page.preview };
  page.saving = true;
  updatePreview();
  let why = null;
  try {
    const r = await api('/api/joints', { values, generation: page.generation });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) why = 'The model changed before the pose was saved. Nothing was written.';
    else if (out.error && !out.head) why = `Pose not saved: ${out.error.code ?? out.error}: ${out.error.message ?? ''}`;
  } catch (e) {
    why = 'Pose not saved: the InstaCAD server did not answer.';
  }
  page.saving = false;
  await loadModel();
  if (why) {
    // A failed save keeps the owner's values, also over a new scene that came meanwhile (R9).
    const defs = jointDefs();
    for (const [n, v] of Object.entries(values)) if (defs[n] && defs[n].type !== 'fixed') page.preview[n] = v;
    page.moving = [];
  }
  updatePreview();
  if (why) notice(why);
  loadHistory();
}

function resetPose() {
  if (!poseDirty() || page.saving) return;
  page.preview = { ...(page.scene?.joints ?? {}) };
  page.moving = [];
  updatePreview();
}

for (const [id, fn] of [['save-pose', savePose], ['reset-pose', resetPose]]) {
  $(id).addEventListener('click', () => { if ($(id).getAttribute('aria-disabled') !== 'true') fn(); });
}

// ---- measure (R11) ----

function showMeasure(m) {
  const label = $('measure-label');
  if (!m || m.first) { label.hidden = true; return; }
  label.textContent = `${fmt(m.distance, 2)} mm · dX ${fmt(m.dx, 2)} dY ${fmt(m.dy, 2)} dZ ${fmt(m.dz, 2)}`;
  label.hidden = false;
  viewer.placeMeasureLabel();
}

// ---- export ▾ (R12) ----

const exportBtn = $('export');
const menu = $('export-menu');
const items = [...menu.querySelectorAll('[role="menuitem"]')];
function openMenu(open, focusIndex = 0) {
  menu.hidden = !open;
  exportBtn.setAttribute('aria-expanded', String(open));
  if (open) items[focusIndex].focus();
}
exportBtn.addEventListener('click', () => openMenu(menu.hidden));
exportBtn.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown') { e.preventDefault(); openMenu(true); }
});
menu.addEventListener('keydown', (e) => {
  const i = items.indexOf(document.activeElement);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus();
  } else if (e.key === 'Escape') {
    e.stopPropagation();
    openMenu(false);
    exportBtn.focus();
  }
});
document.addEventListener('click', (e) => { if (!menu.hidden && !e.target.closest('.menu-wrap')) openMenu(false); });
for (const item of items) {
  item.addEventListener('click', async () => {
    openMenu(false);
    exportBtn.focus();
    const format = item.dataset.format;
    notice(`Exporting ${item.textContent}…`);
    const r = await api('/api/export', { format, generation: page.generation });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) { notice('The model changed. Export again.'); loadModel(); return; }
    if (out.error) {
      const code = out.error.code ?? out.error;
      notice(code === 'stale_revision'
        ? 'Export stopped: the model file changed since this scene was built (stale_revision). Rebuild first.'
        : `Export failed: ${code}: ${out.error.message ?? ''}`);
      return;
    }
    notice(`Exported ${out.paths.length} file${out.paths.length === 1 ? '' : 's'}: ${out.paths.join(', ')}`);
  });
}

// ---- exploded view (spec 014) ----

const EXPLODE_REASON = 'Set Explode to 0 % first';
function exploded() { return page.explode > 0; }

function setExplode(pct) {
  page.explode = pct;
  $('explode').value = String(pct);
  $('explode-value').textContent = `${pct} %`;
  viewer.setExplode(pct / 100);
  if (pct > 0) { // R5: Measure, the gizmo and the cursor need the parts at their model place
    if (controlState.tool !== 'select') setGroup('tool', 'select');
    viewer.clearMeasure();
    $('cursor').textContent = '';
    endIsolate(); // 021 R8
  }
  markPairs();
  lockMeasure();
  applyGizmo();
}

/** One place for the Measure lock reasons: an unsaved pose (005 R8) or an exploded view (014 R5). */
function lockMeasure() {
  const b = document.querySelector('[data-group="tool"] [data-value="measure"]');
  const why = poseDirty() ? POSE_REASON : exploded() ? EXPLODE_REASON : null;
  if (why) { b.setAttribute('aria-disabled', 'true'); b.title = why; }
  else { b.removeAttribute('aria-disabled'); b.title = ''; }
}

$('explode').addEventListener('input', () => setExplode(Number($('explode').value)));
function openExplode(open) {
  $('explode-wrap').dataset.open = String(open);
  $('explode-btn').setAttribute('aria-expanded', String(open));
  if (open) $('explode').focus();
}
$('explode-btn').addEventListener('click', () => openExplode($('explode-wrap').dataset.open !== 'true'));
$('explode-wrap').addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || $('explode-wrap').dataset.open !== 'true') return;
  e.preventDefault(); // Esc closes the popover only, it does not clear the selection
  openExplode(false);
  $('explode-btn').focus();
});
document.addEventListener('click', (e) => {
  if ($('explode-wrap').dataset.open === 'true' && !e.target.closest('#explode-wrap')) openExplode(false);
});

// ---- BOM tab (spec 013 R3, R6) ----

function showBom(scene) {
  const lines = scene?.bom ?? [];
  $('bom-empty').hidden = lines.length > 0;
  $('bom-empty').textContent = scene ? 'This model has no parts.' : 'No model loaded.';
  $('bom').hidden = !lines.length;
  $('bom-body').replaceChildren(...lines.map((l, i) => {
    const tr = document.createElement('tr');
    tr.tabIndex = i === 0 ? 0 : -1; // roving tabindex: one row in the Tab order (R6)
    tr.dataset.parts = l.parts.join(';');
    const cell = (text, col, cls) => {
      const td = document.createElement('td');
      td.dataset.col = col;
      if (cls) td.className = cls;
      td.textContent = text;
      return td;
    };
    const name = cell('', 'name');
    const line = document.createElement('div');
    line.className = 'bom-name';
    const chip = document.createElement('span');
    chip.className = 'kind-chip';
    chip.dataset.kind = l.kind;
    chip.textContent = l.kind === 'bought' ? 'Buy' : 'Print';
    line.append(chip, l.name);
    name.append(line);
    if (l.material || l.note) {
      const sub = document.createElement('div');
      sub.className = 'bom-mat';
      sub.textContent = [l.material, l.note].filter(Boolean).join(' · ');
      name.append(sub);
    }
    const mass = l.mass_g == null ? 'unknown' : `${fmt(l.mass_g, 1)} g`;
    tr.append(cell(String(l.item), 'item'), name, cell(String(l.qty), 'qty', 'num'), cell(mass, 'mass', 'num'));
    return tr;
  }));
  const unknown = scene?.mass_unknown?.length ?? 0;
  $('bom-total').textContent = scene
    ? `Total mass ${fmt(scene.mass_total_g ?? 0, 1)} g${unknown ? ` + ${unknown} part${unknown === 1 ? '' : 's'} with unknown mass` : ''}`
    : '';
}

// One BOM selection at a time: two quick clicks must reach the server in click order (code review 3).
let bomChain = Promise.resolve();
function selectBomLine(tr) {
  bomChain = bomChain.then(() => selectBomLineNow(tr), () => selectBomLineNow(tr));
  return bomChain;
}

async function selectBomLineNow(tr) {
  const parts = tr.dataset.parts.split(';');
  // pending: a selection answer for another part that arrives before ours must not clear the group.
  page.bomGroup = { first: parts[0], others: parts.slice(1), pending: true };
  await postSelection({ kind: 'part', part: parts[0], index: null });
  if (page.bomGroup) page.bomGroup.pending = false;
  bomHighlight(page.selection && !page.selection.stale ? page.selection : null);
}

/** The other parts of the clicked BOM line get the secondary highlight while their first part is selected. */
function bomHighlight(sel) {
  const g = page.bomGroup;
  const mine = g && sel?.kind === 'part' && sel.part === g.first;
  if (!mine && !g?.pending) page.bomGroup = null;
  viewer.showSecondary(mine ? g.others : []);
  for (const tr of $('bom-body').rows) {
    if (mine && tr.dataset.parts.split(';')[0] === g.first) tr.dataset.current = 'true';
    else delete tr.dataset.current;
  }
}

$('bom-body').addEventListener('click', (e) => {
  const tr = e.target.closest('tr');
  if (tr) selectBomLine(tr);
});
$('bom-body').addEventListener('keydown', (e) => {
  const rows = [...$('bom-body').rows];
  const i = rows.indexOf(document.activeElement);
  if (i < 0) return;
  if (e.key === 'Enter') {
    e.preventDefault();
    selectBomLine(rows[i]);
    return;
  }
  const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: rows.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  const target = rows[Math.min(rows.length - 1, Math.max(0, next))];
  for (const r of rows) r.tabIndex = r === target ? 0 : -1;
  target.focus();
});

// ---- history, undo and redo (spec 003 R11, R12) ----

async function loadHistory() {
  let data;
  try {
    const r = await api('/api/history');
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    data = await r.json();
  } catch (e) {
    return;
  }
  // Responses can arrive out of order: ignore an answer for another model, or an older version of this one.
  if (data.model_path !== (page.scene?.model_path ?? null)) return;
  const h = page.history;
  if (h && !h.error && !data.error && data.version < h.version) return;
  page.history = data;
  showHistory(data);
}

/** List order (R11): each line (from a node, on through redo_child or else the newest child, to its leaf) newest
 * last; the other children of a node on a line come right under it as branches, one depth deeper. */
function historyRows(t) {
  const kids = new Map();
  for (const n of t.nodes) kids.set(n.id, []);
  for (const n of t.nodes) if (n.parent != null) kids.get(n.parent)?.push(n);
  const byId = new Map(t.nodes.map((n) => [n.id, n]));
  const onPath = new Set();
  for (let n = byId.get(t.head); n; n = byId.get(n.parent)) onPath.add(n.id);
  const rows = [];
  const line = (start, depth) => {
    let n = start;
    let future = false;
    while (n) {
      rows.push({ node: n, depth, future: depth === 0 && future });
      if (n.id === t.head) future = true;
      const children = kids.get(n.id);
      // On the main line, before head, the next node is the one on the path to head.
      const next = (depth === 0 && !future && children.find((c) => onPath.has(c.id)))
        || byId.get(n.redo_child) || children[children.length - 1];
      for (const c of children) if (c !== next) line(c, depth + 1);
      n = next;
    }
  };
  const root = t.nodes.find((n) => n.parent == null);
  if (root) line(root, 0);
  return rows;
}

const hhmm = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

function showHistory(t) {
  const list = $('history-list');
  const focused = document.activeElement?.closest?.('#history-list .step')?.dataset.id;
  // A history error (bad tree.json, 003 R2): show its fix and allow no history action until a good tree loads.
  const err = $('history-error');
  err.hidden = !t?.error;
  err.textContent = t?.error ? `History unavailable: ${t.error.message}` : '';
  const nodes = (!t || t.error) ? [] : t.nodes;
  const newest = nodes[nodes.length - 1];
  list.replaceChildren();
  for (const { node, depth, future } of nodes.length ? historyRows(t) : []) {
    const li = document.createElement('li');
    li.style.setProperty('--depth', String(depth));
    li.dataset.branch = String(depth > 0);
    li.dataset.future = String(future);
    const mark = document.createElement('span');
    mark.className = 'rail-mark';
    mark.setAttribute('aria-hidden', 'true');
    mark.innerHTML = '<span class="dot"></span><span class="line"></span>';
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'step';
    b.dataset.id = node.id;
    const label = document.createElement('span');
    label.className = 'step-label';
    label.textContent = node.label;
    const meta = document.createElement('span');
    meta.className = 'step-meta';
    const who = node.author === 'you' ? 'You' : 'Agent';
    const when = node.id === t.head && node === newest ? 'now' : hhmm(node.time);
    meta.textContent = [who, when, depth > 0 ? 'undone branch' : ''].filter(Boolean).join(' · ');
    b.append(label, meta);
    if (node.id === t.head) b.setAttribute('aria-current', 'step');
    b.addEventListener('click', () => historyAction('restore', node.id));
    li.append(mark, b);
    list.append(li);
  }
  $('history-count').textContent = nodes.length ? String(nodes.length) : '';
  $('history-empty').hidden = nodes.length > 0 || !!t?.error;
  if (focused) list.querySelector(`.step[data-id="${CSS.escape(focused)}"]`)?.focus();
  const head = nodes.find((n) => n.id === t?.head);
  $('undo').disabled = !page.scene || !head || head.parent == null;
  $('redo').disabled = !page.scene || !head || !nodes.some((n) => n.parent === head.id);
}

let historyBusy = false;
async function historyAction(op, id) {
  const t = page.history;
  if (!page.scene || !t || t.error || t.model_path !== page.scene.model_path || historyBusy) return;
  if (op === 'restore' && id === t.head) return;
  if ((op === 'undo' && $('undo').disabled) || (op === 'redo' && $('redo').disabled)) return;
  historyBusy = true;
  try {
    const r = await api(`/api/${op}`, { generation: page.generation, head: t.head, ...(id ? { id } : {}) });
    const out = await r.json().catch(() => ({}));
    if (r.status === 409) {
      notice('The model changed. Check the history and try again.');
      await Promise.all([loadModel(), loadHistory()]);
      return;
    }
    if (out.error) notice(`${op === 'restore' ? 'Restore' : op === 'undo' ? 'Undo' : 'Redo'}: ${out.error.message ?? out.error}`);
  } finally {
    historyBusy = false;
  }
  loadHistory();
}

$('undo').addEventListener('click', () => historyAction('undo'));
$('redo').addEventListener('click', () => historyAction('redo'));
document.addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
  if (e.target.closest?.('input, select, textarea, [contenteditable="true"]')) return;
  const key = e.key.toLowerCase();
  const op = key === 'z' ? (e.shiftKey ? 'redo' : 'undo') : key === 'y' && e.ctrlKey && !e.shiftKey ? 'redo' : null;
  if (!op) return;
  e.preventDefault();
  historyAction(op);
});

// 016 R6b: Shift+1…7 = Front, Back, Left, Right, Top, Bottom, Iso (the Onshape keys).
const VIEW_KEYS = ['front', 'back', 'left', 'right', 'top', 'bottom', 'iso'];
document.addEventListener('keydown', (e) => {
  if (!e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return;
  const m = /^Digit([1-7])$/.exec(e.code);
  if (!m || e.target.isContentEditable || e.target.closest?.('input, select, textarea')) return;
  e.preventDefault();
  setGroup('view', VIEW_KEYS[m[1] - 1]);
});

// ---- controls ----

controls.addEventListener('change', (e) => {
  const { name, value } = e.detail;
  if (name === 'pick') viewer.pickMode = value;
  else if (name === 'tool') { viewer.setTool(value); applyGizmo(); }
  else if (name === 'snap') applyGizmo();
  else if (name === 'view') viewer.setView(value);
  else if (name === 'display') viewer.setDisplay(value);
  else if (name === 'grid') viewer.setGrid(value);
});
$('zoom-in').addEventListener('click', () => viewer.zoomBy(1.25));
$('zoom-out').addEventListener('click', () => viewer.zoomBy(1 / 1.25));
$('fit').addEventListener('click', () => viewer.fit());

// ---- fullscreen (spec 017): native fullscreen of the view region, else fill the window ----

let fsMode = 'off'; // 'off' | 'native' | 'fill' (R2)
let fsPending = false; // a request is on its way: more clicks wait for it
let fsLeftAt = -Infinity; // when native fullscreen ended: the Esc that ended it must not also clear (R4); one use
const FILL_INERT = '.topbar, .toolbar, .rail, #tree, #props, .splitter';
const inertBefore = new Map(); // fill mode puts back the inert values it found

function setFullscreen(mode) {
  const was = fsMode;
  if (mode === was) return;
  fsMode = mode;
  $('fullscreen').setAttribute('aria-pressed', String(mode !== 'off'));
  document.body.dataset.fill = String(mode === 'fill');
  if (mode === 'fill') {
    for (const el of document.querySelectorAll(FILL_INERT)) { inertBefore.set(el, el.inert); el.inert = true; }
  } else if (was === 'fill') {
    for (const [el, inert] of inertBefore) el.inert = inert;
    inertBefore.clear();
  }
  if (mode === 'off') $('fullscreen').focus();
}
$('fullscreen').addEventListener('click', async () => {
  if (fsPending) return;
  if (fsMode === 'native') return document.exitFullscreen();
  if (fsMode === 'fill') return setFullscreen('off');
  fsPending = true;
  try {
    await document.querySelector('main.main').requestFullscreen(); // a missing API throws a TypeError here
  } catch { /* refused: fill the window below */ }
  fsPending = false;
  setFullscreen(document.fullscreenElement ? 'native' : 'fill');
});
document.addEventListener('fullscreenchange', () => {
  if (document.fullscreenElement || fsMode !== 'native') return;
  fsLeftAt = performance.now();
  setFullscreen('off');
});

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || e.defaultPrevented) return;
  if (!menu.hidden) return;
  // R4: the gizmo and the Explode popover take Esc first (also when focus left the open popover), then fullscreen.
  if ($('explode-wrap').dataset.open === 'true') { openExplode(false); $('explode-btn').focus(); return; }
  if (fsMode === 'native') return;
  if (performance.now() - fsLeftAt < 200) { fsLeftAt = -Infinity; return; }
  if (fsMode === 'fill') { e.preventDefault(); setFullscreen('off'); return; }
  // 021 R8: an open form takes Esc before the isolation, also when the focus is outside it (code review 4).
  if (!$('bed-form').hidden) { e.preventDefault(); openBedForm(false); return; }
  if (page.isolated) { endIsolate(); return; } // 021 R8: before measure and selection, one action per press
  if (viewer.measurePts.length) viewer.clearMeasure();
  else if (page.selection) postSelection(null);
});

// ---- start ----

updateAgentStatus();
if (token) connectEvents();
else {
  $('error-banner').textContent = 'This page needs the link from the open_viewer tool. Ask your agent to call open_viewer and open the link it gives.';
  $('error-banner').hidden = false;
}

// For tests and debugging.
window.__instacad = { viewer, page, writesDone: () => writeChain, selectTab, historyRows, applyGizmo, poseDirty, setExplode, fullscreenMode: () => fsMode,
  isolateState: () => viewer.isolateState(), showInterference };
