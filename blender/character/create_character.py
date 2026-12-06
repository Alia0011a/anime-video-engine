"""
Production-Ready 3D Anime Male Protagonist Generator for Blender 5.x
Repository: anime-video-engine (Visual Identity v1.0 - Cinematic Hybrid 3D)

Generates:
  - blender/character/main-protagonist.blend
  - assets/characters/main-protagonist.glb
  - Optional preview / pose-test renders in PROTAGONIST_PREVIEW_DIR

Coordinate conventions:
  - Blender: +Z Up, -Y Forward, +X Character Left, Feet at Z = 0.0, Height = 1.75 m
  - glTF / Three.js (export_yup=True): +Y Up, +Z Forward, Feet at Y = 0.0, Height = 1.75 m
"""

import math
import os
import struct
import tempfile
import zlib
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
OUT_BLEND = os.path.join(SCRIPT_DIR, "main-protagonist.blend")
OUT_GLB = os.path.join(REPO_ROOT, "assets", "characters", "main-protagonist.glb")
PREVIEW_DIR = os.environ.get("PROTAGONIST_PREVIEW_DIR", "")
SKIP_PREVIEWS = os.environ.get("PROTAGONIST_SKIP_PREVIEWS", "0") == "1"

H = 1.75  # Total target height in meters (175 cm)

# Key anatomical landmarks (Z in meters, 7.5-head athletic 21yo male proportions)
Z_SOLE = 0.000
Z_ANKLE = 0.090
Z_KNEE = 0.485
Z_CROTCH = 0.820
Z_HIP = 0.915
Z_WAIST = 1.045
Z_CHEST = 1.285
Z_SHOULDER = 1.415
Z_NECK_BASE = 1.440
Z_CHIN = 1.505
Z_HEAD_CENTER = 1.615
Z_EYE = 1.618
Z_CROWN = 1.735

# Arm pose (natural relaxed A-pose, slim athletic shoulders)
# +X is character's LEFT, -X is character's RIGHT
ARM_SHOULDER_POS = Vector((0.168, 0.004, 1.362))
ARM_ELBOW_POS = Vector((0.258, -0.012, 1.115))
ARM_WRIST_POS = Vector((0.315, -0.046, 0.865))


# ---------------------------------------------------------------------------
# Utility Helpers & Bulletproof Stdlib PNG Writer
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj):
    if obj.type != 'MESH':
        return
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()


def add_subsurf(obj, levels=1, render_levels=1):
    mod = obj.modifiers.new(name="Subsurf", type='SUBSURF')
    mod.levels = levels
    mod.render_levels = render_levels
    return mod


def apply_modifiers(obj):
    bpy.context.view_layer.objects.active = obj
    for mod in list(obj.modifiers):
        if mod.type != 'ARMATURE':
            bpy.ops.object.modifier_apply(modifier=mod.name)


def create_mesh_object(name, bm, collection, material=None, region_tag=None):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    if region_tag is not None:
        obj["region_tag"] = region_tag
    set_smooth(obj)
    return obj


def write_png_rgba(filepath, rgba_float):
    """Write an HxWx4 float32 [0,1] numpy array as a standard 8-bit RGBA PNG (origin bottom->top flipped)."""
    arr = np.clip(rgba_float * 255.0 + 0.5, 0, 255).astype(np.uint8)
    # Flip vertically so row 0 of numpy array corresponds to UV v=0 (bottom of image)
    arr = np.flipud(arr)
    h, w, _ = arr.shape
    raw_rows = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack("!IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw_rows, level=6))
        + chunk(b"IEND", b"")
    )
    with open(filepath, "wb") as f:
        f.write(png)


def make_packed_image(name, rgba_array, tmp_dir, is_data=False):
    """Write PNG to temp dir, load cleanly into Blender, and pack so EEVEE & glTF always read exact pixels."""
    fpath = os.path.join(tmp_dir, f"{name}.png")
    write_png_rgba(fpath, rgba_array)
    img = bpy.data.images.load(fpath, check_existing=False)
    img.name = name
    img.colorspace_settings.name = 'Non-Color' if is_data else 'sRGB'
    img.pack()
    return img


def generate_uvs(obj, mode='CYLINDER', tile=1.0):
    """Assign seamless UVs (fixing wrap-around seam quads cleanly)."""
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    uv_layer = mesh.uv_layers.active.data
    verts = mesh.vertices

    xs = [v.co.x for v in verts]
    ys = [v.co.y for v in verts]
    zs = [v.co.z for v in verts]
    min_z, max_z = min(zs), max(zs)
    dz = max(max_z - min_z, 1e-4)
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    dx_span = max(max(xs) - min(xs), 1e-4)

    for poly in mesh.polygons:
        raw_uvs = []
        for li in poly.loop_indices:
            v = verts[mesh.loops[li].vertex_index].co
            if mode == 'EYE':
                u = 0.5 + (v.x - cx) / dx_span
                vv = 0.5 + (v.z - 0.5 * (min_z + max_z)) / dz
                raw_uvs.append((u, vv))
            elif mode == 'FACE':
                ang = math.atan2(v.x - cx, -(v.y - cy))
                u = (ang / (2.0 * math.pi)) + 0.5
                vv = (v.z - min_z) / dz
                raw_uvs.append((u, vv))
            else:
                ang = math.atan2(v.x - cx, -(v.y - cy))
                u = (ang / (2.0 * math.pi)) + 0.5
                vv = (v.z - min_z) / dz
                raw_uvs.append((u, vv))

        # Fix cylindrical UV seam wrap-around on faces crossing u=0/1
        if mode != 'EYE':
            us = [p[0] for p in raw_uvs]
            if max(us) - min(us) > 0.5:
                raw_uvs = [(u + 1.0 if u < 0.5 else u, vv) for u, vv in raw_uvs]

        for li, (u, vv) in zip(poly.loop_indices, raw_uvs):
            uv_layer[li].uv = (u * tile, vv * tile)


# ---------------------------------------------------------------------------
# Procedural Packed PBR Textures
# ---------------------------------------------------------------------------
def height_to_normal(height_map, strength=1.5):
    gy, gx = np.gradient(height_map)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(height_map)
    length = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    out = np.zeros((height_map.shape[0], height_map.shape[1], 4), dtype=np.float32)
    out[..., 0] = np.clip((nx / length) * 0.5 + 0.5, 0.0, 1.0)
    out[..., 1] = np.clip((ny / length) * 0.5 + 0.5, 0.0, 1.0)
    out[..., 2] = np.clip((nz / length) * 0.5 + 0.5, 0.0, 1.0)
    out[..., 3] = 1.0
    return out


