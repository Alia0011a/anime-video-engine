
import * as THREE from 'three';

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

export function createStage(width, height, sceneConfig) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x2a3060);
  scene.fog = new THREE.Fog(0x2a3060, 8, 20);

  const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 50);

  const mat = (color, rough = 0.9) =>
    new THREE.MeshStandardMaterial({ color, roughness: rough });

  // Floor.
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(14, 14),
    mat(0x6a6f9a)
  );
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // Back wall.
  const backWall = new THREE.Mesh(
    new THREE.PlaneGeometry(14, 6),
    mat(0x5a6396)
  );
  backWall.position.set(0, 3, -4);
  backWall.receiveShadow = true;
  scene.add(backWall);

  // Side wall.
  const sideWall = new THREE.Mesh(
    new THREE.PlaneGeometry(14, 6),
    mat(0x6872a8)
  );
  sideWall.position.set(-4, 3, 0);
  sideWall.rotation.y = Math.PI / 2;
  sideWall.receiveShadow = true;
  scene.add(sideWall);

  // Window glow.
  const windowGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.6, 2.2),
    new THREE.MeshBasicMaterial({
      color: 0xffd9a0,
      fog: false
    })
  );
  windowGlow.position.set(1.4, 2.3, -3.98);
  scene.add(windowGlow);

  // Environment props.
  const addBox = (w, h, d, x, y, z, color) => {
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(w, h, d),
      mat(color)
    );
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
  };

  addBox(0.9, 0.8, 0.9, -2.3, 0.4, -1.8, 0x7a5c4a);
  addBox(0.5, 0.5, 0.5, -2.9, 0.25, -0.8, 0x8d6b55);
  addBox(0.5, 3, 0.5, 2.8, 1.5, -2.2, 0x4a4f78);

  // Lighting.
  scene.add(new THREE.HemisphereLight(0xaab4f0, 0x4a4066, 2.2));

  const sun = new THREE.DirectionalLight(0xffd2a0, 3.2);
  sun.position.set(3, 5, 2.5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.camera.left = -6;
  sun.shadow.camera.right = 6;
  sun.shadow.camera.top = 6;
  sun.shadow.camera.bottom = -6;
  sun.shadow.camera.far = 20;
  scene.add(sun);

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

    camera.updateProjectionMatrix();
    camera.lookAt(target);
  }

  
  return { renderer, scene, camera, update };
}
