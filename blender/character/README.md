# Main Protagonist (3D Anime Character)

Production-ready 3D anime male protagonist built in Blender 5.3 for `anime-video-engine` (Visual Identity v1.0 — Cinematic Hybrid 3D).

## Files

- `create_character.py` — Reproducible Blender Python generator script (geometry, procedural PBR textures, 49-bone humanoid rig with 5 articulated fingers per hand, skin weights, `Idle` animation, and GLB export).
- `main-protagonist.blend` — Editable Blender source file with packed PBR textures and studio preview setup.
- `../../assets/characters/main-protagonist.glb` — Exported real-time GLB loaded by `src/scene.js`.

## Character Specifications

- **Height:** 1.75 m (feet aligned to ground `Z = 0` in Blender / `Y = 0` in Three.js)
- **Orientation:** Facing `-Y` in Blender → `+Z` in Three.js (`export_yup=True`)
- **Features:** Semi-realistic anime head & face, expressive dark brown eyes, serious/alert expression, layered messy black hair strands, dark charcoal hoodie with draped hood/pocket/drawstrings, black cargo trousers with side pockets, dark sneakers, and 5-fingered articulated hands.
- **Rig:** 49-bone humanoid armature (`Hips`, `Spine`, `Chest`, `Neck`, `Head`, `Shoulder`, `UpperArm`, `LowerArm`, `Hand`, 28 finger bones, `UpperLeg`, `LowerLeg`, `Foot`, `Toe`) with region-isolated smooth skinning weights and a 4-second looping `Idle` animation.

## Regenerating the Asset

```bash
blender --background --python blender/character/create_character.py
```

Optional environment variables:
- `PROTAGONIST_PREVIEW_DIR=<path>` — Renders front, 3/4, face close-up, back, and pose-test previews (walking, turning, arm raise).
- `PROTAGONIST_SKIP_PREVIEWS=1` — Skips preview renders and only rebuilds `.blend` and `.glb`.
