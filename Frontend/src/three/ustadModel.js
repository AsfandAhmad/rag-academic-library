/* Placeholder Ustad Kamil, built from code. Units: about 4.1 tall, feet at y = 0, facing +z. */
import {
  CircleGeometry, CylinderGeometry, DoubleSide, Group, LatheGeometry, Matrix4, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, Quaternion, SphereGeometry, TorusGeometry, Vector2, Vector3,
} from 'three';
import { canvasTexture, lock, merge, mix, random, smooth, sweep, v3 } from './shapes';

const SKIN = '#dc9f73';
const material = (color, extra) => new MeshStandardMaterial({ color, roughness: 0.75, ...extra });
const ellipsoid = (x, y, z, rx, ry, rz) => new SphereGeometry(1, 28, 20).scale(rx, ry, rz).translate(x, y, z);

function linen() {
  return canvasTexture(128, 128, (ctx, w, h) => {
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, w, h);
    for (let i = 0; i < w; i += 4) {
      ctx.fillStyle = i % 8 ? '#969696' : '#6a6a6a';
      ctx.fillRect(i, 0, 2, h);
      ctx.globalAlpha = 0.5;
      ctx.fillRect(0, i, w, 2);
      ctx.globalAlpha = 1;
    }
  }, { color: false, repeat: [9, 7] });
}

/* Lathe with soft vertical folds that deepen towards the hem. */
function cloth(profile, { folds = 0, start = 0, length = Math.PI * 2, segments = 72, depth = 0.84 } = {}) {
  const points = profile.map(([r, y]) => new Vector2(r, y));
  const geometry = new LatheGeometry(points, segments, start, length);
  const p = geometry.attributes.position;
  const [low, high] = [profile[0][1], profile[profile.length - 1][1]];
  for (let i = 0; i < p.count; i += 1) {
    const x = p.getX(i); const z = p.getZ(i);
    const drop = 1 - smooth(low, mix(low, high, 0.62), p.getY(i));
    const a = Math.atan2(x, z);
    const k = 1 + folds * drop * (0.6 * Math.cos(a * 9 + 0.4) + 0.4 * Math.cos(a * 15 + 1.7));
    p.setX(i, x * k);
    p.setZ(i, z * k * depth);
  }
  geometry.computeVertexNormals();
  return geometry;
}

function buildBody(mats) {
  const body = new Group();
  const robe = [[0.8, 0.2], [0.79, 0.3], [0.72, 0.62], [0.64, 1], [0.6, 1.3], [0.61, 1.6], [0.58, 1.85], [0.48, 2.04], [0.3, 2.16], [0.2, 2.24]];
  body.add(new Mesh(cloth(robe, { folds: 0.055, segments: 96 }), mats.robe));

  // Open waistcoat: a wider shell with a gap at the front.
  const gap = 0.52;
  const vest = [[0.73, 0.86], [0.68, 1.05], [0.655, 1.3], [0.66, 1.6], [0.625, 1.86], [0.51, 2.06], [0.32, 2.18]];
  body.add(new Mesh(cloth(vest, { folds: 0.012, start: gap, length: Math.PI * 2 - gap * 2 }), mats.vest));
  for (const side of [-1, 1]) {
    const edge = vest.map(([r, y]) => v3(side * Math.sin(gap) * r, y, Math.cos(gap) * r * 0.84 + 0.008));
    body.add(new Mesh(sweep(edge, () => 0.026, { rings: 30 }), mats.gold));
  }
  const hem = Array.from({ length: 25 }, (_, i) => {
    const a = gap + ((Math.PI * 2 - gap * 2) * i) / 24;
    return v3(Math.sin(a) * 0.735, 0.865, Math.cos(a) * 0.735 * 0.84);
  });
  body.add(new Mesh(sweep(hem, () => 0.026, { rings: 64 }), mats.gold));

  // Sash, knotted at the side.
  const sash = Array.from({ length: 20 }, (_, i) => {
    const a = (i / 20) * Math.PI * 2;
    return v3(Math.sin(a) * 0.615, 1.2 + 0.03 * Math.sin(a), Math.cos(a) * 0.615 * 0.84);
  });
  body.add(new Mesh(sweep(sash, () => [0.095, 0.03], { rings: 60, closed: true }), mats.teal));
  const knot = [ellipsoid(0.15, 1.19, 0.53, 0.075, 0.085, 0.05)];
  for (const dx of [0, 0.09]) {
    knot.push(sweep([v3(0.15, 1.17, 0.54), v3(0.17 + dx, 0.98, 0.6), v3(0.15 + dx * 1.6, 0.74 - dx, 0.64)], (t) => [0.022, 0.045 + 0.03 * t], { up: v3(0, 0, 1), rings: 12 }));
  }
  body.add(new Mesh(merge(knot), mats.teal));
  return body;
}

