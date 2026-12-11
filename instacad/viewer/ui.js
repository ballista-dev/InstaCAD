// Page chrome: button groups, toggles, collapsible sections, tabs, the rail and the panel dividers.
// The 3D scene (scene.js, app.js) listens on `controls` and reads `controlState`.

export const controls = new EventTarget();
export const controlState = { tool: 'select', pick: 'face', view: 'iso', display: 'shaded', grid: true, snap: false };

function emit(name, value) {
  controlState[name] = value;
  controls.dispatchEvent(new CustomEvent('change', { detail: { name, value } }));
}

// Exclusive groups (tool, pick, view, display). Wide layout uses buttons, narrow uses a <select>
// with data-mirrors; both stay in sync so a resize keeps the same state.
export function setGroup(name, value, { silent = false } = {}) {
  const group = document.querySelector(`[data-group="${name}"]`);
  if (group) {
    for (const b of group.querySelectorAll('button[data-value]')) {
      b.setAttribute('aria-pressed', String(b.dataset.value === value));
    }
  }
  const mirror = document.querySelector(`select[data-mirrors="${name}"]`);
  if (mirror) mirror.value = value;
  if (name === 'view') syncCube(value);
  if (silent) controlState[name] = value;
  else emit(name, value);
}

for (const group of document.querySelectorAll('[data-group]')) {
  group.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-value]');
    // aria-disabled keeps a button focusable, so its reason (the title) can be read (004 R9).
    if (b && !b.disabled && b.getAttribute('aria-disabled') !== 'true') setGroup(group.dataset.group, b.dataset.value);
  });
}
// View cube (spec 016). A face is drawn while its model normal · (camera - target) > 0.05 (R1).
const FACE_NORMALS = { front: [0, -1, 0], back: [0, 1, 0], left: [-1, 0, 0], right: [1, 0, 0], top: [0, 0, 1], bottom: [0, 0, -1] };
const FACE_NAMES = { front: 'Front', back: 'Back', left: 'Left', right: 'Right', top: 'Top', bottom: 'Bottom' };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const nearestFace = (v) => Object.keys(FACE_NORMALS).reduce((a, b) => (dot(FACE_NORMALS[b], v) > dot(FACE_NORMALS[a], v) ? b : a));
const cubeWidget = document.getElementById('axis-widget');
const cubeFaces = [...cubeWidget.querySelectorAll('.cube-face')];
const cubeTurns = [...cubeWidget.querySelectorAll('.cube-turn')];

function syncCube(value) {
  for (const f of cubeFaces) f.setAttribute('aria-pressed', String(f.dataset.value === value));
  const faceOn = Object.hasOwn(FACE_NORMALS, value ?? ''); // R6a: the triangles show in a face-on view only
  cubeWidget.dataset.face = String(faceOn);
  for (const t of cubeTurns) { t.tabIndex = faceOn ? 0 : -1; t.setAttribute('aria-hidden', String(!faceOn)); }
}

/** Called after each render with Viewer.orientation(): turn the cube, update the drawn faces and the triangles. */
export function orientCube({ matrix, toCamera, up, right }) {
  document.getElementById('cube').style.transform = `matrix3d(${matrix.map((x) => +x.toFixed(6)).join(',')})`;
  const focused = cubeFaces.includes(document.activeElement) ? document.activeElement : null;
  for (const f of cubeFaces) {
    const drawn = dot(FACE_NORMALS[f.dataset.value], toCamera) > 0.05;
    f.tabIndex = drawn ? 0 : -1;
    f.setAttribute('aria-hidden', String(!drawn));
  }
  if (focused && focused.tabIndex < 0) { // R5: focus never stays on a face that is not drawn
    const pressed = cubeFaces.find((f) => f.getAttribute('aria-pressed') === 'true' && f.tabIndex === 0);
    (pressed ?? cubeFaces.find((f) => f.dataset.value === nearestFace(toCamera))).focus();
  }
  const sides = { up, down: up.map((x) => -x), right, left: right.map((x) => -x) };
  for (const t of cubeTurns) {
    t.dataset.value = nearestFace(sides[t.dataset.side]);
    t.setAttribute('aria-label', `${FACE_NAMES[t.dataset.value]} view (${t.dataset.side})`);
  }
}

cubeWidget.addEventListener('click', (e) => {
  const b = e.target.closest('button[data-value]');
  if (b) setGroup('view', b.dataset.value);
});

for (const sel of document.querySelectorAll('select[data-mirrors]')) {
  sel.addEventListener('change', () => setGroup(sel.dataset.mirrors, sel.value));
}

for (const b of document.querySelectorAll('button[data-toggle]')) {
  b.addEventListener('click', () => {
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', String(on));
    emit(b.dataset.toggle, on);
  });
}

// Collapsible tree sections.
for (const head of document.querySelectorAll('.section-head')) {
  head.addEventListener('click', () => {
    const open = head.getAttribute('aria-expanded') !== 'true';
    head.setAttribute('aria-expanded', String(open));
    document.getElementById(head.getAttribute('aria-controls')).hidden = !open;
  });
}

// Properties tabs: roving tabindex, arrows move between tabs (WAI-ARIA tabs pattern).
const tabs = [...document.querySelectorAll('[role="tab"]')];
export function selectTab(tab) {
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute('aria-selected', String(on));
    t.tabIndex = on ? 0 : -1;
    document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
  }
}
for (const t of tabs) {
  t.addEventListener('click', () => selectTab(t));
  t.addEventListener('keydown', (e) => {
    const i = tabs.indexOf(t);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const target = tabs[(next + tabs.length) % tabs.length];
    selectTab(target);
    target.focus();
  });
}

