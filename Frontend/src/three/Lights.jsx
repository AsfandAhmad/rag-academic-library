import { useEffect } from 'react';
import { useThree } from '@react-three/fiber';
import { PMREMGenerator } from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

/* Soft studio light. The generated room gives metal something to reflect, with nothing to download. */
export default function Lights({ environment = 0.5 }) {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  useEffect(() => {
    const generator = new PMREMGenerator(gl);
    const room = new RoomEnvironment();
    const target = generator.fromScene(room, 0.04);
    scene.environment = target.texture;
    scene.environmentIntensity = environment;
    room.dispose();
    generator.dispose();
    return () => { scene.environment = null; target.dispose(); };
  }, [gl, scene, environment]);
  return (
    <>
      <hemisphereLight args={['#fff4dc', '#6a4a3a', 0.9]} />
      <directionalLight position={[-3, 5, 6]} intensity={2.1} color="#fff0d6" />
      <directionalLight position={[5, 4, -4]} intensity={1.6} color="#ffc777" />
      <directionalLight position={[-6, 2, -3]} intensity={0.8} color="#86a4ff" />
    </>
  );
}