def build_pbr_material(name, base_img, rough_img=None, normal_img=None,
                       roughness=0.6, metallic=0.0, normal_strength=0.3,
                       specular=0.40, coat=0.0):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if base_img is not None:
        tex_base = nt.nodes.new("ShaderNodeTexImage")
        tex_base.image = base_img
        tex_base.location = (-280, 220)
        nt.links.new(tex_base.outputs["Color"], bsdf.inputs["Base Color"])

    if rough_img is not None:
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = rough_img
        tex_r.location = (-280, -20)
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    if normal_img is not None:
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = normal_img
        tex_n.location = (-340, -280)
        n_map = nt.nodes.new("ShaderNodeNormalMap")
        n_map.location = (-40, -260)
        n_map.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], n_map.inputs["Color"])
        nt.links.new(n_map.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def create_all_materials(tmp_dir):
    rng = np.random.default_rng(42)
    mats = {}

    # 1. NATURAL MEDIUM ANIME SKIN (warm medium complexion, soft cheek/nose warmth, matte-natural roughness)
    w, h = 512, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    v = yy / h

    noise_fine = rng.normal(0.0, 0.008, (h, w)).astype(np.float32)
    # Medium natural skin tone with subtle anime-cinematic facial shading
    dx_front = np.abs(u - 0.5)
    cheek_blush = np.exp(-(((dx_front - 0.078) / 0.060) ** 2 + ((v - 0.44) / 0.075) ** 2))
    nose_warm = np.exp(-((dx_front / 0.025) ** 2 + ((v - 0.45) / 0.055) ** 2))
    nose_under_ao = np.exp(-((dx_front / 0.024) ** 2 + ((v - 0.365) / 0.015) ** 2))
    eye_ao = np.exp(-(((dx_front - 0.068) / 0.045) ** 2 + ((v - 0.535) / 0.032) ** 2))
    lip_tint = np.exp(-((dx_front / 0.046) ** 2 + ((v - 0.255) / 0.020) ** 2))
    mouth_line = np.exp(-((dx_front / 0.044) ** 2 + ((v - 0.255) / 0.0055) ** 2))

    # Medium natural skin tone (sRGB ~ #cfa084)
    skin_rgba = np.zeros((h, w, 4), dtype=np.float32)
    skin_rgba[..., 0] = np.clip(0.81 + 0.03 * cheek_blush + 0.02 * nose_warm - 0.08 * eye_ao - 0.08 * nose_under_ao - 0.08 * lip_tint - 0.32 * mouth_line + noise_fine, 0, 1)
    skin_rgba[..., 1] = np.clip(0.63 - 0.02 * cheek_blush - 0.01 * nose_warm - 0.09 * eye_ao - 0.09 * nose_under_ao - 0.16 * lip_tint - 0.32 * mouth_line + noise_fine * 0.8, 0, 1)
    skin_rgba[..., 2] = np.clip(0.52 - 0.03 * cheek_blush - 0.02 * nose_warm - 0.07 * eye_ao - 0.07 * nose_under_ao - 0.14 * lip_tint - 0.28 * mouth_line + noise_fine * 0.7, 0, 1)
    skin_rgba[..., 3] = 1.0

    skin_rough = np.zeros((h, w, 4), dtype=np.float32)
    r_val = np.clip(0.62 - 0.06 * nose_warm - 0.08 * lip_tint + rng.normal(0.0, 0.015, (h, w)), 0.46, 0.74)
    skin_rough[..., 0] = skin_rough[..., 1] = skin_rough[..., 2] = r_val
    skin_rough[..., 3] = 1.0

    skin_norm = height_to_normal(rng.normal(0.5, 0.03, (h, w)).astype(np.float32), strength=0.4)
    mats["skin"] = build_pbr_material(
        "Mat_Skin",
        make_packed_image("Tex_Skin_Base", skin_rgba, tmp_dir, is_data=False),
        make_packed_image("Tex_Skin_Rough", skin_rough, tmp_dir, is_data=True),
        make_packed_image("Tex_Skin_Norm", skin_norm, tmp_dir, is_data=True),
        roughness=0.62, normal_strength=0.10, specular=0.35
    )

    # 2. EXPRESSIVE DARK BROWN ANIME EYE (512x512)
    ew, eh = 512, 512
    ey, ex = np.mgrid[0:eh, 0:ew].astype(np.float32)
    eu = (ex / ew) * 2.0 - 1.0
    ev = (ey / eh) * 2.0 - 1.0
    rad = np.sqrt(eu * eu + ev * ev)
    ang = np.arctan2(ev, eu)

    eye_rgba = np.ones((eh, ew, 4), dtype=np.float32)
    sclera_shade = np.clip(1.0 - 0.20 * (rad ** 2), 0.74, 0.96)
    eye_rgba[..., 0] = sclera_shade * 0.96
    eye_rgba[..., 1] = sclera_shade * 0.95
    eye_rgba[..., 2] = sclera_shade * 0.94

    iris_r = 0.58
    pupil_r = 0.21
    iris_mask = rad <= iris_r
    fibers = 0.5 + 0.5 * np.sin(ang * 34.0 + np.sin(ang * 11.0) * 1.8)
    fibers2 = 0.5 + 0.5 * np.cos(ang * 56.0 - rad * 16.0)
    fiber_mix = 0.65 * fibers + 0.35 * fibers2

    norm_r = np.clip(rad / iris_r, 0.0, 1.0)
    limbal = np.clip((norm_r - 0.76) / 0.24, 0.0, 1.0)
    lower_glow = np.clip((-ev + 0.22) * 1.4, 0.0, 1.0) * (1.0 - limbal)
    upper_shadow = np.clip((ev + 0.14) * 1.35, 0.0, 1.0)

    ir_r = (0.20 + 0.16 * lower_glow + 0.05 * fiber_mix) * (1.0 - 0.58 * limbal) * (1.0 - 0.42 * upper_shadow)
    ir_g = (0.11 + 0.09 * lower_glow + 0.03 * fiber_mix) * (1.0 - 0.62 * limbal) * (1.0 - 0.44 * upper_shadow)
    ir_b = (0.07 + 0.05 * lower_glow + 0.02 * fiber_mix) * (1.0 - 0.65 * limbal) * (1.0 - 0.40 * upper_shadow)

    eye_rgba[..., 0] = np.where(iris_mask, ir_r, eye_rgba[..., 0])
    eye_rgba[..., 1] = np.where(iris_mask, ir_g, eye_rgba[..., 1])
    eye_rgba[..., 2] = np.where(iris_mask, ir_b, eye_rgba[..., 2])

    pupil_mask = rad <= pupil_r
    eye_rgba[..., 0] = np.where(pupil_mask, 0.03, eye_rgba[..., 0])
    eye_rgba[..., 1] = np.where(pupil_mask, 0.025, eye_rgba[..., 1])
    eye_rgba[..., 2] = np.where(pupil_mask, 0.025, eye_rgba[..., 2])

    # Crisp anime catchlights
    hl1 = np.exp(-(((eu + 0.14) / 0.062) ** 2 + ((ev - 0.15) / 0.062) ** 2))
    hl2 = np.exp(-(((eu - 0.12) / 0.030) ** 2 + ((ev + 0.12) / 0.030) ** 2)) * 0.45
    catchlight = np.clip(hl1 * 0.90 + hl2, 0.0, 1.0)
    eye_rgba[..., 0] = np.clip(eye_rgba[..., 0] + catchlight * 0.92, 0, 1)
    eye_rgba[..., 1] = np.clip(eye_rgba[..., 1] + catchlight * 0.95, 0, 1)
    eye_rgba[..., 2] = np.clip(eye_rgba[..., 2] + catchlight * 1.00, 0, 1)

    mats["eye"] = build_pbr_material(
        "Mat_Eye",
        make_packed_image("Tex_Eye_Base", eye_rgba, tmp_dir, is_data=False),
        roughness=0.10, specular=0.75, coat=0.6
    )

    # 3. SILKY MATTE-BLACK HAIR (rich dark charcoal-black, soft strand sheen, NOT metallic mirror)
    hw, hh = 512, 512
    hy, hx = np.mgrid[0:hh, 0:hw].astype(np.float32)
    strand_pattern = (
        0.5 + 0.25 * np.sin(hx * 0.55) + 0.15 * np.sin(hx * 1.7 + hy * 0.02)
        + 0.08 * rng.normal(0.0, 0.4, (hh, hw))
    ).astype(np.float32)
    strand_pattern = np.clip(strand_pattern, 0.0, 1.0)

    hair_rgba = np.zeros((hh, hw, 4), dtype=np.float32)
    hair_rgba[..., 0] = 0.045 + 0.025 * strand_pattern
    hair_rgba[..., 1] = 0.048 + 0.028 * strand_pattern
    hair_rgba[..., 2] = 0.058 + 0.035 * strand_pattern
    hair_rgba[..., 3] = 1.0

    hair_norm = height_to_normal(strand_pattern, strength=1.4)
    mats["hair"] = build_pbr_material(
        "Mat_Hair",
        make_packed_image("Tex_Hair_Base", hair_rgba, tmp_dir, is_data=False),
        normal_img=make_packed_image("Tex_Hair_Norm", hair_norm, tmp_dir, is_data=True),
        roughness=0.52, normal_strength=0.28, specular=0.38
    )

    # 4. DARK CHARCOAL OVERSIZED HOODIE (Heavyweight cotton knit weave, readable under horror moonlight)
    fw, fh = 512, 512
    fy, fx = np.mgrid[0:fh, 0:fw].astype(np.float32)
    weave = (
        0.5 + 0.24 * np.sin(fx * 1.4) * np.cos(fy * 1.4)
        + 0.14 * np.sin((fx + fy) * 0.35)
        + rng.normal(0.0, 0.06, (fh, fw))
    ).astype(np.float32)
    weave = np.clip(weave, 0.0, 1.0)

    hoodie_rgba = np.zeros((fh, fw, 4), dtype=np.float32)
    hoodie_rgba[..., 0] = 0.165 + 0.035 * weave
    hoodie_rgba[..., 1] = 0.175 + 0.038 * weave
    hoodie_rgba[..., 2] = 0.200 + 0.042 * weave
    hoodie_rgba[..., 3] = 1.0

    hoodie_norm = height_to_normal(weave, strength=1.5)
    mats["hoodie"] = build_pbr_material(
        "Mat_Hoodie",
        make_packed_image("Tex_Hoodie_Base", hoodie_rgba, tmp_dir, is_data=False),
        normal_img=make_packed_image("Tex_Hoodie_Norm", hoodie_norm, tmp_dir, is_data=True),
        roughness=0.88, normal_strength=0.28, specular=0.20
    )

    trim_rgba = np.clip(hoodie_rgba * np.array([0.80, 0.80, 0.82, 1.0], dtype=np.float32), 0, 1)
    mats["hoodie_trim"] = build_pbr_material(
        "Mat_Hoodie_Trim",
        make_packed_image("Tex_HoodieTrim_Base", trim_rgba, tmp_dir, is_data=False),
        roughness=0.90, specular=0.18
    )

    # 5. BLACK CARGO TROUSERS (Ripstop/twill weave, crisp dark charcoal-black)
    twill = (
        0.5 + 0.22 * np.sin(fx * 1.1 + fy * 1.1)
        + 0.12 * np.sin(fx * 0.22) * np.sin(fy * 0.22)
        + rng.normal(0.0, 0.05, (fh, fw))
    ).astype(np.float32)
    twill = np.clip(twill, 0.0, 1.0)

    pants_rgba = np.zeros((fh, fw, 4), dtype=np.float32)
    pants_rgba[..., 0] = 0.088 + 0.025 * twill
    pants_rgba[..., 1] = 0.094 + 0.026 * twill
    pants_rgba[..., 2] = 0.108 + 0.030 * twill
    pants_rgba[..., 3] = 1.0

    pants_norm = height_to_normal(twill, strength=1.6)
    mats["pants"] = build_pbr_material(
        "Mat_CargoPants",
        make_packed_image("Tex_Pants_Base", pants_rgba, tmp_dir, is_data=False),
        normal_img=make_packed_image("Tex_Pants_Norm", pants_norm, tmp_dir, is_data=True),
        roughness=0.84, normal_strength=0.30, specular=0.24
    )

    # 6. DARK SNEAKERS
    shoe_rgba = np.zeros((256, 256, 4), dtype=np.float32)
    s_noise = np.clip(0.5 + rng.normal(0.0, 0.10, (256, 256)), 0, 1).astype(np.float32)
    shoe_rgba[..., 0] = 0.105 + 0.028 * s_noise
    shoe_rgba[..., 1] = 0.112 + 0.028 * s_noise
    shoe_rgba[..., 2] = 0.128 + 0.032 * s_noise
    shoe_rgba[..., 3] = 1.0
    mats["shoe_upper"] = build_pbr_material(
        "Mat_Sneaker_Upper",
        make_packed_image("Tex_ShoeUpper_Base", shoe_rgba, tmp_dir, is_data=False),
        normal_img=make_packed_image("Tex_ShoeUpper_Norm", height_to_normal(s_noise, 1.2), tmp_dir, is_data=True),
        roughness=0.76, normal_strength=0.22, specular=0.30
    )

    sole_rgba = np.zeros((128, 128, 4), dtype=np.float32)
    sole_rgba[..., 0] = 0.18
    sole_rgba[..., 1] = 0.185
    sole_rgba[..., 2] = 0.205
    sole_rgba[..., 3] = 1.0
    mats["shoe_sole"] = build_pbr_material(
        "Mat_Sneaker_Sole",
        make_packed_image("Tex_ShoeSole_Base", sole_rgba, tmp_dir, is_data=False),
        roughness=0.85, specular=0.25
    )

    # 7. DARK METAL AGLETS & EYELASHES / BROWS
    metal_rgba = np.full((16, 16, 4), [0.28, 0.30, 0.34, 1.0], dtype=np.float32)
    mats["dark_metal"] = build_pbr_material(
        "Mat_DarkMetal",
        make_packed_image("Tex_DarkMetal", metal_rgba, tmp_dir, is_data=False),
        roughness=0.30, metallic=0.82
    )

    lash_rgba = np.full((16, 16, 4), [0.035, 0.030, 0.035, 1.0], dtype=np.float32)
    mats["lash"] = build_pbr_material(
        "Mat_Eyelash_Brow",
        make_packed_image("Tex_Lash", lash_rgba, tmp_dir, is_data=False),
        roughness=0.65, specular=0.20
    )

    return mats


# ---------------------------------------------------------------------------
# Lofting Primitive
# ---------------------------------------------------------------------------
def build_lofted_tube(ring_specs, n_seg=28, cap_bottom=True, cap_top=True, fold_fn=None):
    bm = bmesh.new()
    rings = []
    for ri, spec in enumerate(ring_specs):
        center, rx, ry = spec[0], spec[1], spec[2]
        rot_x = spec[3] if len(spec) > 3 else 0.0
        shape_fn = spec[4] if len(spec) > 4 else None
        ring_verts = []
        cos_rx = math.cos(rot_x)
        sin_rx = math.sin(rot_x)
        for i in range(n_seg):
            theta = (2.0 * math.pi * i) / n_seg
            lx = rx * math.sin(theta)
            ly = -ry * math.cos(theta)
            lz = 0.0
            if shape_fn is not None:
                sr, dx, dy, dz = shape_fn(theta)
                lx = lx * sr + dx
                ly = ly * sr + dy
                lz += dz
            ry_rot = ly * cos_rx - lz * sin_rx
            rz_rot = ly * sin_rx + lz * cos_rx
            p = Vector((center.x + lx, center.y + ry_rot, center.z + rz_rot))
            if fold_fn is not None:
                p = fold_fn(p, theta, ri / max(len(ring_specs) - 1, 1))
            ring_verts.append(bm.verts.new(p))
        rings.append(ring_verts)

    for r in range(len(rings) - 1):
        r0, r1 = rings[r], rings[r + 1]
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    if cap_bottom and len(rings) > 0:
        c_bot = sum((v.co for v in rings[0]), Vector()) / n_seg
        vb = bm.verts.new(c_bot)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            bm.faces.new((rings[0][ni], rings[0][i], vb))

    if cap_top and len(rings) > 0:
        c_top = sum((v.co for v in rings[-1]), Vector()) / n_seg
        vt = bm.verts.new(c_top)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            bm.faces.new((rings[-1][i], rings[-1][ni], vt))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


# ---------------------------------------------------------------------------
# 1. HEAD, SEMI-REALISTIC ANIME FACE, EYES, BROWS, EARS
# ---------------------------------------------------------------------------
def build_head_and_face(col, mats):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=36, radius=1.0)

    head_rx = 0.082
    head_ry = 0.098
    head_rz = 0.114
    head_c = Vector((0.0, -0.008, Z_HEAD_CENTER))

    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        x = nx * head_rx
        y = ny * head_ry
        z = nz * head_rz

        front = max(0.0, -ny)
        back = max(0.0, ny)

        # Cranium fullness & gentle temple contour
        if nz > 0.15:
            temple_pinch = math.exp(-((abs(nx) - 0.85) / 0.35) ** 2) * math.exp(-((nz - 0.30) / 0.25) ** 2)
            x *= (1.0 - 0.05 * temple_pinch)
            y += 0.010 * back * math.sin(min(1.0, nz) * math.pi * 0.8)

        # Handsome masculine semi-realistic anime jawline (balanced, defined chin, not needle-point)
        if nz < 0.05:
            t_low = min(1.0, max(0.0, (0.05 - nz) / 1.05))
            jaw_taper = 1.0 - 0.32 * (t_low ** 1.45)
            jaw_corner = math.exp(-((nz + 0.44) / 0.20) ** 2) * math.exp(-((abs(nx) - 0.68) / 0.26) ** 2)
            x *= (jaw_taper + 0.065 * jaw_corner)
            chin_mask = math.exp(-((abs(nx)) / 0.38) ** 2) * math.exp(-((nz + 0.88) / 0.24) ** 2)
            y -= 0.014 * front * (t_low ** 1.2) + 0.007 * chin_mask
            z -= 0.004 * chin_mask
            if ny > -0.15 and nz < -0.55:
                z += 0.016 * ((ny + 0.15) / 1.15) * ((-nz - 0.55) / 0.45)

        # Cheekbones
        cheek = math.exp(-((abs(nx) - 0.56) / 0.24) ** 2) * math.exp(-((nz + 0.10) / 0.18) ** 2) * front
        x += math.copysign(0.0045 * cheek, nx)
        y -= 0.004 * cheek

        # Brow ridge & orbital sockets
        brow_ridge = math.exp(-((abs(nx) - 0.34) / 0.32) ** 2) * math.exp(-((nz - 0.22) / 0.085) ** 2) * front
        y -= 0.006 * brow_ridge

        eye_socket = math.exp(-((abs(nx) - 0.38) / 0.18) ** 2) * math.exp(-((nz - 0.03) / 0.115) ** 2) * (front ** 1.5)
        y += 0.0135 * eye_socket

        # Sculpted semi-realistic anime nose
        nose_x = abs(nx)
        nose_bridge = math.exp(-((nose_x) / 0.105) ** 2) * math.exp(-((nz + 0.06) / 0.21) ** 2) * (front ** 2)
        nose_tip = math.exp(-((nose_x) / 0.115) ** 2) * math.exp(-((nz + 0.26) / 0.085) ** 2) * (front ** 2)
        nostril_wing = math.exp(-((nose_x - 0.125) / 0.055) ** 2) * math.exp(-((nz + 0.29) / 0.055) ** 2) * (front ** 2)
        nose_under = math.exp(-((nose_x) / 0.12) ** 2) * math.exp(-((nz + 0.36) / 0.045) ** 2) * (front ** 2)
        y -= (0.0125 * nose_bridge + 0.0165 * nose_tip + 0.0055 * nostril_wing - 0.004 * nose_under)
        z -= 0.0025 * nose_tip

        # Philtrum
        philtrum = math.exp(-((nose_x) / 0.055) ** 2) * math.exp(-((nz + 0.43) / 0.055) ** 2) * (front ** 2)
        y += 0.0020 * philtrum

        # Sculpted serious/tense closed lips
        mouth_w = 0.27
        upper_lip = math.exp(-((nose_x) / (mouth_w * 0.92)) ** 2) * math.exp(-((nz + 0.505) / 0.038) ** 2) * (front ** 2)
        cupid = 1.0 - 0.22 * math.exp(-((nose_x) / 0.045) ** 2)
        mouth_seam = math.exp(-((nose_x) / mouth_w) ** 2) * math.exp(-((nz + 0.545) / 0.018) ** 2) * (front ** 2)
        lower_lip = math.exp(-((nose_x) / (mouth_w * 0.80)) ** 2) * math.exp(-((nz + 0.590) / 0.042) ** 2) * (front ** 2)
        mentolabial = math.exp(-((nose_x) / 0.22) ** 2) * math.exp(-((nz + 0.685) / 0.055) ** 2) * (front ** 2)

        y -= (0.0068 * upper_lip * cupid - 0.0058 * mouth_seam + 0.0062 * lower_lip - 0.0040 * mentolabial)

        v.co = head_c + Vector((x, y, z))

    head_obj = create_mesh_object("Protagonist_Head", bm, col, mats["skin"], region_tag="HEAD")
    generate_uvs(head_obj, mode='FACE')
    created = [head_obj]

    # Ears
    for side in (-1.0, 1.0):
        ebm = bmesh.new()
        bmesh.ops.create_uvsphere(ebm, u_segments=16, v_segments=14, radius=1.0)
        for v in ebm.verts:
            ex, ey, ez = v.co.x, v.co.y, v.co.z
            taper_y = 0.85 + 0.25 * ez
            px = ex * 0.009
            py = ey * 0.018 * taper_y
            pz = ez * 0.030
            if ex * side > 0.0 and abs(ey) < 0.55 and abs(ez) < 0.55:
                px -= side * 0.0045 * (1.0 - (ey * ey + ez * ez) / 0.62)
            if ey > 0.35:
                px += side * 0.003 * (ey - 0.35)
            v.co = Vector((px, py, pz))
        ear_obj = create_mesh_object(f"Ear_{'L' if side > 0 else 'R'}", ebm, col, mats["skin"], region_tag="HEAD")
        ear_obj.location = (side * 0.081, 0.002, Z_EYE - 0.014)
        ear_obj.rotation_euler = Euler((math.radians(-6.0), math.radians(side * 8.0), math.radians(side * -18.0)), 'XYZ')
        bpy.context.view_layer.objects.active = ear_obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        generate_uvs(ear_obj, mode='FACE')
        created.append(ear_obj)

    # Expressive Dark Brown Eyes + Eyelids + Serious Brows
    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"
        eye_pos = Vector((side * 0.0315, -0.0890, Z_EYE))

        bm_eye = bmesh.new()
        bmesh.ops.create_uvsphere(bm_eye, u_segments=24, v_segments=18, radius=0.0132)
        for v in bm_eye.verts:
            v.co = eye_pos + Vector((v.co.x * 1.08, v.co.y * 0.80, v.co.z * 0.94))
        eye_obj = create_mesh_object(f"Eye_{sname}", bm_eye, col, mats["eye"], region_tag="HEAD")
        generate_uvs(eye_obj, mode='EYE')
        created.append(eye_obj)

        # Upper Eyelash Arch (sits slightly lower over top of iris for serious, focused anime gaze)
        lash_pts = []
        for i in range(11):
            t = i / 10.0
            ang = (t - 0.5) * 1.15
            lx = eye_pos.x + side * ((t - 0.45) * 0.030)
            ly = eye_pos.y - 0.0110 * math.cos(ang * 1.3) - 0.0014
            arch = math.sin(t * math.pi) * 0.0052 + (t - 0.5) * 0.0018
            lz = eye_pos.z + 0.0014 + arch
            lash_pts.append(Vector((lx, ly, lz)))

        bm_lash = bmesh.new()
        lash_rings = []
        for i, pt in enumerate(lash_pts):
            t = i / (len(lash_pts) - 1)
            thick = (0.0011 + 0.0019 * math.sin(t * math.pi)) * (0.85 + 0.35 * t)
            ring = [bm_lash.verts.new(pt + Vector((0.0, math.cos(2 * math.pi * j / 8) * thick * 0.7,
                                                   math.sin(2 * math.pi * j / 8) * thick))) for j in range(8)]
            lash_rings.append(ring)
        for i in range(len(lash_rings) - 1):
            for j in range(8):
                nj = (j + 1) % 8
                bm_lash.faces.new((lash_rings[i][j], lash_rings[i][nj], lash_rings[i + 1][nj], lash_rings[i + 1][j]))
        bmesh.ops.recalc_face_normals(bm_lash, faces=bm_lash.faces)
        created.append(create_mesh_object(f"UpperLash_{sname}", bm_lash, col, mats["lash"], region_tag="HEAD"))

        # Upper Eyelid Crease
        bm_lid = bmesh.new()
        lid_rings = []
        for i, pt in enumerate(lash_pts):
            t = i / (len(lash_pts) - 1)
            thick = 0.0020 + 0.0016 * math.sin(t * math.pi)
            p_lid = pt + Vector((0.0, 0.0016, 0.0036))
            ring = [bm_lid.verts.new(p_lid + Vector((0.0, math.cos(2 * math.pi * j / 8) * thick * 1.1,
                                                     math.sin(2 * math.pi * j / 8) * thick * 0.85))) for j in range(8)]
            lid_rings.append(ring)
        for i in range(len(lid_rings) - 1):
            for j in range(8):
                nj = (j + 1) % 8
                bm_lid.faces.new((lid_rings[i][j], lid_rings[i][nj], lid_rings[i + 1][nj], lid_rings[i + 1][j]))
        bmesh.ops.recalc_face_normals(bm_lid, faces=bm_lid.faces)
        lid_obj = create_mesh_object(f"UpperLid_{sname}", bm_lid, col, mats["skin"], region_tag="HEAD")
        generate_uvs(lid_obj, mode='FACE')
        created.append(lid_obj)

        # Lower Eyelid Rim
        bm_llid = bmesh.new()
        llid_rings = []
        for i in range(9):
            t = i / 8.0
            ang = (t - 0.5) * 1.1
            lx = eye_pos.x + side * ((t - 0.45) * 0.026)
            ly = eye_pos.y - 0.0094 * math.cos(ang * 1.2)
            lz = eye_pos.z - 0.0060 - math.sin(t * math.pi) * 0.0020
            thick = 0.0015 + 0.0007 * math.sin(t * math.pi)
            ring = [bm_llid.verts.new(Vector((lx, ly + math.cos(2 * math.pi * j / 6) * thick,
                                              lz + math.sin(2 * math.pi * j / 6) * thick))) for j in range(6)]
            llid_rings.append(ring)
        for i in range(len(llid_rings) - 1):
            for j in range(6):
                nj = (j + 1) % 6
                bm_llid.faces.new((llid_rings[i][j], llid_rings[i][nj], llid_rings[i + 1][nj], llid_rings[i + 1][j]))
        bmesh.ops.recalc_face_normals(bm_llid, faces=bm_llid.faces)
        llid_obj = create_mesh_object(f"LowerLid_{sname}", bm_llid, col, mats["skin"], region_tag="HEAD")
        generate_uvs(llid_obj, mode='FACE')
        created.append(llid_obj)

        # Serious / Alert Sculpted Eyebrow (positioned cleanly in front of brow ridge)
        bm_brow = bmesh.new()
        brow_rings = []
        for i in range(10):
            t = i / 9.0
            bx = side * (0.012 + t * 0.036)
            by = -0.1045 + 0.017 * (t ** 1.55)
            bz = Z_EYE + 0.0150 + 0.0052 * (t ** 0.85) - 0.0040 * ((max(0.0, t - 0.65) / 0.35) ** 2)
            rz = 0.0030 * (1.0 - 0.65 * (t ** 1.5))
            ry = 0.0020 * (1.0 - 0.35 * t)
            ring = [bm_brow.verts.new(Vector((bx, by + math.cos(2 * math.pi * j / 6) * ry,
                                              bz + math.sin(2 * math.pi * j / 6) * rz))) for j in range(6)]
            brow_rings.append(ring)
        for i in range(len(brow_rings) - 1):
            for j in range(6):
                nj = (j + 1) % 6
                bm_brow.faces.new((brow_rings[i][j], brow_rings[i][nj], brow_rings[i + 1][nj], brow_rings[i + 1][j]))
        bmesh.ops.recalc_face_normals(bm_brow, faces=bm_brow.faces)
        created.append(create_mesh_object(f"Eyebrow_{sname}", bm_brow, col, mats["lash"], region_tag="HEAD"))

    # Crisp 3D Mouth Crease Line (serious, tense closed mouth that reads clearly in medium & close-up shots)
    bm_mouth = bmesh.new()
    m_rings = []
    for i in range(11):
        t = (i / 10.0) * 2.0 - 1.0  # -1..1
        mx = t * 0.022
        my = -0.1055 + 0.0085 * (t * t)
        # Serious neutral/slightly tense lip line with subtle central dip
        mz = Z_HEAD_CENTER - 0.0615 - 0.0014 * (t * t) - 0.0006 * math.exp(-(t / 0.25) ** 2)
        r_m = 0.0013 * (1.0 - 0.45 * abs(t))
        ring = [bm_mouth.verts.new(Vector((mx, my + math.cos(2 * math.pi * j / 6) * r_m,
                                           mz + math.sin(2 * math.pi * j / 6) * r_m * 0.8))) for j in range(6)]
        m_rings.append(ring)
    for i in range(len(m_rings) - 1):
        for j in range(6):
            nj = (j + 1) % 6
            bm_mouth.faces.new((m_rings[i][j], m_rings[i][nj], m_rings[i + 1][nj], m_rings[i + 1][j]))
    bmesh.ops.recalc_face_normals(bm_mouth, faces=bm_mouth.faces)
    created.append(create_mesh_object("Mouth_Line", bm_mouth, col, mats["lash"], region_tag="HEAD"))

    return created


