import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const clamp = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => x * x * x * (x * (x * 6 - 15) + 10);
const lerp = THREE.MathUtils.lerp;

function createMannequin() {
  const root = new THREE.Group();
  root.name = 'camera-test-character';
  root.position.set(0, 0, 0);
  root.rotation.set(0, 0, 0);

  const hoodie = new THREE.MeshStandardMaterial({ color: 0x454b55, roughness: 0.88 });
  const pants = new THREE.MeshStandardMaterial({ color: 0x20242b, roughness: 0.92 });
  const skin = new THREE.MeshStandardMaterial({ color: 0xc58f75, roughness: 0.9 });
  const hair = new THREE.MeshStandardMaterial({ color: 0x17191f, roughness: 0.82 });
  const shoes = new THREE.MeshStandardMaterial({ color: 0x111318, roughness: 0.95 });
  const eyeMat = new THREE.MeshStandardMaterial({ color: 0x17151a, roughness: 0.6 });

  function part(geometry, material, position, scale = null) {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(...position);
    if (scale) mesh.scale.set(...scale);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    root.add(mesh);
    return mesh;
  }

  function limb(a, b, radius, material, radiusB = radius) {
    const start = new THREE.Vector3(...a);
    const end = new THREE.Vector3(...b);
    const direction = new THREE.Vector3().subVectors(end, start);
    const length = direction.length();
    const mesh = new THREE.Mesh(
      new THREE.CylinderGeometry(radiusB, radius, length, 12, 1),
      material
    );
    mesh.position.copy(start).add(end).multiplyScalar(0.5);
    mesh.quaternion.setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      direction.normalize()
    );
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    root.add(mesh);

    for (const p of [start, end]) {
      const joint = new THREE.Mesh(
        new THREE.SphereGeometry(radius, 12, 10),
        material
      );
      joint.position.copy(p);
      joint.castShadow = true;
      joint.receiveShadow = true;
      root.add(joint);
    }
    return mesh;
  }

  // Shoes and legs. Character faces +Z and stays fixed.
  part(new THREE.BoxGeometry(0.34, 0.16, 0.52), shoes, [-0.19, 0.09, 0.12]);
  part(new THREE.BoxGeometry(0.34, 0.16, 0.52), shoes, [0.19, 0.09, 0.12]);

  limb([-0.19, 0.18, 0], [-0.19, 0.88, 0], 0.105, pants, 0.12);
  limb([0.19, 0.18, 0], [0.19, 0.88, 0], 0.105, pants, 0.12);

  // Hoodie torso, neck and head.
  part(
    new THREE.CapsuleGeometry(0.29, 0.48, 6, 12),
    hoodie,
    [0, 1.25, 0],
    [1, 1, 0.72]
  );

  part(new THREE.CylinderGeometry(0.085, 0.09, 0.16, 12), skin, [0, 1.68, 0]);

  part(
    new THREE.SphereGeometry(0.235, 20, 16),
    skin,
    [0, 1.94, 0.015],
    [0.88, 1.08, 0.86]
  );

  // Three-dimensional hair.
  part(
    new THREE.SphereGeometry(0.245, 20, 14, 0, Math.PI * 2, 0, Math.PI * 0.58),
    hair,
    [0, 2.015, -0.012],
    [1.04, 0.92, 0.98]
  );

  part(
    new THREE.SphereGeometry(0.16, 16, 10),
    hair,
    [-0.12, 2.105, 0.11],
    [1.0, 0.42, 0.75]
  );

  // Eyes on the front (+Z).
  part(
    new THREE.SphereGeometry(0.025, 10, 8),
    eyeMat,
    [-0.075, 1.965, 0.207],
    [1, 1, 0.5]
  );

  part(
    new THREE.SphereGeometry(0.025, 10, 8),
    eyeMat,
    [0.075, 1.965, 0.207],
    [1, 1, 0.5]
  );

  // Arms and hands.
  limb([-0.27, 1.48, 0], [-0.43, 1.02, 0.035], 0.095, hoodie, 0.075);
  limb([0.27, 1.48, 0], [0.43, 1.02, 0.035], 0.095, hoodie, 0.075);

  part(new THREE.SphereGeometry(0.075, 12, 10), skin, [-0.43, 0.94, 0.045]);
  part(new THREE.SphereGeometry(0.075, 12, 10), skin, [0.43, 0.94, 0.045]);

  return root;
}

