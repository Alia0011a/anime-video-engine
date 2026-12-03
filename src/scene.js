import * as THREE from 'three';

const clamp = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => x * x * (3 - 2 * x);
const lerp = THREE.MathUtils.lerp;

// Placeholder anime-style character drawn on a canvas (no image files needed).
function makeCharacterTexture() {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 1024;
  const g = c.getContext('2d');
  const rr = (x, y, w, h, r, fill) => {
    g.beginPath();
    g.roundRect(x, y, w, h, r);
    g.fillStyle = fill;
    g.fill();
  };
  rr(150, 640, 90, 330, 30, '#2b2d4f'); // left leg
  rr(272, 640, 90, 330, 30, '#2b2d4f'); // right leg
  rr(135, 950, 110, 50, 22, '#e8e8f0'); // left shoe
  rr(267, 950, 110, 50, 22, '#e8e8f0'); // right shoe
  rr(70, 345, 70, 290, 34, '#c8374d'); // left arm
  rr(372, 345, 70, 290, 34, '#c8374d'); // right arm
  rr(135, 330, 242, 330, 40, '#e0475e'); // jacket
  rr(228, 300, 56, 60, 14, '#f3cdb3'); // neck
  g.beginPath(); // back hair
  g.ellipse(256, 235, 125, 150, 0, 0, Math.PI * 2);
  g.fillStyle = '#4b2f7a';
  g.fill();
  g.beginPath(); // face
  g.ellipse(256, 245, 92, 100, 0, 0, Math.PI * 2);
  g.fillStyle = '#f7d9c4';
  g.fill();
  g.beginPath(); // bangs
  g.moveTo(150, 215);
  g.quadraticCurveTo(256, 80, 362, 215);
  g.lineTo(330, 175);
  g.lineTo(290, 215);
  g.lineTo(256, 165);
  g.lineTo(222, 215);
  g.lineTo(182, 175);
  g.closePath();
  g.fillStyle = '#5d3a96';
  g.fill();
  for (const x of [212, 300]) { // eyes
    g.beginPath();
    g.ellipse(x, 262, 20, 28, 0, 0, Math.PI * 2);
    g.fillStyle = '#ffffff';
    g.fill();
    g.beginPath();
    g.ellipse(x, 268, 13, 21, 0, 0, Math.PI * 2);
    g.fillStyle = '#27a3c7';
    g.fill();
    g.beginPath();
    g.arc(x - 4, 258, 5, 0, Math.PI * 2);
    g.fillStyle = '#ffffff';
    g.fill();
  }
  g.beginPath(); // mouth
  g.arc(256, 305, 14, 0.15 * Math.PI, 0.85 * Math.PI);
  g.lineWidth = 4;
  g.strokeStyle = '#a2495b';
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

export function createStage(width, height) {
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

  // --- simple 3D environment: a corner of a room ---
  const mat = (color, rough = 0.9) =>
    new THREE.MeshStandardMaterial({ color, roughness: rough });

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), mat(0x6a6f9a));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  const backWall = new THREE.Mesh(new THREE.PlaneGeometry(14, 6), mat(0x5a6396));
  backWall.position.set(0, 3, -4);
  backWall.receiveShadow = true;
  scene.add(backWall);

  const sideWall = new THREE.Mesh(new THREE.PlaneGeometry(14, 6), mat(0x6872a8));
  sideWall.position.set(-4, 3, 0);
  sideWall.rotation.y = Math.PI / 2;
  sideWall.receiveShadow = true;
  scene.add(sideWall);

  const windowGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.6, 2.2),
    new THREE.MeshBasicMaterial({ color: 0xffd9a0, fog: false })
  );
  windowGlow.position.set(1.4, 2.3, -3.98);
  scene.add(windowGlow);

  const addBox = (w, h, d, x, y, z, color) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(color));
    m.position.set(x, y, z);
    m.castShadow = true;
    m.receiveShadow = true;
    scene.add(m);
  };
  addBox(0.9, 0.8, 0.9, -2.3, 0.4, -1.8, 0x7a5c4a); // crate
  addBox(0.5, 0.5, 0.5, -2.9, 0.25, -0.8, 0x8d6b55); // small crate
  addBox(0.5, 3, 0.5, 2.8, 1.5, -2.2, 0x4a4f78); // pillar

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

  // --- placeholder 2D character: a flat plane standing in the 3D scene ---
  const character = new THREE.Mesh(
    new THREE.PlaneGeometry(0.9, 1.8),
    new THREE.MeshBasicMaterial({ map: makeCharacterTexture(), transparent: true })
  );
  scene.add(character);

  const blob = new THREE.Mesh(
    new THREE.CircleGeometry(0.5, 24),
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.35 })
  );
  blob.rotation.x = -Math.PI / 2;
  blob.scale.set(1, 0.55, 1);
  blob.position.y = 0.01;
  scene.add(blob);

  // --- animation: t is time in seconds (deterministic, no timers) ---
  const target = new THREE.Vector3(0, 1.05, 0);
  const DOLLY_END = 4; // seconds
  const ORBIT_LEN = 6; // seconds
  const R = 3.8;

  function update(t) {
    let angle = 0;
    if (t < DOLLY_END) {
      // shot 1: dolly-in
      const k = ease(clamp(t / DOLLY_END));
      camera.position.set(0, 1.4, lerp(7, R, k));
    } else {
      // shot 2: orbit with a slight crane up
      const k = ease(clamp((t - DOLLY_END) / ORBIT_LEN));
      angle = THREE.MathUtils.degToRad(25) * k;
      camera.position.set(
        target.x + R * Math.sin(angle),
        lerp(1.4, 1.75, k),
        target.z + R * Math.cos(angle)
      );
    }
    camera.lookAt(target);

    // character turns slightly toward the camera and "breathes"
    character.rotation.y = angle * 0.6;
    const s = 1 + 0.008 * Math.sin(t * Math.PI);
    character.scale.y = s;
    character.position.y = 0.9 * s;
  }

  return { renderer, scene, camera, update };
}