# ---------------------------------------------------------------------------
# 2. LAYERED MESSY ANIME BLACK HAIR (Full Volume Cap + Overlapping Tapered Ribbons)
# ---------------------------------------------------------------------------
def build_hair_strand_bm(pts, widths, thicknesses, twist=0.0):
    bm = bmesh.new()
    rings = []
    n_pts = len(pts)
    for i, p in enumerate(pts):
        if i == 0:
            tan = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            tan = (pts[-1] - pts[-2]).normalized()
        else:
            tan = (pts[i + 1] - pts[i - 1]).normalized()

        out = (p - Vector((0.0, 0.0, Z_HEAD_CENTER + 0.01)))
        if out.length < 1e-5:
            out = Vector((0.0, -1.0, 0.0))
        out.normalize()
        side = tan.cross(out)
        if side.length < 1e-5:
            side = Vector((1.0, 0.0, 0.0))
        side.normalize()
        norm = side.cross(tan).normalized()

        t_frac = i / max(n_pts - 1, 1)
        tw = twist * t_frac
        c_tw, s_tw = math.cos(tw), math.sin(tw)
        side_t = side * c_tw + norm * s_tw
        norm_t = -side * s_tw + norm * c_tw

        w = widths[i]
        th = thicknesses[i]
        # Wide, flat anime hair ribbon profile (overlaps smoothly without looking like tubes)
        profile = [
            (0.0, th * 1.05),
            (w * 0.72, th * 0.42),
            (w * 1.00, -th * 0.15),
            (0.0, -th * 0.45),
            (-w * 1.00, -th * 0.15),
            (-w * 0.72, th * 0.42),
        ]
        ring = [bm.verts.new(p + side_t * px + norm_t * py) for px, py in profile]
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(6):
            nj = (j + 1) % 6
            bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))

    tip_p = pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.008
    vt = bm.verts.new(tip_p)
    for j in range(6):
        nj = (j + 1) % 6
        bm.faces.new((rings[-1][j], rings[-1][nj], vt))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def build_hair(col, mats):
    created = []
    hc = Vector((0.0, -0.005, Z_HEAD_CENTER + 0.012))

    # 1. Full Scalp Volume Cap (raised cleanly behind bangs so no horizontal cap line shows on forehead)
    bm_cap = bmesh.new()
    bmesh.ops.create_uvsphere(bm_cap, u_segments=32, v_segments=24, radius=1.0)
    to_del = []
    for v in bm_cap.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        if ny < -0.18 and nz < 0.50:
            to_del.append(v)
            continue
        if nz < -0.52:
            to_del.append(v)
            continue
        rx = 0.091
        ry = 0.108
        rz = 0.119
        crown_lift = 0.012 * max(0.0, nz) * (0.75 + 0.25 * math.sin(nx * 4.5 + ny * 3.5))
        v.co = hc + Vector((nx * rx, ny * ry, nz * rz + crown_lift))
    bmesh.ops.delete(bm_cap, geom=to_del, context='VERTS')
    bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces)
    cap_obj = create_mesh_object("Hair_ScalpCap", bm_cap, col, mats["hair"], region_tag="HEAD")
    generate_uvs(cap_obj, mode='CYLINDER')
    created.append(cap_obj)

    def make_layered_strand(name, az_deg, elev_start_deg, length, sweep_az_deg,
                            lift, width_base, thick_base, layer_offset=0.0,
                            messy_wave=0.0, n_steps=9, twist=0.0):
        pts, widths, thicks = [], [], []
        az0 = math.radians(az_deg)
        el0 = math.radians(elev_start_deg)
        part_origin = Vector((-0.020, -0.015, Z_HEAD_CENTER + 0.118 + layer_offset * 0.4))

        for s in range(n_steps):
            t = s / (n_steps - 1)
            az = az0 + math.radians(sweep_az_deg) * (t ** 1.2)
            el = el0 - t * (length / 0.112)
            r_x = 0.088 + layer_offset
            r_y = 0.106 + layer_offset
            r_z = 0.117 + layer_offset

            if el > -0.32:
                cx = math.sin(az) * math.cos(el) * r_x
                cy = -math.cos(az) * math.cos(el) * r_y
                cz = math.sin(el) * r_z
            else:
                drop = (-0.32 - el) * 0.102
                cx = math.sin(az) * math.cos(-0.32) * r_x * (1.0 - 0.08 * min(1.0, drop * 6.0))
                cy = -math.cos(az) * math.cos(-0.32) * r_y * (1.0 - 0.06 * min(1.0, drop * 6.0))
                cz = math.sin(-0.32) * r_z - drop

            wave = math.sin(t * math.pi) * lift
            out_dir = Vector((math.sin(az), -math.cos(az), 0.20)).normalized()
            p = hc + Vector((cx, cy, cz)) + out_dir * wave
            tan_side = Vector((math.cos(az), math.sin(az), 0.0))
            p += tan_side * (math.sin(t * math.pi * 1.3) * messy_wave)

            if s == 0 and elev_start_deg > 58:
                p = p.lerp(part_origin, 0.40)

            pts.append(p)
            w_prof = math.sin(min(1.0, t * 0.85 + 0.15) * math.pi) ** 0.65
            if t < 0.25:
                w_prof = max(w_prof, 0.85)
            widths.append(max(0.0020, width_base * w_prof * (1.0 - 0.86 * (t ** 2.3))))
            thicks.append(max(0.0012, thick_base * (1.0 - 0.78 * (t ** 1.8))))

        bm_s = build_hair_strand_bm(pts, widths, thicks, twist=twist)
        obj_s = create_mesh_object(name, bm_s, col, mats["hair"], region_tag="HEAD")
        generate_uvs(obj_s, mode='CYLINDER')
        return obj_s

    # A. Layered Swept Fringe / Bangs (wider flatter sheets, parted naturally above eyes)
    bangs_specs = [
        (-36, 62, 0.132, -12, 0.012, 0.025, 0.008, 0.003, -0.004),
        (-24, 66, 0.120, -10, 0.013, 0.024, 0.008, 0.005, -0.003),
        (-12, 68, 0.100, -10, 0.014, 0.022, 0.007, 0.006, -0.003),
        (0,   69, 0.106,  14, 0.015, 0.024, 0.008, 0.007,  0.005),
        (12,  67, 0.118,  16, 0.014, 0.025, 0.008, 0.006,  0.005),
        (26,  64, 0.130,  14, 0.013, 0.025, 0.008, 0.004,  0.004),
        # Upper textured crown-fringe accents
        (-18, 75, 0.105, -15, 0.019, 0.020, 0.007, 0.010, -0.005),
        (8,   76, 0.110,  18, 0.020, 0.021, 0.007, 0.011,  0.006),
        (22,  73, 0.115,  16, 0.018, 0.020, 0.007, 0.009,  0.004),
    ]
    for idx, sp in enumerate(bangs_specs):
        created.append(make_layered_strand(f"Hair_Bang_{idx}", *sp, twist=0.14 if sp[0] > 0 else -0.14))

    # B. Temple & Sideburn Framing Locks
    for side_sign, sname in ((1.0, "L"), (-1.0, "R")):
        side_specs = [
            (42 * side_sign, 60, 0.158,  7 * side_sign, 0.012, 0.026, 0.008, 0.003,  0.003 * side_sign),
            (58 * side_sign, 56, 0.168,  5 * side_sign, 0.013, 0.027, 0.009, 0.004,  0.004 * side_sign),
            (76 * side_sign, 54, 0.165, -4 * side_sign, 0.013, 0.028, 0.009, 0.004, -0.003 * side_sign),
            (94 * side_sign, 52, 0.164, -5 * side_sign, 0.013, 0.028, 0.009, 0.004, -0.002 * side_sign),
            (54 * side_sign, 70, 0.140,  8 * side_sign, 0.019, 0.023, 0.008, 0.009,  0.004 * side_sign),
            (80 * side_sign, 68, 0.146,  4 * side_sign, 0.020, 0.024, 0.008, 0.010,  0.004 * side_sign),
        ]
        for idx, sp in enumerate(side_specs):
            created.append(make_layered_strand(f"Hair_Side_{sname}_{idx}", *sp))

    # C. Back & Crown Layered Clumps (full 360-degree silhouette)
    back_angles = [-165, -148, -130, -112, 112, 130, 148, 165, 180]
    for idx, az in enumerate(back_angles):
        created.append(make_layered_strand(
            f"Hair_BackInner_{idx}", az, 56 + (idx % 3) * 3,
            0.180 + (idx % 2) * 0.016, (idx % 3 - 1) * 5,
            0.012, 0.032, 0.010, 0.004, ((idx % 2) * 2 - 1) * 0.003
        ))
        created.append(make_layered_strand(
            f"Hair_BackOuter_{idx}", az + 7, 72 + (idx % 2) * 4,
            0.150 + (idx % 3) * 0.014, ((idx % 2) * 2 - 1) * 8,
            0.019, 0.025, 0.008, 0.010, ((idx % 2) * 2 - 1) * 0.005
        ))

    # D. Lower Nape Strands
    for idx, az in enumerate([-156, -138, -122, 122, 138, 156, 176]):
        created.append(make_layered_strand(
            f"Hair_Nape_{idx}", az, 8, 0.090 + (idx % 2) * 0.012,
            ((idx % 2) * 2 - 1) * 4, 0.006, 0.022, 0.007, 0.002, 0.002
        ))

    return created


