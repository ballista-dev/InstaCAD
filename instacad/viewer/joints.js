// Joint pose math (spec 005), the browser twin of instacad/joints.py. No imports.
// Matrices are Float64Array(16), column-major (element row r, column c at index c*4 + r),
// the layout of Three.js Matrix4.fromArray / .elements. Column vectors: F_C = F_P · J.

const identity = () => { const m = new Float64Array(16); m[0] = m[5] = m[10] = m[15] = 1; return m; };

function mul(a, b) {
  const out = new Float64Array(16);
  for (let c = 0; c < 4; c++)
    for (let r = 0; r < 4; r++) {
      let s = 0;
      for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
      out[c * 4 + r] = s;
    }
  return out;
}

const unit = (a) => { const n = Math.hypot(a[0], a[1], a[2]); return [a[0] / n, a[1] / n, a[2] / n]; };

export function translation(v) { const m = identity(); m[12] = v[0]; m[13] = v[1]; m[14] = v[2]; return m; }

// Rodrigues, right-hand rule, deg degrees about unit axis a through the origin.
export function rotationAboutAxis(axis, deg) {
  const [x, y, z] = unit(axis);
  const t = deg * Math.PI / 180, c = Math.cos(t), s = Math.sin(t), v = 1 - c;
  const m = identity();
  m[0] = c + x * x * v;     m[4] = x * y * v - z * s; m[8] = x * z * v + y * s;
  m[1] = y * x * v + z * s; m[5] = c + y * y * v;     m[9] = y * z * v - x * s;
  m[2] = z * x * v - y * s; m[6] = z * y * v + x * s; m[10] = c + z * z * v;
  return m;
}

export function jointMatrix(joint, value) {
  if (joint.type === "fixed") return identity();
  if (joint.type === "hinge") {
    const o = joint.origin;
    return mul(mul(translation(o), rotationAboutAxis(joint.axis, value)), translation([-o[0], -o[1], -o[2]]));
  }
  if (joint.type === "slider") { const a = unit(joint.axis); return translation([a[0] * value, a[1] * value, a[2] * value]); }
  throw new Error(`unknown joint type ${joint.type}`);
}

// values (optional) overrides each joint's own value. Returns {part: Float64Array(16)}.
export function poseMatrices(parts, joints, values = {}) {
  const byChild = new Map();
  for (const [name, j] of Object.entries(joints)) byChild.set(j.child, [name, j]);
  const out = {};
  const resolve = (part, visiting) => {
    if (part in out) return out[part];
    if (!byChild.has(part)) return (out[part] = identity());
    if (visiting.has(part)) throw new Error(`joint cycle through part ${part}`);
    visiting.add(part);
    const [name, j] = byChild.get(part);
    const value = values && name in values ? values[name] : (j.value ?? 0);
    return (out[part] = mul(resolve(j.parent, visiting), jointMatrix(j, value)));
  };
  for (const p of parts) resolve(p, new Set());
  for (const j of Object.values(joints)) { resolve(j.parent, new Set()); resolve(j.child, new Set()); }
  return out;
}

// Per joint: its child and every part below it (depth-first).
export function movedParts(joints) {
  const children = new Map();
  for (const j of Object.values(joints)) {
    if (!children.has(j.parent)) children.set(j.parent, []);
    children.get(j.parent).push(j.child);
  }
  const below = (part, seen) => {
    if (seen.has(part)) throw new Error(`joint cycle through part ${part}`);
    seen.add(part);
    let res = [part];
    for (const c of children.get(part) || []) res = res.concat(below(c, seen));
    return res;
  };
  const out = {};
  for (const [name, j] of Object.entries(joints)) out[name] = below(j.child, new Set());
  return out;
}