// Work area (spec 011): the rail shows or hides the tree and the properties panel, the dividers set their widths.
// The stored widths are what the user set; the shown widths get smaller only to keep 160 px for the view (R6).
const workspace = document.querySelector('.workspace');
const LAYOUT_KEY = 'instacad.layout.v1';
const RAIL = 48, SPLIT = 6, VIEW_MIN = 160, MIN_WINDOW = 360, STEP = 16;
// dir: +1 when a drag to the right makes the panel wider.
const PANELS = {
  tree: { min: 180, max: 480, def: 240, open: 'treeOpen', track: '--s1-col', dir: 1 },
  props: { min: 260, max: 560, def: 300, open: 'propsOpen', track: '--s2-col', dir: -1 },
};
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const layout = loadLayout();
const shown = { tree: 0, props: 0 };

function loadLayout() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(LAYOUT_KEY)); } catch { /* defaults */ }
  if (!saved || typeof saved !== 'object') saved = {};
  const out = {};
  for (const [name, p] of Object.entries(PANELS)) {
    const w = saved[name];
    out[name] = typeof w === 'number' && Number.isFinite(w) ? clamp(w, p.min, p.max) : p.def;
    out[p.open] = typeof saved[p.open] === 'boolean' ? saved[p.open] : true;
  }
  return out;
}
function saveLayout() {
  try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout)); } catch { /* the layout is not kept */ }
}

function applyLayout() {
  const open = Object.keys(PANELS).filter((n) => layout[PANELS[n].open]);
  const room = Math.max(workspace.clientWidth, MIN_WINDOW) - RAIL - VIEW_MIN - SPLIT * open.length;
  const want = open.reduce((sum, n) => sum + layout[n], 0);
  const k = want > room ? Math.max(0, room) / want : 1;
  for (const [name, p] of Object.entries(PANELS)) {
    const on = layout[p.open];
    shown[name] = on ? Math.floor(layout[name] * k) : 0;
    workspace.style.setProperty(`--${name}-col`, `${shown[name]}px`);
    workspace.style.setProperty(p.track, on ? `${SPLIT}px` : '0px');
    workspace.dataset[p.open] = String(on);
    document.querySelector(`.rail-btn[data-panel="${name}"]`).setAttribute('aria-expanded', String(on));
    const sp = document.querySelector(`.splitter[data-panel="${name}"]`);
    sp.setAttribute('aria-valuemin', p.min);
    sp.setAttribute('aria-valuemax', p.max);
    sp.setAttribute('aria-valuenow', layout[name]);
    sp.setAttribute('aria-valuetext', on && shown[name] < layout[name]
      ? `${layout[name]} px, shown at ${shown[name]} px` : `${layout[name]} px`);
  }
}

// R2: a wider panel stops where the view would get under 160 px, but a panel never goes under its minimum.
function setWidth(name, w) {
  const p = PANELS[name];
  const other = name === 'tree' ? 'props' : 'tree';
  const otherW = layout[PANELS[other].open] ? shown[other] + SPLIT : 0;
  const fit = workspace.clientWidth - RAIL - SPLIT - otherW - VIEW_MIN;
  if (w > layout[name]) w = Math.min(w, Math.max(fit, layout[name]));
  layout[name] = Math.round(clamp(w, p.min, p.max));
  applyLayout();
}

for (const sp of document.querySelectorAll('.splitter')) {
  const name = sp.dataset.panel;
  const p = PANELS[name];
  let drag = null;
  // Pointer capture keeps the drag on the divider, so the camera controls never see it (R1).
  sp.addEventListener('pointerdown', (e) => {
    if (!e.isPrimary || e.button !== 0) return;
    e.preventDefault();
    sp.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, w: layout[name] };
    sp.dataset.dragging = 'true';
    workspace.dataset.resizing = 'true';
  });
  sp.addEventListener('pointermove', (e) => { if (drag) setWidth(name, drag.w + (e.clientX - drag.x) * p.dir); });
  const end = () => {
    if (!drag) return;
    drag = null;
    delete sp.dataset.dragging;
    delete workspace.dataset.resizing;
    saveLayout();
  };
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) sp.addEventListener(type, end);
  sp.addEventListener('dblclick', () => { setWidth(name, p.def); saveLayout(); });
  sp.addEventListener('keydown', (e) => {
    const w = layout[name];
    const next = { ArrowRight: w + STEP * p.dir, ArrowLeft: w - STEP * p.dir, Home: p.min, End: p.max, Enter: p.def }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setWidth(name, next);
    saveLayout();
  });
}

function setOpen(name, on) {
  layout[PANELS[name].open] = on;
  applyLayout();
  saveLayout();
}
for (const name of Object.keys(PANELS)) {
  document.querySelector(`.rail-btn[data-panel="${name}"]`).addEventListener('click', () => setOpen(name, !layout[PANELS[name].open]));
}
// History: show the tree, open the History section and scroll it to the top of the tree (R7).
document.querySelector('.rail-btn[data-panel="history"]').addEventListener('click', () => {
  if (!layout.treeOpen) setOpen('tree', true);
  const head = document.querySelector('#sec-history .section-head');
  if (head.getAttribute('aria-expanded') !== 'true') head.click();
  const tree = document.getElementById('tree');
  tree.scrollTop += document.getElementById('sec-history').getBoundingClientRect().top - tree.getBoundingClientRect().top;
});

new ResizeObserver(applyLayout).observe(workspace);
applyLayout();
