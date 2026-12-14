
# Anime Video Engine

A cinematic 3D anime-style video production engine for vertical Shorts.

## Production Direction

- Stylized 3D game-animation visuals
- Anime-inspired characters
- Detailed 3D environments
- Cinematic lighting, shadows and atmosphere
- Natural character animation
- Story-driven camera work
- Automated cloud rendering through GitHub Actions

## Rendering Pipeline

Scene JSON → Three.js → Headless Chrome → PNG Frames → FFmpeg → MP4

## Commands

```bash
npm install
npm run check
npm run render:draft
npm run render:final
```

## Camera System

The camera system supports:

- Dolly
- Track
- Pan
- Tilt
- Orbit
- Smooth shot transitions
- Optional camera shake
- Reusable framing presets

## Camera Presets

- Wide
- Medium
- Close-up
- Extreme close-up
- Low angle
- High angle
- Side profile
- Over the shoulder
- POV
- Reveal
- Reaction

## Project Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).