# ---------------------------------------------------------------------------
# 3. NECK (Strong natural masculine proportions + trapezius transition)
# ---------------------------------------------------------------------------
def build_neck(col, mats):
    def neck_shape(theta):
        scm = math.exp(-((abs(abs(theta) - 0.72)) / 0.35) ** 2)
        return (1.0 + 0.04 * scm, 0.0, 0.0, 0.0)

    rings = [
        (Vector((0.0, 0.006, 1.390)), 0.072, 0.064, 0.0, None),
        (Vector((0.0, 0.002, 1.430)), 0.052, 0.052, 0.0, neck_shape),
        (Vector((0.0, -0.002, 1.472)), 0.046, 0.049, 0.0, neck_shape),
        (Vector((0.0, -0.004, 1.515)), 0.045, 0.049, 0.0, None),
        (Vector((0.0, -0.002, 1.548)), 0.046, 0.052, 0.0, None),
    ]
    bm = build_lofted_tube(rings, n_seg=24, cap_bottom=True, cap_top=True)
    obj = create_mesh_object("Protagonist_Neck", bm, col, mats["skin"], region_tag="NECK")
    generate_uvs(obj, mode='CYLINDER')
    return [obj]


# ---------------------------------------------------------------------------
# 4. DARK CHARCOAL HOODIE (Slim Athletic Cut, Seamless Rounded Shoulders, Folds)
# ---------------------------------------------------------------------------
def build_hoodie(col, mats):
    created = []

    def torso_shape(z_frac):
        def fn(theta):
            front = max(0.0, math.cos(theta))
            back = max(0.0, -math.cos(theta))
            side = abs(math.sin(theta))
            sr = 1.0 + 0.08 * side
            dy = -0.010 * front * math.sin(z_frac * math.pi)
            dy += 0.008 * back * math.sin(z_frac * math.pi)
            return (sr, 0.0, dy, 0.0)
        return fn

    def hoodie_fold_fn(p, theta, z_frac):
        mid_mask = math.sin(z_frac * math.pi) ** 0.75
        low_gather = math.exp(-((z_frac - 0.14) / 0.14) ** 2)
        f1 = math.sin(theta * 5.0 + z_frac * 3.8) * 0.0048 * mid_mask
        f2 = math.cos(theta * 9.0 - z_frac * 5.2) * 0.0030 * low_gather
        f3 = math.sin(theta * 3.0 - z_frac * 2.5) * 0.0036 * mid_mask
        radial = Vector((p.x, p.y, 0.0))
        if radial.length > 1e-4:
            radial.normalize()
            p = p + radial * (f1 + f2 + f3)
        return p

    # Slim athletic male hoodie torso (natural V-taper, NOT barrel-wide!)
    torso_rings = [
        (Vector((0.0, 0.005, 0.820)), 0.150, 0.108, 0.0, torso_shape(0.00)),
        (Vector((0.0, 0.004, 0.858)), 0.158, 0.114, 0.0, torso_shape(0.07)),
        (Vector((0.0, 0.001, 0.915)), 0.166, 0.122, 0.0, torso_shape(0.16)),
        (Vector((0.0, -0.001, 0.990)), 0.160, 0.118, 0.0, torso_shape(0.28)),
        (Vector((0.0, -0.002, 1.075)), 0.162, 0.118, 0.0, torso_shape(0.42)),
        (Vector((0.0, -0.003, 1.165)), 0.172, 0.122, 0.0, torso_shape(0.57)),
        (Vector((0.0, -0.002, 1.265)), 0.184, 0.124, 0.0, torso_shape(0.73)),
        (Vector((0.0, 0.001, 1.350)), 0.188, 0.116, 0.0, torso_shape(0.87)),
        (Vector((0.0, 0.004, 1.402)), 0.152, 0.100, 0.0, torso_shape(0.95)),
        (Vector((0.0, 0.006, 1.438)), 0.092, 0.082, 0.0, torso_shape(1.00)),
    ]
    bm_torso = build_lofted_tube(torso_rings, n_seg=36, cap_bottom=True, cap_top=True, fold_fn=hoodie_fold_fn)
    torso_obj = create_mesh_object("Hoodie_Torso", bm_torso, col, mats["hoodie"], region_tag="TORSO")
    generate_uvs(torso_obj, mode='CYLINDER', tile=2.0)
    created.append(torso_obj)

    # Ribbed Collar Rim (wraps cleanly around neck base, sealing hood front transition)
    col_rings = [
        (Vector((0.0, 0.004, 1.408)), 0.095, 0.082, 0.0, None),
        (Vector((0.0, 0.003, 1.430)), 0.078, 0.072, 0.0, None),
        (Vector((0.0, 0.002, 1.448)), 0.066, 0.064, 0.0, None),
    ]
    bm_col = build_lofted_tube(col_rings, n_seg=28, cap_bottom=False, cap_top=False)
    col_obj = create_mesh_object("Hoodie_Collar", bm_col, col, mats["hoodie_trim"], region_tag="TORSO")
    generate_uvs(col_obj, mode='CYLINDER', tile=2.0)
    created.append(col_obj)

    # Ribbed Bottom Hem
    hem_rings = [
        (Vector((0.0, 0.005, 0.795)), 0.156, 0.112, 0.0, None),
        (Vector((0.0, 0.004, 0.832)), 0.160, 0.116, 0.0, None),
        (Vector((0.0, 0.004, 0.866)), 0.162, 0.118, 0.0, None),
    ]
    bm_hem = build_lofted_tube(hem_rings, n_seg=36, cap_bottom=False, cap_top=False)
    hem_obj = create_mesh_object("Hoodie_RibHem", bm_hem, col, mats["hoodie_trim"], region_tag="TORSO")
    generate_uvs(hem_obj, mode='CYLINDER', tile=2.0)
    created.append(hem_obj)

    # Front Kangaroo Pocket
    bm_pock = bmesh.new()
    nx_p, nz_p = 14, 8
    front_grid, back_grid = [], []
    for iz in range(nz_p):
        vz = iz / (nz_p - 1)
        z = 0.880 + vz * 0.170
        half_w = 0.125 - 0.036 * (vz ** 1.15)
        f_row, b_row = [], []
        for ix in range(nx_p):
            ux = (ix / (nx_p - 1)) * 2.0 - 1.0
            x = ux * half_w
            curve_y = -0.125 + 0.024 * (ux * ux)
            pouch_bulge = -0.013 * math.sin((1.0 - abs(ux)) * math.pi * 0.5) * math.sin(vz * math.pi)
            f_row.append(bm_pock.verts.new(Vector((x, curve_y + pouch_bulge, z))))
            b_row.append(bm_pock.verts.new(Vector((x, curve_y + 0.012, z))))
        front_grid.append(f_row)
        back_grid.append(b_row)

    for iz in range(nz_p - 1):
        for ix in range(nx_p - 1):
            bm_pock.faces.new((front_grid[iz][ix], front_grid[iz][ix + 1], front_grid[iz + 1][ix + 1], front_grid[iz + 1][ix]))
            bm_pock.faces.new((back_grid[iz][ix + 1], back_grid[iz][ix], back_grid[iz + 1][ix], back_grid[iz + 1][ix + 1]))
    for ix in range(nx_p - 1):
        bm_pock.faces.new((back_grid[0][ix], back_grid[0][ix + 1], front_grid[0][ix + 1], front_grid[0][ix]))
        bm_pock.faces.new((front_grid[-1][ix], front_grid[-1][ix + 1], back_grid[-1][ix + 1], back_grid[-1][ix]))
    for iz in range(nz_p - 1):
        bm_pock.faces.new((back_grid[iz][0], front_grid[iz][0], front_grid[iz + 1][0], back_grid[iz + 1][0]))
        bm_pock.faces.new((front_grid[iz][-1], back_grid[iz][-1], back_grid[iz + 1][-1], front_grid[iz + 1][-1]))
    bmesh.ops.recalc_face_normals(bm_pock, faces=bm_pock.faces)
    pock_obj = create_mesh_object("Hoodie_Pocket", bm_pock, col, mats["hoodie"], region_tag="TORSO")
    generate_uvs(pock_obj, mode='CYLINDER', tile=2.0)
    created.append(pock_obj)

    # Draped Hood around Collar & Upper Back
    bm_hood = bmesh.new()
    n_u, n_v = 28, 10
    outer_g, inner_g = [], []
    for iv in range(n_v):
        v_frac = iv / (n_v - 1)
        o_row, i_row = [], []
        for iu in range(n_u):
            u_frac = iu / (n_u - 1)
            ang = math.radians(-152.0 + u_frac * 304.0)
            back_w = (0.5 + 0.5 * math.cos(ang)) ** 1.15
            rad_x = 0.082 + v_frac * (0.036 + 0.062 * back_w)
            rad_y = 0.076 + v_frac * (0.028 + 0.088 * back_w)
            x = math.sin(ang) * rad_x
            y = 0.015 + math.cos(ang) * rad_y
            z_collar = 1.435 + 0.036 * math.sin(v_frac * math.pi * 0.72) * (0.45 + 0.55 * back_w)
            z_drop = -0.118 * (v_frac ** 1.55) * back_w
            fold = 0.007 * math.sin(ang * 4.0 + v_frac * 3.0) * math.sin(v_frac * math.pi)
            z = z_collar + z_drop + fold
            o_row.append(bm_hood.verts.new(Vector((x, y, z + 0.006))))
            i_row.append(bm_hood.verts.new(Vector((x * 0.93, y * 0.93, z - 0.006))))
        outer_g.append(o_row)
        inner_g.append(i_row)

    for iv in range(n_v - 1):
        for iu in range(n_u - 1):
            bm_hood.faces.new((outer_g[iv][iu], outer_g[iv][iu + 1], outer_g[iv + 1][iu + 1], outer_g[iv + 1][iu]))
            bm_hood.faces.new((inner_g[iv][iu + 1], inner_g[iv][iu], inner_g[iv + 1][iu], inner_g[iv + 1][iu + 1]))
    for iu in range(n_u - 1):
        bm_hood.faces.new((outer_g[-1][iu], outer_g[-1][iu + 1], inner_g[-1][iu + 1], inner_g[-1][iu]))
    bmesh.ops.recalc_face_normals(bm_hood, faces=bm_hood.faces)
    hood_obj = create_mesh_object("Hoodie_Hood", bm_hood, col, mats["hoodie"], region_tag="TORSO")
    generate_uvs(hood_obj, mode='CYLINDER', tile=2.0)
    created.append(hood_obj)

    # Braided Drawstrings with Dark Metal Aglets
    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"
        cord_pts = []
        for k in range(10):
            t = k / 9.0
            cx = side * (0.032 + 0.007 * math.sin(t * math.pi) + (0.004 * t if side > 0 else -0.002 * t))
            cy = -0.095 - 0.036 * math.sin(min(1.0, t * 1.4) * math.pi * 0.5) - 0.003 * math.sin(t * math.pi * 2.0)
            cz = 1.415 - t * 0.168
            cord_pts.append(Vector((cx, cy, cz)))

        bm_c = bmesh.new()
        c_rings = []
        for pt in cord_pts:
            ring = [bm_c.verts.new(pt + Vector((math.cos(2 * math.pi * j / 6) * 0.0030,
                                                math.sin(2 * math.pi * j / 6) * 0.0030, 0.0))) for j in range(6)]
            c_rings.append(ring)
        for k in range(len(c_rings) - 1):
            for j in range(6):
                nj = (j + 1) % 6
                bm_c.faces.new((c_rings[k][j], c_rings[k][nj], c_rings[k + 1][nj], c_rings[k + 1][j]))
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
        created.append(create_mesh_object(f"Hoodie_Drawstring_{sname}", bm_c, col, mats["hoodie_trim"], region_tag="TORSO"))

        bm_ag = bmesh.new()
        bmesh.ops.create_cone(bm_ag, cap_ends=True, cap_tris=False, segments=8,
                              radius1=0.0036, radius2=0.0032, depth=0.017)
        for v in bm_ag.verts:
            v.co += cord_pts[-1] + Vector((0.0, 0.0, -0.008))
        created.append(create_mesh_object(f"Hoodie_Aglet_{sname}", bm_ag, col, mats["dark_metal"], region_tag="TORSO"))

    # Seamless Rounded Deltoid Shoulders + Tapered Sleeves + Ribbed Cuffs
    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"
        p_in = Vector((side * 0.128, 0.004, 1.360))   # tucked smoothly inside upper chest
        p_sh = Vector((side * ARM_SHOULDER_POS.x, ARM_SHOULDER_POS.y, ARM_SHOULDER_POS.z))
        p_el = Vector((side * ARM_ELBOW_POS.x, ARM_ELBOW_POS.y, ARM_ELBOW_POS.z))
        p_wr = Vector((side * ARM_WRIST_POS.x, ARM_WRIST_POS.y, ARM_WRIST_POS.z))

        # Smooth Bezier-like centerline from inner shoulder -> rounded deltoid -> elbow -> wrist
        sleeve_pts = []
        sleeve_rads = []
        cap_specs = [
            (p_in, 0.064),
            (p_in.lerp(p_sh, 0.55) + Vector((0.0, 0.0, 0.005)), 0.070),
            (p_sh, 0.068),
            (p_sh.lerp(p_el, 0.18), 0.065),
        ]
        for pt, rad in cap_specs:
            sleeve_pts.append(pt)
            sleeve_rads.append(rad)

        # Upper arm -> elbow -> forearm -> wrist
        n_arm = 11
        for k in range(1, n_arm):
            t = k / (n_arm - 1)
            if t <= 0.48:
                u = t / 0.48
                pt = (p_sh.lerp(p_el, 0.18)).lerp(p_el, u)
                rad = 0.071 * (1.0 - u) + 0.056 * u
            else:
                u = (t - 0.48) / 0.52
                pt = p_el.lerp(p_wr, u)
                gather = 0.009 * math.exp(-((u - 0.80) / 0.14) ** 2)
                rad = (0.056 * (1.0 - u) + 0.040 * u) + gather
            sleeve_pts.append(pt)
            sleeve_rads.append(rad)

        bm_sl = bmesh.new()
        s_rings = []
        n_seg = 22
        for k, (pt, rad) in enumerate(zip(sleeve_pts, sleeve_rads)):
            if k == 0:
                tan = (sleeve_pts[1] - sleeve_pts[0]).normalized()
            elif k == len(sleeve_pts) - 1:
                tan = (sleeve_pts[-1] - sleeve_pts[-2]).normalized()
            else:
                tan = (sleeve_pts[k + 1] - sleeve_pts[k - 1]).normalized()
            ref = Vector((0.0, 1.0, 0.0))
            u_ax = tan.cross(ref).normalized()
            v_ax = u_ax.cross(tan).normalized()
            t_frac = k / (len(sleeve_pts) - 1)
            ring = []
            for j in range(n_seg):
                a = 2.0 * math.pi * j / n_seg
                elbow_crease = 0.0040 * math.exp(-((t_frac - 0.56) / 0.11) ** 2) * math.sin(a * 3.0 + t_frac * 8.0)
                cuff_crease = 0.0035 * math.exp(-((t_frac - 0.88) / 0.09) ** 2) * math.cos(a * 5.0)
                r = rad + elbow_crease + cuff_crease
                ring.append(bm_sl.verts.new(pt + (u_ax * math.cos(a) + v_ax * math.sin(a)) * r))
            s_rings.append(ring)

        for k in range(len(s_rings) - 1):
            for j in range(n_seg):
                nj = (j + 1) % n_seg
                bm_sl.faces.new((s_rings[k][j], s_rings[k][nj], s_rings[k + 1][nj], s_rings[k + 1][j]))
        # Cap inner shoulder cleanly
        v_in = bm_sl.verts.new(p_in - Vector((side * 0.015, 0.0, 0.0)))
        for j in range(n_seg):
            nj = (j + 1) % n_seg
            bm_sl.faces.new((s_rings[0][nj], s_rings[0][j], v_in))
        bmesh.ops.recalc_face_normals(bm_sl, faces=bm_sl.faces)
        sl_obj = create_mesh_object(f"Hoodie_Sleeve_{sname}", bm_sl, col, mats["hoodie"], region_tag=f"ARM_{sname}")
        generate_uvs(sl_obj, mode='CYLINDER', tile=2.0)
        created.append(sl_obj)

        # Ribbed Wrist Cuff
        dir_wr = (p_wr - p_el).normalized()
        cuff_p0 = p_wr - dir_wr * 0.042
        cuff_p1 = p_wr + dir_wr * 0.004
        bm_cf = bmesh.new()
        u_ax = dir_wr.cross(Vector((0.0, 1.0, 0.0))).normalized()
        v_ax = u_ax.cross(dir_wr).normalized()
        cf_rings = []
        for cp, cr in [(cuff_p0, 0.042), (cuff_p0.lerp(cuff_p1, 0.5), 0.037), (cuff_p1, 0.034)]:
            ring = [bm_cf.verts.new(cp + (u_ax * math.cos(2 * math.pi * j / 18) + v_ax * math.sin(2 * math.pi * j / 18)) * cr) for j in range(18)]
            cf_rings.append(ring)
        for k in range(len(cf_rings) - 1):
            for j in range(18):
                nj = (j + 1) % 18
                bm_cf.faces.new((cf_rings[k][j], cf_rings[k][nj], cf_rings[k + 1][nj], cf_rings[k + 1][j]))
        bmesh.ops.recalc_face_normals(bm_cf, faces=bm_cf.faces)
        cf_obj = create_mesh_object(f"Hoodie_Cuff_{sname}", bm_cf, col, mats["hoodie_trim"], region_tag=f"ARM_{sname}")
        generate_uvs(cf_obj, mode='CYLINDER', tile=2.0)
        created.append(cf_obj)

    return created


