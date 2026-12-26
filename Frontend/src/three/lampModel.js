/* Placeholder brass lamp and the smoke that comes out of it. */
import {
  BufferAttribute, BufferGeometry, Group, LatheGeometry, Mesh, MeshStandardMaterial, Points, ShaderMaterial,
  SphereGeometry, TorusGeometry, Vector2,
} from 'three';
import { canvasTexture, merge, mix, random, smooth, sweep, v3 } from './shapes';

/* Where the dragon leaves the lamp. */
export const SPOUT = v3(1.36, 0.98, 0.12);

function engraving() {
  return canvasTexture(512, 128, (ctx, w, h) => {
    ctx.fillStyle = '#909090';
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = '#303030';
    ctx.lineWidth = 5;
    for (let x = 0; x < w; x += 64) {
      ctx.beginPath(); ctx.arc(x + 32, h / 2, 22, 0, 7); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x, h / 2); ctx.quadraticCurveTo(x + 32, 0, x + 64, h / 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x, h / 2); ctx.quadraticCurveTo(x + 32, h, x + 64, h / 2); ctx.stroke();
    }
    ctx.fillStyle = '#303030';
    ctx.fillRect(0, 4, w, 5);
    ctx.fillRect(0, h - 9, w, 5);
  }, { color: false, repeat: [2, 1] });
}

const lathe = (profile, segments = 56) => new LatheGeometry(profile.map(([r, y]) => new Vector2(r, y)), segments);

export function buildLamp() {
  const brass = new MeshStandardMaterial({ color: '#d99a35', metalness: 0.92, roughness: 0.27 });
  const engraved = new MeshStandardMaterial({ color: '#c98a2c', metalness: 0.9, roughness: 0.36, bumpMap: engraving(), bumpScale: 3 });
  const gem = new MeshStandardMaterial({ color: '#1c9a8f', roughness: 0.12, metalness: 0.1, emissive: '#0b4f4b' });
  const lacquer = new MeshStandardMaterial({ color: '#a3241a', roughness: 0.3 });
  const lamp = new Group();

  lamp.add(new Mesh(merge([
    lathe([[0, 0], [0.56, 0], [0.58, 0.04], [0.5, 0.09], [0.3, 0.14], [0.2, 0.22], [0.2, 0.28], [0.32, 0.34]]),
    lathe([[0.3, 0.33], [0.62, 0.38], [0.82, 0.5], [0.875, 0.6]]),
    lathe([[0.875, 0.78], [0.8, 0.9], [0.62, 1], [0.4, 1.06], [0.36, 1.09]]),
    lathe([[0.42, 1.07], [0.43, 1.11], [0.36, 1.2], [0.2, 1.31], [0.07, 1.36], [0.06, 1.42]]),
    new SphereGeometry(0.085, 20, 14).translate(0, 1.48, 0),
    new TorusGeometry(0.4, 0.03, 10, 48).rotateX(Math.PI / 2).translate(0, 1.08, 0),
    new TorusGeometry(0.88, 0.026, 10, 64).rotateX(Math.PI / 2).translate(0, 0.6, 0),
    new TorusGeometry(0.88, 0.026, 10, 64).rotateX(Math.PI / 2).translate(0, 0.78, 0),
    // Spout, opening upwards at SPOUT.
    sweep([v3(0.6, 0.55, 0.02), v3(0.95, 0.52, 0.06), v3(1.2, 0.66, 0.1), v3(SPOUT.x, SPOUT.y, SPOUT.z)],
      (t) => mix(0.27, 0.115, smooth(0, 0.75, t)) + 0.055 * smooth(0.86, 1, t), { rings: 34, sides: 22, up: v3(0, 0, 1) }),
    // Handle with a curled thumb rest.
    sweep([v3(-0.74, 0.86, 0), v3(-1.12, 1.12, 0), v3(-1.42, 0.86, 0), v3(-1.3, 0.5, 0), v3(-0.95, 0.36, 0), v3(-0.6, 0.46, 0)],
      (t) => 0.055 + 0.03 * Math.sin(Math.PI * t), { rings: 44, sides: 14, up: v3(0, 0, 1) }),
    sweep([v3(-1.2, 1.06, 0), v3(-1.42, 1.22, 0), v3(-1.34, 1.38, 0), v3(-1.2, 1.32, 0), v3(-1.24, 1.24, 0)],
      (t) => mix(0.055, 0.03, t), { rings: 24, sides: 10, up: v3(0, 0, 1) }),
  ]), brass));
  lamp.add(new Mesh(lathe([[0.875, 0.6], [0.893, 0.69], [0.875, 0.78]], 72), engraved));
  lamp.add(new Mesh(new TorusGeometry(0.115, 0.075, 12, 24).rotateX(Math.PI / 2).scale(1, 0.4, 1).translate(SPOUT.x, SPOUT.y - 0.02, SPOUT.z), brass));

  const gems = [];
  for (let i = 0; i < 12; i += 1) {
    const a = (i / 12) * Math.PI * 2;
    gems.push(new SphereGeometry(0.042, 12, 10).translate(Math.sin(a) * 0.71, 0.96, Math.cos(a) * 0.71));
  }
  lamp.add(new Mesh(merge(gems), gem));
  lamp.add(new Mesh(new TorusGeometry(0.5, 0.028, 8, 48).rotateX(Math.PI / 2).translate(0, 0.08, 0), lacquer));
  return lamp;
}

