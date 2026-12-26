/* Placeholder golden dragon, built from code. Its body slides along a fixed path out of the lamp spout. */
import {
  CatmullRomCurve3, ConeGeometry, DoubleSide, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, Object3D, SphereGeometry, Vector3,
} from 'three';
import { SPOUT } from './lampModel';
import { PYRAMID } from './pyramidModel';
import { canvasTexture, clamp01, lock, loft, merge, mix, ramp, random, smooth, sweep, tubeGeometry, v3, writeRing } from './shapes';

/* Out of the lamp, round the back of the pyramid, once across its face and up over the top. */
const PATH = [
  SPOUT, v3(2.1, 1.3, -0.3), v3(3.2, 1.6, -2.2), v3(3.0, 1.9, -5.2), v3(1.2, 2.2, -7.1), v3(-1.5, 2.4, -6.9), v3(-2.8, 2.55, -4.9),
  v3(-2.2, 2.75, -2.8), v3(-0.3, 3.0, -2.2), v3(1.5, 3.45, -2.8), v3(2.0, 4.2, -4.3), v3(1.1, 4.85, -5.0), v3(0.0, 5.15, -4.1), v3(-0.6, 5.2, -3.1),
];
const GIRTH = 1.45;
const SAMPLES = 400;
const RINGS = 150;
const SIDES = 20;
const FINS = 46;

const RADIUS = [[0, 0.09], [0.08, 0.15], [0.25, 0.27], [0.42, 0.335], [0.6, 0.32], [0.78, 0.27], [0.92, 0.25], [1, 0.27]];
function bodyRadius(u) {
  const i = Math.max(1, RADIUS.findIndex(([at]) => at >= u));
  const [a, ra] = RADIUS[i - 1];
  const [b, rb] = RADIUS[i];
  return GIRTH * mix(ra, rb, smooth(a, b, u));
}

/* One tile of skin: v = 0 is the spine, v = 0.5 the belly. Rows of overlapping scales, plates underneath. */
function scaleTexture(color) {
  return canvasTexture(128, 512, (ctx, w, h) => {
    ctx.fillStyle = color ? '#8f4e12' : '#202020';
    ctx.fillRect(0, 0, w, h);
    const rows = 4;
    const across = 16;
    const sy = h / across;
    // Painted from the head backwards so each scale overlaps the one behind it.
    for (let r = rows + 1; r >= -2; r -= 1) {
      for (let c = -1; c <= across; c += 1) {
        const y = (c + (r % 2 ? 0.5 : 0)) * sy;
        const x = ((r + 1) * w) / rows;
        const g = ctx.createRadialGradient(x, y, 2, x, y, sy * 1.15);
        const [inner, outer] = color ? ['#ffd772', '#b56a1a'] : ['#ffffff', '#404040'];
        g.addColorStop(0, inner); g.addColorStop(0.72, color ? '#e9a838' : '#b8b8b8'); g.addColorStop(1, outer);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.ellipse(x, y, (w / rows) * 1.25, sy * 0.56, 0, 0, 7);
        ctx.fill();
      }
    }
    const top = h * 0.385;
    const depth = h * 0.23;
    for (let p = 0; p < 4; p += 1) {
      const x = (p * w) / 4;
      const g = ctx.createLinearGradient(x, 0, x + w / 4, 0);
      const stops = color ? ['#c98a3c', '#fff0c4', '#f6d596'] : ['#303030', '#e8e8e8', '#c0c0c0'];
      stops.forEach((s, i) => g.addColorStop([0, 0.25, 1][i], s));
      ctx.fillStyle = g;
      ctx.fillRect(x, top, w / 4, depth);
    }
  }, { color, repeat: [1, 1] });
}

function flame(length, width, rand, curl = 0.4) {
  const s = (rand() - 0.5) * curl;
  return lock([v3(0, 0, 0), v3(s * 0.4, length * 0.32, -length * 0.12), v3(s, length * 0.55, -length * 0.5), v3(s * 0.4, length * 0.62, -length)], width, { flat: 0.5, rings: 12, sides: 6 });
}