# ---------------------------------------------------------------------------
# 5. ANATOMICAL HANDS WITH 5 ARTICULATED FINGERS
# ---------------------------------------------------------------------------
def build_hands(col, mats):
    created = []
    finger_joint_data = {}

    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"
        p_el = Vector((side * ARM_ELBOW_POS.x, ARM_ELBOW_POS.y, ARM_ELBOW_POS.z))
        p_wr = Vector((side * ARM_WRIST_POS.x, ARM_WRIST_POS.y, ARM_WRIST_POS.z))

        down_dir = (p_wr - p_el).normalized()
        palm_in = Vector((-side * 0.92, -0.25, 0.0)).normalized()
        thumb_dir = down_dir.cross(palm_in).normalized()
        if thumb_dir.y > 0:
            thumb_dir = -thumb_dir
        palm_in = thumb_dir.cross(down_dir).normalized()

        # Sculpted Palm
        bm_palm = bmesh.new()
        palm_sections = [
            (-0.015, 0.023, 0.017, 0.0),
            (0.010,  0.027, 0.015, 0.0),
            (0.040,  0.036, 0.014, 0.002),
            (0.075,  0.039, 0.013, 0.003),
            (0.085,  0.034, 0.010, 0.002),
        ]
        p_rings = []
        n_seg = 16
        for dist, w_rad, t_rad, p_off in palm_sections:
            c = p_wr + down_dir * dist + palm_in * p_off
            ring = []
            for j in range(n_seg):
                a = 2.0 * math.pi * j / n_seg
                rx = math.cos(a) * w_rad
                ry = math.sin(a) * t_rad
                if math.cos(a) > 0.2 and math.sin(a) > 0.0 and 0.015 < dist < 0.062:
                    ry += 0.0045 * math.cos(a) * math.sin(a)
                ring.append(bm_palm.verts.new(c + thumb_dir * rx + palm_in * ry))
            p_rings.append(ring)

        for k in range(len(p_rings) - 1):
            for j in range(n_seg):
                nj = (j + 1) % n_seg
                bm_palm.faces.new((p_rings[k][j], p_rings[k][nj], p_rings[k + 1][nj], p_rings[k + 1][j]))
        vt0 = bm_palm.verts.new(p_wr - down_dir * 0.018)
        vt1 = bm_palm.verts.new(p_wr + down_dir * 0.088)
        for j in range(n_seg):
            nj = (j + 1) % n_seg
            bm_palm.faces.new((p_rings[0][nj], p_rings[0][j], vt0))
            bm_palm.faces.new((p_rings[-1][j], p_rings[-1][nj], vt1))
        bmesh.ops.recalc_face_normals(bm_palm, faces=bm_palm.faces)
        palm_obj = create_mesh_object(f"Hand_Palm_{sname}", bm_palm, col, mats["skin"], region_tag=f"HAND_{sname}")
        generate_uvs(palm_obj, mode='CYLINDER')
        created.append(palm_obj)

        # 5 Articulated Fingers
        finger_specs = [
            ("Thumb",  0.030, 0.025, 0.008, [0.031, 0.026],        0.0094, [20, 22],      32),
            ("Index",  0.027, 0.080, 0.001, [0.034, 0.023, 0.018], 0.0078, [16, 24, 18],   5),
            ("Middle", 0.009, 0.083, 0.000, [0.039, 0.025, 0.019], 0.0082, [18, 28, 20],   0),
            ("Ring",  -0.009, 0.081, 0.001, [0.035, 0.023, 0.018], 0.0076, [22, 32, 22],  -5),
            ("Pinky", -0.026, 0.076, 0.002, [0.027, 0.018, 0.015], 0.0065, [26, 36, 24], -10),
        ]

        finger_joint_data[sname] = {}
        for fname, off_th, off_dn, off_pl, lens, r0, curls, spread in finger_specs:
            base_pt = p_wr + thumb_dir * off_th + down_dir * off_dn + palm_in * off_pl
            sp_rad = math.radians(spread)
            cur_dir = (down_dir * math.cos(sp_rad) + thumb_dir * math.sin(sp_rad)).normalized()
            if fname == "Thumb":
                cur_dir = (down_dir * 0.65 + thumb_dir * 0.68 + palm_in * 0.34).normalized()

            joints = [base_pt]
            cur_p = base_pt.copy()
            f_dirs = []
            for seg_l, curl_deg in zip(lens, curls):
                c_rad = math.radians(curl_deg)
                cur_dir = (cur_dir * math.cos(c_rad) + palm_in * math.sin(c_rad)).normalized()
                f_dirs.append(cur_dir.copy())
                cur_p = cur_p + cur_dir * seg_l
                joints.append(cur_p.copy())
            finger_joint_data[sname][fname] = joints

            bm_f = bmesh.new()
            f_rings = []
            n_fseg = 10
            sample_pts, sample_dirs, sample_rads = [], [], []
            total_l = sum(lens)
            acc_l = 0.0
            for seg_i in range(len(lens)):
                p0, p1 = joints[seg_i], joints[seg_i + 1]
                d_vec = f_dirs[seg_i]
                for sub in range(3 if seg_i < len(lens) - 1 else 4):
                    frac = sub / 3.0
                    if seg_i > 0 and sub == 0:
                        continue
                    pt = p0.lerp(p1, frac)
                    prog = (acc_l + frac * lens[seg_i]) / total_l
                    knuckle = 0.0007 * math.exp(-((frac) / 0.18) ** 2)
                    taper = 1.0 - 0.32 * (prog ** 1.1)
                    if seg_i == len(lens) - 1 and sub == 3:
                        taper *= 0.62
                    sample_pts.append(pt)
                    sample_dirs.append(d_vec)
                    sample_rads.append(r0 * taper + knuckle)
                acc_l += lens[seg_i]

            for pt, d_vec, rad in zip(sample_pts, sample_dirs, sample_rads):
                u_ax = d_vec.cross(palm_in)
                if u_ax.length < 1e-4:
                    u_ax = thumb_dir
                u_ax.normalize()
                v_ax = u_ax.cross(d_vec).normalized()
                ring = [bm_f.verts.new(pt + (u_ax * math.cos(2 * math.pi * j / n_fseg) * 1.05
                                             + v_ax * math.sin(2 * math.pi * j / n_fseg) * 0.92) * rad)
                        for j in range(n_fseg)]
                f_rings.append(ring)

            for k in range(len(f_rings) - 1):
                for j in range(n_fseg):
                    nj = (j + 1) % n_fseg
                    bm_f.faces.new((f_rings[k][j], f_rings[k][nj], f_rings[k + 1][nj], f_rings[k + 1][j]))
            vtip = bm_f.verts.new(sample_pts[-1] + sample_dirs[-1] * (sample_rads[-1] * 0.55))
            for j in range(n_fseg):
                nj = (j + 1) % n_fseg
                bm_f.faces.new((f_rings[-1][j], f_rings[-1][nj], vtip))
            bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)

            f_obj = create_mesh_object(f"Finger_{fname}_{sname}", bm_f, col, mats["skin"],
                                       region_tag=f"FINGER_{fname}_{sname}")
            generate_uvs(f_obj, mode='CYLINDER')
            created.append(f_obj)

    return created, finger_joint_data


