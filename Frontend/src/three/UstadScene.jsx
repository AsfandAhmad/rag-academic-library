import { useEffect, useMemo, useRef, useState } from 'react';
import { useFrame } from '@react-three/fiber';
import Stage, { FitCamera } from './Stage';
import Lights from './Lights';
import { GlbModel, findClip, loadModel } from './GlbModel';
import { buildUstad } from './ustadModel';
import { disposeTree } from './shapes';

const HEIGHT = 4.15;

function Placeholder({ state }) {
  const ustad = useMemo(() => buildUstad(), []);
  useEffect(() => () => disposeTree(ustad.group), [ustad]);
  useFrame((_, delta) => ustad.update(Math.min(delta, 0.1), state));
  return <primitive object={ustad.group} />;
}

/* Gives a model without the matching clip a small whole-body motion, so states still look different. */
function StateSway({ state, enabled, children }) {
  const ref = useRef(null);
  const time = useRef(0);
  useFrame((_, delta) => {
    if (!enabled) return;
    const dt = Math.min(delta, 0.1);
    time.current += dt;
    const t = time.current;
    const target = {
      idle: [Math.sin(t * 1.1) * 0.015, Math.sin(t * 0.6) * 0.06, 0],
      listening: [0.09, 0.18, 0.05 + Math.sin(t * 2) * 0.02],
      thinking: [-0.05, -0.3 + Math.sin(t * 0.7) * 0.1, -0.05],
      speaking: [Math.sin(t * 5) * 0.03, Math.sin(t * 1.7) * 0.16, Math.sin(t * 2.6) * 0.03],
    }[state];
    const ease = 1 - Math.exp(-dt * 5);
    ['x', 'y', 'z'].forEach((axis, i) => { ref.current.rotation[axis] += (target[i] - ref.current.rotation[axis]) * ease; });
  });
  return <group ref={ref}>{children}</group>;
}

export default function UstadScene({ state, onPlaceholder, ...stage }) {
  const [gltf, setGltf] = useState(undefined);

  useEffect(() => {
    let live = true;
    loadModel('ustad', HEIGHT).then((model) => {
      if (!live) return;
      setGltf(model);
      onPlaceholder(!model);
    });
    return () => { live = false; };
  }, [onPlaceholder]);

  if (gltf === undefined) return null;
  return (
    <Stage {...stage} camera={{ fov: 26, near: 0.5, far: 60 }}>
      <FitCamera width={2.7} height={4.75} center={[0, 2.08, 0]} lift={0.5} />
      <Lights environment={0.4} />
      {gltf
        ? <StateSway state={state} enabled={!findClip(gltf.animations, state)}><GlbModel gltf={gltf} state={state} /></StateSway>
        : <Placeholder state={state} />}
    </Stage>
  );
}