function buildShoes(mats) {
  const shoes = new Group();
  for (const side of [-1, 1]) {
    const shoe = sweep(
      [v3(0, 0.12, -0.16), v3(0, 0.12, 0.05), v3(0, 0.1, 0.27), v3(0, 0.14, 0.43), v3(0, 0.25, 0.46)],
      (t) => [mix(0.12, 0.03, t ** 2.2) * Math.min(1, t * 12 + 0.05), mix(0.17, 0.02, t ** 2.4) * Math.min(1, t * 12 + 0.05)],
      { rings: 26, sides: 16 },
    );
    const mesh = new Mesh(shoe, mats.leather);
    mesh.position.set(side * 0.29, 0, 0.42);
    mesh.rotation.y = side * 0.24;
    shoes.add(mesh);
  }
  return shoes;
}

/* Wrist at the origin, fingers along +y, palm facing +z. `side` puts the thumb on the inner edge. */
function buildHand(side, mats) {
  const hand = new Group();
  hand.add(new Mesh(merge([
    ellipsoid(0, 0.1, 0, 0.115, 0.13, 0.058),
    lock([v3(side * 0.06, 0.05, 0.02), v3(side * 0.145, 0.12, 0.045), v3(side * 0.15, 0.225, 0.05)], 0.045, { rings: 10, sides: 10 }),
  ]), mats.skin));
  const fingers = new Group();
  fingers.position.y = 0.17;
  fingers.add(new Mesh(merge([[-0.075, 0.15], [-0.026, 0.18], [0.025, 0.185], [0.073, 0.155]].map(([x, l]) => sweep(
    [v3(x, -0.03, 0), v3(x * 1.02, l * 0.5, 0.004), v3(x * 1.02, l, 0)],
    (t) => 0.031 * Math.sqrt(Math.max(0, 1 - Math.max(0, (t - 0.78) / 0.22) ** 2)) + 1e-3,
    { rings: 14, sides: 10, up: v3(0, 0, 1) },
  ))), mats.skin));
  hand.add(fingers);
  hand.userData.fingers = fingers;
  return hand;
}

function buildArm(side, mats) {
  const cuff = new LatheGeometry([[0.13, 0], [0.155, 0.2], [0.2, 0.42], [0.235, 0.6], [0.222, 0.612], [0.17, 0.5]].map(([r, y]) => new Vector2(r, y)), 24);
  return {
    side,
    shoulder: v3(side * 0.5, 1.95, 0.02),
    upper: new Mesh(new CylinderGeometry(0.15, 0.2, 1, 20, 1, true).translate(0, 0.5, 0), mats.robe),
    lower: new Mesh(cuff, mats.robe),
    trim: new Mesh(new TorusGeometry(0.23, 0.017, 8, 28).rotateX(Math.PI / 2).translate(0, 0.6, 0), mats.gold),
    joints: [new Mesh(new SphereGeometry(0.205, 20, 16), mats.robe), new Mesh(new SphereGeometry(0.152, 18, 14), mats.robe)],
    hand: buildHand(-side, mats),
  };
}