# ---------------------------------------------------------------------------
# 6. BLACK CARGO TROUSERS
# ---------------------------------------------------------------------------
def build_cargo_pants(col, mats):
    created = []

    pelvis_rings = [
        (Vector((0.0, 0.006, 0.775)), 0.148, 0.104, 0.0, None),
        (Vector((0.0, 0.005, 0.840)), 0.156, 0.110, 0.0, None),
        (Vector((0.0, 0.004, 0.910)), 0.154, 0.108, 0.0, None),
        (Vector((0.0, 0.004, 0.960)), 0.148, 0.104, 0.0, None),
    ]
    bm_pel = build_lofted_tube(pelvis_rings, n_seg=32, cap_bottom=True, cap_top=True)
    pel_obj = create_mesh_object("Pants_Pelvis", bm_pel, col, mats["pants"], region_tag="HIPS")
    generate_uvs(pel_obj, mode='CYLINDER', tile=2.0)
    created.append(pel_obj)

    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"

        def leg_fold_fn(p, theta, z_frac):
            knee_m = math.exp(-((z_frac - 0.50) / 0.10) ** 2)
            ankle_m = math.exp(-((z_frac - 0.10) / 0.10) ** 2)
            fold = (
                0.0042 * knee_m * math.sin(theta * 3.0 + z_frac * 10.0)
                + 0.0048 * ankle_m * math.cos(theta * 4.0 - z_frac * 14.0)
                + 0.0020 * math.sin(theta * 5.0 + z_frac * 6.0)
            )
            cx = side * 0.095
            radial = Vector((p.x - cx, p.y, 0.0))
            if radial.length > 1e-4:
                radial.normalize()
                p = p + radial * fold
            return p

        leg_rings = [
            (Vector((side * 0.098, -0.006, 0.088)), 0.055, 0.058, 0.0, None),
            (Vector((side * 0.098, -0.004, 0.145)), 0.064, 0.068, 0.0, None),
            (Vector((side * 0.097,  0.004, 0.255)), 0.070, 0.075, 0.0, None),
            (Vector((side * 0.096,  0.007, 0.365)), 0.074, 0.079, 0.0, None),
            (Vector((side * 0.095, -0.003, 0.485)), 0.075, 0.079, 0.0, None),
            (Vector((side * 0.094,  0.000, 0.610)), 0.082, 0.088, 0.0, None),
            (Vector((side * 0.090,  0.004, 0.735)), 0.088, 0.095, 0.0, None),
            (Vector((side * 0.084,  0.005, 0.855)), 0.090, 0.096, 0.0, None),
        ]
        bm_leg = build_lofted_tube(leg_rings, n_seg=26, cap_bottom=True, cap_top=True, fold_fn=leg_fold_fn)
        leg_obj = create_mesh_object(f"Pants_Leg_{sname}", bm_leg, col, mats["pants"], region_tag=f"LEG_{sname}")
        generate_uvs(leg_obj, mode='CYLINDER', tile=2.0)
        created.append(leg_obj)

        # Side Cargo Pocket
        bm_cp = bmesh.new()
        bmesh.ops.create_cube(bm_cp, size=1.0)
        bmesh.ops.subdivide_edges(bm_cp, edges=bm_cp.edges, cuts=2, use_grid_fill=True)
        for v in bm_cp.verts:
            vx, vy, vz = v.co.x, v.co.y, v.co.z
            curve_in = -side * 0.011 * ((vy * 2.0) ** 2)
            pleat = side * 0.0035 * math.exp(-((vy * 2.0) / 0.25) ** 2) if vx * side > 0 else 0.0
            v.co = Vector((side * 0.175 + vx * 0.026 + curve_in + pleat, 0.004 + vy * 0.092, 0.625 + vz * 0.142))
        cp_obj = create_mesh_object(f"Pants_CargoPocket_{sname}", bm_cp, col, mats["pants"], region_tag=f"LEG_{sname}")
        generate_uvs(cp_obj, mode='CYLINDER', tile=2.0)
        created.append(cp_obj)

        # Cargo Flap
        bm_fl = bmesh.new()
        bmesh.ops.create_cube(bm_fl, size=1.0)
        bmesh.ops.subdivide_edges(bm_fl, edges=bm_fl.edges, cuts=1, use_grid_fill=True)
        for v in bm_fl.verts:
            vx, vy, vz = v.co.x, v.co.y, v.co.z
            curve_in = -side * 0.010 * ((vy * 2.0) ** 2)
            v.co = Vector((side * 0.180 + vx * 0.015 + curve_in, 0.004 + vy * 0.096, 0.690 + vz * 0.036))
        fl_obj = create_mesh_object(f"Pants_CargoFlap_{sname}", bm_fl, col, mats["hoodie_trim"], region_tag=f"LEG_{sname}")
        generate_uvs(fl_obj, mode='CYLINDER', tile=2.0)
        created.append(fl_obj)

    return created