export async function createStage(width, height, sceneConfig) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x060b14);
  scene.fog = new THREE.FogExp2(0x0b1526, 0.032);

  const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 120);

  // Moonlit horror night sky gradient dome + soft moon glow
  const skyCanvas = document.createElement('canvas');
  skyCanvas.width = 256;
  skyCanvas.height = 256;
  const sctx = skyCanvas.getContext('2d');
  const skyGrad = sctx.createLinearGradient(0, 0, 0, 256);
  skyGrad.addColorStop(0.0, '#040812');
  skyGrad.addColorStop(0.45, '#0b1628');
  skyGrad.addColorStop(0.72, '#1a2f4d');
  skyGrad.addColorStop(1.0, '#0a1220');
  sctx.fillStyle = skyGrad;
  sctx.fillRect(0, 0, 256, 256);
  const skyTex = new THREE.CanvasTexture(skyCanvas);
  skyTex.colorSpace = THREE.SRGBColorSpace;
  const skyDome = new THREE.Mesh(
    new THREE.SphereGeometry(65, 24, 16),
    new THREE.MeshBasicMaterial({ map: skyTex, side: THREE.BackSide, fog: false })
  );
  scene.add(skyDome);

  // Helper: soft radial glow / mist texture
  function makeRadialTex(innerColor, midColor) {
    const c = document.createElement('canvas');
    c.width = 128;
    c.height = 128;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(64, 64, 2, 64, 64, 62);
    g.addColorStop(0.0, innerColor);
    g.addColorStop(0.35, midColor);
    g.addColorStop(1.0, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  // Soft misty moon halo behind forest treeline
  const moonHalo = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: makeRadialTex('rgba(215,235,255,0.95)', 'rgba(110,160,225,0.32)'),
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false
    })
  );
  moonHalo.position.set(3.5, 19, -46);
  moonHalo.scale.set(18, 18, 1);
  scene.add(moonHalo);

  // M3 v2: Load textured 3D Dark Horror Japanese Night Alley (.glb)
  const loader = new GLTFLoader();
  const gltf = await loader.loadAsync('/assets/environments/horror-alley.glb');
  const environment = gltf.scene;
  environment.name = 'horror-alley-environment';
  environment.traverse((child) => {
    if (child.isMesh) {
      child.castShadow = true;
      child.receiveShadow = true;
    }
  });
  scene.add(environment);

  // High-contrast chiaroscuro horror lighting
  scene.add(new THREE.HemisphereLight(0x3a5d90, 0x060910, 0.42));

  // Dramatic back-side moonlight casting long shadows & crisp rim light
  const moonlight = new THREE.DirectionalLight(0x92c4ff, 3.0);
  moonlight.position.set(8, 15, -14);
  moonlight.castShadow = true;
  moonlight.shadow.mapSize.set(1024, 1024);
  moonlight.shadow.camera.left = -12;
  moonlight.shadow.camera.right = 12;
  moonlight.shadow.camera.top = 12;
  moonlight.shadow.camera.bottom = -12;
  moonlight.shadow.camera.far = 42;
  scene.add(moonlight);

  // Alley pole streetlamp SpotLight + volumetric beam cone
  const streetLamp = new THREE.SpotLight(0xa8d0ff, 46, 22, Math.PI * 0.34, 0.72, 1.5);
  streetLamp.position.set(3.9, 5.45, -7.2);
  streetLamp.target.position.set(0.8, 0, -5.8);
  streetLamp.castShadow = true;
  scene.add(streetLamp);
  scene.add(streetLamp.target);

  const lampCone = new THREE.Mesh(
    new THREE.ConeGeometry(2.6, 5.6, 20, 1, true),
    new THREE.MeshBasicMaterial({
      color: 0x8ebeff,
      transparent: true,
      opacity: 0.09,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    })
  );
  lampCone.position.set(3.2, 2.75, -6.9);
  lampCone.rotation.z = -0.22;
  lampCone.rotation.x = 0.1;
  scene.add(lampCone);

  // Hero house warm amber upstairs window PointLight + soft cinema bloom
  const windowLight = new THREE.PointLight(0xff8c2b, 40, 24, 1.5);
  windowLight.position.set(1.7, 4.65, -13.0);
  scene.add(windowLight);

  const windowBloom = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: makeRadialTex('rgba(255,175,85,0.75)', 'rgba(255,115,35,0.22)'),
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    })
  );
  windowBloom.position.set(1.7, 4.65, -13.45);
  windowBloom.scale.set(5.5, 4.2, 1);
  scene.add(windowBloom);

  // Moody protagonist key/rim fill so character reads clearly in close-up & 180-deg orbit
  const characterKey = new THREE.SpotLight(0x88baff, 9.5, 13, Math.PI * 0.32, 0.85, 1.4);
  characterKey.position.set(-2.2, 3.4, 3.6);
  characterKey.target.position.set(0, 1.3, 0);
  scene.add(characterKey);
  scene.add(characterKey.target);

  // Low-lying volumetric ground mist layers drifting over wet asphalt
  const mistTex = makeRadialTex('rgba(130,170,215,0.22)', 'rgba(85,125,175,0.09)');
  const mistLayers = [];
  for (let i = 0; i < 12; i++) {
    const m = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: mistTex,
        transparent: true,
        opacity: 0.55,
        depthWrite: false
      })
    );
    const baseX = ((i % 3) - 1) * 2.4;
    const baseY = 0.45 + (i % 4) * 0.22;
    const baseZ = 4.0 - i * 1.9;
    m.position.set(baseX, baseY, baseZ);
    m.scale.set(6.5 + (i % 3) * 1.6, 2.2 + (i % 2) * 0.8, 1);
    m.userData = { baseX, speed: 0.18 + (i % 3) * 0.08, phase: i * 1.1 };
    scene.add(m);
    mistLayers.push(m);
  }

  // Temporary solid 3D mannequin for camera testing.
  const character = createMannequin();
  scene.add(character);

  const blob = new THREE.Mesh(
    new THREE.CircleGeometry(0.5, 24),
    new THREE.MeshBasicMaterial({
      color: 0x000000,
      transparent: true,
      opacity: 0.35,
      fog: false
    })
  );
  blob.rotation.x = -Math.PI / 2;
  blob.scale.set(1, 0.55, 1);
  blob.position.y = 0.01;
  scene.add(blob);


  const target = new THREE.Vector3(0, 1.05, 0);
  const CAMERA_CONFIG = sceneConfig;

  const supportedTypes = new Set([
    'dolly',
    'track',
    'pan',
    'tilt',
    'orbit'
  ]);

  const validVector = (v) =>
    Array.isArray(v) &&
    v.length === 3 &&
    v.every(Number.isFinite);

  if (
    !CAMERA_CONFIG ||
    !Number.isFinite(CAMERA_CONFIG.duration) ||
    CAMERA_CONFIG.duration <= 0 ||
    !Array.isArray(CAMERA_CONFIG.shots) ||
    CAMERA_CONFIG.shots.length === 0
  ) {
    throw new Error('Invalid camera scene configuration');
  }

  let previousEnd = 0;

  for (const [index, shot] of CAMERA_CONFIG.shots.entries()) {
    if (
      !Number.isFinite(shot.start) ||
      !Number.isFinite(shot.end) ||
      shot.start < 0 ||
      shot.end <= shot.start ||
      shot.end > CAMERA_CONFIG.duration ||
      shot.start < previousEnd - 0.000001 ||
      !supportedTypes.has(shot.type)
    ) {
      throw new Error(`Invalid camera shot at index ${index}`);
    }

    previousEnd = shot.end;

    if (shot.type === 'orbit') {
      if (
        !validVector(shot.target) ||
        !shot.from ||
        !shot.to ||
        !['angle', 'radius', 'height'].every(
          key =>
            Number.isFinite(shot.from[key]) &&
            Number.isFinite(shot.to[key])
        ) ||
        !Number.isFinite(shot.fov)
      ) {
        throw new Error(`Invalid orbit data at shot ${index}`);
      }
    } else if (
      !shot.from ||
      !shot.to ||
      !validVector(shot.from.position) ||
      !validVector(shot.to.position) ||
      !validVector(shot.from.target) ||
      !validVector(shot.to.target) ||
      !Number.isFinite(shot.from.fov) ||
      !Number.isFinite(shot.to.fov)
    ) {
      throw new Error(`Invalid camera pose at shot ${index}`);
    }
  }

  const smoothStep = x => x * x * (3 - 2 * x);

  const easeInOut = x =>
    x < 0.5
      ? 4 * x * x * x
      : 1 - Math.pow(-2 * x + 2, 3) / 2;

  function getEasedProgress(shot, progress) {
    switch (shot.easing) {
      case 'linear':
        return progress;

      case 'ease-in':
        return progress * progress;

      case 'ease-out':
        return 1 - Math.pow(1 - progress, 2);

      case 'ease-in-out':
        return easeInOut(progress);

      case 'smooth':
      default:
        return smoothStep(progress);
    }
  }

  function update(t) {
    const time = THREE.MathUtils.clamp(
      t,
      0,
      CAMERA_CONFIG.duration
    );

    const shotIndex = CAMERA_CONFIG.shots.findIndex(
      (shot, index) =>
        time >= shot.start &&
        (
          time < shot.end ||
          (
            index === CAMERA_CONFIG.shots.length - 1 &&
            time <= shot.end
          )
        )
    );

    if (shotIndex === -1) return;

    const shot = CAMERA_CONFIG.shots[shotIndex];

    const progress = clamp(
      (time - shot.start) / (shot.end - shot.start)
    );

    const k = getEasedProgress(shot, progress);

    if (shot.type === 'orbit') {
      const angle = lerp(
        shot.from.angle,
        shot.to.angle,
        k
      );

      const radius = lerp(
        shot.from.radius,
        shot.to.radius,
        k
      );

      const height = lerp(
        shot.from.height,
        shot.to.height,
        k
      );

      camera.position.set(
        -radius * Math.sin(angle),
        height,
        radius * Math.cos(angle)
      );

      target.set(...shot.target);
      camera.fov = shot.fov;
    } else {
      const fromPosition = new THREE.Vector3(
        ...shot.from.position
      );

      const toPosition = new THREE.Vector3(
        ...shot.to.position
      );

      const fromTarget = new THREE.Vector3(
        ...shot.from.target
      );

      const toTarget = new THREE.Vector3(
        ...shot.to.target
      );

      camera.position.lerpVectors(
        fromPosition,
        toPosition,
        k
      );

      target.lerpVectors(
        fromTarget,
        toTarget,
        k
      );

      camera.fov = lerp(
        shot.from.fov,
        shot.to.fov,
        k
      );
    }

    if (shot.shake) {
      const amount = Number.isFinite(shot.shake.amount)
        ? Math.max(0, shot.shake.amount)
        : 0.025;

      const frequency = Number.isFinite(shot.shake.frequency)
        ? Math.max(0, shot.shake.frequency)
        : 18;

      const fadeIn = clamp(progress / 0.15);
      const fadeOut = clamp((1 - progress) / 0.15);
      const strength = amount * Math.min(fadeIn, fadeOut);

      camera.position.x +=
        Math.sin(time * frequency) * strength;

      camera.position.y +=
        Math.cos(time * frequency * 1.37) *
        strength * 0.65;
    }

    for (const m of mistLayers) {
      m.position.x = m.userData.baseX + Math.sin(time * m.userData.speed + m.userData.phase) * 0.65;
    }

    camera.updateProjectionMatrix();
    camera.lookAt(target);
  }


  return { renderer, scene, camera, update };
                                }