function buildBeard(mats) {
  const rand = random(9);
  const locks = [];
  const layers = [
    // row, count, spread, root radius, length, thickness
    [0, 17, 1.66, 0.6, 0.62, 0.105],
    [1, 15, 1.4, 0.63, 0.74, 0.1],
    [2, 11, 1.02, 0.66, 0.68, 0.092],
  ];
  for (const [row, count, spread, radius, length, thick] of layers) {
    for (let i = 0; i < count; i += 1) {
      const s = (i / (count - 1)) * 2 - 1;
      const a = s * spread;
      const middle = 1 - Math.abs(s);
      const y = mix(0.04, -0.42, smooth(0, 0.62, middle)) + row * 0.035;
      const l = length * (0.42 + 0.58 * smooth(0, 0.85, middle)) * (0.9 + rand() * 0.2);
      const x = Math.sin(a) * radius;
      const z = Math.cos(a) * radius * 0.95;
      const curl = (rand() - 0.5) * 0.14;
      locks.push(lock([
        v3(x * 0.86, y + 0.06, z * 0.84),
        v3(x * 1.06, y - l * 0.3, z * 1.03 + 0.03 * row),
        v3(x * 0.86 + curl, y - l * 0.7, z * 0.98 + 0.05),
        v3(x * 0.5 + curl * 1.6, y - l, z * 0.86 + 0.09),
      ], thick * (0.85 + rand() * 0.3), { flat: 0.72, rings: 12, sides: 8, up: v3(Math.sin(a), 0, Math.cos(a)) }));
    }
  }
  locks.push(ellipsoid(0, -0.52, 0.26, 0.5, 0.36, 0.38));
  return new Mesh(merge(locks), mats.hair);
}

function buildTurban(mats) {
  const turban = new Group();
  turban.add(new Mesh(ellipsoid(0, 0.62, -0.04, 0.74, 0.5, 0.74), mats.turban));
  const wrap = (radius, y, pitch, roll, height, thick) => {
    const tilt = new Matrix4().makeRotationZ(roll).multiply(new Matrix4().makeRotationX(pitch));
    const points = Array.from({ length: 18 }, (_, i) => {
      const a = (i / 18) * Math.PI * 2;
      return v3(Math.sin(a) * radius, 0, Math.cos(a) * radius * 0.98).applyMatrix4(tilt).add(v3(0, y, -0.03));
    });
    return sweep(points, (t) => [height * (1 + 0.14 * Math.sin(t * 21 + roll * 9)), thick], { rings: 58, sides: 12, closed: true });
  };
  // Alternating tilts cross at the front, the way a wound turban does.
  turban.add(new Mesh(merge([
    wrap(0.71, 0.37, 0.05, 0.03, 0.12, 0.085),
    wrap(0.73, 0.5, 0.1, 0.27, 0.125, 0.095),
    wrap(0.73, 0.52, 0.1, -0.27, 0.12, 0.09),
    wrap(0.7, 0.68, 0.02, 0.24, 0.125, 0.09),
    wrap(0.69, 0.7, 0.02, -0.24, 0.12, 0.085),
    wrap(0.58, 0.87, -0.04, 0.2, 0.115, 0.085),
    wrap(0.55, 0.9, -0.04, -0.17, 0.11, 0.08),
    wrap(0.36, 1.04, -0.05, 0.08, 0.1, 0.09),
  ]), mats.turban));
  turban.add(new Mesh(ellipsoid(0, 1.06, -0.04, 0.24, 0.12, 0.24), mats.turban));
  // Loose end hanging behind the shoulder.
  turban.add(new Mesh(sweep([v3(0.42, 0.45, -0.58), v3(0.52, 0.05, -0.68), v3(0.56, -0.5, -0.6), v3(0.52, -0.95, -0.56)], (t) => [0.022, 0.13 + 0.03 * t], { rings: 18, up: v3(0.4, 0, 1) }), mats.turban));
  const jewel = new Mesh(ellipsoid(0, 0.56, 0.79, 0.07, 0.085, 0.04), mats.jewel);
  const bezel = new Mesh(new TorusGeometry(0.085, 0.02, 10, 28).scale(1, 1.18, 1).translate(0, 0.56, 0.785), mats.gold);
  turban.add(jewel, bezel);
  return turban;
}

