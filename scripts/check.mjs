
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  CAMERA_PRESETS,
  validateCameraConfig,
  createCinematicCamera
} from '../src/camera.js';

const ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '..'
);

function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

async function run() {
  console.log('1. Checking scene configuration...');

  const scenePath = path.join(
    ROOT,
    'scenes',
    'scene-01.json'
  );

  const config = JSON.parse(
    fs.readFileSync(scenePath, 'utf8')
  );

  validateCameraConfig(config);

  console.log('Scene timeline: OK');

  console.log('2. Checking camera presets...');

  const presetNames = [
    'wide',
    'medium',
    'close-up',
    'extreme-close-up',
    'low-angle',
    'high-angle',
    'side-profile',
    'over-the-shoulder',
    'pov',
    'reveal',
    'reaction'
  ];

  for (const name of presetNames) {
    const preset = CAMERA_PRESETS[name];

    assert(preset, `Missing preset: ${name}`);

    assert(
      [
        preset.radius,
        preset.height,
        preset.angle,
        preset.fov
      ].every(Number.isFinite),
      `Invalid preset values: ${name}`
    );

    assert(
      preset.radius > 0 &&
      preset.fov > 0 &&
      preset.fov < 180,
      `Invalid preset range: ${name}`
    );
  }

  console.log('11 camera presets: OK');

  console.log('3. Testing camera controller...');

  const camera = {
    position: {
      set(x, y, z) {
        this.x = x;
        this.y = y;
        this.z = z;
      }
    },

    lookAt(x, y, z) {
      this.target = [x, y, z];
    },

    updateProjectionMatrix() {
      this.updated = true;
    },

    fov: 35
  };

  const rig = createCinematicCamera(camera, {
    duration: 2,
    shots: [
      {
        start: 0,
        end: 2,
        type: 'preset',
        preset: 'close-up',
        target: [0, 1.75, 0]
      }
    ]
  });

  const result = rig.update(1);

  assert(result.shotIndex === 0, 'Wrong shot index');
  assert(camera.updated, 'Projection update failed');

  assert(
    Math.abs(camera.position.z - 3.4) < 0.001,
    'Close-up position is incorrect'
  );

  console.log('Camera controller: OK');

  console.log('4. Testing invalid timeline...');

  let rejected = false;

  try {
    validateCameraConfig({
      duration: 2,
      shots: [
        {
          start: 0,
          end: 1,
          type: 'preset',
          preset: 'close-up',
          target: [0, 1, 0]
        }
      ]
    });
  } catch {
    rejected = true;
  }

  assert(
    rejected,
    'Invalid timeline was not rejected'
  );

  console.log('Invalid timeline rejection: OK');

  console.log('5. Checking scene module syntax...');

  await import('../src/scene.js');

  console.log('Scene module syntax: OK');

  console.log('\nALL CHECKS PASSED');
}

run().catch((error) => {
  console.error('\nCHECK FAILED');
  console.error(error.stack || error.message);
  process.exitCode = 1;
});