# ---------------------------------------------------------------------------
# 7. DETAILED DARK SNEAKERS
# ---------------------------------------------------------------------------
def build_sneakers(col, mats):
    created = []
    for side in (-1.0, 1.0):
        sname = "L" if side > 0 else "R"
        foot_cx = side * 0.099
        toe_yaw = math.radians(side * 5.0)
        rot_m = Matrix.Rotation(toe_yaw, 4, 'Z')

        def to_foot_world(local_p):
            return Vector((foot_cx, 0.0, 0.0)) + (rot_m @ local_p)

        # Sole
        bm_sole = bmesh.new()
        n_ring = 28
        sole_levels = [(0.000, 0.96, 0.98), (0.008, 1.00, 1.00), (0.022, 1.01, 1.00), (0.028, 0.98, 0.99)]
        s_rings = []
        for z_h, sx, sy in sole_levels:
            ring = []
            for j in range(n_ring):
                a = 2.0 * math.pi * j / n_ring
                u_y = -math.cos(a)
                py = (-0.056 + u_y * 0.126) * sy
                w_prof = 0.043 + 0.011 * math.exp(-((u_y + 0.42) / 0.42) ** 2) - 0.006 * math.exp(-((u_y - 0.25) / 0.30) ** 2)
                px = math.sin(a) * w_prof * sx
                z_lift = 0.005 * max(0.0, (-u_y - 0.72) / 0.28) if z_h < 0.01 else 0.0
                ring.append(bm_sole.verts.new(to_foot_world(Vector((px, py, z_h + z_lift)))))
            s_rings.append(ring)

        for k in range(len(s_rings) - 1):
            for j in range(n_ring):
                nj = (j + 1) % n_ring
                bm_sole.faces.new((s_rings[k][j], s_rings[k][nj], s_rings[k + 1][nj], s_rings[k + 1][j]))
        vb = bm_sole.verts.new(to_foot_world(Vector((0.0, -0.055, 0.000))))
        vt = bm_sole.verts.new(to_foot_world(Vector((0.0, -0.055, 0.028))))
        for j in range(n_ring):
            nj = (j + 1) % n_ring
            bm_sole.faces.new((s_rings[0][nj], s_rings[0][j], vb))
            bm_sole.faces.new((s_rings[-1][j], s_rings[-1][nj], vt))
        bmesh.ops.recalc_face_normals(bm_sole, faces=bm_sole.faces)
        created.append(create_mesh_object(f"Sneaker_Sole_{sname}", bm_sole, col, mats["shoe_sole"], region_tag=f"FOOT_{sname}"))

        # Upper
        bm_up = bmesh.new()
        up_levels = [
            (0.024, 0.98, 0.000, 0.000, 0.000),
            (0.044, 0.94, 0.006, 0.000, 0.012),
            (0.064, 0.86, 0.032, -0.004, 0.024),
            (0.084, 0.76, 0.080, -0.008, 0.026),
            (0.100, 0.68, 0.110, -0.012, 0.014),
        ]
        u_rings = []
        for z_b, sx, toe_sh, heel_sh, arch_b in up_levels:
            ring = []
            for j in range(n_ring):
                a = 2.0 * math.pi * j / n_ring
                u_y = -math.cos(a)
                y_front = -0.180 + toe_sh
                y_back = 0.068 + heel_sh
                py = 0.5 * (y_front + y_back) + 0.5 * (y_back - y_front) * u_y
                w_prof = (0.043 + 0.010 * math.exp(-((u_y + 0.42) / 0.42) ** 2)) * sx
                px = math.sin(a) * w_prof
                z_val = z_b + arch_b * max(0.0, -u_y) * (1.0 - max(0.0, -u_y - 0.55))
                ring.append(bm_up.verts.new(to_foot_world(Vector((px, py, z_val)))))
            u_rings.append(ring)

        for k in range(len(u_rings) - 1):
            for j in range(n_ring):
                nj = (j + 1) % n_ring
                bm_up.faces.new((u_rings[k][j], u_rings[k][nj], u_rings[k + 1][nj], u_rings[k + 1][j]))
        vt_u = bm_up.verts.new(to_foot_world(Vector((0.0, 0.000, 0.102))))
        for j in range(n_ring):
            nj = (j + 1) % n_ring
            bm_up.faces.new((u_rings[-1][j], u_rings[-1][nj], vt_u))
        bmesh.ops.recalc_face_normals(bm_up, faces=bm_up.faces)
        up_obj = create_mesh_object(f"Sneaker_Upper_{sname}", bm_up, col, mats["shoe_upper"], region_tag=f"FOOT_{sname}")
        generate_uvs(up_obj, mode='CYLINDER', tile=2.0)
        created.append(up_obj)

        # Laces
        for li in range(4):
            t_l = li / 3.0
            ly = -0.114 + t_l * 0.054
            lz = 0.054 + t_l * 0.034
            bm_lc = bmesh.new()
            bmesh.ops.create_cube(bm_lc, size=1.0)
            for v in bm_lc.verts:
                px = v.co.x * (0.044 - t_l * 0.006)
                py = ly + v.co.y * 0.009
                pz = lz + v.co.z * 0.006 - 0.006 * (v.co.x * v.co.x * 4.0)
                v.co = to_foot_world(Vector((px, py, pz)))
            created.append(create_mesh_object(f"Sneaker_Lace_{sname}_{li}", bm_lc, col, mats["hoodie_trim"], region_tag=f"FOOT_{sname}"))

    return created


# ---------------------------------------------------------------------------
# 8. FULL HUMANOID ARMATURE + REGION-ISOLATED SMOOTH SKINNING
# ---------------------------------------------------------------------------
def build_humanoid_armature(col, finger_joint_data):
    arm_data = bpy.data.armatures.new("ProtagonistRig")
    arm_obj = bpy.data.objects.new("ProtagonistRig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')

    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None, connect=False):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0.0, 0.0, 0.02))
        if parent is not None:
            b.parent = parent
            b.use_connect = connect
        return b

    hips = add_bone("Hips", (0.0, 0.004, Z_HIP), (0.0, 0.002, Z_WAIST))
    spine = add_bone("Spine", (0.0, 0.002, Z_WAIST), (0.0, 0.000, 1.195), hips, True)
    chest = add_bone("Chest", (0.0, 0.000, 1.195), (0.0, 0.002, Z_NECK_BASE), spine, True)
    neck = add_bone("Neck", (0.0, 0.002, Z_NECK_BASE), (0.0, -0.002, 1.540), chest, True)
    head = add_bone("Head", (0.0, -0.002, 1.540), (0.0, -0.005, Z_CROWN), neck, True)

    for side in (-1.0, 1.0):
        sn = "L" if side > 0 else "R"
        p_sh_in = Vector((side * 0.060, 0.003, 1.388))
        p_sh_out = Vector((side * ARM_SHOULDER_POS.x, ARM_SHOULDER_POS.y, ARM_SHOULDER_POS.z))
        p_el = Vector((side * ARM_ELBOW_POS.x, ARM_ELBOW_POS.y, ARM_ELBOW_POS.z))
        p_wr = Vector((side * ARM_WRIST_POS.x, ARM_WRIST_POS.y, ARM_WRIST_POS.z))
        hand_tip = p_wr + (p_wr - p_el).normalized() * 0.085

        sh = add_bone(f"Shoulder_{sn}", p_sh_in, p_sh_out, chest, False)
        ua = add_bone(f"UpperArm_{sn}", p_sh_out, p_el, sh, True)
        la = add_bone(f"LowerArm_{sn}", p_el, p_wr, ua, True)
        ha = add_bone(f"Hand_{sn}", p_wr, hand_tip, la, True)

        for fname, joints in finger_joint_data[sn].items():
            prev_b = ha
            for ji in range(len(joints) - 1):
                fb = add_bone(f"{fname}{ji + 1}_{sn}", joints[ji], joints[ji + 1], prev_b, ji > 0)
                prev_b = fb

    for side in (-1.0, 1.0):
        sn = "L" if side > 0 else "R"
        ul = add_bone(f"UpperLeg_{sn}", (side * 0.092, 0.004, 0.895), (side * 0.095, -0.002, Z_KNEE), hips, False)
        ll = add_bone(f"LowerLeg_{sn}", (side * 0.095, -0.002, Z_KNEE), (side * 0.098, -0.004, Z_ANKLE), ul, True)
        ft = add_bone(f"Foot_{sn}", (side * 0.098, -0.004, Z_ANKLE), (side * 0.099, -0.112, 0.025), ll, True)
        add_bone(f"Toe_{sn}", (side * 0.099, -0.112, 0.025), (side * 0.099, -0.180, 0.018), ft, True)

    bpy.ops.object.mode_set(mode='OBJECT')
    return arm_obj


def assign_region_skin_weights(mesh_objs, arm_obj):
    bones = arm_obj.data.bones
    bone_segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in bones}

    def pt_seg_dist(p, a, b):
        ab = b - a
        denom = ab.length_squared
        if denom < 1e-8:
            return (p - a).length
        t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
        return (p - (a + ab * t)).length

    def allowed_bones_for_tag(tag):
        if tag == "HEAD":
            return ["Head"]
        if tag == "NECK":
            return ["Neck", "Head", "Chest"]
        if tag == "TORSO":
            return ["Hips", "Spine", "Chest", "Neck", "Shoulder_L", "Shoulder_R"]
        if tag == "HIPS":
            return ["Hips", "Spine", "UpperLeg_L", "UpperLeg_R"]
        if tag in ("ARM_L", "ARM_R"):
            sn = tag[-1]
            return [f"Shoulder_{sn}", f"UpperArm_{sn}", f"LowerArm_{sn}", f"Hand_{sn}"]
        if tag in ("HAND_L", "HAND_R"):
            sn = tag[-1]
            return [f"LowerArm_{sn}", f"Hand_{sn}"]
        if tag.startswith("FINGER_"):
            parts = tag.split("_")
            fname, sn = parts[1], parts[2]
            f_bones = [b for b in bone_segs if b.startswith(fname) and b.endswith(f"_{sn}")]
            return f_bones + [f"Hand_{sn}"]
        if tag in ("LEG_L", "LEG_R"):
            sn = tag[-1]
            return ["Hips", f"UpperLeg_{sn}", f"LowerLeg_{sn}", f"Foot_{sn}"]
        if tag in ("FOOT_L", "FOOT_R"):
            sn = tag[-1]
            return [f"LowerLeg_{sn}", f"Foot_{sn}", f"Toe_{sn}"]
        return list(bone_segs.keys())

    for obj in mesh_objs:
        tag = obj.get("region_tag", "TORSO")
        valid = [b for b in allowed_bones_for_tag(tag) if b in bone_segs]
        vgroups = {b: obj.vertex_groups.new(name=b) for b in valid}

        for v in obj.data.vertices:
            p = obj.matrix_world @ v.co
            if len(valid) == 1:
                vgroups[valid[0]].add([v.index], 1.0, 'REPLACE')
                continue

            dists = [(pt_seg_dist(p, *bone_segs[bname]), bname) for bname in valid]
            dists.sort(key=lambda x: x[0])
            top = dists[:3]
            eps = 0.008 if tag.startswith("FINGER_") else 0.032
            power = 4.0 if tag.startswith("FINGER_") else 3.2
            ws = [(1.0 / ((d + eps) ** power), bname) for d, bname in top]
            total = sum(w for w, _ in ws)
            for w, bname in ws:
                vgroups[bname].add([v.index], w / total, 'REPLACE')