function buildHead(mats) {
  const head = new Group();
  head.add(new Mesh(merge([
    ellipsoid(0, 0, 0, 0.7, 0.7, 0.66),
    ellipsoid(0, -0.74, -0.04, 0.24, 0.3, 0.24),
  ]), mats.skin));
  head.add(new Mesh(merge([
    ellipsoid(0, -0.1, 0.73, 0.135, 0.115, 0.13),
    ellipsoid(0, 0.02, 0.665, 0.07, 0.13, 0.08),
    ellipsoid(-0.095, -0.125, 0.69, 0.07, 0.062, 0.075),
    ellipsoid(0.095, -0.125, 0.69, 0.07, 0.062, 0.075),
  ]), mats.nose));
  head.add(new Mesh(merge([ellipsoid(-0.36, -0.13, 0.475, 0.17, 0.135, 0.13), ellipsoid(0.36, -0.13, 0.475, 0.17, 0.135, 0.13)]), mats.cheek));

  for (const side of [-1, 1]) {
    const ear = new Group();
    ear.position.set(side * 0.7, 0, -0.02);
    ear.rotation.set(0, side * -0.35, side * -0.12);
    ear.add(new Mesh(new TorusGeometry(0.105, 0.045, 10, 24).scale(0.85, 1.25, 1), mats.skin));
    ear.add(new Mesh(ellipsoid(0, 0, -0.01, 0.09, 0.13, 0.03), mats.nose));
    head.add(ear);
  }

  const eyes = [];
  const brows = [];
  for (const side of [-1, 1]) {
    const eye = new Group();
    eye.position.set(side * 0.245, 0.055, 0.6);
    eye.add(new Mesh(new SphereGeometry(1, 24, 18).scale(0.098, 0.112, 0.06), mats.eyeWhite));
    const iris = new Group();
    iris.add(new Mesh(new SphereGeometry(1, 20, 14).scale(0.06, 0.07, 0.03).translate(0, 0, 0.042), mats.iris));
    iris.add(new Mesh(new SphereGeometry(0.0175, 10, 8).translate(-0.02, 0.027, 0.073), mats.glint));
    eye.add(iris);
    // Heavy upper lid: gives a gentle, smiling look instead of a stare.
    const lid = new Mesh(new SphereGeometry(1, 24, 10, 0, Math.PI * 2, 0, Math.PI / 2).scale(0.108, 0.122, 0.085), mats.skin);
    lid.rotation.x = -0.66;
    eye.add(lid);
    head.add(eye);
    // Smile creases at the outer corner.
    head.add(new Mesh(merge([0, 1].map((i) => lock(
      [v3(side * 0.43, 0.07 - i * 0.05, 0.5), v3(side * 0.49, 0.09 - i * 0.075, 0.455), v3(side * 0.54, 0.12 - i * 0.12, 0.4)], 0.011,
    ))), mats.nose));
    eyes.push({ eye, iris });

    const brow = new Group();
    brow.position.set(side * 0.25, 0.27, 0.6);
    const hairs = [];
    for (let i = 0; i < 7; i += 1) {
      const s = i / 6;
      const x = side * mix(-0.13, 0.13, s);
      const y = 0.045 * Math.sin(Math.PI * s);
      hairs.push(lock([v3(x - side * 0.035, y - 0.02, -0.02), v3(x + side * 0.02, y + 0.035, 0.055), v3(x + side * 0.11, y + 0.01 - s * 0.05, 0.05 - s * 0.05)], 0.044, { rings: 9, sides: 8 }));
    }
    brow.add(new Mesh(merge(hairs), mats.hair));
    head.add(brow);
    brows.push({ brow, side });
  }

  const glasses = [];
  for (const side of [-1, 1]) {
    glasses.push(new TorusGeometry(0.197, 0.021, 12, 44).rotateY(side * 0.12).translate(side * 0.245, 0.04, 0.765));
    glasses.push(sweep([v3(side * 0.43, 0.07, 0.74), v3(side * 0.62, 0.09, 0.48), v3(side * 0.72, 0.07, 0.05)], () => 0.017, { rings: 14 }));
  }
  glasses.push(sweep([v3(-0.055, 0.05, 0.785), v3(0, 0.085, 0.81), v3(0.055, 0.05, 0.785)], () => 0.019, { rings: 12 }));
  head.add(new Mesh(merge(glasses), mats.gold));
  const lens = merge([-1, 1].map((side) => new CircleGeometry(0.19, 32).rotateY(side * 0.12).translate(side * 0.245, 0.04, 0.767)));
  head.add(new Mesh(lens, mats.lens));

  const mouth = new Group();
  mouth.position.set(0, -0.37, 0.66);
  mouth.add(new Mesh(new SphereGeometry(1, 28, 18).scale(0.17, 0.13, 0.07), mats.mouth));
  mouth.add(new Mesh(new SphereGeometry(1, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2).scale(0.125, 0.055, 0.03).rotateX(Math.PI).translate(0, 0.075, 0.056), mats.teeth));
  mouth.add(new Mesh(new SphereGeometry(1, 20, 12).scale(0.09, 0.045, 0.03).translate(0, -0.07, 0.05), mats.tongue));
  head.add(mouth);

  const moustache = [];
  for (const side of [-1, 1]) {
    for (let i = 0; i < 4; i += 1) {
      const d = i * 0.028;
      moustache.push(lock([
        v3(side * 0.01, -0.2 - d * 0.4, 0.735),
        v3(side * 0.17, -0.225 - d, 0.76 - d * 0.3),
        v3(side * 0.35, -0.3 - d * 1.2, 0.665),
        v3(side * (0.5 - d), -0.27 - d * 1.9, 0.56),
      ], 0.074, { rings: 14, sides: 10 }));
    }
  }
  const moustacheMesh = new Mesh(merge(moustache), mats.hair);
  const beard = buildBeard(mats);
  const turban = buildTurban(mats);
  turban.position.y = 0.14;
  turban.scale.y = 0.88;
  head.add(moustacheMesh, beard, turban);
  return { head, eyes, brows, mouth, moustache: moustacheMesh, beard };
}

