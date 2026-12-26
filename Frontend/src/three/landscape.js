/* Desert at Giza by day and night. `day` runs from 0 (night) to 1 (day) and is eased every frame. */
import {
  BackSide, BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, Fog, Group, HemisphereLight,
  Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, Points, ShaderMaterial, SphereGeometry, Vector3,
} from 'three';
import { canvasTexture, lock, merge, mix, random, smooth, sweep, v3 } from './shapes';

const SKY_VERTEX = `varying vec3 vDir;
void main() { vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const SKY_FRAGMENT = `
uniform float uDay, uTime; uniform vec3 uSun, uMoon; uniform sampler2D uNoise; varying vec3 vDir;
vec3 ramp(vec3 low, vec3 middle, vec3 high, float h) {
  return mix(mix(low, middle, smoothstep(0.0, 0.2, h)), high, smoothstep(0.14, 0.62, h));
}
void main() {
  vec3 dir = normalize(vDir);
  float h = max(dir.y, 0.0);
  vec3 night = ramp(vec3(0.30, 0.31, 0.56), vec3(0.13, 0.18, 0.44), vec3(0.035, 0.055, 0.17), h);
  vec3 day = ramp(vec3(0.985, 0.88, 0.66), vec3(0.66, 0.82, 0.90), vec3(0.24, 0.51, 0.76), h);
  vec3 color = mix(night, day, uDay);

  float sunAngle = acos(clamp(dot(dir, uSun), -1.0, 1.0));
  vec3 across = normalize(cross(uSun, vec3(0.0, 1.0, 0.0)));
  vec3 over = cross(across, uSun);
  float turn = atan(dot(dir, over), dot(dir, across));
  float rays = 0.5 + 0.5 * sin(turn * 18.0 + uTime * 0.05);
  rays = smoothstep(0.35, 0.95, rays) * exp(-sunAngle * 6.5) * smoothstep(0.045, 0.09, sunAngle);
  float glow = exp(-sunAngle * 7.0) * 0.85 + exp(-sunAngle * 2.4) * 0.28;
  color = mix(color, vec3(1.0, 0.92, 0.66), clamp(glow + rays * 0.5, 0.0, 1.0) * uDay);
  color = mix(color, vec3(1.0, 0.99, 0.90), (1.0 - smoothstep(0.058, 0.066, sunAngle)) * uDay);

  float moonAngle = acos(clamp(dot(dir, uMoon), -1.0, 1.0));
  color += vec3(0.55, 0.62, 0.92) * (exp(-moonAngle * 11.0) * 0.55 + exp(-moonAngle * 3.0) * 0.14) * (1.0 - uDay);

  vec2 uv = vec2(dir.x / (0.35 + h), h * 2.6);
  float n = texture2D(uNoise, uv * vec2(0.34, 0.9) + vec2(uTime * 0.0022, 0.0)).r * 0.65
          + texture2D(uNoise, uv * vec2(0.9, 2.3) - vec2(uTime * 0.0035, 0.1)).r * 0.35;
  float cloud = smoothstep(0.50, 0.74, n) * smoothstep(0.03, 0.16, h) * (1.0 - smoothstep(0.5, 0.75, h));
  color = mix(color, mix(vec3(0.36, 0.42, 0.68), vec3(1.0, 0.985, 0.95), uDay), cloud * mix(0.38, 0.72, uDay));
  gl_FragColor = vec4(min(color, 1.0), 1.0);
}`;

const STAR_VERTEX = `attribute float seed; uniform float uTime, uSize; varying float vGlow;
void main() {
  vGlow = 0.55 + 0.45 * sin(uTime * (0.6 + seed * 1.8) + seed * 40.0);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  gl_PointSize = uSize * (1.0 + 2.4 * seed * seed * seed);
}`;
const STAR_FRAGMENT = `uniform float uDay; varying float vGlow;
void main() {
  float d = length(gl_PointCoord - 0.5) * 2.0;
  gl_FragColor = vec4(1.0, 0.95, 0.82, (1.0 - smoothstep(0.2, 1.0, d)) * vGlow * (1.0 - uDay));
}`;

function blobs(ctx, w, h, count, rand, paint) {
  for (let i = 0; i < count; i += 1) {
    const { x, y, r, color } = paint(rand, i);
    // Drawn at every wrapped position so the texture tiles.
    for (const dx of [-w, 0, w]) {
      for (const dy of [-h, 0, h]) {
        if (x + dx + r < 0 || x + dx - r > w || y + dy + r < 0 || y + dy - r > h) continue;
        const g = ctx.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, r);
        g.addColorStop(0, color(1));
        g.addColorStop(1, color(0));
        ctx.fillStyle = g;
        ctx.fillRect(x + dx - r, y + dy - r, r * 2, r * 2);
      }
    }
  }
}

const cloudNoise = () => canvasTexture(256, 256, (ctx, w, h) => {
  ctx.fillStyle = '#707070';
  ctx.fillRect(0, 0, w, h);
  blobs(ctx, w, h, 520, random(5), (rand, i) => {
    const light = rand() > 0.5 ? 255 : 0;
    return {
      x: rand() * w, y: rand() * h, r: i < 90 ? 34 + rand() * 40 : 6 + rand() * 18,
      color: (a) => `rgba(${light},${light},${light},${a * 0.2})`,
    };
  });
}, { color: false });

const moonTexture = () => canvasTexture(512, 256, (ctx, w, h) => {
  ctx.fillStyle = '#e4e6ee';
  ctx.fillRect(0, 0, w, h);
  const rand = random(12);
  blobs(ctx, w, h, 60, rand, (r) => ({
    x: r() * w, y: h * (0.15 + r() * 0.7), r: 14 + r() * 40, color: (a) => `rgba(150,156,178,${a * 0.42})`,
  }));
  for (let i = 0; i < 60; i += 1) {
    const x = rand() * w; const y = h * (0.12 + rand() * 0.76); const r = 2 + rand() ** 3 * 15;
    ctx.fillStyle = 'rgba(126,132,156,0.5)';
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.75)';
    ctx.lineWidth = Math.max(1, r * 0.16);
    ctx.beginPath(); ctx.arc(x, y, r, 0.2, 2.6); ctx.stroke();
  }
});

/* Courses of limestone blocks: `color` draws tones, otherwise heights for the bump map. */
export const masonry = (color) => canvasTexture(512, 512, (ctx, w, h) => {
  const rand = random(31);
  const rows = 16;
  ctx.fillStyle = color ? '#7d5a2e' : '#101010';
  ctx.fillRect(0, 0, w, h);
  for (let r = 0; r < rows; r += 1) {
    let x = -rand() * 40;
    while (x < w) {
      const bw = 34 + rand() * 38;
      const tone = 0.78 + rand() * 0.32;
      ctx.fillStyle = color
        ? `rgb(${226 * tone},${178 * tone},${104 * tone})`
        : `rgb(${200 * tone},${200 * tone},${200 * tone})`;
      ctx.fillRect(x + 1, (r * h) / rows + 2.5, bw - 2, h / rows - 3.5);
      x += bw;
    }
  }
}, { color });

const sandGrain = () => canvasTexture(256, 256, (ctx, w, h) => {
  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 2) {
      const ripple = Math.sin(((y + 5 * Math.sin((x / w) * Math.PI * 4)) / h) * Math.PI * 28);
      const v = 128 + ripple * 60;
      ctx.fillStyle = `rgb(${v},${v},${v})`;
      ctx.fillRect(x, y, 2, 1);
    }
  }
}, { color: false, repeat: [26, 20] });

export function pyramidGeometry(half, height) {
  const position = [];
  const uv = [];
  const tile = 9;
  for (let side = 0; side < 4; side += 1) {
    const a = (side * Math.PI) / 2;
    const corner = (s) => [Math.cos(a) * half - Math.sin(a) * half * s, Math.sin(a) * half + Math.cos(a) * half * s];
    const [x0, z0] = corner(1);
    const [x1, z1] = corner(-1);
    position.push(x0, 0, z0, x1, 0, z1, 0, height, 0);
    uv.push(0, 0, (2 * half) / tile, 0, half / tile, (height * 1.25) / tile);
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(position), 3));
  geometry.setAttribute('uv', new BufferAttribute(new Float32Array(uv), 2));
  geometry.computeVertexNormals();
  return geometry;
}

const ridge = (x) => 1 - Math.abs(Math.sin(x));

function duneHeight(x, z) {
  const bend = x + Math.sin(z * 0.09) * 5;
  return 1.5 * ridge(bend * 0.075 + z * 0.045 + 0.6) ** 1.6
    + 0.8 * ridge(bend * 0.16 - z * 0.07 + 2.1) ** 1.4
    + 0.18 * Math.sin(x * 0.5 + z * 0.3);
}

function terrain(width, depth, cols, rows, height) {
  const geometry = new PlaneGeometry(width, depth, cols, rows).rotateX(-Math.PI / 2);
  const p = geometry.attributes.position;
  for (let i = 0; i < p.count; i += 1) p.setY(i, height(p.getX(i), p.getZ(i)));
  geometry.computeVertexNormals();
  return geometry;
}

function palm(seed, trunk, leaf) {
  const rand = random(seed);
  const group = new Group();
  const top = v3(0.5 + rand() * 0.5, 4.4 + rand(), 0);
  const trunkGeometry = sweep([v3(0, 0, 0), v3(0.15, 1.6, 0), v3(0.3, 3, 0), top], (t) => 0.2 - 0.09 * t + 0.018 * Math.sin(t * 90), { rings: 48, sides: 8 });
  const fronds = [];
  for (let i = 0; i < 22; i += 1) {
    const a = (i / 11) * Math.PI * 2 + rand() * 0.4;
    const young = i >= 11;
    const r = (young ? 1.25 : 1.85) + rand() * 0.6;
    const droop = young ? -0.5 + rand() * 0.3 : 0.3 + rand() * 1.1;
    const at = (d, y) => v3(top.x + Math.cos(a) * d * r, top.y + y, Math.sin(a) * d * r);
    fronds.push(lock([at(0, 0), at(0.35, 0.5), at(0.75, 0.35 - droop * 0.5), at(1.05, -0.45 - droop)], 0.17, { flat: 0.14, rings: 10, sides: 5 }));
  }
  group.add(new Mesh(trunkGeometry, trunk), new Mesh(merge(fronds), leaf));
  return group;
}

export function buildLandscape(initialDay) {
  const group = new Group();
  let day = initialDay;
  let time = 0;

  const sky = new ShaderMaterial({
    vertexShader: SKY_VERTEX, fragmentShader: SKY_FRAGMENT, side: BackSide, depthWrite: false, fog: false,
    uniforms: {
      uDay: { value: day }, uTime: { value: 0 }, uNoise: { value: cloudNoise() },
      uSun: { value: new Vector3() }, uMoon: { value: new Vector3() },
    },
  });
  const dome = new Mesh(new SphereGeometry(200, 32, 20), sky);
  dome.renderOrder = -3;
  group.add(dome);

  const rand = random(77);
  const starCount = 420;
  const starPosition = new Float32Array(starCount * 3);
  const starSeed = new Float32Array(starCount);
  for (let i = 0; i < starCount; i += 1) {
    const a = -Math.PI / 2 + (rand() - 0.5) * 2.4;
    const y = 0.08 + rand() * 0.7;
    const r = Math.sqrt(1 - y * y);
    starPosition.set([Math.cos(a) * r * 190, y * 190, Math.sin(a) * r * 190], i * 3);
    starSeed[i] = rand();
  }
  const starGeometry = new BufferGeometry();
  starGeometry.setAttribute('position', new BufferAttribute(starPosition, 3));
  starGeometry.setAttribute('seed', new BufferAttribute(starSeed, 1));
  const starMaterial = new ShaderMaterial({
    vertexShader: STAR_VERTEX, fragmentShader: STAR_FRAGMENT, transparent: true, depthWrite: false, fog: false,
    uniforms: { uDay: sky.uniforms.uDay, uTime: sky.uniforms.uTime, uSize: { value: 2 } },
  });
  const stars = new Points(starGeometry, starMaterial);
  stars.renderOrder = -2;
  group.add(stars);

  const moon = new Mesh(
    new SphereGeometry(8.6, 40, 28),
    new MeshBasicMaterial({ map: moonTexture(), transparent: true, fog: false, depthWrite: false, toneMapped: false }),
  );
  moon.renderOrder = -1;
  group.add(moon);

  const sand = new MeshStandardMaterial({ color: '#d69a55', roughness: 1, bumpMap: sandGrain(), bumpScale: 0.4 });
  const desert = new Mesh(terrain(240, 130, 150, 90, (x, z) => duneHeight(x, z) - 0.9), sand);
  desert.position.z = -50;
  const nearDune = new Mesh(
    terrain(70, 16, 90, 24, (x, z) => 1.5 * smooth(8, -4, z) * (0.35 + 0.65 * ridge(x * 0.11 + 0.9 + z * 0.05) ** 1.5) - 1.1),
    sand,
  );
  nearDune.position.set(0, 0, 7);
  const farDune = new Mesh(
    terrain(300, 24, 110, 8, (x, z) => 4.6 * ridge(x * 0.033 + 0.4) ** 2 * smooth(-12, 4, z) + 1.2 * Math.sin(x * 0.07) - 1),
    sand,
  );
  farDune.position.z = -100;
  group.add(desert, nearDune, farDune);

  const stone = new MeshStandardMaterial({ map: masonry(true), bumpMap: masonry(false), bumpScale: 0.9, roughness: 0.95 });
  [
    // x, z, half base, height, turn
    [-13, -26, 9.6, 13.2, 0.62],
    [4.5, -58, 9.2, 12.4, 0.7],
    [23, -40, 10.2, 13.6, 0.86],
    [-42, -74, 9, 12, 0.6],
  ].forEach(([x, z, half, height, turn]) => {
    const mesh = new Mesh(pyramidGeometry(half, height), stone);
    mesh.position.set(x, -0.8, z);
    mesh.rotation.y = turn;
    group.add(mesh);
  });

  const trunk = new MeshStandardMaterial({ color: '#7a5433', roughness: 1 });
  const leaf = new MeshStandardMaterial({ color: '#4f7a3c', roughness: 0.8, side: DoubleSide });
  [[-10.6, -2, 1.05, 3], [-17.5, -6, 0.85, 8], [11.4, -3, 0.95, 15], [27, -22, 1, 22]].forEach(([x, z, scale, seed]) => {
    const tree = palm(seed, trunk, leaf);
    tree.position.set(x, -0.6, z);
    tree.scale.setScalar(scale);
    tree.rotation.y = seed;
    group.add(tree);
  });

  const key = new DirectionalLight('#ffffff', 1);
  key.position.set(-20, 11, 5);
  const ambient = new HemisphereLight('#ffffff', '#ffffff', 1);
  group.add(key, ambient);

  const fog = new Fog('#000000', 25, 170);
  const colors = {
    fog: [new Color('#39427a'), new Color('#f2d6a2')],
    key: [new Color('#f7cfa6'), new Color('#ffe3b4')],
    above: [new Color('#6a7ad6'), new Color('#cfe4f7')],
    below: [new Color('#3a2a3e'), new Color('#c98a50')],
  };
  const blend = (name, target) => target.lerpColors(colors[name][0], colors[name][1], day);

  function apply() {
    sky.uniforms.uDay.value = day;
    sky.uniforms.uTime.value = time;
    // The sun sets behind the dunes while the moon rises, and the reverse.
    sky.uniforms.uSun.value.set(mix(0.42, 0.1, day), mix(-0.12, 0.315, smooth(0, 1, day)), -1).normalize();
    sky.uniforms.uMoon.value.set(mix(0.1, -0.2, day), mix(0.315, -0.14, smooth(0, 1, day)), -1).normalize();
    moon.position.copy(sky.uniforms.uMoon.value).multiplyScalar(150);
    moon.rotation.y = 0.6 + time * 0.004;
    moon.material.opacity = 1 - smooth(0.5, 0.95, day);
    moon.visible = day < 0.96;
    blend('fog', fog.color);
    blend('key', key.color);
    blend('above', ambient.color);
    blend('below', ambient.groundColor);
    key.intensity = mix(1.9, 3.7, day);
    ambient.intensity = mix(1.35, 1.3, day);
  }
  apply();

  return {
    group,
    update(dt, target, pixelRatio) {
      if (!group.parent.fog) group.parent.fog = fog;
      time += dt;
      starMaterial.uniforms.uSize.value = 2.1 * pixelRatio;
      const step = dt / 1.4;
      day += Math.max(-step, Math.min(step, target - day));
      apply();
    },
  };
}
