import {
  BufferAttribute, BufferGeometry, CanvasTexture, CatmullRomCurve3, Color, RepeatWrapping, SRGBColorSpace, Vector3,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export const v3 = (x, y, z) => new Vector3(x, y, z);
export const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const smooth = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
export const mix = (a, b, t) => a + (b - a) * t;

/* Repeatable random numbers, so a model looks the same on every visit. */
export function random(seed) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* Allocates a tube of `rings` cross-sections with `sides` vertices each. Fill it with writeRing. */
export function tubeGeometry(rings, sides, uvLength = 1) {
  const geometry = new BufferGeometry();
  const row = sides + 1;
  const uv = new Float32Array(rings * row * 2);
  const index = [];
  for (let i = 0; i < rings; i += 1) {
    for (let j = 0; j < row; j += 1) {
      uv.set([(i / (rings - 1)) * uvLength, j / sides], (i * row + j) * 2);
      if (i < rings - 1 && j < sides) {
        const a = i * row + j;
        index.push(a, a + 1, a + row, a + 1, a + row + 1, a + row);
      }
    }
  }
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(rings * row * 3), 3));
  geometry.setAttribute('normal', new BufferAttribute(new Float32Array(rings * row * 3), 3));
  geometry.setAttribute('uv', new BufferAttribute(uv, 2));
  geometry.setIndex(index);
  geometry.userData = { sides };
  return geometry;
}

/* `up` and `side` span the cross-section; angle 0 points along `up`. */
export function writeRing(geometry, ring, center, up, side, height, width) {
  const { sides } = geometry.userData;
  const position = geometry.attributes.position.array;
  const normal = geometry.attributes.normal.array;
  const h = Math.max(height, 1e-4);
  const w = Math.max(width, 1e-4);
  let k = ring * (sides + 1) * 3;
  for (let j = 0; j <= sides; j += 1) {
    const a = (j / sides) * Math.PI * 2;
    const c = Math.cos(a);
    const s = Math.sin(a);
    position[k] = center.x + up.x * c * h + side.x * s * w;
    position[k + 1] = center.y + up.y * c * h + side.y * s * w;
    position[k + 2] = center.z + up.z * c * h + side.z * s * w;
    let nx = up.x * c * w + side.x * s * h;
    let ny = up.y * c * w + side.y * s * h;
    let nz = up.z * c * w + side.z * s * h;
    const length = Math.hypot(nx, ny, nz) || 1;
    nx /= length; ny /= length; nz /= length;
    normal[k] = nx; normal[k + 1] = ny; normal[k + 2] = nz;
    k += 3;
  }
}

const TIP = 1e-3;

/* Tube along points. radius(t) returns a number or [height, width]. `up` steers which way "height" faces. */
export function sweep(points, radius, { rings = 14, sides = 8, up = v3(0, 1, 0.001), closed = false, uvLength = 1 } = {}) {
  const curve = new CatmullRomCurve3(points, closed, 'centripetal');
  const geometry = tubeGeometry(rings, sides, uvLength);
  const n = new Vector3();
  const b = new Vector3();
  for (let i = 0; i < rings; i += 1) {
    const t = i / (rings - 1);
    const at = closed ? t % 1 : t;
    const tangent = curve.getTangent(at);
    n.copy(up).addScaledVector(tangent, -up.dot(tangent));
    if (n.lengthSq() < 1e-6) n.set(1, 0, 0).addScaledVector(tangent, -tangent.x);
    n.normalize();
    b.crossVectors(tangent, n);
    const r = radius(t);
    writeRing(geometry, i, curve.getPoint(at), n, b, r[0] ?? r, r[1] ?? r);
  }
  return geometry;
}

/* A lock of hair or a flame: thick at the root, pointed at the tip. */
export const lock = (points, r, { flat = 1, rings = 9, sides = 6, up } = {}) => sweep(
  points,
  (t) => { const w = r * (Math.sin(Math.PI * (0.22 + 0.78 * t)) ** 0.8 + TIP); return [w * flat, w]; },
  { rings, sides, up },
);