function buildHead(mats) {
  const head = new Group();
  const rand = random(17);

  // Cross-sections along the head: z, y, half width, height above, height below.
  const skull = loft([
    [-0.42, 0.0, 0.2, 0.2, 0.2], [-0.2, 0.05, 0.31, 0.27, 0.24], [0.06, 0.08, 0.36, 0.29, 0.2], [0.3, 0.06, 0.31, 0.22, 0.15],
    [0.55, 0.0, 0.235, 0.15, 0.11], [0.8, 0.0, 0.23, 0.15, 0.1], [1.0, 0.03, 0.245, 0.17, 0.1], [1.14, 0.02, 0.17, 0.11, 0.08], [1.18, 0.02, 0.02, 0.02, 0.02],
  ], { rings: 40, sides: 26 });
  head.add(new Mesh(skull, mats.gold));

  const jaw = new Group();
  jaw.position.set(0, -0.1, 0.02);
  jaw.add(new Mesh(loft([
    [-0.12, -0.02, 0.2, 0.08, 0.12], [0.12, -0.04, 0.25, 0.06, 0.13], [0.45, -0.05, 0.19, 0.04, 0.09], [0.78, -0.03, 0.17, 0.04, 0.08], [0.98, 0.0, 0.12, 0.04, 0.07], [1.03, 0.01, 0.02, 0.01, 0.02],
  ], { rings: 28, sides: 22 }), mats.gold));
  jaw.add(new Mesh(loft([[0, 0, 0.17, 0.05, 0.02], [0.4, -0.01, 0.15, 0.05, 0.02], [0.8, 0, 0.12, 0.04, 0.02], [0.95, 0.01, 0.03, 0.02, 0.01]], { rings: 14, sides: 14 }), mats.mouth));
  jaw.add(new Mesh(sweep([v3(0, 0.05, 0.1), v3(0, 0.1, 0.45), v3(0, 0.1, 0.78), v3(0, 0.2, 1.0)], (t) => [0.03 * (1 - t * 0.7), 0.1 * (1 - t ** 3) + 0.004], { rings: 18, sides: 12 }), mats.tongue));
  head.add(jaw);
  head.add(new Mesh(loft([[0.05, -0.1, 0.2, 0.02, 0.05], [0.5, -0.09, 0.19, 0.02, 0.05], [0.95, -0.06, 0.18, 0.02, 0.04], [1.08, -0.05, 0.08, 0.01, 0.02]], { rings: 14, sides: 14 }), mats.mouth));

  const tooth = (parent, x, y, z, size, down) => {
    const mesh = new Mesh(new ConeGeometry(size * 0.3, size, 10), mats.ivory);
    mesh.position.set(x, y + (down ? -size / 2 : size / 2), z);
    mesh.rotation.x = down ? Math.PI : 0;
    parent.add(mesh);
  };
  for (const side of [-1, 1]) {
    tooth(head, side * 0.175, -0.05, 1.0, 0.24, true);
    tooth(jaw, side * 0.115, 0, 0.9, 0.2, false);
    for (let i = 0; i < 5; i += 1) {
      tooth(head, side * (0.2 + i * 0.006), -0.07, 0.84 - i * 0.13, 0.11, true);
      tooth(jaw, side * (0.14 + i * 0.012), 0, 0.74 - i * 0.13, 0.095, false);
    }
  }

  const bumps = [];
  const dark = [];
  const crest = [];
  const horns = [];
  const eyes = [];
  for (const side of [-1, 1]) {
    // Nostrils, cheeks and brow ridges.
    bumps.push(new SphereGeometry(0.1, 18, 14).scale(1, 0.85, 1.1).translate(side * 0.13, 0.17, 1.0));
    bumps.push(new SphereGeometry(0.2, 20, 14).scale(0.6, 0.85, 1.15).translate(side * 0.29, -0.03, 0.02));
    bumps.push(sweep([v3(side * 0.16, 0.2, 0.62), v3(side * 0.3, 0.33, 0.42), v3(side * 0.37, 0.34, 0.16), v3(side * 0.38, 0.22, -0.1)], (t) => 0.075 * Math.sin(Math.PI * (0.12 + 0.86 * t)) + 0.012, { rings: 18, sides: 12 }));
    dark.push(new SphereGeometry(0.052, 14, 10).translate(side * 0.155, 0.185, 1.075));
    eyes.push(side);
    for (let i = 0; i < 5; i += 1) {
      const lift = 0.16 + i * 0.05;
      crest.push(lock([v3(side * 0.27, 0.34, 0.42 - i * 0.09), v3(side * (0.36 + i * 0.03), 0.42 + lift * 0.6, 0.3 - i * 0.12), v3(side * (0.46 + i * 0.05), 0.42 + lift, 0.02 - i * 0.16)], 0.06, { rings: 10, sides: 8 }));
    }
    // Antlers: a swept main beam with two tines.
    horns.push(sweep([v3(side * 0.17, 0.3, 0.02), v3(side * 0.25, 0.62, -0.14), v3(side * 0.4, 0.88, -0.45), v3(side * 0.42, 1.2, -0.72)], (t) => 0.082 * (1 - t) ** 0.7 + 0.006 * Math.sin(t * 60) * (1 - t) + 0.005, { rings: 34, sides: 12 }));
    horns.push(sweep([v3(side * 0.28, 0.68, -0.2), v3(side * 0.34, 0.9, -0.12), v3(side * 0.42, 1.1, -0.12)], (t) => 0.05 * (1 - t) ** 0.7 + 0.004, { rings: 14, sides: 10 }));
    horns.push(sweep([v3(side * 0.38, 0.88, -0.44), v3(side * 0.55, 0.98, -0.52), v3(side * 0.68, 1.14, -0.56)], (t) => 0.044 * (1 - t) ** 0.7 + 0.004, { rings: 14, sides: 10 }));
    // Ears.
    bumps.push(lock([v3(side * 0.3, 0.2, -0.12), v3(side * 0.5, 0.3, -0.26), v3(side * 0.72, 0.34, -0.5)], 0.1, { flat: 0.4, rings: 12, sides: 10 }));
  }
  for (let i = 0; i < 6; i += 1) {
    bumps.push(new SphereGeometry(0.045 - i * 0.003, 12, 10).scale(1.3, 0.8, 1).translate(0, 0.165 + 0.04 * smooth(2, 5, i), 0.9 - i * 0.11));
  }
  head.add(new Mesh(merge(bumps), mats.gold), new Mesh(merge(dark), mats.dark), new Mesh(merge(horns), mats.ivory));

  eyes.forEach((side) => {
    const eye = new Group();
    eye.position.set(side * 0.27, 0.19, 0.36);
    eye.rotation.y = side * 0.75;
    eye.add(new Mesh(new SphereGeometry(0.105, 22, 16), mats.eye));
    eye.add(new Mesh(new SphereGeometry(0.06, 16, 12).scale(0.62, 1.15, 0.5).translate(0, 0, 0.083), mats.dark));
    eye.add(new Mesh(new SphereGeometry(0.018, 8, 8).translate(-0.02, 0.045, 0.112), mats.glint));
    head.add(eye);
  });

  // Mane: a ring of flames behind the skull, a beard under the jaw.
  const mane = crest.map((g) => ramp(g, '#a52814', '#f0a13a'));
  for (let row = 0; row < 3; row += 1) {
    for (let i = 0; i < 17; i += 1) {
      const a = mix(-2.35, 2.35, i / 16) + (rand() - 0.5) * 0.14;
      const l = (0.62 + row * 0.2) * (0.8 + rand() * 0.45);
      const dx = Math.sin(a); const dy = Math.cos(a);
      const r = 0.27;
      const swirl = (rand() - 0.5) * 0.3;
      mane.push(ramp(lock([
        v3(dx * r, dy * r * 0.95, -0.06 - row * 0.12),
        v3(dx * (r + l * 0.34) - dy * swirl * 0.3, dy * (r + l * 0.34), -0.16 - row * 0.12),
        v3(dx * (r + l * 0.52) - dy * swirl, dy * (r + l * 0.5) + 0.04, -0.2 - row * 0.12 - l * 0.55),
        v3(dx * (r + l * 0.42), dy * (r + l * 0.42) + 0.12, -0.2 - row * 0.12 - l * 1.05),
      ], 0.075, { flat: 0.6, rings: 12, sides: 7 }), '#8f1710', rand() > 0.4 ? '#f2b34c' : '#ffdf9a'));
    }
  }
  head.add(new Mesh(merge(mane), mats.mane));
  const beard = [];
  for (let i = 0; i < 9; i += 1) {
    const x = (i / 8 - 0.5) * 0.3;
    const l = 0.42 - Math.abs(x) * 0.7;
    const z = 0.82 - Math.abs(x) * 1.1;
    beard.push(ramp(lock([v3(x, -0.06, z), v3(x * 1.4, -0.12 - l * 0.4, z + 0.02), v3(x * 1.6 + (rand() - 0.5) * 0.1, -0.1 - l, z - 0.14)], 0.045, { rings: 10, sides: 6 }), '#a52814', '#ffcf7a'));
  }
  jaw.add(new Mesh(merge(beard), mats.mane));

  const whiskers = [-1, 1].map((side) => {
    const geometry = tubeGeometry(26, 8);
    head.add(new Mesh(geometry, mats.whisker));
    return { side, geometry };
  });
  return { head, jaw, whiskers };
}

