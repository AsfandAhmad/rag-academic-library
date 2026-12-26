import { useEffect, useMemo, useRef, useState } from 'react';
import { useFrame } from '@react-three/fiber';
import Stage, { FitCamera } from './Stage';
import Lights from './Lights';
import { GlbModel, loadModel } from './GlbModel';
import { buildDragon } from './dragonModel';
import { buildLamp, buildSmoke, SPOUT } from './lampModel';
import { buildPyramid } from './pyramidModel';
import { clamp01, disposeTree, smooth } from './shapes';

const LAMP_HEIGHT = 1.5;
const DRAGON_HEIGHT = 6;

/* Clock for the whole scene: `progress` runs 0 to 1 during the intro and stays at 1 afterwards. */
function useIntroClock(intro, introMs) {
  const clock = useRef({ time: 0, progress: intro === 'done' ? 1 : 0, startedAt: null });
  useFrame((_, delta) => {
    const c = clock.current;
    const dt = Math.min(delta, 0.1);
    c.time += dt;
    if (intro === 'playing') {
      c.startedAt ??= performance.now();
      c.progress = clamp01((performance.now() - c.startedAt) / introMs);
    } else if (intro === 'done') {
      // After "Skip intro" the rest plays out quickly instead of jumping.
      c.progress = Math.min(1, c.progress + dt * 2.5);
    }
  }, -1);
  return clock;
}

function Performance({ day, intro, introMs, dragonGltf, lampGltf }) {
  const clock = useIntroClock(intro, introMs);
  const dragon = useMemo(() => (dragonGltf ? null : buildDragon()), [dragonGltf]);
  const lamp = useMemo(() => (lampGltf ? null : buildLamp()), [lampGltf]);
  const smoke = useMemo(() => buildSmoke(), []);
  const pyramid = useMemo(() => buildPyramid(), []);
  const lampRef = useRef(null);
  const riser = useRef(null);

  useEffect(() => () => { if (dragon) disposeTree(dragon.group); }, [dragon]);
  useEffect(() => () => { if (lamp) disposeTree(lamp); }, [lamp]);
  useEffect(() => () => disposeTree(smoke.points), [smoke]);
  useEffect(() => () => disposeTree(pyramid.group), [pyramid]);
  useEffect(() => pyramid.light(day), [pyramid, day]);

  useFrame(({ size, gl }, delta) => {
    const { time, progress } = clock.current;
    const dt = Math.min(delta, 0.1);
    dragon?.update(time, progress);
    smoke.update(time, progress, size.height * gl.getPixelRatio());

    const shake = smooth(0, 0.06, progress) * (1 - smooth(0.2, 0.42, progress));
    lampRef.current.rotation.z = Math.sin(time * 38) * 0.035 * shake;
    lampRef.current.position.y = Math.abs(Math.sin(time * 27)) * 0.03 * shake;

    if (riser.current) {
      const rise = smooth(0.12, 0.85, progress);
      riser.current.scale.setScalar(Math.max(rise, 0.001));
      riser.current.rotation.y = (1 - rise) * 4;
      riser.current.position.y += (SPOUT.y * (1 - rise) + 0.95 * rise + Math.sin(time * 1.2) * 0.05 * rise - riser.current.position.y) * Math.min(1, dt * 12);
    }
  });

  return (
    <>
      <primitive object={pyramid.group} />
      <group ref={lampRef}>{lamp ? <primitive object={lamp} /> : <GlbModel gltf={lampGltf} state="idle" />}</group>
      {dragon
        ? <primitive object={dragon.group} />
        : <group ref={riser}><GlbModel gltf={dragonGltf} state={intro === 'done' ? 'idle' : 'rise'} once={intro !== 'done'} /></group>}
      <primitive object={smoke.points} />
    </>
  );
}

export default function DragonScene({ day, intro, introMs, ...stage }) {
  const [models, setModels] = useState(null);

  useEffect(() => {
    let live = true;
    Promise.all([loadModel('dragon', DRAGON_HEIGHT), loadModel('lamp', LAMP_HEIGHT)]).then(([dragon, lamp]) => {
      if (!live) return;
      setModels({ dragon, lamp });
    });
    return () => { live = false; };
  }, []);

  if (!models) return null;
  return (
    <Stage {...stage} camera={{ fov: 28, near: 0.5, far: 80 }}>
      <FitCamera width={8.4} height={7.9} center={[0, 3.2, -2.4]} lift={0.7} turn={-0.05} />
      <Lights environment={0.75} />
      <Performance day={day} intro={intro} introMs={introMs} dragonGltf={models.dragon} lampGltf={models.lamp} />
    </Stage>
  );
}
