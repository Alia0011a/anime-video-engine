import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { createCinematicCamera } from './camera.js';
const clamp = (x) => Math.min(1, Math.max(0, x));

async function loadProtagonist(loader) {
  const gltf = await loader.loadAsync('/assets/characters/main-protagonist.glb');
  const root = gltf.scene;
  root.name = 'main-protagonist';
  root.position.set(0, 0, 0);
  root.rotation.set(0, 0, 0);

  root.traverse((child) => {
    if (child.isMesh) {
      child.castShadow = true;
      child.receiveShadow = true;
      // Prevent skinned mesh frustum-culling artifacts in tight close-up & orbit shots
      if (child.isSkinnedMesh) {
        child.frustumCulled = false;
      }
    }
  });

  // Ground-contact safety check: ensure soles rest cleanly at Y = 0
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root);
  if (Number.isFinite(box.min.y) && Math.abs(box.min.y) > 0.002) {
    root.position.y -= box.min.y;
  }

  let mixer = null;
  const actions = {};
  if (gltf.animations && gltf.animations.length > 0) {
    mixer = new THREE.AnimationMixer(root);
    for (const clip of gltf.animations) {
      const action = mixer.clipAction(clip);
      action.play();
      action.setEffectiveWeight(0);
      actions[clip.name] = action;
    }
    const defaultAction =
      actions.Idle ||
      Object.values(actions)[0];
    if (defaultAction) defaultAction.setEffectiveWeight(1);
  }

  const rightHandBone =
    root.getObjectByName('hand.R') ||
    root.getObjectByName('handR') ||
    null;

  return { root, mixer, actions, rightHandBone };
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

  // Alley pole streetlamp SpotLight + soft GLSL volumetric light shaft (M3.3)
  const streetLamp = new THREE.SpotLight(0xa8d0ff, 46, 22, Math.PI * 0.34, 0.72, 1.5);
  streetLamp.position.set(3.9, 5.45, -7.2);
  streetLamp.target.position.set(0.8, 0, -5.8);
  streetLamp.castShadow = true;
  scene.add(streetLamp);
  scene.add(streetLamp.target);

  // Soft radial lamp bulb glow halo
  const lampHalo = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: makeRadialTex('rgba(215,235,255,0.92)', 'rgba(120,175,245,0.28)'),
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    })
  );
  lampHalo.position.set(3.85, 5.46, -7.2);
  lampHalo.scale.set(1.8, 1.8, 1);
  scene.add(lampHalo);

  // Custom soft volumetric light shaft shader (Fresnel edge fade + vertical falloff + subtle mist wisps)
  const lampBeamMat = new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(0x8ebeff) },
      uTime: { value: 0.0 },
      uOpacity: { value: 0.24 }
    },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vViewDir = normalize(-mvPos.xyz);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      void main() {
        // Soft Fresnel falloff eliminates hard triangular cone edges
        float edge = pow(abs(dot(normalize(vNormal), normalize(vViewDir))), 2.35);
        // Smooth vertical fade: brighter near lamp head (vUv.y = 1), softly dissolving at ground (vUv.y = 0)
        float vFade = smoothstep(0.0, 0.42, vUv.y) * smoothstep(1.0, 0.86, vUv.y);
        // Subtle drifting fog wisps inside the beam
        float wisp = 0.84 + 0.16 * sin(vUv.y * 9.0 - uTime * 0.9 + sin(vUv.x * 12.56 + uTime * 0.4));
        float alpha = edge * vFade * wisp * uOpacity;
        gl_FragColor = vec4(uColor, alpha);
      }
    `,
    transparent: true,
    side: THREE.FrontSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false
  });
  const lampCone = new THREE.Mesh(
    new THREE.ConeGeometry(2.8, 5.7, 36, 12, true),
    lampBeamMat
  );
  lampCone.position.set(3.2, 2.72, -6.9);
  lampCone.rotation.z = -0.22;
  lampCone.rotation.x = 0.1;
  scene.add(lampCone);

  // Subtle floating dust/mist motes caught inside the streetlamp beam (M3.4)
  const moteCount = 36;
  const motePositions = new Float32Array(moteCount * 3);
  const moteBase = [];
  for (let i = 0; i < moteCount; i++) {
    const mx = 2.0 + ((i * 37) % 100) / 100 * 2.5;
    const my = 0.4 + ((i * 53) % 100) / 100 * 4.7;
    const mz = -8.2 + ((i * 29) % 100) / 100 * 2.4;
    motePositions[i * 3] = mx;
    motePositions[i * 3 + 1] = my;
    motePositions[i * 3 + 2] = mz;
    moteBase.push({ x: mx, y: my, z: mz, phase: i * 0.9 });
  }
  const moteGeo = new THREE.BufferGeometry();
  moteGeo.setAttribute('position', new THREE.BufferAttribute(motePositions, 3));
  const motePoints = new THREE.Points(
    moteGeo,
    new THREE.PointsMaterial({
      map: makeRadialTex('rgba(200,225,255,0.85)', 'rgba(130,175,235,0.22)'),
      size: 0.14,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    })
  );
  scene.add(motePoints);

  // Soft-feathered glossy rainwater puddles blending smoothly into wet cracked asphalt (M3.2 + M3.3)
  const puddleAlpha = makeRadialTex('rgba(255,255,255,0.85)', 'rgba(255,255,255,0.28)');
  const puddleMat = new THREE.MeshStandardMaterial({
    color: 0x0b121e,
    roughness: 0.05,
    metalness: 0.30,
    transparent: true,
    opacity: 0.62,
    alphaMap: puddleAlpha,
    depthWrite: false
  });
  for (const [px, pz, sx, sz, rot] of [
    [-1.4,  3.2, 2.2, 1.4,  0.25],
    [ 1.8,  1.5, 2.5, 1.6, -0.18],
    [-2.1, -2.8, 2.3, 1.3,  0.40],
    [ 1.3, -5.8, 3.0, 1.8, -0.12],
    [-1.1, -8.5, 2.6, 1.5,  0.15]
  ]) {
    const puddle = new THREE.Mesh(new THREE.PlaneGeometry(sx, sz), puddleMat);
    puddle.rotation.x = -Math.PI / 2;
    puddle.rotation.z = rot;
    puddle.position.set(px, 0.008, pz);
    puddle.receiveShadow = true;
    scene.add(puddle);
  }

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
// Soft front fill light for clearer face and hoodie details
const characterFill = new THREE.PointLight(0x9bbcff, 3.5, 8, 2);
characterFill.position.set(1.8, 2.1, 2.8);
scene.add(characterFill);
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

  // M4 + M5: Load rigged 3D anime protagonist (.glb) with multi-clip animations
  const {
    root: character,
    mixer: characterMixer,
    actions: characterActions,
    rightHandBone
  } = await loadProtagonist(loader);
  scene.add(character);

  // Focused handheld flashlight beam (activated smoothly during FlashlightHold shots)
  const handFlashlight = new THREE.SpotLight(0xdbeaff, 0, 18, Math.PI * 0.22, 0.65, 1.4);
  handFlashlight.position.set(-0.35, 1.15, 0.35);
  handFlashlight.target.position.set(-0.2, 0.9, 5.0);
  scene.add(handFlashlight);
  scene.add(handFlashlight.target);

  const handWorldPos = new THREE.Vector3();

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


  const CAMERA_CONFIG = sceneConfig;
  const cameraRig = createCinematicCamera(camera, CAMERA_CONFIG);

  function update(t) {
    const time = THREE.MathUtils.clamp(t, 0, CAMERA_CONFIG.duration);
    const { shot, shotIndex, progress } = cameraRig.update(time);

    if (characterMixer) {
const CAMERA_CONFIG = sceneConfig;
const cameraRig = createCinematicCamera(camera, CAMERA_CONFIG);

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

    if (characterMixer) {
      const targetAnim = shot.animation || 'Idle';
      const prevAnim =
        shotIndex > 0 ? (CAMERA_CONFIG.shots[shotIndex - 1].animation || 'Idle') : targetAnim;
      const blendDuration = 0.85;
      const localElapsed = time - shot.start;
      const useBlend = shotIndex > 0 && prevAnim !== targetAnim && localElapsed < blendDuration;
      const wTarget = useBlend ? easeInOut(clamp(localElapsed / blendDuration)) : 1.0;
      const wPrev = useBlend ? 1.0 - wTarget : 0.0;

      for (const [name, action] of Object.entries(characterActions)) {
        if (name === targetAnim) {
          action.setEffectiveWeight(wTarget);
        } else if (useBlend && name === prevAnim) {
          action.setEffectiveWeight(wPrev);
        } else {
          action.setEffectiveWeight(0);
        }
      }
      // Fallback if requested clip name is absent
      if (!characterActions[targetAnim] && characterActions.Idle) {
        characterActions.Idle.setEffectiveWeight(1);
      }

      characterMixer.setTime(time);

      // Sync handheld flashlight beam to right hand bone during FlashlightHold shots
      const flashWeight = characterActions.FlashlightHold
        ? characterActions.FlashlightHold.getEffectiveWeight()
        : 0;
      if (flashWeight > 0.01) {
        character.updateMatrixWorld(true);
        if (rightHandBone) {
          rightHandBone.getWorldPosition(handWorldPos);
          handFlashlight.position.copy(handWorldPos).add(new THREE.Vector3(0, 0.02, 0.08));
        }
        const scanX = Math.sin(time * 1.57) * 0.9;
        handFlashlight.target.position.set(
          handFlashlight.position.x + scanX,
          handFlashlight.position.y - 0.12,
          handFlashlight.position.z + 5.5
        );
        handFlashlight.intensity = 28 * flashWeight;
      } else {
        handFlashlight.intensity = 0;
      }
    }

    // M3.3 + M3.4: Subtle horror atmosphere (volumetric beam mist, flickering lights, drifting motes)
    lampBeamMat.uniforms.uTime.value = time;
    const lampFlicker =
      0.94 +
      0.06 * Math.sin(time * 7.3) * Math.sin(time * 19.1) -
      0.16 * Math.exp(-Math.pow((time - 4.25) / 0.09, 2));
    streetLamp.intensity = 46 * lampFlicker;
    lampBeamMat.uniforms.uOpacity.value = 0.24 * lampFlicker;
    lampHalo.material.opacity = 0.85 * lampFlicker;

    const winFlicker =
      0.95 +
      0.05 * Math.sin(time * 5.2 + 0.7) -
      0.24 * Math.exp(-Math.pow((time - 2.65) / 0.11, 2)) -
      0.18 * Math.exp(-Math.pow((time - 6.85) / 0.08, 2));
    windowLight.intensity = 40 * winFlicker;
    windowBloom.material.opacity = 0.92 * winFlicker;

    const mPos = moteGeo.attributes.position;
    for (let i = 0; i < moteBase.length; i++) {
      const b = moteBase[i];
      mPos.setXYZ(
        i,
        b.x + Math.sin(time * 0.45 + b.phase) * 0.18,
        b.y + Math.cos(time * 0.32 + b.phase) * 0.12,
        b.z + Math.sin(time * 0.38 + b.phase * 1.3) * 0.14
      );
    }
    mPos.needsUpdate = true;

    for (const m of mistLayers) {
      m.position.x = m.userData.baseX + Math.sin(time * m.userData.speed + m.userData.phase) * 0.65;
    }

    cameraRig.update(time);
  }


  return { renderer, scene, camera, update };
                                }