const forward = new Vector3();
const across = new Vector3();
const over = new Vector3();
const spot = new Vector3();
const ahead = new Vector3();
function updateWhisker({ side, geometry }, time) {
  const at = (t, out) => out.set(
    side * (0.2 + 0.75 * Math.sin(t * 1.9) + 0.09 * Math.sin(time * 2.2 - t * 5 + side) * t),
    0.03 + 0.34 * Math.sin(t * 3.4) - 0.5 * t * t + 0.1 * Math.sin(time * 1.8 - t * 6) * t,
    1.04 + 0.18 * Math.sin(t * 3) - 1.15 * t * t,
  );
  for (let i = 0; i < 26; i += 1) {
    const t = i / 25;
    at(t, spot);
    forward.subVectors(at(t + 0.02, ahead), spot).normalize();
    over.set(0, 1, 0).addScaledVector(forward, -forward.y).normalize();
    across.crossVectors(forward, over);
    writeRing(geometry, i, spot, over, across, 0.034 * (1 - t) ** 0.6 + 0.002, 0.034 * (1 - t) ** 0.6 + 0.002);
  }
  geometry.attributes.position.needsUpdate = true;
  geometry.attributes.normal.needsUpdate = true;
}

/* Local axes: +x outwards, +y towards the spine, +z towards the head. */
function buildLeg(side, front, mats) {
  const rand = random(front ? 40 : 60);
  const leg = new Group();
  const knee = v3(side * 0.42, -0.24, front ? 0.12 : -0.2);
  const ankle = v3(side * 0.56, -0.62, front ? 0.42 : 0.12);
  leg.add(new Mesh(merge([
    sweep([v3(side * 0.1, 0.0, 0), v3(side * 0.3, -0.06, 0), knee], (t) => mix(0.2, 0.115, t), { rings: 14, sides: 14 }),
    sweep([knee.clone().multiplyScalar(0.94), knee, knee.clone().lerp(ankle, 0.5), ankle], (t) => mix(0.13, 0.075, smooth(0, 1, t)), { rings: 16, sides: 12 }),
    new SphereGeometry(0.115, 16, 12).scale(1.1, 0.7, 1.2).translate(ankle.x, ankle.y - 0.02, ankle.z + 0.04),
  ]), mats.gold));
  const toes = [];
  const claws = [];
  for (let i = 0; i < 4; i += 1) {
    const a = i < 3 ? (i - 1) * 0.6 : Math.PI;
    const dx = Math.sin(a); const dz = Math.cos(a);
    const p = (d, y) => v3(ankle.x + dx * d, ankle.y + y, ankle.z + 0.04 + dz * d);
    toes.push(sweep([p(0.05, 0), p(0.16, 0.05), p(0.25, -0.02)], (t) => 0.052 - 0.012 * t, { rings: 10, sides: 10 }));
    claws.push(sweep([p(0.23, 0), p(0.33, -0.02), p(0.37, -0.15)], (t) => 0.036 * (1 - t) ** 0.7 + 0.003, { rings: 12, sides: 10 }));
  }
  leg.add(new Mesh(merge(toes), mats.gold), new Mesh(merge(claws), mats.ivory));
  const tuft = [];
  for (let i = 0; i < 6; i += 1) {
    const l = 0.3 + rand() * 0.25;
    const s = (i / 5 - 0.5) * 0.24;
    tuft.push(ramp(lock([
      knee.clone().add(v3(s * 0.4, s, 0)),
      knee.clone().add(v3(side * 0.1, s + 0.08, -l * 0.5)),
      knee.clone().add(v3(side * 0.04, s * 1.5 + 0.16, -l)),
    ], 0.055, { flat: 0.6, rings: 10, sides: 6 }), '#8f1710', '#f2b34c'));
  }
  leg.add(new Mesh(merge(tuft), mats.mane));
  return leg;
}

