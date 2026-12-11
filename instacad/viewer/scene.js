// The 3D view: Three.js scene, camera and view controls, picking, highlight and measure.
// Model coordinates are mm with Z up. The front view looks along +Y (as render_image in spec 001).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { TransformControls } from 'three/addons/controls/TransformControls.js';

const CLICK_PX = 4;   // a press and release that moves less is a click, more is an orbit (R8)
const EDGE_PX = 6;    // an edge within this many CSS px of the pointer can be picked (R8)
const PICK = new THREE.Color(0xf08c3a);   // the mock's selection orange
const PICK_ALT = new THREE.Color(0x7c3aed); // used when the part itself is orange-ish (001 palette color 2)
const PICK_LINE = 0xc2410c;

function pickColor(partColor) {
  const c = new THREE.Color(partColor);
  return Math.hypot(c.r - PICK.r, c.g - PICK.g, c.b - PICK.b) < 0.35 ? PICK_ALT : PICK;
}
const EDGE = 0x1d2330;
const REFERENCE = 0xc4c9d1; // light gray at 50 % (006 R6)
const OVERLAP = 0xff00ff; // 021 R7: the shared volume, the 019 highlight magenta
const ISOLATED_OPACITY = 0.35; // 021 R7: the two parts of an isolated pair, as 019 see-through
const GIZMO_TOOLS = new Set(['move', 'rotate', 'scale']);
const DEG = 180 / Math.PI;
const IDENTITY = { move: [0, 0, 0], rotate: [0, 0, 0], scale: [1, 1, 1] };
const roundTo = (v, step) => Math.round(v / step) * step + 0; // + 0 turns -0 into 0

function setPivot(pivot, c, placement) {
  const pl = { ...IDENTITY, ...placement };
  pivot.position.copy(c).add(new THREE.Vector3(...pl.move));
  pivot.rotation.set(pl.rotate[0] / DEG, pl.rotate[1] / DEG, pl.rotate[2] / DEG);
  pivot.scale.set(...pl.scale);
}

// Direction from the target to the camera. The top view has a tiny -Y part so that +Y is up on screen.
export const VIEW_DIRS = {
  iso: new THREE.Vector3(1, -1, 1).normalize(),
  front: new THREE.Vector3(0, -1, 0),
  top: new THREE.Vector3(0, -1e-4, 1).normalize(),
  right: new THREE.Vector3(1, 0, 0),
  back: new THREE.Vector3(0, 1, 0),   // 016 R2
  left: new THREE.Vector3(-1, 0, 0),
  bottom: new THREE.Vector3(0, -1e-4, -1).normalize(),
};

// 016 R3: the view cube's local axes (CSS: x right, y down, z to the viewer) map to model (x, -z, -y), so its
// Right face is +X, Front -Y and Top +Z. FLIP_Y turns view space (y up) into CSS space (y down).
const CUBE_BASIS = new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, -1, 0, 0, -1, 0, 0, 0, 0, 0, 1);
const FLIP_Y = new THREE.Matrix4().makeScale(1, -1, 1);

function decode(b64, Type) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Type(bytes.buffer);
}

const EXPLODE_K = 1.5; // 014 R2: at 100 %, a part moves 1.5 times its distance from the center

function disposeTree(obj) {
  obj.traverse((o) => {
    o.geometry?.dispose();
    if (o.material) [].concat(o.material).forEach((m) => m.dispose());
  });
  obj.removeFromParent();
}

