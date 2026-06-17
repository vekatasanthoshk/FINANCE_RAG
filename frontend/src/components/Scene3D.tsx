"use client";
import { Canvas, useFrame } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from '@react-three/drei';

function Particles() {
  const count = 3000;
  const mesh = useRef<THREE.InstancedMesh>(null);

  // Generate random positions
  const particlesPosition = useMemo(() => {
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 20;     // x
      positions[i * 3 + 1] = (Math.random() - 0.5) * 20; // y
      positions[i * 3 + 2] = (Math.random() - 0.5) * 20; // z
    }
    return positions;
  }, [count]);

  const dummy = useMemo(() => new THREE.Object3D(), []);

  useFrame((state) => {
    if (mesh.current) {
      mesh.current.rotation.y = state.clock.getElapsedTime() * 0.05;
      mesh.current.rotation.x = state.clock.getElapsedTime() * 0.03;
      
      let i = 0;
      for (let x = 0; x < count; x++) {
        const time = state.clock.getElapsedTime();
        const xPos = particlesPosition[i];
        const yPos = particlesPosition[i + 1];
        const zPos = particlesPosition[i + 2];

        dummy.position.set(
          xPos + Math.sin(time + x) * 0.1,
          yPos + Math.cos(time + x) * 0.1,
          zPos + Math.sin(time + x) * 0.1
        );
        dummy.updateMatrix();
        mesh.current.setMatrixAt(x, dummy.matrix);
        i += 3;
      }
      mesh.current.instanceMatrix.needsUpdate = true;
    }
  });

  return (
    <>
      <instancedMesh ref={mesh} args={[undefined, undefined, count]}>
        <sphereGeometry args={[0.03, 8, 8]} />
        <meshStandardMaterial color="#88ccff" emissive="#0044ff" emissiveIntensity={0.5} />
      </instancedMesh>
    </>
  );
}

export default function Scene3D() {
  return (
    <div className="fixed inset-0 z-0 pointer-events-none">
      <Canvas camera={{ position: [0, 0, 8], fov: 60 }}>
        <color attach="background" args={['#050814']} />
        <ambientLight intensity={0.5} />
        <pointLight position={[10, 10, 10]} intensity={1} color="#00ffff" />
        <Particles />
        <OrbitControls enableZoom={false} enablePan={false} autoRotate autoRotateSpeed={0.5} />
      </Canvas>
    </div>
  );
}
