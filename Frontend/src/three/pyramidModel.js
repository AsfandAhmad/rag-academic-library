/* The pyramid the dragon hides behind, on a patch of sand that fades into the scenery. */
import { CircleGeometry, Group, Mesh, MeshStandardMaterial } from 'three';
import { masonry, pyramidGeometry } from './landscape';
import { canvasTexture } from './shapes';

export const PYRAMID = { z: -4.2, half: 2.7, height: 3.9, turn: 0.72 };

export function buildPyramid() {
  const group = new Group();
  const stone = new MeshStandardMaterial({ map: masonry(true), bumpMap: masonry(false), bumpScale: 1.2, roughness: 1, metalness: 0 });
  // The texture is laid out for the large pyramids of the background.
  [stone.map, stone.bumpMap].forEach((texture) => texture.repeat.set(3, 3));
  const main = new Mesh(pyramidGeometry(PYRAMID.half, PYRAMID.height), stone);
  main.position.z = PYRAMID.z;
  main.rotation.y = PYRAMID.turn;

  const fade = canvasTexture(128, 128, (ctx, w, h) => {
    const g = ctx.createRadialGradient(w / 2, h / 2, w * 0.2, w / 2, h / 2, w / 2);
    g.addColorStop(0, '#fff');
    g.addColorStop(1, '#000');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }, { color: false });
  const sand = new MeshStandardMaterial({ color: '#d69a55', roughness: 1, metalness: 0, alphaMap: fade, transparent: true, depthWrite: false });
  const ground = new Mesh(new CircleGeometry(6.5, 48).rotateX(-Math.PI / 2), sand);
  ground.position.set(0, 0, -2.6);
  ground.renderOrder = -1;
  group.add(ground, main);

  return {
    group,
    light(day) {
      stone.color.set(day ? '#ffffff' : '#8d7c86');
      sand.color.set(day ? '#dba664' : '#64401c');
    },
  };
}
