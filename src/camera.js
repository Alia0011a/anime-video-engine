
import * as THREE from 'three';

const clamp = (v) => Math.max(0, Math.min(1, v));

const lerp = THREE.MathUtils.lerp;

const easeInOut = (t) =>
  t < 0.5
    ? 4 * t * t * t
    : 1 - Math.pow(-2 * t + 2, 3) / 2;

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

function validateConfig(config) {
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
    'orbit'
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

    if (shot.type === 'orbit') {
      if (
        !Array.isArray(shot.target) ||
        shot.target.length !== 3 ||
        !shot.from ||
        !shot.to ||
        !['angle', 'radius', 'height'].every(
          k =>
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
          (v, j) => Math.abs(v - shot.to.position[j]) > 0.0001
        )
      ) {
        throw new Error(
          `${shot.type} must keep the camera position fixed`
        );
      }
    }

    if (
      shot.transitionIn !== undefined &&
      (!Number.isFinite(shot.transitionIn) ||
        shot.transitionIn < 0 ||
        shot.transitionIn > shot.end - shot.start)
    ) {
      throw new Error(`Invalid transitionIn at shot ${i}`);
    }

    previousEnd = shot.end;
  });

  if (Math.abs(previousEnd - config.duration) > 0.000001) {
    throw new Error('Camera timeline must cover the full duration');
  }
}

function samplePose(shot, progress) {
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
  validateConfig(config);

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

    // Smoothly blend from the previous shot.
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

    // Cinematic camera shake.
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