/* Two-bone arm: places the elbow so the hand reaches `wrist`, bending towards `pole`. */
const UPPER = 0.62;
const LOWER = 0.6;
const Y = v3(0, 1, 0);
const tmp = new Vector3();
const elbow = new Vector3();
const bend = new Vector3();
function reach(arm, wrist, pole) {
  const { shoulder } = arm;
  tmp.subVectors(wrist, shoulder);
  const distance = Math.min(tmp.length(), (UPPER + LOWER) * 0.995);
  tmp.normalize();
  const end = shoulder.clone().addScaledVector(tmp, distance);
  const along = (UPPER ** 2 - LOWER ** 2 + distance ** 2) / (2 * distance);
  bend.copy(pole).addScaledVector(tmp, -pole.dot(tmp)).normalize();
  elbow.copy(shoulder).addScaledVector(tmp, along).addScaledVector(bend, Math.sqrt(Math.max(0, UPPER ** 2 - along ** 2)));
  arm.upper.position.copy(shoulder);
  arm.upper.quaternion.setFromUnitVectors(Y, tmp.subVectors(elbow, shoulder).normalize());
  arm.upper.scale.y = UPPER;
  arm.lower.position.copy(elbow);
  arm.lower.quaternion.setFromUnitVectors(Y, tmp.subVectors(end, elbow).normalize());
  arm.trim.position.copy(elbow);
  arm.trim.quaternion.copy(arm.lower.quaternion);
  arm.joints[0].position.copy(shoulder);
  arm.joints[1].position.copy(elbow);
  arm.hand.position.copy(end);
}

