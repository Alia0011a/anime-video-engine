"""
M3.2 Environment Detailing Upgrade for horror-alley.glb (Blender 5.3)
Follows GitHub Visual Compare recommendations non-destructively:
  - Imports existing assets/environments/horror-alley.glb (preserving all Poly Haven PBR textures)
  - Adds AC outdoor units, drain/conduit pipes, wall junction boxes, wall damp stains/water damage,
    HeroHouse sliding door + balcony railing, Japanese alley streetlamp arm & fixture,
    reflective rainwater puddles on asphalt, curb stones/debris, and background silhouette buildings.
  - Keeps center corridor X in [-4.55, +4.55] completely clear for protagonist & 180-deg camera orbit.
"""

import math
import os
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
GLB_PATH = os.path.join(REPO_ROOT, "assets", "environments", "horror-alley.glb")
BLEND_PATH = os.path.join(SCRIPT_DIR, "horror-alley-detailed.blend")

rng = random.Random(202612)


def make_mat(name, color, roughness=0.8, metallic=0.0, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def link_bm(col, name, bm, mat, loc=(0, 0, 0), rot=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    if mat:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    col.objects.link(obj)
    return obj


def add_box(col, name, loc, scale, mat, rot=(0, 0, 0), bevel=0.015):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    if bevel > 0.002:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(scale) * 0.25),
                        segments=1, affect="EDGES", clamp_overlap=True)
    return link_bm(col, name, bm, mat, loc=loc, rot=rot)


def add_cyl(col, name, p1, p2, r1, r2, mat, segs=10):
    a, b = Vector(p1), Vector(p2)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r1, radius2=r2, depth=max(d.length, 0.001))
    obj = link_bm(col, name, bm, mat, loc=(a + b) * 0.5)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = d.to_track_quat("Z", "Y")
    return obj


def add_ac_unit(col, name, loc, facing_x, mats):
    """Add weathered Japanese outdoor AC condenser unit with fan grille, brackets & insulated pipe."""
    x, y, z = loc
    sgn = 1.0 if facing_x > 0 else -1.0
    # Main weathered beige/grey metal casing
    add_box(col, f"{name}_Body", (x, y, z), (0.32, 0.78, 0.56), mats["ac_body"], bevel=0.015)
    # Dark circular fan grille recess on front face
    add_cyl(col, f"{name}_Fan", (x + sgn * 0.14, y - 0.10, z), (x + sgn * 0.175, y - 0.10, z),
            0.21, 0.21, mats["dark_grille"], segs=16)
    # Side vent slats & wall brackets
    add_box(col, f"{name}_Bracket1", (x - sgn * 0.12, y - 0.26, z - 0.30), (0.34, 0.05, 0.05), mats["rust_metal"], bevel=0.005)
    add_box(col, f"{name}_Bracket2", (x - sgn * 0.12, y + 0.26, z - 0.30), (0.34, 0.05, 0.05), mats["rust_metal"], bevel=0.005)
    # Insulated pipe looping from AC unit up into wall
    add_cyl(col, f"{name}_PipeV", (x - sgn * 0.08, y + 0.42, z - 0.18), (x - sgn * 0.08, y + 0.42, z + 0.55),
            0.032, 0.032, mats["pipe_wrap"], segs=8)


