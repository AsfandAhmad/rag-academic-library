import { useCallback, useEffect, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { NeutralToneMapping } from 'three';
import { isSoftwareRenderer } from './support';

const SLOW_FRAME = 0.09; // seconds; below about 11 fps
const SAMPLE = 20;

/* Asks for frames at a capped rate, and only while the scene is active. */
function Ticker({ active, fps }) {
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    if (!active) return undefined;
    let id;
    let last = 0;
    const loop = (now) => {
      id = requestAnimationFrame(loop);
      if (now - last < 1000 / fps - 3) return;
      last = now;
      invalidate();
    };
    id = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(id);
  }, [active, fps, invalidate]);
  return null;
}

function Watch({ active, onReady, onLost, onSlow }) {
  const gl = useThree((s) => s.gl);
  const frames = useRef(0);
  const slow = useRef({ total: 0, count: 0 });

  useEffect(() => { slow.current = { total: 0, count: 0 }; }, [active]);

  useFrame((_, delta) => {
    frames.current += 1;
    if (frames.current === 2) onReady();
    // The first frames compile shaders, and a long gap means the tab was paused.
    if (frames.current < 8 || delta > 1) return;
    const s = slow.current;
    s.total += delta;
    s.count += 1;
    if (s.count === SAMPLE) {
      if (s.total / SAMPLE > SLOW_FRAME) onSlow();
      slow.current = { total: 0, count: 0 };
    }
  });

  useEffect(() => {
    const canvas = gl.domElement;
    const lost = (event) => { event.preventDefault(); onLost(); };
    const restored = () => { frames.current = 0; };
    canvas.addEventListener('webglcontextlost', lost);
    canvas.addEventListener('webglcontextrestored', restored);
    return () => {
      canvas.removeEventListener('webglcontextlost', lost);
      canvas.removeEventListener('webglcontextrestored', restored);
    };
  }, [gl, onLost]);
  return null;
}

/* Builds shaders in the background, so the first frame does not freeze the page. Must be the last child. */
function Compile({ onDone }) {
  const { gl, scene, camera } = useThree();
  useEffect(() => {
    if (!gl.getContext().getExtension('KHR_parallel_shader_compile')) {
      onDone();
      return undefined;
    }
    let live = true;
    const done = () => { if (live) onDone(); };
    gl.compileAsync(scene, camera).then(done, done);
    return () => { live = false; };
  }, [gl, scene, camera, onDone]);
  return null;
}

const RATE = [8, 15]; // frames per second at the two reduced quality levels

/* Moves the camera so a width x height area centred on `center` always fits, whatever the parent's shape. */
export function FitCamera({ width, height, center, lift = 0, turn = 0 }) {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  const [x, y, z] = center;
  useEffect(() => {
    const half = Math.tan((camera.fov * Math.PI) / 360);
    const aspect = size.width / Math.max(size.height, 1);
    const distance = Math.max(height / 2 / half, width / 2 / half / aspect);
    camera.position.set(x + Math.sin(turn) * distance, y + lift, z + Math.cos(turn) * distance);
    camera.lookAt(x, y, z);
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, size, invalidate, width, height, x, y, z, lift, turn]);
  return null;
}

export default function Stage({ active, onReady, onLost, fps = 40, maxDpr = 1.75, camera, children }) {
  const [quality, setQuality] = useState(() => (isSoftwareRenderer() ? 1 : 2));
  const [compiled, setCompiled] = useState(false);
  const onCompiled = useCallback(() => setCompiled(true), []);
  const dpr = quality === 2 ? Math.min(window.devicePixelRatio || 1, maxDpr) : quality === 1 ? 0.75 : 0.5;
  return (
    <Canvas
      frameloop={compiled ? 'demand' : 'never'}
      dpr={dpr}
      camera={camera}
      // Checking for shader errors would make every first use wait for the compiler.
      onCreated={({ gl }) => { gl.debug.checkShaderErrors = false; }}
      gl={{ antialias: true, alpha: true, powerPreference: 'low-power', toneMapping: NeutralToneMapping }}
      resize={{ scroll: false, debounce: 100 }}
    >
      <Ticker active={active && compiled} fps={RATE[quality] ?? fps} />
      <Watch active={active} onReady={onReady} onLost={onLost} onSlow={() => setQuality((q) => Math.max(0, q - 1))} />
      {children}
      <Compile onDone={onCompiled} />
    </Canvas>
  );
}