export function buildDragon() {
  const gold = { metalness: 0.45, roughness: 0.4 };
  const mats = {
    skin: new MeshStandardMaterial({ ...gold, map: scaleTexture(true), bumpMap: scaleTexture(false), bumpScale: 4 }),
    gold: new MeshStandardMaterial({ ...gold, color: '#dd9a30' }),
    ivory: new MeshStandardMaterial({ color: '#f6e7c6', roughness: 0.4 }),
    mane: new MeshStandardMaterial({ vertexColors: true, roughness: 0.55, side: DoubleSide }),
    whisker: new MeshStandardMaterial({ color: '#f4c765', roughness: 0.4, metalness: 0.3 }),
    mouth: new MeshStandardMaterial({ color: '#6b1512', roughness: 0.6 }),
    tongue: new MeshStandardMaterial({ color: '#d0453a', roughness: 0.45 }),
    dark: new MeshStandardMaterial({ color: '#2a0d08', roughness: 0.3 }),
    eye: new MeshStandardMaterial({ color: '#ffe9a0', roughness: 0.15, emissive: '#c8860f', emissiveIntensity: 0.55 }),
    glint: new MeshBasicMaterial({ color: '#ffffff' }),
  };

  const curve = new CatmullRomCurve3(PATH, false, 'centripetal');
  curve.arcLengthDivisions = 1200;
  const total = curve.getLength();
  const path = curve.getSpacedPoints(SAMPLES);

  const group = new Group();
  const bodyGeometry = tubeGeometry(RINGS, SIDES, 18);
  const body = new Mesh(bodyGeometry, mats.skin);
  body.frustumCulled = false;
  group.add(body);

  const rand = random(8);
  const finGeometry = merge([
    ramp(flame(0.34, 0.085, rand, 0), '#8f1710', '#f2b34c'),
    ramp(flame(0.24, 0.06, rand, 0.5).translate(0.03, 0, -0.05), '#a52814', '#ffdf9a'),
  ]);
  const fins = new InstancedMesh(finGeometry, mats.mane, FINS);
  fins.frustumCulled = false;
  group.add(fins);

  const { head, jaw, whiskers } = buildHead(mats);
  group.add(head);
  const legs = [[0.45, 1], [0.45, -1], [0.79, 1], [0.79, -1]].map(([u, side]) => {
    const leg = buildLeg(side, u > 0.6, mats);
    const holder = new Object3D();
    holder.add(leg);
    group.add(holder);
    return { u, side, leg, holder };
  });

  const centers = Array.from({ length: RINGS }, () => new Vector3());
  const spines = Array.from({ length: RINGS }, () => new Vector3(0, 1, 0));
  const tangents = Array.from({ length: RINGS }, () => new Vector3());
  const radii = new Float32Array(RINGS);
  const wanted = new Vector3();
  const side = new Vector3();
  const matrix = new Matrix4();
  const scaling = new Matrix4();
  const headX = new Vector3();
  const headY = new Vector3();
  const headZ = new Vector3();

  function pointAt(distance, time, out) {
    const f = clamp01(distance / total) * SAMPLES;
    const i = Math.min(SAMPLES - 1, Math.floor(f));
    out.lerpVectors(path[i], path[i + 1], f - i);
    // A wave that travels up the body and vanishes at the spout.
    const grow = smooth(0, total * 0.35, distance);
    const phase = time * 1.55 - distance * 0.95;
    out.x += Math.sin(phase) * 0.085 * grow;
    out.y += Math.sin(phase * 0.8 + 1.3) * 0.07 * grow;
    out.z += Math.cos(phase) * 0.09 * grow;
    return out;
  }

  const frameMatrix = (i, out) => {
    side.crossVectors(spines[i], tangents[i]);
    return out.makeBasis(side, spines[i], tangents[i]).setPosition(centers[i]);
  };

  return {
    group,
    update(time, progress) {
      // Out quickly, then settling; the last part of the intro is a roar.
      const out = 1 - (1 - clamp01((progress - 0.08) / 0.78)) ** 1.8;
      group.visible = out > 0.002;
      if (!group.visible) return;
      const headAt = total * out;

      for (let i = 0; i < RINGS; i += 1) {
        const u = i / (RINGS - 1);
        const distance = headAt - (1 - u) * total;
        pointAt(Math.max(0, distance), time, centers[i]);
        radii[i] = bodyRadius(u) * mix(0.28, 1, smooth(0, 0.9, distance)) * (distance <= 0 ? 0.2 : 1);
      }
      for (let i = 0; i < RINGS; i += 1) {
        tangents[i].subVectors(centers[Math.min(RINGS - 1, i + 1)], centers[Math.max(0, i - 1)]);
        if (tangents[i].lengthSq() < 1e-8) tangents[i].set(0.1, 1, 0);
        tangents[i].normalize();
      }
      for (let i = RINGS - 1; i >= 0; i -= 1) {
        // The spine faces up, or outwards where the body climbs.
        wanted.set(centers[i].x * 0.9, 0.9, (centers[i].z - PYRAMID.z) * 0.5);
        if (i < RINGS - 1) wanted.normalize().multiplyScalar(0.12).add(spines[i + 1]);
        spines[i].copy(wanted).addScaledVector(tangents[i], -wanted.dot(tangents[i])).normalize();
        side.crossVectors(tangents[i], spines[i]);
        writeRing(bodyGeometry, i, centers[i], spines[i], side, radii[i], radii[i] * 0.94);
      }
      bodyGeometry.attributes.position.needsUpdate = true;
      bodyGeometry.attributes.normal.needsUpdate = true;

      for (let k = 0; k < FINS; k += 1) {
        const u = 0.06 + (k / (FINS - 1)) * 0.9;
        const i = Math.round(u * (RINGS - 1));
        frameMatrix(i, matrix);
        matrix.setPosition(side.copy(centers[i]).addScaledVector(spines[i], radii[i] * 0.9));
        const size = (radii[i] / 0.3) * mix(0.75, 1.25, smooth(0.6, 0.95, u)) * (1 + 0.1 * Math.sin(time * 3 - k * 0.6));
        fins.setMatrixAt(k, matrix.multiply(scaling.makeScale(size, size, size)));
      }
      fins.instanceMatrix.needsUpdate = true;

      legs.forEach(({ u, side: s, leg, holder }) => {
        const i = Math.round(u * (RINGS - 1));
        frameMatrix(i, holder.matrix);
        holder.matrixAutoUpdate = false;
        holder.matrixWorldNeedsUpdate = true;
        leg.position.set(s * radii[i] * 0.55, -radii[i] * 0.35, 0);
        leg.scale.setScalar(Math.max(0.01, smooth(0.6, 1.8, headAt - (1 - u) * total)) * 0.95 * GIRTH);
        leg.rotation.set(Math.sin(time * 1.5 + u * 9 + s) * 0.16, 0, Math.sin(time * 1.2 + s * 1.4) * 0.08);
      });

      // The head follows the neck during the rise, then turns towards the reader.
      const last = RINGS - 1;
      const settle = smooth(0.5, 0.9, out);
      headZ.copy(tangents[last]).multiplyScalar(1 - settle * 0.85);
      headZ.addScaledVector(spot.set(-0.72 + Math.sin(time * 0.6) * 0.14, -0.1 + Math.sin(time * 0.9) * 0.07, 0.72), settle * 0.95).normalize();
      headY.copy(spines[last]).lerp(spot.set(0.05, 1, 0.1), settle);
      headX.crossVectors(headY, headZ).normalize();
      headY.crossVectors(headZ, headX);
      head.matrixAutoUpdate = false;
      head.matrix.makeBasis(headX, headY, headZ).setPosition(centers[last]);
      const size = 1.12 * GIRTH * mix(0.2, 1, smooth(0, 0.42, out));
      head.matrix.multiply(scaling.makeScale(size, size, size));
      head.matrixWorldNeedsUpdate = true;

      const roar = smooth(0.62, 0.78, progress) * (1 - smooth(0.9, 1, progress));
      jaw.rotation.x = 0.3 + 0.05 * Math.sin(time * 1.3) + roar * 0.3;
      whiskers.forEach((w) => updateWhisker(w, time));
    },
  };
}