/* Solid through cross-sections [z, y, halfWidth, topHeight, bottomHeight]; rounded box when power < 1. */
export function loft(sections, { sides = 20, rings = 28, power = 0.85 } = {}) {
  const curves = [0, 1, 2, 3, 4].map((k) => sections.map((s) => s[k]));
  const at = (values, t) => {
    const x = t * (values.length - 1);
    const i = Math.min(values.length - 2, Math.floor(x));
    const f = x - i;
    const p0 = values[Math.max(0, i - 1)]; const p1 = values[i];
    const p2 = values[i + 1]; const p3 = values[Math.min(values.length - 1, i + 2)];
    return p1 + 0.5 * f * (p2 - p0 + f * (2 * p0 - 5 * p1 + 4 * p2 - p3 + f * (3 * (p1 - p2) + p3 - p0)));
  };
  const geometry = tubeGeometry(rings, sides);
  const position = geometry.attributes.position.array;
  let k = 0;
  for (let i = 0; i < rings; i += 1) {
    const [z, y, w, top, bottom] = curves.map((c) => at(c, i / (rings - 1)));
    for (let j = 0; j <= sides; j += 1) {
      const a = (j / sides) * Math.PI * 2;
      const c = Math.cos(a);
      const s = Math.sin(a);
      const shape = (x) => Math.sign(x) * Math.abs(x) ** power;
      position[k] = -shape(s) * Math.max(w, TIP);
      position[k + 1] = y + shape(c) * Math.max(c > 0 ? top : bottom, TIP);
      position[k + 2] = z;
      k += 3;
    }
  }
  // Side is mirrored so that the faces point outwards along +z.
  geometry.computeVertexNormals();
  weldSeam(geometry, rings, sides);
  return geometry;
}

function weldSeam(geometry, rings, sides) {
  const n = geometry.attributes.normal;
  for (let i = 0; i < rings; i += 1) {
    const a = i * (sides + 1);
    const b = a + sides;
    const v = v3(n.getX(a) + n.getX(b), n.getY(a) + n.getY(b), n.getZ(a) + n.getZ(b)).normalize();
    n.setXYZ(a, v.x, v.y, v.z);
    n.setXYZ(b, v.x, v.y, v.z);
  }
}

/* Paints a root-to-tip colour ramp on a tube so many locks can share one material. */
export function ramp(geometry, from, to) {
  const a = new Color(from);
  const b = new Color(to);
  const c = new Color();
  const { uv } = geometry.attributes;
  const colors = new Float32Array(uv.count * 3);
  for (let i = 0; i < uv.count; i += 1) {
    c.lerpColors(a, b, uv.getX(i)).toArray(colors, i * 3);
  }
  geometry.setAttribute('color', new BufferAttribute(colors, 3));
  return geometry;
}

export const merge = (list) => {
  const merged = mergeGeometries(list);
  list.forEach((g) => g.dispose());
  return merged;
};

export function canvasTexture(width, height, draw, { color = true, repeat = [1, 1] } = {}) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext('2d'), width, height);
  const texture = new CanvasTexture(canvas);
  texture.wrapS = RepeatWrapping;
  texture.wrapT = RepeatWrapping;
  texture.repeat.set(...repeat);
  texture.anisotropy = 4;
  if (color) texture.colorSpace = SRGBColorSpace;
  return texture;
}

export function disposeTree(root) {
  root.traverse((node) => {
    node.geometry?.dispose();
    [].concat(node.material ?? []).forEach((material) => {
      Object.values(material).forEach((value) => { if (value?.isTexture) value.dispose(); });
      Object.values(material.uniforms ?? {}).forEach(({ value }) => { if (value?.isTexture) value.dispose(); });
      material.dispose();
    });
    if (node.isInstancedMesh) node.dispose();
  });
}
