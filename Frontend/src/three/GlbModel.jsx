import { useEffect, useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { AnimationMixer, Box3, LoopOnce, Vector3 } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { loadModelData } from './models';
import { disposeTree } from './shapes';

/* Scales a model to `height`, stands it on y = 0 and centres it. */
export function normalise(scene, height) {
  const box = new Box3().setFromObject(scene);
  const size = box.getSize(new Vector3());
  const center = box.getCenter(new Vector3());
  const scale = height / (size.y || 1);
  scene.scale.multiplyScalar(scale);
  scene.position.sub(center.multiplyScalar(scale));
  scene.position.y += height / 2;
}

/* Resolves to {scene, animations} or null when the file is missing or unreadable. */
export async function loadModel(name, height) {
  const data = await loadModelData(name);
  if (!data) return null;
  try {
    const gltf = await new GLTFLoader().parseAsync(data.slice(0), '/models/');
    normalise(gltf.scene, height);
    return gltf;
  } catch (error) {
    console.warn(`/models/${name}.glb could not be read, using the placeholder.`, error);
    return null;
  }
}

export const findClip = (clips, name) => clips.find((clip) => clip.name.toLowerCase().includes(name));

/* Plays the clip named after `state`, cross-fading on change. Falls back to "idle", then to the first clip. */
export function GlbModel({ gltf, state, once = false }) {
  const mixer = useMemo(() => new AnimationMixer(gltf.scene), [gltf]);
  const current = useRef(null);

  useEffect(() => {
    const clip = findClip(gltf.animations, state) ?? findClip(gltf.animations, 'idle') ?? gltf.animations[0];
    if (!clip) return;
    const next = mixer.clipAction(clip);
    if (next === current.current) return;
    next.reset();
    if (once && clip.name.toLowerCase().includes(state)) {
      next.setLoop(LoopOnce);
      next.clampWhenFinished = true;
    }
    next.fadeIn(current.current ? 0.35 : 0).play();
    current.current?.fadeOut(0.35);
    current.current = next;
  }, [gltf, mixer, state, once]);

  useEffect(() => () => { mixer.stopAllAction(); disposeTree(gltf.scene); }, [gltf, mixer]);
  useFrame((_, delta) => mixer.update(Math.min(delta, 0.1)));
  return <primitive object={gltf.scene} />;
}