export class Viewer {
  constructor(container, { onPick, onCursor, onMeasure, onViewChanged, onZoom, onPlacement, onOrient }) {
    this.container = container;
    this.cb = { onPick, onCursor, onMeasure, onViewChanged, onZoom, onPlacement, onOrient };
    this.pickMode = 'face';
    this.tool = 'select';
    this.display = 'shaded';
    this.view = 'iso';
    this.parts = [];      // [{name, mesh, edges (LineSegments), data}]
    this.refs = [];       // [{name, mesh, data}] references (006): drawn after the parts, never exported
    this.hiddenRefs = new Set(); // names; app.js keeps the same Set across rebuilds
    this.radius = 50;
    this.halfHeight = 60; // ortho frustum half height at zoom 1 (= Fit)

    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setClearColor(0xf6f7f9);
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
    this.camera.up.set(0, 0, 1);
    this.scene.add(this.camera);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8a94a6, 1.6));
    const sun = new THREE.DirectionalLight(0xffffff, 1.6);
    sun.position.set(0.4, 0.6, 1); // follows the camera, so the lit side is always the visible side
    this.camera.add(sun);

    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.overlay = new THREE.Group(); // highlight and measure; never picked
    this.scene.add(this.overlay);
    this.grid = null;
    this.gridOn = true;

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.zoomToCursor = true;
    this.controls.addEventListener('change', () => { this.requestRender(); this.cb.onZoom?.(this.zoomPercent()); });
    this.controls.addEventListener('end', () => this.checkPreset());

    this.raycaster = new THREE.Raycaster();
    this.raycaster.params.Line.threshold = 0;
    this.highlight = null;
    this.measurePts = [];
    this.measureLabel = null;
    this.explode = 0; // 014: 0..1
    this.previewMats = null; // 005 joint preview matrices, {part: Matrix4}
    this.offsets = {};

    const el = this.renderer.domElement;
    el.addEventListener('pointerdown', (e) => {
      if (e.button === 0) this.down = { x: e.clientX, y: e.clientY };
      this.gizmoUsed = false; // the gizmo's own pointerdown listener (added later) sets it on a handle
    });
    el.addEventListener('pointerup', (e) => {
      if (e.button !== 0 || !this.down) return;
      const moved = Math.hypot(e.clientX - this.down.x, e.clientY - this.down.y);
      this.down = null;
      if (moved < CLICK_PX && !this.gizmoUsed) this.click(e.clientX, e.clientY);
    });
    el.addEventListener('pointermove', (e) => { this.pointer = { x: e.clientX, y: e.clientY }; this.requestCursor(); });
    el.addEventListener('pointerleave', () => { this.pointer = null; this.cb.onCursor?.(null); });

    this.initGizmo();

    new ResizeObserver(() => this.resize()).observe(container);
    this.resize();
    this.setView('iso');
  }

  // ---- frame and camera ----

  resize() {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(w, h);
    this.updateFrustum();
  }

  updateFrustum() {
    const { clientWidth: w, clientHeight: h } = this.container;
    const aspect = Math.max(1, w) / Math.max(1, h);
    const c = this.camera;
    c.top = this.halfHeight; c.bottom = -this.halfHeight;
    c.right = this.halfHeight * aspect; c.left = -c.right;
    c.updateProjectionMatrix();
    this.requestRender();
  }

  requestRender() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = null;
      this.renderer.render(this.scene, this.camera);
      this.placeMeasureLabel();
      this.cb.onOrient?.(this.orientation());
    });
  }

  /** 016: what the view cube needs. `matrix` is F · R · B (column-major, for CSS matrix3d); `toCamera`, `up` and
   *  `right` are model directions (target to camera, screen up, screen right). */
  orientation() {
    this.camera.updateMatrixWorld();
    const rot = new THREE.Matrix4().extractRotation(this.camera.matrixWorldInverse);
    const matrix = FLIP_Y.clone().multiply(rot).multiply(CUBE_BASIS).elements;
    const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0).normalize();
    const up = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 1).normalize();
    const toCamera = this.camera.position.clone().sub(this.controls.target).normalize();
    return { matrix, toCamera: toCamera.toArray(), up: up.toArray(), right: right.toArray() };
  }

  bounds() {
    this.scene.updateMatrixWorld(true); // the part groups have manual matrices (joint preview, explode)
    const box = new THREE.Box3();
    for (const p of this.parts) box.expandByObject(p.mesh);
    for (const r of this.refs) if (r.mesh.visible) box.expandByObject(r.mesh);
    return box;
  }

  fit() {
    const box = this.bounds();
    if (box.isEmpty()) return;
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const { clientWidth: w, clientHeight: h } = this.container;
    const aspect = Math.max(1, w) / Math.max(1, h);
    this.halfHeight = (sphere.radius * 1.1) / Math.min(1, aspect);
    const dir = this.camera.position.clone().sub(this.controls.target).normalize();
    this.controls.target.copy(sphere.center);
    this.camera.position.copy(sphere.center).addScaledVector(dir, sphere.radius * 4);
    this.camera.near = sphere.radius * 0.01;
    this.camera.far = sphere.radius * 10;
    this.camera.zoom = 1;
    this.updateFrustum();
    this.controls.update();
    this.cb.onZoom?.(this.zoomPercent());
  }

  zoomPercent() { return Math.round(this.camera.zoom * 100); }

  zoomBy(f) {
    this.camera.zoom = Math.min(100, Math.max(0.05, this.camera.zoom * f));
    this.camera.updateProjectionMatrix();
    this.requestRender();
    this.cb.onZoom?.(this.zoomPercent());
  }

  setView(name) {
    const dir = VIEW_DIRS[name];
    if (!dir) return;
    this.view = name;
    const dist = Math.max(this.camera.position.distanceTo(this.controls.target), this.radius * 4);
    this.camera.position.copy(this.controls.target).addScaledVector(dir, dist);
    this.camera.lookAt(this.controls.target);
    this.controls.update();
    this.requestRender();
  }

  // After the user orbits, the view is no longer the preset; tell the page so the preset button is released.
  checkPreset() {
    if (!this.view) return;
    const dir = this.camera.position.clone().sub(this.controls.target).normalize();
    if (dir.angleTo(VIEW_DIRS[this.view]) > 0.01) {
      this.view = null;
      this.cb.onViewChanged?.(null);
    }
  }

  // ---- scene ----

  setScene(scene, { fit }) {
    this.detachGizmo();
    this.clearHighlight();
    this.clearMeasure();
    this.clearIsolate(); // 021 R8: app.js isolates again when the pair is still in the new scene
    this.showJointAxis(null);
    for (const p of this.parts) disposeTree(p.group); // replaced meshes are disposed (R6)
    for (const r of this.refs) disposeTree(r.mesh);
    this.parts = [];
    this.previewMats = null;
    for (const part of scene.parts) this.parts.push(this.buildPart(part));
    this.refs = (scene.references ?? []).filter((r) => r.mesh).map((r) => this.buildReference(r));
    const box = this.bounds();
    this.radius = box.isEmpty() ? 50 : box.getBoundingSphere(new THREE.Sphere()).radius;
    this.buildGrid(box);
    this.applyMatrices(); // a new scene keeps the explode value (014 R3)
    this.applyDisplay();
    if (fit) this.fit();
    else {
      this.camera.near = this.radius * 0.01;
      this.camera.far = Math.max(this.camera.far, this.camera.position.distanceTo(this.controls.target) + this.radius * 6);
      this.camera.updateProjectionMatrix();
    }
    this.requestRender();
  }

  buildPart(part) {
    const m = part.mesh;
    const position = decode(m.vertices, Float32Array);
    const index = decode(m.triangles, Uint32Array);
    const faceIndex = decode(m.face_index, Uint32Array);
    const edgePts = decode(m.edge_points, Float32Array);
    const edgeOff = decode(m.edge_offsets, Uint32Array);

    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.BufferAttribute(position, 3));
    geom.setIndex(new THREE.BufferAttribute(index, 1));
    geom.computeVertexNormals(); // vertices are per face, so normals stay sharp at the edges
    geom.computeBoundingSphere();
    const mat = new THREE.MeshStandardMaterial({
      color: part.color, roughness: 0.75, metalness: 0, side: THREE.DoubleSide,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
    });
    const mesh = new THREE.Mesh(geom, mat);
    mesh.userData.part = part.name;

    const seg = [];
    for (let e = 0; e < part.edges.length; e++) {
      if (part.edges[e].seam) continue;
      for (let i = edgeOff[e]; i + 1 < edgeOff[e + 1]; i++) {
        seg.push(edgePts[3 * i], edgePts[3 * i + 1], edgePts[3 * i + 2], edgePts[3 * i + 3], edgePts[3 * i + 4], edgePts[3 * i + 5]);
      }
    }
    const lineGeom = new THREE.BufferGeometry();
    lineGeom.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3));
    const lines = new THREE.LineSegments(lineGeom, new THREE.LineBasicMaterial({ color: EDGE, transparent: true }));

    const group = new THREE.Group();
    group.matrixAutoUpdate = false; // the joint preview sets the matrix (005 R7)
    group.add(mesh, lines);
    this.root.add(group);
    return { name: part.name, data: part, group, mesh, lines, faceIndex, edgePts, edgeOff };
  }

  buildReference(ref) {
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.BufferAttribute(decode(ref.mesh.vertices, Float32Array), 3));
    geom.setIndex(new THREE.BufferAttribute(decode(ref.mesh.triangles, Uint32Array), 1));
    geom.computeVertexNormals();
    geom.computeBoundingSphere();
    const mat = new THREE.MeshStandardMaterial({
      color: REFERENCE, roughness: 0.9, metalness: 0, side: THREE.DoubleSide, transparent: true, opacity: 0.5,
      depthWrite: false, // blended over the parts, depth-tested against them
    });
    const mesh = new THREE.Mesh(geom, mat);
    mesh.renderOrder = 1; // after the opaque parts
    mesh.userData.reference = ref.name;
    mesh.visible = !this.hiddenRefs.has(ref.name) && !this.isolated;
    this.root.add(mesh);
    return { name: ref.name, mesh, data: ref };
  }

  setReferenceVisible(name, visible) {
    const r = this.refs.find((q) => q.name === name);
    if (r) r.mesh.visible = visible && !this.isolated; // 021 R7: hidden while a pair is isolated
    if (!visible && this.highlightRef === name) this.clearHighlight();
    this.requestRender();
  }

  buildGrid(box) {
    if (this.grid) disposeTree(this.grid);
    const size = box.isEmpty() ? new THREE.Vector3(100, 100, 0) : box.getSize(new THREE.Vector3());
    const span = Math.max(size.x, size.y, 10) * 2;
    const step = 10 ** Math.floor(Math.log10(span / 10)); // about 10-100 cells
    const cells = Math.ceil(span / step / 2) * 2;
    this.grid = new THREE.GridHelper(cells * step, cells, 0xc9ced6, 0xdfe2e7);
    this.grid.rotation.x = Math.PI / 2; // GridHelper lies in XZ; the model floor is XY
    const c = box.isEmpty() ? new THREE.Vector3() : box.getCenter(new THREE.Vector3());
    this.grid.position.set(Math.round(c.x / step) * step, Math.round(c.y / step) * step, box.isEmpty() ? 0 : box.min.z);
    this.grid.visible = this.gridOn;
    this.scene.add(this.grid);
  }

  setGrid(on) {
    this.gridOn = on;
    if (this.grid) this.grid.visible = on;
    this.requestRender();
  }

  setDisplay(mode) {
    this.display = mode;
    this.applyDisplay();
  }

  applyDisplay() {
    const x = this.display === 'xray';
    for (const p of this.parts) {
      const m = p.mesh.material;
      m.visible = this.display !== 'wireframe';
      m.transparent = x; m.opacity = x ? 0.25 : 1; m.depthWrite = !x;
      p.lines.material.depthTest = !x; p.lines.material.opacity = x ? 0.7 : 1;
      if (this.isolated?.has(p.name)) { // 021 R7: see-through in every display mode
        m.visible = true; m.transparent = true; m.opacity = ISOLATED_OPACITY; m.depthWrite = false;
      }
      m.needsUpdate = true; p.lines.material.needsUpdate = true;
    }
    for (const o of this.overlay.children) if (o.material && o.userData.followsDisplay) o.material.depthTest = !x;
    this.requestRender();
  }

  // ---- isolate a pair (spec 021 R7, R9) ----

  /** Only the parts in `names` are shown, see-through, with the shared shape `mesh` ({vertices, triangles},
   * base64) in magenta. Every other part, every reference and the BOM overlays are hidden. The camera stays. */
  isolate(names, mesh) {
    this.clearIsolate();
    this.detachGizmo();
    this.clearMeasure();
    this.isolated = new Set(names);
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.BufferAttribute(decode(mesh.vertices, Float32Array), 3));
    geom.setIndex(new THREE.BufferAttribute(decode(mesh.triangles, Uint32Array), 1));
    geom.computeVertexNormals();
    this.overlap = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({
      color: OVERLAP, roughness: 0.6, metalness: 0, side: THREE.DoubleSide,
    }));
    this.overlap.renderOrder = -1; // drawn before the see-through parts, so they blend over it
    this.scene.add(this.overlap); // not under root: never picked
    this.applyIsolate();
  }

  clearIsolate() {
    if (!this.isolated) return;
    this.isolated = null;
    if (this.overlap) disposeTree(this.overlap);
    this.overlap = null;
    this.applyIsolate();
  }

  applyIsolate() {
    const on = this.isolated;
    for (const p of this.parts) p.group.visible = !on || on.has(p.name);
    for (const r of this.refs) r.mesh.visible = !on && !this.hiddenRefs.has(r.name);
    for (const m of this.secondary ?? []) m.visible = !on;
    // A highlight can hang in the overlay (after the gizmo let it go): show it only on a shown part (code review 2).
    if (this.highlight) this.highlight.visible = !on || (!this.highlightRef && on.has(this.highlightPart));
    this.applyDisplay();
  }

  /** The part meshes that can be hit: all, or the isolated pair. */
  shownMeshes() {
    return this.parts.filter((p) => !this.isolated || this.isolated.has(p.name)).map((p) => p.mesh);
  }

  // ---- picking ----

  ndc(x, y) {
    const r = this.renderer.domElement.getBoundingClientRect();
    return new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
  }

  hit(x, y, withRefs = false) {
    this.raycaster.setFromCamera(this.ndc(x, y), this.camera);
    // A hidden reference is never picked (006 R6).
    const refs = withRefs ? this.refs.filter((r) => r.mesh.visible).map((r) => r.mesh) : [];
    return this.raycaster.intersectObjects([...this.shownMeshes(), ...refs], false)[0] ?? null;
  }

  toScreen(v) {
    const r = this.renderer.domElement.getBoundingClientRect();
    const p = v.clone().project(this.camera);
    return { x: r.left + ((p.x + 1) / 2) * r.width, y: r.top + ((1 - p.y) / 2) * r.height };
  }

  click(x, y) {
    if (this.pickLocked) return; // an unsaved joint preview (005 R8)
    if (this.tool === 'measure') return this.measureClick(x, y);
    if (GIZMO_TOOLS.has(this.tool)) {
      // Move, Rotate and Scale act on a whole part: a click picks the part under the pointer.
      const h = this.hit(x, y);
      if (h) this.cb.onPick?.({ kind: 'part', part: this.parts.find((p) => p.mesh === h.object).name, index: null });
      return;
    }
    if (this.tool !== 'select') return;
    if (this.pickMode === 'edge') return this.cb.onPick?.(this.pickEdge(x, y));
    const h = this.hit(x, y, this.pickMode === 'part');
    if (!h) return this.cb.onPick?.(null);
    if (h.object.userData.reference) return this.cb.onPick?.({ kind: 'reference', name: h.object.userData.reference });
    const part = this.parts.find((p) => p.mesh === h.object);
    if (this.pickMode === 'part') return this.cb.onPick?.({ kind: 'part', part: part.name, index: null });
    this.cb.onPick?.({ kind: 'face', part: part.name, index: part.faceIndex[h.faceIndex] });
  }

  // Nearest drawn edge within EDGE_PX of the pointer that is not hidden behind a surface.
  pickEdge(x, y) {
    const cands = [];
    const a = new THREE.Vector3(), b = new THREE.Vector3();
    this.scene.updateMatrixWorld(true);
    for (const p of this.parts) {
      if (this.isolated && !this.isolated.has(p.name)) continue; // 021 R9: a hidden part has no edges to pick
      const world = p.group.matrixWorld; // an exploded part is drawn at its offset (014 R4)
      for (let e = 0; e < p.data.edges.length; e++) {
        if (p.data.edges[e].seam) continue;
        let best = null;
        for (let i = p.edgeOff[e]; i + 1 < p.edgeOff[e + 1]; i++) {
          a.fromArray(p.edgePts, 3 * i).applyMatrix4(world); b.fromArray(p.edgePts, 3 * i + 3).applyMatrix4(world);
          const sa = this.toScreen(a), sb = this.toScreen(b);
          const dx = sb.x - sa.x, dy = sb.y - sa.y;
          const len2 = dx * dx + dy * dy;
          const t = len2 ? Math.min(1, Math.max(0, ((x - sa.x) * dx + (y - sa.y) * dy) / len2)) : 0;
          const d = Math.hypot(sa.x + t * dx - x, sa.y + t * dy - y);
          if (d <= EDGE_PX && (!best || d < best.d)) best = { d, point: a.clone().lerp(b, t) };
        }
        if (best) cands.push({ ...best, depth: best.point.clone().project(this.camera).z, part: p.name, index: e });
      }
    }
    // Nearest on screen first; edges that overlap on screen (within half a pixel) go front to back, so in X-ray
    // and Wireframe the front edge wins. Every candidate within EDGE_PX is checked: no cut-off (002 review, 5).
    cands.sort((u, v) => (Math.round(u.d * 2) - Math.round(v.d * 2)) || (u.depth - v.depth));
    const seeThrough = this.display !== 'shaded' || !!this.isolated; // 021 R7: the isolated pair is see-through
    for (const c of cands) {
      if (seeThrough || this.edgeVisible(c.point)) return { kind: 'edge', part: c.part, index: c.index };
    }
    return null;
  }

  edgeVisible(point) {
    const s = this.toScreen(point);
    this.raycaster.setFromCamera(this.ndc(s.x, s.y), this.camera);
    const ray = this.raycaster.ray;
    const along = point.clone().sub(ray.origin).dot(ray.direction);
    const h = this.raycaster.intersectObjects(this.shownMeshes(), false)[0];
    return !h || h.distance >= along - this.radius * 0.003;
  }

  requestCursor() {
    if (this.cursorFrame) return;
    this.cursorFrame = requestAnimationFrame(() => {
      this.cursorFrame = null;
      if (!this.pointer) return;
      const h = this.hit(this.pointer.x, this.pointer.y);
      this.cb.onCursor?.(h ? h.point : null);
    });
  }

  // ---- highlight (R8, R9) ----

  /** 013 R3: a lighter highlight on the other parts of a BOM line. Each hangs under its part's group, so it moves
   * with the part. */
  showSecondary(names) {
    for (const m of this.secondary ?? []) {
      m.parent?.remove(m);
      m.geometry.dispose();
      m.material.dispose();
    }
    this.secondary = [];
    for (const name of names) {
      const p = this.parts.find((q) => q.name === name);
      if (!p) continue;
      const geom = new THREE.BufferGeometry();
      geom.setAttribute('position', p.mesh.geometry.getAttribute('position'));
      geom.setIndex(new THREE.BufferAttribute(p.mesh.geometry.index.array, 1));
      const mesh = new THREE.Mesh(geom, new THREE.MeshBasicMaterial({
        color: pickColor(p.data.color), side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -1,
        polygonOffsetUnits: -4, transparent: true, opacity: 0.45,
      }));
      mesh.userData.secondary = name;
      mesh.visible = !this.isolated; // 021 R7: hidden while a pair is isolated, back after
      p.group.add(mesh);
      this.secondary.push(mesh);
    }
    this.requestRender();
  }

  secondaryParts() {
    return (this.secondary ?? []).filter((m) => m.parent).map((m) => m.userData.secondary);
  }

  clearHighlight() {
    if (this.highlight) disposeTree(this.highlight);
    this.highlight = null;
    this.requestRender();
  }

  showSelection(sel) {
    this.clearHighlight();
    this.highlightRef = null;
    if (sel?.kind === 'reference') {
      const r = this.refs.find((q) => q.name === sel.name);
      this.highlightPart = null;
      if (!r || !r.mesh.visible) return;
      this.highlightRef = r.name;
      const mesh = new THREE.Mesh(r.mesh.geometry.clone(), new THREE.MeshBasicMaterial({
        color: PICK, side: THREE.DoubleSide, transparent: true, opacity: 0.45, depthWrite: false,
      }));
      mesh.renderOrder = 2;
      this.highlight = mesh;
      (this.gizmo?.kind === 'reference' && this.gizmo.part === r.name ? this.gizmo.inner : this.overlay).add(mesh);
      this.requestRender();
      return;
    }
    const p = sel && this.parts.find((q) => q.name === sel.part);
    this.highlightPart = p?.name ?? null;
    if (!p) return;
    const group = new THREE.Group();
    const fill = () => new THREE.MeshBasicMaterial({
      color: pickColor(p.data.color), side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4,
      transparent: true, opacity: 0.85,
    });
    if (sel.kind === 'part' || sel.kind === 'face') {
      const geom = new THREE.BufferGeometry();
      geom.setAttribute('position', p.mesh.geometry.getAttribute('position'));
      const src = p.mesh.geometry.index.array;
      if (sel.kind === 'part') geom.setIndex(new THREE.BufferAttribute(src, 1));
      else {
        const idx = [];
        for (let t = 0; t < p.faceIndex.length; t++) {
          if (p.faceIndex[t] === sel.index) idx.push(src[3 * t], src[3 * t + 1], src[3 * t + 2]);
        }
        geom.setIndex(idx);
      }
      group.add(new THREE.Mesh(geom, fill()));
    } else if (sel.kind === 'edge') {
      const path = new THREE.CurvePath();
      const a = new THREE.Vector3(), b = new THREE.Vector3();
      for (let i = p.edgeOff[sel.index]; i + 1 < p.edgeOff[sel.index + 1]; i++) {
        path.add(new THREE.LineCurve3(a.fromArray(p.edgePts, 3 * i).clone(), b.fromArray(p.edgePts, 3 * i + 3).clone()));
      }
      if (path.curves.length) {
        const tube = new THREE.TubeGeometry(path, Math.max(8, path.curves.length * 2), this.radius * 0.006, 8, false);
        const mesh = new THREE.Mesh(tube, new THREE.MeshBasicMaterial({ color: PICK_LINE }));
        mesh.userData.followsDisplay = true;
        group.add(mesh);
      }
    }
    this.highlight = group;
    group.visible = !this.isolated || this.isolated.has(p.name); // 021: no highlight on a hidden part
    // With the gizmo on this part, the highlight moves with it; else it hangs under the part's group, so it moves
    // with the explode offset (014 R3).
    (this.gizmo?.kind === 'part' && this.gizmo.part === p.name ? this.gizmo.inner : p.group).add(group);
    this.applyDisplay();
  }

  // ---- gizmo: move, rotate, scale (spec 004 R9) ----
  //
  // A placement is T(c + move) · Rz · Ry · Rx · S · T(−c), with c the part's bbox center before placement. The
  // pivot Object3D carries T(c + move) · R · S (Euler order "ZYX" is Rz · Ry · Rx). The shown mesh is already
  // placed, so it hangs under the pivot through the inverse of the pivot's start matrix: at the start nothing
  // moves, and during a drag the mesh shows exactly the placement the pivot describes.

  initGizmo() {
    const tc = new TransformControls(this.camera, this.renderer.domElement);
    tc.setSpace('world');
    tc.addEventListener('change', () => this.requestRender());
    tc.addEventListener('dragging-changed', (e) => { this.controls.enabled = !e.value; });
    tc.addEventListener('mouseDown', () => {
      this.gizmoUsed = true;
      this.gizmoCancelled = false;
      if (this.gizmo) this.gizmo.start = this.readPlacement(); // snap changes only what this drag changes
    });
    tc.addEventListener('objectChange', () => this.snapPivot());
    tc.addEventListener('mouseUp', () => {
      this.controls.enabled = true;
      if (!this.gizmoCancelled && this.gizmo) this.cb.onPlacement?.(this.gizmo.part, this.readPlacement(), this.gizmo.kind);
    });
    this.scene.add(tc.getHelper());
    this.tc = tc;
    // Capture phase, so the page's own Esc (clear selection, close panels) does not also run.
    window.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || !tc.dragging) return;
      e.preventDefault();
      e.stopPropagation();
      this.cancelDrag();
    }, true);
  }

  cancelDrag() {
    this.tc.reset(); // back to the start of this drag
    this.gizmoCancelled = true;
    this.tc.dragging = false; // ends the drag (no mouseUp, so nothing is sent) and turns orbit back on
    this.tc.axis = null;
    this.controls.enabled = true;
    this.requestRender();
  }

  /** mode: 'move' | 'rotate' | 'scale' | null. placement: {move?, rotate?, scale?}; center: c (model mm).
   * kind: 'part', or 'reference' (006 R7: a reference's mesh hangs under the pivot the same way). */
  setGizmo(mode, partName, placement, center, snap, kind = 'part') {
    if (this.tc.dragging) return;
    this.detachGizmo();
    const found = mode && center && (kind === 'reference' ? this.refs : this.parts).find((q) => q.name === partName);
    if (!found || (kind === 'reference' && !found.mesh.visible)) return;
    const obj = kind === 'reference' ? found.mesh : found.group;
    const pivot = new THREE.Object3D();
    pivot.rotation.order = 'ZYX';
    const c = new THREE.Vector3(...center);
    setPivot(pivot, c, placement);
    pivot.updateMatrixWorld(true);
    const inner = new THREE.Group();
    inner.matrixAutoUpdate = false;
    inner.matrix.copy(pivot.matrixWorld).invert();
    pivot.add(inner);
    this.scene.add(pivot);
    inner.add(obj);
    const lit = kind === 'reference' ? this.highlightRef : this.highlightPart;
    if (this.highlight && lit === found.name) inner.add(this.highlight);
    this.gizmo = { part: found.name, kind, obj, pivot, inner, c, snap, placement: { ...IDENTITY, ...placement } };
    this.tc.setMode(mode === 'move' ? 'translate' : mode);
    // Move snap is applied in snapPivot: TransformControls would round the world position c + move, not the move.
    this.tc.setTranslationSnap(null);
    this.tc.setRotationSnap(snap ? Math.PI / 12 : null);
    this.tc.setScaleSnap(snap ? 0.1 : null);
    this.tc.attach(pivot);
    this.requestRender();
  }

  detachGizmo() {
    const g = this.gizmo;
    this.controls.enabled = true; // orbit always comes back
    if (!g) return;
    if (this.tc.dragging) this.cancelDrag();
    this.tc.detach();
    this.root.add(g.obj);
    if (this.highlight?.parent === g.inner) this.overlay.add(this.highlight);
    g.pivot.removeFromParent();
    this.gizmo = null;
    this.requestRender();
  }

  /** The pivot as a placement: {move, rotate (degrees), scale}. A value the pivot still has from the scene's
   * placement comes back as that exact number; a changed one is rounded (float noise from the matrices). */
  readPlacement() {
    const { pivot, c, placement } = this.gizmo;
    const r = pivot.rotation;
    const read = (field, now, step) => now.map((v, i) => {
      const was = placement[field][i];
      return Math.abs(v - was) < 1e-9 * Math.max(1, Math.abs(was)) ? was : roundTo(v, step);
    });
    return {
      move: read('move', pivot.position.clone().sub(c).toArray(), 1e-4),
      rotate: read('rotate', [r.x, r.y, r.z].map((v) => v * DEG), 1e-4),
      scale: read('scale', pivot.scale.toArray(), 1e-5),
    };
  }

  /** Snap only what the current drag changes (its mode and handle axes); every other value stays exact. */
  snapPivot() {
    const g = this.gizmo;
    if (g?.snap && g.start) {
      const now = this.readPlacement();
      const keep = { ...g.start };
      const axes = this.tc.axis ?? '';
      const on = (i) => axes.includes('XYZ'[i]);
      if (this.tc.mode === 'translate') keep.move = now.move.map((v, i) => (on(i) ? roundTo(v, 1) : g.start.move[i]));
      else if (this.tc.mode === 'rotate') {
        // A world-axis turn can change all three Euler angles: snap the ones that moved.
        keep.rotate = now.rotate.map((v, i) => (Math.abs(v - g.start.rotate[i]) > 1e-6 ? roundTo(v, 15) : g.start.rotate[i]));
      } else if (this.tc.mode === 'scale') {
        keep.scale = now.scale.map((v, i) => (on(i) ? Math.max(0.1, roundTo(v, 0.1)) : g.start.scale[i]));
      }
      setPivot(g.pivot, g.c, keep);
    }
    this.requestRender();
  }

  // ---- measure (R11) ----

  clearMeasure() {
    for (const o of [...this.overlay.children]) if (o.userData.measure) disposeTree(o);
    this.measurePts = [];
    if (this.measureLabel) this.measureLabel.hidden = true;
    this.cb.onMeasure?.(null);
    this.requestRender();
  }

  measureClick(x, y) {
    const h = this.hit(x, y);
    if (!h) return; // a click on empty space does nothing
    if (this.measurePts.length === 2) this.clearMeasure();
    this.measurePts.push(h.point.clone());
    const dot = new THREE.Mesh(new THREE.SphereGeometry(this.radius * 0.012, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0x1f5fd6, depthTest: false }));
    dot.position.copy(h.point); dot.renderOrder = 10; dot.userData.measure = true;
    this.overlay.add(dot);
    if (this.measurePts.length === 2) {
      const [p, q] = this.measurePts;
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([p, q]),
        new THREE.LineBasicMaterial({ color: 0x1f5fd6, depthTest: false }));
      line.renderOrder = 10; line.userData.measure = true;
      this.overlay.add(line);
      const d = q.clone().sub(p);
      this.cb.onMeasure?.({ distance: d.length(), dx: d.x, dy: d.y, dz: d.z, mid: p.clone().lerp(q, 0.5) });
    } else this.cb.onMeasure?.({ first: h.point.clone() });
    this.requestRender();
  }

  placeMeasureLabel() {
    if (!this.measureLabel || this.measurePts.length !== 2) return;
    const mid = this.measurePts[0].clone().lerp(this.measurePts[1], 0.5);
    const s = this.toScreen(mid);
    const r = this.container.getBoundingClientRect();
    this.measureLabel.style.left = `${s.x - r.left}px`;
    this.measureLabel.style.top = `${s.y - r.top}px`;
  }

  setTool(tool) {
    this.tool = tool;
    if (tool !== 'measure') this.clearMeasure();
  }

  // ---- joint preview (spec 005 R7) ----

  /** mats: {part: THREE.Matrix4} = F_preview · F⁻¹ (the shown meshes are already in pose F); null = identity. */
  setPartMatrices(mats) {
    this.previewMats = mats;
    this.applyMatrices();
  }

  // ---- exploded view (spec 014 R2) ----

  setExplode(t) {
    this.explode = t;
    this.applyMatrices();
  }

  /** Each part group matrix is T(offset) · preview. The offsets come from the posed boxes (preview applied, no
   * offset), computed again on every call, so they never drift. */
  applyMatrices() {
    const posed = this.parts.map((p) => {
      const m = this.previewMats?.[p.name] ?? new THREE.Matrix4();
      if (!p.mesh.geometry.boundingBox) p.mesh.geometry.computeBoundingBox();
      return { p, m, box: p.mesh.geometry.boundingBox.clone().applyMatrix4(m) };
    });
    const all = new THREE.Box3();
    for (const q of posed) all.union(q.box);
    const c = all.getCenter(new THREE.Vector3());
    this.offsets = {};
    for (const { p, m, box } of posed) {
      const d = box.getCenter(new THREE.Vector3()).sub(c);
      const off = this.explode > 0 && d.length() >= 0.5 ? d.multiplyScalar(this.explode * EXPLODE_K) : new THREE.Vector3();
      this.offsets[p.name] = off.toArray();
      p.group.matrix.makeTranslation(off.x, off.y, off.z).multiply(m);
      p.group.matrixWorldNeedsUpdate = true;
    }
    this.requestRender();
  }

  /** The selected joint's axis: a line through `origin` along `dir` (world mm), or none. */
  showJointAxis(origin, dir) {
    if (this.jointAxis) disposeTree(this.jointAxis);
    this.jointAxis = null;
    if (origin) {
      const half = Math.max(this.radius * 0.6, 10);
      const pts = [origin.clone().addScaledVector(dir, -half), origin.clone().addScaledVector(dir, half)];
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({ color: 0x1f5fd6, depthTest: false }));
      line.renderOrder = 10;
      this.jointAxis = line;
      this.overlay.add(line);
    }
    this.requestRender();
  }

  // ---- test and debug hooks ----

  pointOnScreen(xyz) { return this.toScreen(new THREE.Vector3(...xyz)); }

  faceCenterOnScreen(partName, index) {
    const p = this.parts.find((q) => q.name === partName);
    return this.pointOnScreen(p.data.faces[index].center);
  }

  /** 014 tests: a face center or an edge's middle point where the part is drawn now (explode and preview). */
  shownFaceCenterOnScreen(partName, index) {
    const p = this.parts.find((q) => q.name === partName);
    this.scene.updateMatrixWorld(true);
    return this.toScreen(new THREE.Vector3(...p.data.faces[index].center).applyMatrix4(p.group.matrixWorld));
  }

  shownEdgePointOnScreen(partName, index) {
    const p = this.parts.find((q) => q.name === partName);
    this.scene.updateMatrixWorld(true);
    const i = p.edgeOff[index], j = p.edgeOff[index + 1] - 1;
    const a = new THREE.Vector3().fromArray(p.edgePts, 3 * i), b = new THREE.Vector3().fromArray(p.edgePts, 3 * j);
    return this.toScreen(a.lerp(b, 0.5).applyMatrix4(p.group.matrixWorld));
  }

  partMatrices() {
    return Object.fromEntries(this.parts.map((p) => [p.name, p.group.matrix.toArray()]));
  }

  /** Every part's shown box projected on screen, inside the canvas? (014 R6) */
  partsInView() {
    this.scene.updateMatrixWorld(true);
    const r = this.renderer.domElement.getBoundingClientRect();
    return this.parts.every((p) => {
      const b = new THREE.Box3().setFromObject(p.mesh, true);
      for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) {
        const s = this.toScreen(new THREE.Vector3(x, y, z));
        if (s.x < r.left - 1 || s.x > r.right + 1 || s.y < r.top - 1 || s.y > r.bottom + 1) return false;
      }
      return true;
    });
  }

  /** A point on a reference's front lower side, to click it in tests (006 R6.a). */
  referencePointOnScreen(name) {
    const r = this.refs.find((q) => q.name === name);
    const b = r.data.bbox;
    return this.pointOnScreen([(b.min[0] + b.max[0]) / 2, b.min[1], b.min[2] + 0.2 * b.size[2]]);
  }

  /** Show a placement on the gizmo's part without a drag (R6.a preview check). */
  previewPlacement(placement) {
    setPivot(this.gizmo.pivot, this.gizmo.c, placement);
    this.requestRender();
  }

  /** World bbox of a part's (or a reference's) shown mesh (with a gizmo preview), as {min, max}. */
  partBox(partName) {
    const p = this.parts.find((q) => q.name === partName) ?? this.refs.find((q) => q.name === partName);
    this.scene.updateMatrixWorld(true); // force: the gizmo's inner group has a manual matrix
    const box = new THREE.Box3().setFromObject(p.mesh, true);
    return { min: box.min.toArray(), max: box.max.toArray() };
  }

  /** Screen point at pivot + t · (gizmo size) along a direction, to aim at a gizmo handle. */
  gizmoPointOnScreen(dir, t) {
    const cam = this.camera;
    const size = ((cam.top - cam.bottom) / cam.zoom) * this.tc.size / 4; // as TransformControlsGizmo scales
    const w = this.gizmo.pivot.getWorldPosition(new THREE.Vector3());
    return this.toScreen(w.addScaledVector(new THREE.Vector3(...dir).normalize(), t * size));
  }

  viewDirection() {
    return this.camera.getWorldDirection(new THREE.Vector3()).toArray();
  }

  /** 021 tests: the shown part and reference names, the part surface opacities, and the overlap mesh. */
  isolateState() {
    const shown = (o) => { for (let q = o; q; q = q.parent) if (!q.visible) return false; return true; };
    const parts = this.parts.filter((p) => shown(p.mesh));
    return {
      parts: parts.map((p) => p.name),
      references: this.refs.filter((r) => shown(r.mesh)).map((r) => r.name),
      opacity: Object.fromEntries(parts.map((p) => [p.name, p.mesh.material.visible ? p.mesh.material.opacity : 0])),
      overlap: !!this.overlap?.parent,
      overlapColor: this.overlap ? `#${this.overlap.material.color.getHexString()}` : null,
      overlapBox: this.overlap ? new THREE.Box3().setFromObject(this.overlap).getSize(new THREE.Vector3()).toArray() : null,
      secondary: (this.secondary ?? []).filter((m) => m.parent && shown(m)).map((m) => m.userData.secondary),
      highlight: this.highlight ? shown(this.highlight) : null,
      camera: this.camera.matrixWorld.toArray().concat([this.camera.zoom]),
    };
  }
}