# ---------------------------------------------------------------------------
# 9. SUBTLE ALERT IDLE ANIMATION (Y-axis yaw for vertical bones!)
# ---------------------------------------------------------------------------
def add_idle_animation(arm_obj):
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 96

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')

    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    action = bpy.data.actions.new(name="Idle")
    arm_obj.animation_data.action = action

    pb = arm_obj.pose.bones
    for bname in ("Spine", "Chest", "Neck", "Head", "UpperArm_L", "UpperArm_R"):
        if bname in pb:
            pb[bname].rotation_mode = 'XYZ'

    # Note: For vertical bones (Chest, Neck, Head), local X = pitch, local Y = yaw (left/right look)
    keyframes = [
        (1,   0.000,  0.000,  0.000,  0.000),
        (25,  0.018, -0.008,  0.045,  0.012),
        (49,  0.002,  0.004, -0.035,  0.002),
        (73,  0.016, -0.006,  0.025,  0.010),
        (96,  0.000,  0.000,  0.000,  0.000),
    ]
    for frame, cx, hx, hyaw, arm_z in keyframes:
        pb["Chest"].rotation_euler = Euler((cx, 0.0, 0.0), 'XYZ')
        pb["Chest"].keyframe_insert(data_path="rotation_euler", frame=frame)
        pb["Neck"].rotation_euler = Euler((hx * 0.4, hyaw * 0.4, 0.0), 'XYZ')
        pb["Neck"].keyframe_insert(data_path="rotation_euler", frame=frame)
        pb["Head"].rotation_euler = Euler((hx, hyaw, 0.0), 'XYZ')
        pb["Head"].keyframe_insert(data_path="rotation_euler", frame=frame)
        pb["UpperArm_L"].rotation_euler = Euler((0.0, 0.0, arm_z), 'XYZ')
        pb["UpperArm_L"].keyframe_insert(data_path="rotation_euler", frame=frame)
        pb["UpperArm_R"].rotation_euler = Euler((0.0, 0.0, -arm_z), 'XYZ')
        pb["UpperArm_R"].keyframe_insert(data_path="rotation_euler", frame=frame)

    bpy.ops.object.mode_set(mode='OBJECT')


# ---------------------------------------------------------------------------
# 10. STUDIO PREVIEW & RIG POSE TESTS
# ---------------------------------------------------------------------------
def setup_preview_studio():
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 540
    scene.render.resolution_y = 960
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.05, 0.07, 0.12, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    def add_area_light(name, loc, target, energy, color, size):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        return lo

    lights = [
        add_area_light("KeyLight", (1.6, -2.6, 2.3), (0.0, 0.0, 1.15), 240.0, (0.96, 0.97, 1.0), 2.4),
        add_area_light("FillLight", (-1.9, -1.8, 1.7), (0.0, 0.0, 1.15), 95.0, (0.68, 0.82, 1.0), 2.4),
        add_area_light("RimLight", (-1.4, 2.2, 2.2), (0.0, 0.0, 1.25), 180.0, (0.55, 0.78, 1.0), 1.8),
    ]

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.lens = 50.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o
    return lights, cam_o


def render_previews_and_pose_tests(arm_obj, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    lights, cam_o = setup_preview_studio()
    scene = bpy.context.scene

    def snap(filename, cam_loc, cam_target, lens=50.0):
        cam_o.data.lens = lens
        cam_o.location = cam_loc
        cam_o.rotation_euler = (Vector(cam_target) - Vector(cam_loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(out_dir, filename)
        bpy.ops.render.render(write_still=True)

    scene.frame_set(1)
    snap("01_front_full.png", (0.0, -3.50, 1.02), (0.0, 0.0, 0.92), 50.0)
    snap("02_three_quarter.png", (1.80, -3.00, 1.10), (0.0, 0.0, 0.95), 50.0)
    snap("03_face_closeup.png", (0.24, -0.98, 1.62), (0.0, -0.02, 1.59), 75.0)
    snap("04_back_full.png", (0.55, 3.45, 1.08), (0.0, 0.0, 0.94), 50.0)

    saved_action = arm_obj.animation_data.action if arm_obj.animation_data else None
    if arm_obj.animation_data:
        arm_obj.animation_data.action = None

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm_obj.pose.bones

    def reset_pose():
        for b in pb:
            b.rotation_mode = 'XYZ'
            b.rotation_euler = (0.0, 0.0, 0.0)
            b.location = (0.0, 0.0, 0.0)

    # Pose Test 1: Walking
    reset_pose()
    pb["UpperLeg_L"].rotation_euler = Euler((math.radians(-26), 0, 0), 'XYZ')
    pb["LowerLeg_L"].rotation_euler = Euler((math.radians(14), 0, 0), 'XYZ')
    pb["UpperLeg_R"].rotation_euler = Euler((math.radians(22), 0, 0), 'XYZ')
    pb["LowerLeg_R"].rotation_euler = Euler((math.radians(26), 0, 0), 'XYZ')
    pb["UpperArm_L"].rotation_euler = Euler((math.radians(18), 0, 0), 'XYZ')
    pb["LowerArm_L"].rotation_euler = Euler((math.radians(-22), 0, 0), 'XYZ')
    pb["UpperArm_R"].rotation_euler = Euler((math.radians(-24), 0, 0), 'XYZ')
    pb["LowerArm_R"].rotation_euler = Euler((math.radians(-30), 0, 0), 'XYZ')
    pb["Spine"].rotation_euler = Euler((math.radians(3), math.radians(-8), 0), 'XYZ')
    bpy.context.view_layer.update()
    snap("05_pose_walk.png", (2.4, -2.5, 1.05), (0.0, 0.0, 0.92), 50.0)

    # Pose Test 2: Turning / Alert Look (local Y = yaw twist!)
    reset_pose()
    pb["Spine"].rotation_euler = Euler((0, math.radians(12), 0), 'XYZ')
    pb["Chest"].rotation_euler = Euler((0, math.radians(18), 0), 'XYZ')
    pb["Neck"].rotation_euler = Euler((0, math.radians(16), 0), 'XYZ')
    pb["Head"].rotation_euler = Euler((math.radians(-4), math.radians(24), 0), 'XYZ')
    bpy.context.view_layer.update()
    snap("06_pose_turn.png", (1.6, -2.8, 1.25), (0.0, 0.0, 1.15), 55.0)

    # Pose Test 3: Arm Raise + Finger Curl
    reset_pose()
    pb["UpperArm_R"].rotation_euler = Euler((math.radians(-55), 0, math.radians(16)), 'XYZ')
    pb["LowerArm_R"].rotation_euler = Euler((math.radians(-52), 0, 0), 'XYZ')
    pb["UpperArm_L"].rotation_euler = Euler((math.radians(-16), 0, math.radians(-8)), 'XYZ')
    pb["LowerArm_L"].rotation_euler = Euler((math.radians(-26), 0, 0), 'XYZ')
    for fn in ("Index", "Middle", "Ring", "Pinky"):
        for ji in (1, 2, 3):
            bname = f"{fn}{ji}_R"
            if bname in pb:
                pb[bname].rotation_euler = Euler((math.radians(32), 0, 0), 'XYZ')
    bpy.context.view_layer.update()
    snap("07_pose_arm_raise.png", (-1.4, -2.6, 1.25), (0.0, 0.0, 1.15), 52.0)

    reset_pose()
    bpy.ops.object.mode_set(mode='OBJECT')
    if arm_obj.animation_data and saved_action:
        arm_obj.animation_data.action = saved_action
    scene.frame_set(1)
    return lights, cam_o


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    clear_scene()
    col = bpy.context.scene.collection

    with tempfile.TemporaryDirectory(prefix="protagonist_tex_") as tmp_dir:
        mats = create_all_materials(tmp_dir)

        all_meshes = []
        all_meshes.extend(build_head_and_face(col, mats))
        all_meshes.extend(build_hair(col, mats))
        all_meshes.extend(build_neck(col, mats))
        all_meshes.extend(build_hoodie(col, mats))
        hand_meshes, finger_joint_data = build_hands(col, mats)
        all_meshes.extend(hand_meshes)
        all_meshes.extend(build_cargo_pants(col, mats))
        all_meshes.extend(build_sneakers(col, mats))

        for obj in all_meshes:
            if any(k in obj.name for k in ("Head", "Hoodie_Torso", "Hoodie_Hood", "Hoodie_Sleeve", "Pants_Leg", "Sneaker_Upper", "Hand_Palm")):
                add_subsurf(obj, levels=1, render_levels=1)
                apply_modifiers(obj)

        arm_obj = build_humanoid_armature(col, finger_joint_data)
        assign_region_skin_weights(all_meshes, arm_obj)

        bpy.ops.object.select_all(action='DESELECT')
        for m in all_meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = all_meshes[0]
        bpy.ops.object.join()
        char_obj = bpy.context.view_layer.objects.active
        char_obj.name = "Protagonist_Mesh"
        set_smooth(char_obj)

        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        zs = [v.co.z for v in char_obj.data.vertices]
        min_z, max_z = min(zs), max(zs)
        scale_f = H / max(max_z - min_z, 1e-4)

        for v in char_obj.data.vertices:
            v.co = Vector((v.co.x * scale_f, v.co.y * scale_f, (v.co.z - min_z) * scale_f))
        char_obj.data.update()

        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        for b in arm_obj.data.edit_bones:
            b.head = Vector((b.head.x * scale_f, b.head.y * scale_f, (b.head.z - min_z) * scale_f))
            b.tail = Vector((b.tail.x * scale_f, b.tail.y * scale_f, (b.tail.z - min_z) * scale_f))
        bpy.ops.object.mode_set(mode='OBJECT')

        char_obj.parent = arm_obj
        arm_mod = char_obj.modifiers.new(name="Armature", type='ARMATURE')
        arm_mod.object = arm_obj

        add_idle_animation(arm_obj)

        zs_final = [v.co.z for v in char_obj.data.vertices]
        print(f"PROTAGONIST_STATS: verts={len(char_obj.data.vertices)} tris={sum(len(p.vertices)-2 for p in char_obj.data.polygons)} "
              f"bones={len(arm_obj.data.bones)} height={max(zs_final)-min(zs_final):.4f}m min_z={min(zs_final):.4f}m")

        # Export clean GLB
        os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
        bpy.ops.object.select_all(action='DESELECT')
        arm_obj.select_set(True)
        char_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.export_scene.gltf(
            filepath=OUT_GLB,
            export_format='GLB',
            use_selection=True,
            export_yup=True,
            export_skins=True,
            export_animations=True,
            export_materials='EXPORT',
            export_image_format='JPEG',
            export_jpeg_quality=92,
        )
        print(f"EXPORTED_GLB: {OUT_GLB} ({os.path.getsize(OUT_GLB)} bytes)")

        if PREVIEW_DIR and not SKIP_PREVIEWS:
            render_previews_and_pose_tests(arm_obj, PREVIEW_DIR)
            print(f"PREVIEWS_SAVED: {PREVIEW_DIR}")
        else:
            setup_preview_studio()

        # Configure viewport shading for GUI viewing
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.shading.type = 'MATERIAL'
                        space.overlay.show_bones = False
                        if space.region_3d:
                            space.region_3d.view_location = Vector((0.0, 0.0, 0.95))
                            space.region_3d.view_distance = 2.5
                            space.region_3d.view_rotation = Euler((math.radians(82), 0.0, math.radians(-22)), 'XYZ').to_quaternion()

        os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
        print(f"SAVED_BLEND: {OUT_BLEND}")


if __name__ == "__main__":
    main()