const basis = new Matrix4();
const facing = new Quaternion();
const sideways = new Vector3();
function orient(hand, fingers, palm) {
  const y = fingers.clone().normalize();
  const z = palm.clone().addScaledVector(y, -palm.dot(y)).normalize();
  sideways.crossVectors(y, z);
  hand.quaternion.copy(facing.setFromRotationMatrix(basis.makeBasis(sideways, y, z)));
}

/* Each pose is a flat list of numbers, so moving between poses is one eased blend.
   Hands: L is the character's left (x > 0). Each has wrist, finger direction, palm direction, elbow pole, curl. */
const LAYOUT = {
  lean: 3, head: 3, look: 2, brows: 2, squint: 1, smile: 1, talk: 1, motes: 1,
  wristL: 3, fingersL: 3, palmL: 3, poleL: 3, curlL: 1,
  wristR: 3, fingersR: 3, palmR: 3, poleR: 3, curlR: 1,
};
const POSES = {
  idle: (t) => ({
    lean: [0.01, 0, Math.sin(t * 0.7) * 0.012],
    head: [0.03 + Math.sin(t * 0.9) * 0.02, Math.sin(t * 0.45) * 0.12, Math.sin(t * 0.6) * 0.025],
    look: [Math.sin(t * 0.45) * 0.012, 0], brows: [0.01, 0.01], squint: 0.14, smile: 0.9, talk: 0, motes: 0,
    wristL: [0.075, 1.48, 0.8], fingersL: [-0.1, 1, 0.12], palmL: [-1, 0, 0], poleL: [0.8, -1, 0.1], curlL: 0,
    wristR: [-0.075, 1.48, 0.8], fingersR: [0.1, 1, 0.12], palmR: [1, 0, 0], poleR: [-0.8, -1, 0.1], curlR: 0,
  }),
  listening: (t) => ({
    lean: [0.13, 0.12, -0.04],
    head: [0.08 + 0.055 * Math.max(0, Math.sin(t * 2.1)) ** 2, -0.3, -0.2],
    look: [0.012, 0.005], brows: [0.055, 0.055], squint: 0.08, smile: 0.6, talk: 0, motes: 0,
    wristL: [0.9, 2.5, 0.34], fingersL: [-0.12, 1, -0.12], palmL: [-0.55, 0.05, 0.8], poleL: [1, -0.7, 0.1], curlL: 0.35,
    wristR: [-0.3, 1.5, 0.72], fingersR: [1, 0.35, -0.1], palmR: [0, 0.1, -1], poleR: [-1, -0.7, 0], curlR: 0.1,
  }),
  thinking: (t) => ({
    lean: [-0.03, -0.08, 0.02],
    head: [-0.13 + Math.sin(t * 0.8) * 0.025, 0.3 + Math.sin(t * 0.5) * 0.06, 0.1],
    look: [0.026, 0.032], brows: [0.075, -0.015], squint: 0.2, smile: 0.1, talk: 0, motes: 1,
    wristL: [0.1, 1.36, 0.76], fingersL: [-1, 0.1, 0.05], palmL: [0, 1, 0.1], poleL: [0.9, -1, -0.1], curlL: 0.5,
    wristR: [-0.1, 1.98 + Math.sin(t * 1.7) * 0.11, 1.05], fingersR: [0.55, 1, -0.15], palmR: [0.25, 0.1, -1], poleR: [-0.6, -1, 0.1], curlR: 0.55,
  }),
  speaking: (t) => {
    const l = Math.sin(t * 2.6);
    const r = Math.sin(t * 2.6 + 2.2);
    return {
      lean: [0.05, Math.sin(t * 1.3) * 0.07, Math.sin(t * 1.3) * 0.025],
      head: [0.02 + Math.sin(t * 5.2) * 0.035, Math.sin(t * 1.3) * 0.18, Math.sin(t * 2.6) * 0.05],
      look: [0, 0], brows: [0.03 + 0.025 * l, 0.03 + 0.025 * l], squint: 0.1, smile: 0.6, talk: 1, motes: 0,
      wristL: [0.78, 1.62 + l * 0.14, 0.7 + l * 0.06], fingersL: [0.5, 0.75, 0.55], palmL: [-0.5, 0.35, 0.9], poleL: [1, -1, -0.1], curlL: 0.2 + l * 0.1,
      wristR: [-0.78, 1.62 + r * 0.14, 0.7 + r * 0.06], fingersR: [-0.5, 0.75, 0.55], palmR: [0.5, 0.35, 0.9], poleR: [-1, -1, -0.1], curlR: 0.2 + r * 0.1,
    };
  },
};
const flatten = (pose) => Object.keys(LAYOUT).flatMap((key) => pose[key]);
const read = {};
function unflatten(values) {
  let i = 0;
  for (const [key, count] of Object.entries(LAYOUT)) {
    read[key] = count === 1 ? values[i] : count === 3 ? v3(values[i], values[i + 1], values[i + 2]) : [values[i], values[i + 1]];
    i += count;
  }
  return read;
}

