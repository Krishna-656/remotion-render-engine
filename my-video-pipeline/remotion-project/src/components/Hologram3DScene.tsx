import React, {useEffect, useRef} from 'react';
import {
  Easing,
  interpolate,
  random,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import * as THREE from 'three';
import {Hologram3DData, SceneComponentProps} from './types';

interface Hologram3DSceneProps extends SceneComponentProps {
  data: Hologram3DData;
}

export const Hologram3DScene: React.FC<Hologram3DSceneProps> = ({
  data,
  palette,
  portrait,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const entrance = spring({
    frame,
    fps,
    config: {damping: 14, mass: 0.8, stiffness: 95},
  });

  const modelType = data.modelType || 'microchip';
  const primaryColor = palette[0] || '#38bdf8';
  const secondaryColor = palette[1] || '#818cf8';
  const accentColor = palette[2] || '#f59e0b';
  const neonCyan = '#00f5ff';
  const neonGold = '#ffd700';

  const threeState = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    modelGroup: THREE.Group;
    pulseLight: THREE.PointLight;
    laserSpark?: THREE.Mesh;
    particles?: THREE.Points;
    laserBeam?: THREE.Line;
  } | null>(null);

  // Initialize Three.js scene
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const canvasWidth = portrait ? 960 : 1280;
    const canvasHeight = portrait ? 1080 : 800;

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x030712, 0.045);

    const camera = new THREE.PerspectiveCamera(
      45,
      canvasWidth / canvasHeight,
      0.1,
      1000
    );
    camera.position.set(0, 1.2, 8.2);

    const renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'high-performance',
    });
    renderer.setSize(canvasWidth, canvasHeight);
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.35;

    // Studio Lighting Array
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(new THREE.Color(primaryColor), 3.0);
    keyLight.position.set(5, 7, 5);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(new THREE.Color(secondaryColor), 2.5);
    rimLight.position.set(-6, -4, -3);
    scene.add(rimLight);

    const topDownBeam = new THREE.DirectionalLight(0xffffff, 2.0);
    topDownBeam.position.set(0, 10, 0);
    scene.add(topDownBeam);

    const pulseLight = new THREE.PointLight(new THREE.Color(accentColor), 3.5, 14);
    pulseLight.position.set(0, 0.6, 2.0);
    scene.add(pulseLight);

    // Floating Cyber Dust Particle Cloud (350 particles)
    const particleCount = 350;
    const particleGeo = new THREE.BufferGeometry();
    const particlePositions = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount * 3; i += 3) {
      particlePositions[i] = (random(`holo-part-${i}-x`) - 0.5) * 16;
      particlePositions[i + 1] = (random(`holo-part-${i}-y`) - 0.5) * 14;
      particlePositions[i + 2] = (random(`holo-part-${i}-z`) - 0.5) * 12;
    }
    particleGeo.setAttribute('position', new THREE.BufferAttribute(particlePositions, 3));
    const particleMat = new THREE.PointsMaterial({
      color: new THREE.Color(primaryColor),
      size: 0.07,
      transparent: true,
      opacity: 0.65,
      blending: THREE.AdditiveBlending,
    });
    const particles = new THREE.Points(particleGeo, particleMat);
    scene.add(particles);

    // Perspective Cyber Ground Grid
    const gridHelper = new THREE.GridHelper(24, 28, new THREE.Color(primaryColor), new THREE.Color(0x1e293b));
    gridHelper.position.y = -3.2;
    scene.add(gridHelper);

    const modelGroup = new THREE.Group();
    scene.add(modelGroup);

    let laserSpark: THREE.Mesh | undefined;
    let laserBeam: THREE.Line | undefined;

    if (modelType === 'microchip') {
      // 1. Multi-tier Silicon Substrate (Chamfered Base)
      const substrateGeo = new THREE.BoxGeometry(4.2, 4.2, 0.28);
      const substrateMat = new THREE.MeshStandardMaterial({
        color: 0x070c18,
        metalness: 0.9,
        roughness: 0.2,
      });
      const substrate = new THREE.Mesh(substrateGeo, substrateMat);
      modelGroup.add(substrate);

      // Substrate Edge Wireframe Glow
      const wireEdges = new THREE.EdgesGeometry(substrateGeo);
      const wireMat = new THREE.LineBasicMaterial({
        color: new THREE.Color(primaryColor),
        linewidth: 2,
      });
      const wire = new THREE.LineSegments(wireEdges, wireMat);
      modelGroup.add(wire);

      // 2. Integrated Heat Spreader / Circuit Shield (Dark Titanium)
      const shieldGeo = new THREE.BoxGeometry(3.4, 3.4, 0.12);
      const shieldMat = new THREE.MeshStandardMaterial({
        color: 0x0f172a,
        metalness: 0.8,
        roughness: 0.3,
      });
      const shield = new THREE.Mesh(shieldGeo, shieldMat);
      shield.position.z = 0.18;
      modelGroup.add(shield);

      // 3. Central Multi-Core Die Cluster (Silicon Wafer Blue & Gold)
      const coreDieGeo = new THREE.BoxGeometry(2.0, 2.0, 0.22);
      const coreDieMat = new THREE.MeshStandardMaterial({
        color: new THREE.Color(neonCyan),
        metalness: 0.95,
        roughness: 0.1,
        emissive: new THREE.Color(neonCyan),
        emissiveIntensity: 0.35,
      });
      const coreDie = new THREE.Mesh(coreDieGeo, coreDieMat);
      coreDie.position.z = 0.32;
      modelGroup.add(coreDie);

      // Partitioned Logic Units on Die (CPU Core Blocks, GPU Shader Array)
      const partitionMat = new THREE.MeshStandardMaterial({
        color: new THREE.Color(neonGold),
        metalness: 0.9,
        roughness: 0.15,
        emissive: new THREE.Color(accentColor),
        emissiveIntensity: 0.45,
      });

      const offsets = [
        [-0.5, -0.5],
        [0.5, -0.5],
        [-0.5, 0.5],
        [0.5, 0.5],
      ];
      offsets.forEach(([ox, oy], idx) => {
        const blockGeo = new THREE.BoxGeometry(0.72, 0.72, 0.14);
        const block = new THREE.Mesh(blockGeo, partitionMat);
        block.position.set(ox, oy, 0.45);
        block.name = `coreBlock_${idx}`;
        modelGroup.add(block);
      });

      // 4. Gold Interconnect Contact Pins around periphery (28 Pins)
      const pinGeo = new THREE.CylinderGeometry(0.05, 0.05, 0.35, 8);
      const pinMat = new THREE.MeshStandardMaterial({
        color: 0xffb703,
        metalness: 0.95,
        roughness: 0.1,
      });

      for (let i = 0; i < 7; i++) {
        const offset = -1.8 + i * 0.6;
        // Top and Bottom rows
        const pinTop = new THREE.Mesh(pinGeo, pinMat);
        pinTop.rotation.x = Math.PI / 2;
        pinTop.position.set(offset, 2.18, 0);
        modelGroup.add(pinTop);

        const pinBot = new THREE.Mesh(pinGeo, pinMat);
        pinBot.rotation.x = Math.PI / 2;
        pinBot.position.set(offset, -2.18, 0);
        modelGroup.add(pinBot);

        // Left and Right rows
        const pinLeft = new THREE.Mesh(pinGeo, pinMat);
        pinLeft.rotation.z = Math.PI / 2;
        pinLeft.position.set(-2.18, offset, 0);
        modelGroup.add(pinLeft);

        const pinRight = new THREE.Mesh(pinGeo, pinMat);
        pinRight.rotation.z = Math.PI / 2;
        pinRight.position.set(2.18, offset, 0);
        modelGroup.add(pinRight);
      }

      // 5. Dual Holographic Orbital Gimbal Rings
      const ringGeo1 = new THREE.TorusGeometry(3.2, 0.035, 16, 80);
      const ringMat1 = new THREE.MeshBasicMaterial({
        color: new THREE.Color(primaryColor),
        transparent: true,
        opacity: 0.75,
      });
      const ring1 = new THREE.Mesh(ringGeo1, ringMat1);
      ring1.name = 'ring1';
      modelGroup.add(ring1);

      const ringGeo2 = new THREE.TorusGeometry(3.8, 0.025, 16, 90);
      const ringMat2 = new THREE.MeshBasicMaterial({
        color: new THREE.Color(accentColor),
        transparent: true,
        opacity: 0.6,
      });
      const ring2 = new THREE.Mesh(ringGeo2, ringMat2);
      ring2.name = 'ring2';
      modelGroup.add(ring2);

      // 6. Real-Time EUV Laser Beam targeting center
      const beamGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(0, 0, 5.5),
        new THREE.Vector3(0, 0, 0.5),
      ]);
      const beamMat = new THREE.LineBasicMaterial({
        color: 0x38bdf8,
        linewidth: 4,
        blending: THREE.AdditiveBlending,
      });
      laserBeam = new THREE.Line(beamGeo, beamMat);
      laserBeam.name = 'laserBeam';
      modelGroup.add(laserBeam);

      // Contact Spark Mesh
      const sparkGeo = new THREE.SphereGeometry(0.18, 16, 16);
      const sparkMat = new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.9,
        blending: THREE.AdditiveBlending,
      });
      laserSpark = new THREE.Mesh(sparkGeo, sparkMat);
      laserSpark.position.set(0, 0, 0.52);
      laserSpark.name = 'laserSpark';
      modelGroup.add(laserSpark);

    } else if (modelType === 'globe') {
      // 1. Inner Glowing Planetary Core
      const coreGeo = new THREE.SphereGeometry(2.1, 32, 32);
      const coreMat = new THREE.MeshStandardMaterial({
        color: 0x07152b,
        emissive: new THREE.Color(primaryColor),
        emissiveIntensity: 0.25,
        roughness: 0.4,
      });
      const globeCore = new THREE.Mesh(coreGeo, coreMat);
      modelGroup.add(globeCore);

      // 2. High-Density Continental Dot Matrix Particles (700 points)
      const globeDotsCount = 700;
      const globeDotPositions = new Float32Array(globeDotsCount * 3);
      for (let i = 0; i < globeDotsCount; i++) {
        const phi = Math.acos(-1 + (2 * i) / globeDotsCount);
        const theta = Math.sqrt(globeDotsCount * Math.PI) * phi;
        const radius = 2.22;
        globeDotPositions[i * 3] = radius * Math.cos(theta) * Math.sin(phi);
        globeDotPositions[i * 3 + 1] = radius * Math.sin(theta) * Math.sin(phi);
        globeDotPositions[i * 3 + 2] = radius * Math.cos(phi);
      }
      const globeDotsGeo = new THREE.BufferGeometry();
      globeDotsGeo.setAttribute('position', new THREE.BufferAttribute(globeDotPositions, 3));
      const globeDotsMat = new THREE.PointsMaterial({
        color: new THREE.Color(neonCyan),
        size: 0.085,
        transparent: true,
        opacity: 0.9,
        blending: THREE.AdditiveBlending,
      });
      const globeDots = new THREE.Points(globeDotsGeo, globeDotsMat);
      modelGroup.add(globeDots);

      // 3. Holographic Wireframe Icosahedron Shell
      const shellGeo = new THREE.IcosahedronGeometry(2.35, 2);
      const shellWire = new THREE.WireframeGeometry(shellGeo);
      const shellMat = new THREE.LineBasicMaterial({
        color: new THREE.Color(secondaryColor),
        transparent: true,
        opacity: 0.35,
      });
      const shell = new THREE.LineSegments(shellWire, shellMat);
      shell.name = 'globeShell';
      modelGroup.add(shell);

      // 4. Global Semiconductor Supply Chain Laser Arcs (3 Arcs)
      for (let a = 0; a < 3; a++) {
        const curve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(Math.cos(a * 2.1) * 2.2, Math.sin(a * 2.1) * 2.2, 0.4),
          new THREE.Vector3(Math.cos(a * 2.1 + 0.8) * 3.1, Math.sin(a * 2.1 + 0.8) * 3.1, 1.4),
          new THREE.Vector3(Math.cos(a * 2.1 + 1.6) * 2.2, Math.sin(a * 2.1 + 1.6) * 2.2, 0.2),
        ]);
        const tubeGeo = new THREE.TubeGeometry(curve, 32, 0.04, 8, false);
        const tubeMat = new THREE.MeshBasicMaterial({
          color: new THREE.Color(accentColor),
          transparent: true,
          opacity: 0.8,
        });
        const arcMesh = new THREE.Mesh(tubeGeo, tubeMat);
        modelGroup.add(arcMesh);
      }

      // 5. Orbiting Satellite Array
      const satGroup = new THREE.Group();
      satGroup.name = 'satellite';
      const satBodyGeo = new THREE.BoxGeometry(0.35, 0.35, 0.35);
      const satBodyMat = new THREE.MeshStandardMaterial({color: 0xffffff, metalness: 0.9});
      const satBody = new THREE.Mesh(satBodyGeo, satBodyMat);
      satGroup.add(satBody);

      const panelGeo = new THREE.BoxGeometry(0.9, 0.22, 0.02);
      const panelMat = new THREE.MeshStandardMaterial({color: 0x0284c7, metalness: 0.8});
      const panelLeft = new THREE.Mesh(panelGeo, panelMat);
      panelLeft.position.x = -0.65;
      satGroup.add(panelLeft);

      const panelRight = new THREE.Mesh(panelGeo, panelMat);
      panelRight.position.x = 0.65;
      satGroup.add(panelRight);

      modelGroup.add(satGroup);
    }

    threeState.current = {
      renderer,
      scene,
      camera,
      modelGroup,
      pulseLight,
      laserSpark,
      particles,
      laserBeam,
    };

    return () => {
      renderer.dispose();
      scene.clear();
      threeState.current = null;
    };
  }, [modelType, primaryColor, secondaryColor, accentColor, portrait]);

  // Frame update
  useEffect(() => {
    const state = threeState.current;
    if (!state) return;

    const {renderer, scene, camera, modelGroup, pulseLight, laserSpark, particles} = state;

    // Smooth continuous cinematic rotation
    const baseRotationY = (frame / fps) * 0.85;
    const baseRotationX = 0.38 + Math.sin(frame / 40) * 0.1;

    modelGroup.rotation.y = baseRotationY;
    modelGroup.rotation.x = baseRotationX;
    modelGroup.scale.setScalar(entrance);

    // Pulse core light & laser spark
    const pulseFactor = Math.sin(frame / 6) * 0.5 + 0.5;
    pulseLight.intensity = 2.5 + pulseFactor * 2.0;

    if (laserSpark) {
      const sparkScale = 0.8 + pulseFactor * 0.8;
      laserSpark.scale.setScalar(sparkScale);
      (laserSpark.material as THREE.MeshBasicMaterial).opacity = 0.6 + pulseFactor * 0.4;
    }

    // Slowly drift ambient particles
    if (particles) {
      particles.rotation.y = frame * 0.0015;
      particles.rotation.x = Math.sin(frame * 0.001) * 0.05;
    }

    // Gimbal Rings
    const ring1 = modelGroup.getObjectByName('ring1');
    if (ring1) {
      ring1.rotation.x = frame * 0.035;
      ring1.rotation.y = frame * 0.02;
    }
    const ring2 = modelGroup.getObjectByName('ring2');
    if (ring2) {
      ring2.rotation.y = -frame * 0.03;
      ring2.rotation.z = frame * 0.015;
    }

    // Satellite Orbit
    const satellite = modelGroup.getObjectByName('satellite');
    if (satellite) {
      const angle = frame * 0.04;
      satellite.position.set(Math.cos(angle) * 3.4, Math.sin(angle) * 1.6, Math.sin(angle) * 3.0);
      satellite.rotation.y = -angle;
    }

    // Camera dolly push-in for cinematic depth
    const dolly = interpolate(frame, [0, durationInFrames], [8.4, 7.3], {
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    camera.position.z = dolly;

    renderer.render(scene, camera);
  }, [frame, fps, entrance, durationInFrames]);

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      {/* 3D WebGL Canvas Viewport */}
      <div
        style={{
          position: 'relative',
          width: portrait ? 960 : 1280,
          height: portrait ? 1080 : 800,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${entrance})`,
          filter: `drop-shadow(0 0 60px ${primaryColor}44)`,
        }}
      >
        <canvas
          ref={canvasRef}
          style={{
            width: '100%',
            height: '100%',
            display: 'block',
          }}
        />

        {/* Futuristic Sci-Fi FUI Targeting Brackets */}
        <div
          style={{
            position: 'absolute',
            top: 40,
            left: 40,
            width: 44,
            height: 44,
            borderTop: `3px solid ${primaryColor}`,
            borderLeft: `3px solid ${primaryColor}`,
            opacity: 0.85,
          }}
        />
        <div
          style={{
            position: 'absolute',
            top: 40,
            right: 40,
            width: 44,
            height: 44,
            borderTop: `3px solid ${primaryColor}`,
            borderRight: `3px solid ${primaryColor}`,
            opacity: 0.85,
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 40,
            left: 40,
            width: 44,
            height: 44,
            borderBottom: `3px solid ${primaryColor}`,
            borderLeft: `3px solid ${primaryColor}`,
            opacity: 0.85,
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 40,
            right: 40,
            width: 44,
            height: 44,
            borderBottom: `3px solid ${primaryColor}`,
            borderRight: `3px solid ${primaryColor}`,
            opacity: 0.85,
          }}
        />

        {/* Real-Time Telemetry HUD Overlay */}
        <div
          style={{
            position: 'absolute',
            top: portrait ? 70 : 45,
            left: 70,
            display: 'flex',
            flexDirection: 'column',
            gap: 4,
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 12,
            letterSpacing: 2,
            color: `${primaryColor}CC`,
            textTransform: 'uppercase',
            pointerEvents: 'none',
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 6}}>
            <span style={{width: 6, height: 6, borderRadius: '50%', background: '#10b981', boxShadow: '0 0 8px #10b981'}} />
            <span>OPTICAL SENSOR // ONLINE</span>
          </div>
          <div style={{color: '#94a3b8', fontSize: 11}}>
            LAT: {(35.6895 + Math.sin(frame / 60) * 0.05).toFixed(4)}° N
          </div>
          <div style={{color: '#94a3b8', fontSize: 11}}>
            EUV WAVELENGTH: 13.5 nm
          </div>
        </div>

        {/* Right Corner Hardware Status Badge */}
        <div
          style={{
            position: 'absolute',
            top: portrait ? 70 : 45,
            right: 70,
            background: 'rgba(15, 23, 42, 0.75)',
            border: `1px solid ${primaryColor}55`,
            backdropFilter: 'blur(10px)',
            borderRadius: 8,
            padding: '8px 16px',
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 12,
            color: '#FFFFFF',
            letterSpacing: 1.5,
            textAlign: 'right',
            boxShadow: '0 8px 30px rgba(0,0,0,0.6)',
          }}
        >
          <div style={{color: primaryColor, fontWeight: 700}}>
            {data.badge || '3D HARDWARE MODEL'}
          </div>
          <div style={{color: '#94a3b8', fontSize: 10, marginTop: 2}}>
            EUV TWINSCAN EXE:5000
          </div>
        </div>
      </div>

      {/* Dynamic Telemetry Specs Cards (Bottom Section) */}
      {data.specs && data.specs.length > 0 && (
        <div
          style={{
            position: 'absolute',
            bottom: portrait ? 130 : 60,
            display: 'flex',
            gap: 16,
            zIndex: 30,
            opacity: interpolate(frame, [15, 30], [0, 1], {extrapolateRight: 'clamp'}),
            transform: `translateY(${interpolate(frame, [15, 30], [20, 0], {extrapolateRight: 'clamp'})}px)`,
          }}
        >
          {data.specs.map((spec, idx) => (
            <div
              key={idx}
              style={{
                background: 'rgba(15, 23, 42, 0.85)',
                border: `1.5px solid ${idx === 0 ? primaryColor : idx === 1 ? secondaryColor : accentColor}88`,
                backdropFilter: 'blur(12px)',
                borderRadius: 14,
                padding: '10px 20px',
                textAlign: 'center',
                boxShadow: '0 12px 35px rgba(0, 0, 0, 0.75)',
              }}
            >
              <div
                style={{
                  fontSize: 11,
                  fontFamily: '"JetBrains Mono", monospace',
                  letterSpacing: 1.5,
                  color: '#94a3b8',
                  textTransform: 'uppercase',
                  marginBottom: 2,
                }}
              >
                {spec.label}
              </div>
              <div
                style={{
                  fontSize: 20,
                  fontWeight: 900,
                  color: idx === 0 ? primaryColor : idx === 1 ? secondaryColor : accentColor,
                  fontFamily: '"Montserrat", -apple-system, sans-serif',
                  letterSpacing: 0.5,
                  textShadow: `0 0 16px ${idx === 0 ? primaryColor : idx === 1 ? secondaryColor : accentColor}88`,
                }}
              >
                {spec.value}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