const SMOKE_VERTEX = `
attribute vec4 seed; uniform float uTime, uBurst, uScale; varying float vAlpha, vTurn, vShade;
void main() {
  float age = fract(uTime * (0.10 + 0.07 * seed.y) + seed.x);
  float a = seed.z * 6.283 + age * 2.6;
  float spread = mix(0.06, 0.95, pow(age, 0.8)) * (0.35 + 0.65 * seed.w);
  vec3 p = vec3(${SPOUT.x.toFixed(3)}, ${SPOUT.y.toFixed(3)}, ${SPOUT.z.toFixed(3)});
  p += vec3(-0.75 * age * age + cos(a) * spread, age * (1.5 + 1.0 * seed.w + uBurst * 1.3), sin(a) * spread * 0.8 - 0.1);
  vec4 view = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * view;
  gl_PointSize = uScale * mix(0.28, 1.25, sqrt(age)) * (0.7 + 0.6 * seed.y) / -view.z;
  vAlpha = smoothstep(0.0, 0.12, age) * pow(1.0 - age, 1.3) * (0.34 + 0.4 * uBurst);
  vTurn = seed.z * 6.283 + uTime * 0.25 * (seed.y - 0.5);
  vShade = 0.86 + 0.14 * seed.w;
}`;
const SMOKE_FRAGMENT = `
uniform sampler2D uPuff; varying float vAlpha, vTurn, vShade;
void main() {
  vec2 p = gl_PointCoord - 0.5;
  float edge = 1.0 - smoothstep(0.34, 0.5, length(p));
  p = mat2(cos(vTurn), -sin(vTurn), sin(vTurn), cos(vTurn)) * p + 0.5;
  vec4 puff = texture2D(uPuff, p);
  gl_FragColor = vec4(mix(vec3(0.62, 0.55, 0.60), vec3(1.0, 0.965, 0.90), puff.r) * vShade, puff.a * vAlpha * edge);
}`;

export function buildSmoke() {
  const count = 64;
  const rand = random(3);
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(count * 3), 3));
  geometry.setAttribute('seed', new BufferAttribute(Float32Array.from({ length: count * 4 }, rand), 4));
  const puff = canvasTexture(128, 128, (ctx) => {
    const r = random(21);
    for (let i = 0; i < 46; i += 1) {
      const a = r() * 7; const d = Math.sqrt(r()) * 34; const size = 12 + r() * 16;
      const x = 64 + Math.cos(a) * d; const y = 64 + Math.sin(a) * d;
      const light = 175 + r() * 80;
      const g = ctx.createRadialGradient(x, y, 0, x, y, size);
      g.addColorStop(0, `rgba(${light},${light},${light},0.42)`);
      g.addColorStop(1, `rgba(${light},${light},${light},0)`);
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 128, 128);
    }
  }, { color: false });
  const material = new ShaderMaterial({
    vertexShader: SMOKE_VERTEX, fragmentShader: SMOKE_FRAGMENT, transparent: true, depthWrite: false,
    uniforms: { uTime: { value: 0 }, uBurst: { value: 0 }, uScale: { value: 1 }, uPuff: { value: puff } },
  });
  const points = new Points(geometry, material);
  points.frustumCulled = false;
  points.renderOrder = 5;
  let burstTime = 0;
  let last = 0;
  return {
    points,
    update(time, progress, pixelHeight) {
      const burst = smooth(0.02, 0.15, progress) * (1 - smooth(0.6, 1, progress));
      burstTime += (time - last) * (1 + burst * 3);
      last = time;
      material.uniforms.uTime.value = burstTime + 20;
      material.uniforms.uBurst.value = burst;
      material.uniforms.uScale.value = pixelHeight * 2.0;
      points.visible = progress > 0.01;
    },
  };
}
