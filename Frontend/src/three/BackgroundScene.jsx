import { useEffect, useMemo, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import Stage from './Stage';
import { buildLandscape } from './landscape';
import { disposeTree } from './shapes';

function Landscape({ day }) {
  const world = useMemo(() => buildLandscape(day ? 1 : 0), []); // eslint-disable-line react-hooks/exhaustive-deps
  const pointer = useRef({ x: 0, y: 0, scroll: 0 });
  const view = useRef({ x: 0, y: 0, scroll: 0 });
  const size = useThree((s) => s.size);
  const camera = useThree((s) => s.camera);

  useEffect(() => () => disposeTree(world.group), [world]);

  useEffect(() => {
    camera.fov = size.width < size.height ? 62 : 42;
    camera.updateProjectionMatrix();
  }, [camera, size]);

  useEffect(() => {
    const onMove = (event) => {
      pointer.current.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.current.y = (event.clientY / window.innerHeight) * 2 - 1;
    };
    const onScroll = () => { pointer.current.scroll = Math.min(window.scrollY / window.innerHeight, 2); };
    onScroll();
    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('scroll', onScroll);
    };
  }, []);

  useFrame(({ gl }, delta) => {
    const dt = Math.min(delta, 0.1);
    const ease = 1 - Math.exp(-dt * 2.5);
    const v = view.current;
    v.x += (pointer.current.x - v.x) * ease;
    v.y += (pointer.current.y - v.y) * ease;
    v.scroll += (pointer.current.scroll - v.scroll) * ease;
    camera.position.set(v.x * 1.5, 3.4 - v.y * 0.5 + v.scroll * 1.6, 20 - v.scroll * 1.5);
    camera.lookAt(v.x * 0.4, 5.2 - v.scroll * 0.9, -20);
    world.update(dt, day ? 1 : 0, gl.getPixelRatio());
  });

  return <primitive object={world.group} />;
}

export default function BackgroundScene({ day, ...stage }) {
  return (
    <Stage {...stage} fps={30} maxDpr={1.25} camera={{ fov: 42, near: 0.5, far: 260, position: [0, 3.4, 20] }}>
      <Landscape day={day} />
    </Stage>
  );
}