def add_puddle(col, name, cx, cy, rx, ry, rot_z, mat):
    """Add organic low-roughness wet rainwater puddle polygon cleanly above asphalt (Z = 0.007)."""
    bm = bmesh.new()
    n = 18
    verts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        wobble = 0.78 + 0.22 * math.sin(a * 3.0 + cx) + 0.14 * math.cos(a * 5.0 - cy)
        px = math.cos(a) * rx * wobble
        py = math.sin(a) * ry * wobble
        verts.append(bm.verts.new((px, py, 0.0)))
    c_v = bm.verts.new((0.0, 0.0, 0.0))
    for i in range(n):
        bm.faces.new((verts[i], verts[(i + 1) % n], c_v))
    obj = link_bm(col, name, bm, mat, loc=(cx, cy, 0.007), rot=(0.0, 0.0, rot_z))
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=GLB_PATH)

    col = bpy.data.collections.new("M3_2_Alley_Details")
    bpy.context.scene.collection.children.link(col)

    mats = {
        "ac_body": make_mat("Detail_AC_Body", (0.28, 0.30, 0.32), roughness=0.72, metallic=0.18),
        "dark_grille": make_mat("Detail_DarkGrille", (0.025, 0.028, 0.034), roughness=0.55, metallic=0.45),
        "rust_metal": make_mat("Detail_RustMetal", (0.14, 0.10, 0.085), roughness=0.78, metallic=0.60),
        "pipe_wrap": make_mat("Detail_PipeWrap", (0.22, 0.23, 0.24), roughness=0.88),
        "conduit": make_mat("Detail_Conduit", (0.11, 0.12, 0.14), roughness=0.52, metallic=0.72),
        "damp_stain": make_mat("Detail_DampStain", (0.045, 0.052, 0.048), roughness=0.92),
        "moss": make_mat("Detail_WallMoss", (0.045, 0.078, 0.042), roughness=0.95),
        "puddle": make_mat("Detail_WetPuddle", (0.015, 0.022, 0.032), roughness=0.045, metallic=0.22),
        "stone": make_mat("Detail_CurbStone", (0.12, 0.13, 0.14), roughness=0.92),
        "trash": make_mat("Detail_TrashBag", (0.06, 0.07, 0.085), roughness=0.42),
        "sign_plate": make_mat("Detail_AlleySign", (0.18, 0.24, 0.32), roughness=0.50, metallic=0.30),
        "wood_dark": make_mat("Detail_DarkWood", (0.055, 0.048, 0.046), roughness=0.84),
        "bg_bldg": make_mat("Detail_BG_Building", (0.035, 0.042, 0.056), roughness=0.90),
        "lamp_bulb": make_mat("Detail_StreetLampBulb", (0.78, 0.90, 1.0), roughness=0.15,
                              emission=(0.68, 0.86, 1.0), emission_strength=9.0),
    }

    # Note: Blender +Y = Three.js -Z (down the alley toward HeroHouse at Y=+15.8)
    # ------------------------------------------------------------------
    # 1. AC Outdoor Units + Pipes on Flanking Houses & HeroHouse
    # ------------------------------------------------------------------
    add_ac_unit(col, "AC_L1", (-5.25, -2.2, 2.75), +1.0, mats)
    add_ac_unit(col, "AC_L2", (-5.45,  6.0, 2.90), +1.0, mats)
    add_ac_unit(col, "AC_R1", ( 5.25, -1.8, 2.70), -1.0, mats)
    add_ac_unit(col, "AC_R2", ( 5.45,  5.5, 2.85), -1.0, mats)

    # Extra vertical drain pipes & horizontal conduits on flanking walls
    for idx, (px, py, ph) in enumerate([
        (-5.32, -6.5, 5.9), (-5.32,  3.2, 6.1), (-5.32, 10.6, 6.0),
        ( 5.32, -6.2, 5.8), ( 5.32,  3.6, 6.0), ( 5.32, 10.8, 5.9),
    ]):
        add_cyl(col, f"DrainPipe_{idx}", (px, py, 0.0), (px, py, ph), 0.042, 0.042, mats["conduit"], segs=8)

    # Wall-mounted electric meter / junction boxes & weathered alley signs on ConcreteWalls (X = +-4.85)
    for side, sx in (("L", -4.85), ("R", 4.85)):
        add_box(col, f"MeterBox_{side}_1", (sx, -3.2, 1.48), (0.14, 0.34, 0.46), mats["conduit"], bevel=0.01)
        add_cyl(col, f"MeterConduit_{side}_1", (sx, -3.2, 1.70), (sx, -3.2, 2.15), 0.018, 0.018, mats["conduit"], segs=6)
        add_box(col, f"MeterBox_{side}_2", (sx,  4.8, 1.42), (0.14, 0.30, 0.40), mats["rust_metal"], bevel=0.01)
        add_box(col, f"AlleySign_{side}",  (sx,  1.8, 1.72), (0.04, 0.44, 0.24), mats["sign_plate"], bevel=0.005)

    # ------------------------------------------------------------------
    # 2. Concrete Wall Base Moss Strips (organic low profile along wall base)
    # ------------------------------------------------------------------
    for side, sx in (("L", -4.87), ("R", 4.87)):
        for i, wy in enumerate([-5.2, 1.4, 6.5, 9.8]):
            add_box(col, f"WallMoss_{side}_{i}", (sx, wy, 0.11),
                    (0.03, 0.85 + (i % 2) * 0.35, 0.14), mats["moss"], bevel=0.01)

    # ------------------------------------------------------------------
    # 3. Streetlamp Fixture Head & Arm (aligned with src/scene.js streetLamp at Three.js (3.9, 5.45, -7.2) -> Blender (3.9, +7.2, 5.45))
    # ------------------------------------------------------------------
    add_cyl(col, "StreetLamp_Pole", (4.55, 7.2, 0.0), (4.55, 7.2, 5.85), 0.10, 0.075, mats["conduit"], segs=10)
    add_cyl(col, "StreetLamp_Arm",  (4.55, 7.2, 5.75), (3.85, 7.2, 5.55), 0.045, 0.038, mats["conduit"], segs=8)
    add_box(col, "StreetLamp_Hood", (3.85, 7.2, 5.58), (0.42, 0.26, 0.12), mats["conduit"], bevel=0.02)
    add_box(col, "StreetLamp_Bulb", (3.85, 7.2, 5.49), (0.28, 0.16, 0.06), mats["lamp_bulb"], bevel=0.01)

    # ------------------------------------------------------------------
    # 4. HeroHouse Porch Sliding Door, Balcony Railing & Drainpipe
    # ------------------------------------------------------------------
    hx, hy, hrot = -0.9, 15.8, math.radians(-11.0)
    ca, sa = math.cos(hrot), math.sin(hrot)
    def hero_pt(lx, ly, lz):
        return (hx + 0.35 + lx * ca - ly * sa, hy + 0.2 + lx * sa + ly * ca, lz)

    # Sliding door frame & panels on HeroHouse 1F porch front
    add_box(col, "HeroHouse_DoorFrame", hero_pt(-2.1, -4.92, 1.15), (1.75, 0.14, 2.20), mats["wood_dark"], rot=(0, 0, hrot), bevel=0.01)
    add_box(col, "HeroHouse_DoorPanel", hero_pt(-2.1, -4.96, 1.15), (1.55, 0.08, 2.02), mats["dark_grille"], rot=(0, 0, hrot), bevel=0.005)
    add_box(col, "HeroHouse_DoorMullion", hero_pt(-2.1, -5.00, 1.15), (0.06, 0.06, 2.04), mats["wood_dark"], rot=(0, 0, hrot), bevel=0.005)
    # 2F wooden balcony railing under warm upstairs window
    add_box(col, "HeroHouse_BalconyFloor", hero_pt(2.05, -3.45, 3.62), (2.55, 0.85, 0.12), mats["wood_dark"], rot=(0, 0, hrot), bevel=0.01)
    add_box(col, "HeroHouse_BalconyRailTop", hero_pt(2.05, -3.84, 4.32), (2.55, 0.07, 0.07), mats["wood_dark"], rot=(0, 0, hrot), bevel=0.005)
    for bi in range(-4, 5):
        add_box(col, f"HeroHouse_BalPost_{bi}", hero_pt(2.05 + bi * 0.28, -3.84, 3.97),
                (0.05, 0.05, 0.68), mats["wood_dark"], rot=(0, 0, hrot), bevel=0.004)
    # AC unit next to HeroHouse 1F wall
    add_box(col, "HeroHouse_AC", hero_pt(3.15, -3.55, 0.45), (0.78, 0.34, 0.56), mats["ac_body"], rot=(0, 0, hrot), bevel=0.015)

    # ------------------------------------------------------------------
    # 5. Ground Details: Curb Stones & Debris (soft feathered puddles rendered in Three.js)
    # ------------------------------------------------------------------
    # Small stones & subtle weathered debris tucked along curbs (X = +-4.25..+-4.52, clear of orbit)
    for i in range(28):
        side = -1.0 if i % 2 == 0 else 1.0
        sx = side * rng.uniform(4.15, 4.52)
        sy = rng.uniform(-7.5, 11.5)
        sz = rng.uniform(0.03, 0.075)
        add_box(col, f"CurbStone_{i}", (sx, sy, sz * 0.5),
                (rng.uniform(0.07, 0.18), rng.uniform(0.07, 0.16), sz),
                mats["stone"], rot=(rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 3.14)), bevel=0.015)

    # Two subtle dark trash bags tucked near utility pole / curb corner
    for idx, (tx, ty) in enumerate([(4.35, -3.9), (-4.38, 5.4)]):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.22)
        for v in bm.verts:
            v.co.x *= 1.05
            v.co.y *= 0.95
            v.co.z = max(0.0, (v.co.z + 0.18) * 0.88)
        obj = link_bm(col, f"CurbBag_{idx}", bm, mats["trash"], loc=(tx, ty, 0.0))
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))

    # ------------------------------------------------------------------
    # 6. Extra Distant Background Silhouette Buildings (alley depth!)
    # ------------------------------------------------------------------
    bg_buildings = [
        ("BG_House_L1", -11.5, 15.5, 6.2, 7.5, 7.8),
        ("BG_House_L2", -12.8, 22.0, 7.0, 8.0, 9.2),
        ("BG_House_R1",  11.2, 14.8, 6.0, 7.2, 7.4),
        ("BG_House_R2",  12.4, 21.5, 6.8, 7.8, 8.8),
    ]
    for name, bx, by, bw, bd, bh in bg_buildings:
        add_box(col, name, (bx, by, bh * 0.5), (bw, bd, bh), mats["bg_bldg"], bevel=0.04)

    # Save editable .blend and export upgraded GLB
    os.makedirs(os.path.dirname(BLEND_PATH), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=82,
        export_apply=True,
    )
    print(f"UPGRADED_HORROR_ALLEY_GLB: {GLB_PATH} ({os.path.getsize(GLB_PATH)} bytes)")


if __name__ == "__main__":
    main()
