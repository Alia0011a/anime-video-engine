
import * as THREE from 'three';

const clamp = (v) => Math.max(0, Math.min(1, v));
const lerp = THREE.MathUtils.lerp;

const easeInOut = (t) =>
  t < 0.5
    ? 4 * t * t * t
    : 1 - Math.pow(-2 * t + 2, 3) / 2;

// Reusable camera framing presets.
// Angles are in radians. Angle 0 means front view.
export const CAMERA_PRESETS = {
  'wide': {
    radius: 8,
    height: 2.0,
    angle: 0,
    fov: 55
  },
  'medium': {
    radius: 5.5,
    height: 1.7,
    angle: 0,
    fov: 45
  },
  'close-up': {
    radius: 3.4,
    height: 1.9,
    angle: 0,
    fov: 38
  },
  'extreme-close-up': {
    radius: 2.3,
    height: 1.7,
    angle: 0,
    fov: 32
  },
  'low-angle': {
    radius: 4.5,
    height: 0.65,
    angle: 0,
    fov: 42
  },
  'high-angle': {
    radius: 5,
    height: 3.6,
    angle: 0,
    fov: 45
  },
  'side-profile': {
    radius: 4.2,
    height: 1.65,
    angle: Math.PI / 2,
    fov: 42
  },
  'over-the-shoulder': {
    radius: 3.8,
    height: 1.65,
    angle: 0.32,
    fov: 42
  },
  'pov': {
    radius: 0.2,
    height: 1.65,
    angle: 0,
    fov: 65
  },
  'reveal': {
    radius: 7,
    height: 2.4,
    angle: -0.45,
    fov: 48
  },
  'reaction': {
    radius: 2.8,
    height: 1.8,
    angle: 0,
    fov: 35
  }
};

function easeProgress(t, type = 'smooth') {
  switch (type) {
    case 'linear':
      return t;
    case 'ease-in':
      return t * t;
    case 'ease-out':
      return 1 - (1 - t) ** 2;
    case 'ease-in-out':
      return easeInOut(t);
    default:
      return t * t * (3 - 2 * t);
  }
}

function presetPose(name, target) {
  const preset = CAMERA_PRESETS[name];

  if (!preset) {
    throw new Error(`Unknown camera preset: ${name}`);
  }

  const [tx, ty, tz] = target;

  return {
    position: [
      tx - preset.radius * Math.sin(preset.angle),
      preset.height,
      tz + preset.radius * Math.cos(preset.angle)
    ],
    target: [tx, ty, tz],
    fov: preset.fov
  };
}

export function validateCameraConfig(config) {
  if (
    !config ||
    !Number.isFinite(config.duration) ||
    config.duration <= 0 ||
    !Array.isArray(config.shots) ||
    config.shots.length === 0
  ) {
    throw new Error('Invalid cinematic camera configuration');
  }

  let previousEnd = 0;

  const supported = [
    'dolly',
    'track',
    'pan',
    'tilt',
    'orbit',
    'preset'
  ];

  config.shots.forEach((shot, i) => {
    if (
      !supported.includes(shot.type) ||
      !Number.isFinite(shot.start) ||
      !Number.isFinite(shot.end) ||
      Math.abs(shot.start - previousEnd) > 0.000001 ||
      shot.end <= shot.start ||
      shot.end > config.duration
    ) {
      throw new Error(`Invalid camera timeline at shot ${i}`);
    }

    if (shot.type === 'preset') {
      if (
        !CAMERA_PRESETS[shot.preset] ||
        !Array.isArray(shot.target) ||
        shot.target.length !== 3 ||
        !shot.target.every(Number.isFinite)
      ) {
        throw new Error(`Invalid camera preset at shot ${i}`);
      }
    } else if (shot.type === 'orbit') {
      if (
        !Array.isArray(shot.target) ||
        shot.target.length !== 3 ||
        !shot.target.every(Number.isFinite) ||
        !shot.from ||
        !shot.to ||
        !['angle', 'radius', 'height'].every(
          (k) =>
            Number.isFinite(shot.from[k]) &&
            Number.isFinite(shot.to[k])
        ) ||
        !Number.isFinite(shot.fov) ||
        shot.from.radius <= 0 ||
        shot.to.radius <= 0
      ) {
        throw new Error(`Invalid orbit shot ${i}`);
      }
    } else {
      for (const pose of [shot.from, shot.to]) {
        if (
          !pose ||
          !Array.isArray(pose.position) ||
          !Array.isArray(pose.target) ||
          pose.position.length !== 3 ||
          pose.target.length !== 3 ||
          ![...pose.position, ...pose.target, pose.fov]
            .every(Number.isFinite)
        ) {
          throw new Error(`Invalid camera pose at shot ${i}`);
        }
      }

      if (
        ['pan', 'tilt'].includes(shot.type) &&
        shot.from.position.some(
          (v, j) =>
            Math.abs(v - shot.to.position[j]) > 0.0001
        )
      ) {
        throw new Error(
          `${shot.type} must keep the camera position fixed`
        );
      }
    }

    if (
      shot.transitionIn !== undefined &&
      (
        !Number.isFinite(shot.transitionIn) ||
        shot.transitionIn < 0 ||
        shot.transitionIn > shot.end - shot.start
      )
    ) {
      throw new Error(`Invalid transitionIn at shot ${i}`);
    }

    if (
      shot.shake !== undefined &&
      (
        !Number.isFinite(shot.shake.amount ?? 0.025) ||
        !Number.isFinite(shot.shake.frequency ?? 18) ||
        (shot.shake.amount ?? 0.025) < 0 ||
        (shot.shake.frequency ?? 18) < 0
      )
    ) {
      throw new Error(`Invalid camera shake at shot ${i}`);
    }

    previousEnd = shot.end;
  });

  if (Math.abs(previousEnd - config.duration) > 0.000001) {
    throw new Error('Camera timeline must cover the full duration');
  }

  return true;
}