export function buildUstad() {
  const weave = linen();
  const mats = {
    robe: material('#eadcb8', { roughness: 0.9, bumpMap: weave, bumpScale: 0.5, side: DoubleSide }),
    vest: material('#6b3d20', { roughness: 0.85, bumpMap: weave, bumpScale: 0.7, side: DoubleSide }),
    gold: material('#dca23a', { metalness: 0.85, roughness: 0.3 }),
    teal: material('#1f7f7b', { roughness: 0.7, side: DoubleSide }),
    leather: material('#6a2f1a', { roughness: 0.45 }),
    skin: material(SKIN, { roughness: 0.62 }),
    nose: material('#d38f64', { roughness: 0.55 }),
    cheek: material('#de9270', { roughness: 0.62 }),
    hair: material('#f4f1ea', { roughness: 0.8 }),
    turban: material('#faf4e4', { roughness: 0.88 }),
    jewel: material('#1c9a8f', { roughness: 0.12, metalness: 0.2, emissive: '#0c5450' }),
    eyeWhite: material('#fffdf8', { roughness: 0.25 }),
    iris: material('#38200f', { roughness: 0.12 }),
    glint: new MeshBasicMaterial({ color: '#ffffff' }),
    lens: material('#dff2ff', { transparent: true, opacity: 0.13, roughness: 0.05, metalness: 0.2, depthWrite: false }),
    mouth: material('#5a1a17', { roughness: 0.6 }),
    teeth: material('#fffaf0', { roughness: 0.35 }),
    tongue: material('#c75a55', { roughness: 0.5 }),
    mote: new MeshBasicMaterial({ color: '#ffd166', transparent: true }),
    rug: material('#175f5c', { roughness: 0.95 }),
    shadow: new MeshBasicMaterial({
      transparent: true, depthWrite: false,
      map: canvasTexture(128, 128, (ctx) => {
        const g = ctx.createRadialGradient(64, 64, 8, 64, 64, 62);
        g.addColorStop(0, 'rgba(20,8,10,0.75)');
        g.addColorStop(1, 'rgba(20,8,10,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 128, 128);
      }),
    }),
  };

  const group = new Group();
  const rug = new Mesh(new CylinderGeometry(1.1, 1.13, 0.045, 64), mats.rug);
  const rims = new Mesh(merge([
    new TorusGeometry(1.1, 0.03, 8, 72).rotateX(Math.PI / 2),
    new TorusGeometry(0.98, 0.012, 6, 72).rotateX(Math.PI / 2).translate(0, 0.024, 0),
  ]), mats.gold);
  const shadow = new Mesh(new CircleGeometry(0.98, 40).rotateX(-Math.PI / 2).translate(0, 0.03, 0.06), mats.shadow);
  group.add(rug, rims, shadow, buildShoes(mats));

  const torso = new Group();
  torso.add(buildBody(mats));
  const arms = [buildArm(1, mats), buildArm(-1, mats)];
  arms.forEach((arm) => torso.add(arm.upper, arm.lower, arm.trim, ...arm.joints, arm.hand));
  const { head, eyes, brows, mouth, moustache, beard } = buildHead(mats);
  const neck = new Group();
  neck.position.set(0, 2.3, 0.02);
  head.position.y = 0.56;
  neck.add(head);
  torso.add(neck);
  group.add(torso);

  const motes = [0, 1, 2].map((i) => {
    const mote = new Mesh(new SphereGeometry(0.05 + i * 0.022, 16, 12), mats.mote);
    group.add(mote);
    return mote;
  });

  let time = 0;
  let values = null;
  return {
    group,
    update(dt, state) {
      time += dt;
      const target = flatten(POSES[state](time));
      const ease = 1 - Math.exp(-dt * 6);
      values = values ? values.map((v, i) => v + (target[i] - v) * ease) : target;
      const pose = unflatten(values);
      const breath = Math.sin(time * 1.7);

      torso.rotation.set(pose.lean.x, pose.lean.y, pose.lean.z);
      torso.scale.set(1 + breath * 0.005, 1 + breath * 0.007, 1 + breath * 0.009);
      neck.rotation.set(pose.head.x, pose.head.y, pose.head.z);

      reach(arms[0], pose.wristL, pose.poleL);
      reach(arms[1], pose.wristR, pose.poleR);
      orient(arms[0].hand, pose.fingersL, pose.palmL);
      orient(arms[1].hand, pose.fingersR, pose.palmR);
      arms[0].hand.userData.fingers.rotation.x = pose.curlL;
      arms[1].hand.userData.fingers.rotation.x = pose.curlR;

      const blinkAt = time % 3.7;
      const blink = blinkAt < 0.16 ? 1 - Math.sin((blinkAt / 0.16) * Math.PI) : 1;
      eyes.forEach(({ eye, iris }) => {
        eye.scale.y = Math.max(0.06, blink * (1 - pose.squint));
        iris.position.set(pose.look[0], pose.look[1], 0);
      });
      brows.forEach(({ brow, side }) => {
        const raise = pose.brows[side > 0 ? 0 : 1];
        brow.position.y = 0.27 + raise;
        brow.rotation.z = side * raise * -1.6;
      });

      // Irregular syllables rather than a steady flap.
      const syllable = Math.abs(Math.sin(time * 8.5)) * (0.55 + 0.45 * Math.sin(time * 3.1)) + 0.12 * Math.abs(Math.sin(time * 14));
      const open = pose.talk * syllable;
      mouth.scale.set(1 + pose.smile * 0.25 - open * 0.15, 0.35 + pose.smile * 0.4 + open * 1.1, 1);
      mouth.position.y = -0.385 - open * 0.035;
      moustache.position.y = open * 0.012;
      beard.position.y = -open * 0.05;

      mats.mote.opacity = pose.motes;
      motes.forEach((mote, i) => {
        mote.visible = pose.motes > 0.02;
        const bob = Math.sin(time * 1.8 + i * 1.1);
        mote.position.set(0.86 + i * 0.13, 3.12 + i * 0.27 + bob * 0.05, 0.35);
        mote.scale.setScalar(pose.motes * (0.85 + 0.25 * bob));
      });
    },
  };
}