function samplePose(shot, progress) {
  if (shot.type === 'preset') {
    return presetPose(shot.preset, shot.target);
  }

  const k = easeProgress(progress, shot.easing);

  if (shot.type === 'orbit') {
    const angle = lerp(shot.from.angle, shot.to.angle, k);
    const radius = lerp(shot.from.radius, shot.to.radius, k);
    const height = lerp(shot.from.height, shot.to.height, k);

    return {
      position: [
        -radius * Math.sin(angle),
        height,
        radius * Math.cos(angle)
      ],
      target: [...shot.target],
      fov: shot.fov
    };
  }

  return {
    position: shot.from.position.map(
      (v, i) => lerp(v, shot.to.position[i], k)
    ),
    target: shot.from.target.map(
      (v, i) => lerp(v, shot.to.target[i], k)
    ),
    fov: lerp(shot.from.fov, shot.to.fov, k)
  };
}

function blendPose(a, b, weight) {
  return {
    position: a.position.map(
      (v, i) => lerp(v, b.position[i], weight)
    ),
    target: a.target.map(
      (v, i) => lerp(v, b.target[i], weight)
    ),
    fov: lerp(a.fov, b.fov, weight)
  };
}

export function createCinematicCamera(camera, config) {
  validateCameraConfig(config);

  function update(time) {
    const t = THREE.MathUtils.clamp(
      time,
      0,
      config.duration
    );

    let shotIndex = config.shots.findIndex(
      (shot, i) =>
        t >= shot.start &&
        (
          t < shot.end ||
          (i === config.shots.length - 1 && t <= shot.end)
        )
    );

    if (shotIndex < 0) {
      shotIndex = config.shots.length - 1;
    }

    const shot = config.shots[shotIndex];

    const progress = clamp(
      (t - shot.start) / (shot.end - shot.start)
    );

    let pose = samplePose(shot, progress);

    // Blend from the previous shot.
    const transition = shot.transitionIn ?? 0;

    if (shotIndex > 0 && transition > 0) {
      const localTime = t - shot.start;

      if (localTime < transition) {
        const previous = samplePose(
          config.shots[shotIndex - 1],
          1
        );

        const weight = easeInOut(
          clamp(localTime / transition)
        );

        pose = blendPose(previous, pose, weight);
      }
    }

    // Optional cinematic camera shake.
    if (shot.shake) {
      const amount = Math.max(
        0,
        shot.shake.amount ?? 0.025
      );

      const frequency = Math.max(
        0,
        shot.shake.frequency ?? 18
      );

      const fadeIn = clamp(progress / 0.15);
      const fadeOut = clamp((1 - progress) / 0.15);
      const strength = amount * Math.min(fadeIn, fadeOut);

      pose.position[0] +=
        Math.sin(t * frequency) * strength;

      pose.position[1] +=
        Math.cos(t * frequency * 1.37) *
        strength * 0.65;
    }

    camera.position.set(...pose.position);
    camera.lookAt(...pose.target);
    camera.fov = pose.fov;
    camera.updateProjectionMatrix();

    return { shot, shotIndex, progress };
  }

  return { update };
}
