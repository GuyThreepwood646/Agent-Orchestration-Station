"""Blender side of AOS's 3D asset review. Runs inside headless Blender (3.x or 4.x), started by aos/geom.py:

    blender -b --factory-startup --python-exit-code 1 -P aos/blender_review.py -- convert <in> <out.glb>
    blender -b --factory-startup --python-exit-code 1 -P aos/blender_review.py -- render <in> <out folder>
        [--type character|hands|item|prop|building|vehicle|plant] [--size 1024] [--crop-size 1024] [--texture 1|0]

    blender -b --factory-startup --python-exit-code 1 -P aos/blender_review.py -- peers <list.json> <out folder>

peers:   one textured front three-quarter picture (0.png, 1.png, ...) of each file in the JSON list, all in the
         same light from the same angle, each framed to fill its picture; heights.json names their heights in metres
         (aos/consistency.py).
convert: imports a mesh file (.fbx, .blend, .obj, .glb/.gltf, .dae, .ply, .stl) and exports it as GLB with its
         skeleton and named empties (sockets), for the geometry gate.
render:  the standard review set, written into the out folder with manifest.json naming every file:
         - six neutral views on mid grey: front, back, left, right, front three-quarter, back three-quarter
           (orthographic, flat studio light, the asset framed whole, Workbench so no GPU or textures are needed)
         - the same six views with the textures on (Workbench TEXTURE), under texture_views in the manifest, unless
           --texture 0. The untextured views are kept: texture can hide bad geometry, and shape can hide bad texture,
           so the critic sees both sets.
         - crops at full size (--crop-size, never shrunk): each hand and the face, framed on the hand and head bones
           when there is a skeleton, else on the hand or head end of the bounding box
         - a solid black silhouette on white, front view
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

GREY = (0.5, 0.5, 0.5)
VIEWS = {                     # name: (azimuth degrees from the front, elevation degrees)
    "front": (0, 0), "back": (180, 0), "left": (-90, 0), "right": (90, 0),
    "front_three_quarter": (35, 15), "back_three_quarter": (215, 15),
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 3:
        raise SystemExit("usage: convert <in> <out.glb> | render <in> <out folder> [--type T] [--size N]")
    opts = {"type": "character", "size": 1024, "crop-size": 1024, "texture": "1"}
    rest = argv[3:]
    for i in range(0, len(rest) - 1, 2):
        opts[rest[i].lstrip("-")] = rest[i + 1]
    return argv[0], argv[1], argv[2], opts


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    clear()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=path)
        else:
            bpy.ops.import_scene.obj(filepath=path)
    elif ext == ".dae":
        bpy.ops.wm.collada_import(filepath=path)
    elif ext == ".ply":
        (bpy.ops.wm.ply_import if hasattr(bpy.ops.wm, "ply_import") else bpy.ops.import_mesh.ply)(filepath=path)
    elif ext == ".stl":
        (bpy.ops.wm.stl_import if hasattr(bpy.ops.wm, "stl_import") else bpy.ops.import_mesh.stl)(filepath=path)
    else:
        raise SystemExit(f"cannot import {ext}")


def convert(src, out):
    import_any(src)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=False, export_apply=True,
                              export_skins=True, export_yup=True)
    print(f"converted: {out}")


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]


def bounds(objs):
    lo = Vector((1e30, 1e30, 1e30))
    hi = Vector((-1e30, -1e30, -1e30))
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        ev = o.evaluated_get(deps)
        for c in ev.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def bone_points():
    """name -> world position of every bone head (for crops)."""
    out = {}
    for o in bpy.context.scene.objects:
        if o.type == "ARMATURE":
            for b in o.pose.bones:
                out[b.name] = o.matrix_world @ b.head
                out[b.name + ".tail"] = o.matrix_world @ b.tail
    for o in bpy.context.scene.objects:
        if o.type == "EMPTY":
            out[o.name] = o.matrix_world.translation.copy()
    return out


def setup(size, silhouette=False, color="MATERIAL"):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    sh = scene.display.shading
    sh.light = "FLAT" if silhouette else "STUDIO"
    sh.color_type = "SINGLE" if silhouette else color
    sh.single_color = (0, 0, 0) if silhouette else (0.8, 0.8, 0.8)
    sh.show_shadows = False
    sh.show_cavity = not silhouette
    sh.background_type = "VIEWPORT"
    sh.background_color = (1, 1, 1) if silhouette else GREY
    if scene.world is None:
        scene.world = bpy.data.worlds.new("review")
    scene.world.color = (1, 1, 1) if silhouette else GREY
    scene.view_settings.view_transform = "Standard"


def camera():
    cam = bpy.data.objects.get("AOS_review_cam")
    if cam is None:
        cam = bpy.data.objects.new("AOS_review_cam", bpy.data.cameras.new("AOS_review_cam"))
        bpy.context.scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    bpy.context.scene.camera = cam
    return cam


def aim(cam, centre, azimuth, elevation, extent):
    """Point the camera at centre from the given direction (Blender: front is -Y, up is Z), framing extent."""
    az, el = math.radians(azimuth), math.radians(elevation)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = centre + d * (extent * 4 + 1)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = extent * 1.15
    cam.data.clip_start = 0.001
    cam.data.clip_end = extent * 10 + 10


def shoot(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def find(points, *words, side=None):
    for name, p in points.items():
        n = name.lower()
        if name.endswith(".tail") or not all(w in n for w in words):
            continue
        if side == "L" and not ("left" in n or n.endswith((".l", "_l")) or ".l." in n or "_l_" in n):
            continue
        if side == "R" and not ("right" in n or n.endswith((".r", "_r")) or ".r." in n or "_r_" in n):
            continue
        return p
    return None


def render(src, folder, opts):
    import_any(src)
    objs = meshes()
    if not objs:
        raise SystemExit("no mesh to render")
    size, crop = int(opts["size"]), int(opts["crop-size"])
    kind = opts["type"]
    lo, hi = bounds(objs)
    centre, dims = (lo + hi) / 2, hi - lo
    extent = max(dims) or 1.0
    os.makedirs(folder, exist_ok=True)
    man = {"source": src, "type": kind, "views": {}, "crops": {}, "notes": [],
           "height_m": round(dims.z, 4)}
    cam = camera()
    setup(size)
    for name, (az, el) in VIEWS.items():
        aim(cam, centre, az, el, extent)
        man["views"][name] = shoot(os.path.join(folder, f"{name}.png"))
    if opts.get("texture", "1") != "0":
        setup(size, color="TEXTURE")
        man["texture_views"] = {}
        for name, (az, el) in VIEWS.items():
            aim(cam, centre, az, el, extent)
            man["texture_views"][name] = shoot(os.path.join(folder, f"texture-{name}.png"))
        setup(size)                                          # the crops and silhouette stay untextured
    # Crops at full size, framed on the bones (or the ends of the bounding box).
    pts = bone_points()
    targets = {}
    hand_l, hand_r = find(pts, "hand", side="L"), find(pts, "hand", side="R")
    head = find(pts, "head")
    if kind in ("character", "hands"):
        if hand_l is not None:
            targets["hand_left"] = (hand_l, extent * (0.12 if kind == "character" else 0.45))
        if hand_r is not None:
            targets["hand_right"] = (hand_r, extent * (0.12 if kind == "character" else 0.45))
        if hand_l is None and hand_r is None:
            man["notes"].append("no hand bones: the hand crop frames the hand end of the bounding box")
            end = Vector((centre.x, centre.y, hi.z - dims.z * 0.15)) if kind == "hands" else \
                Vector((hi.x - dims.x * 0.08, centre.y, centre.z))
            targets["hands"] = (end, extent * (0.5 if kind == "hands" else 0.15))
    if kind == "character":
        if head is not None:
            targets["face"] = (head + Vector((0, 0, dims.z * 0.06)), dims.z * 0.2)
        else:
            man["notes"].append("no head bone: the face crop frames the top of the bounding box")
            targets["face"] = (Vector((centre.x, centre.y, hi.z - dims.z * 0.1)), dims.z * 0.22)
    if kind == "item":
        targets["detail"] = (centre, extent * 0.5)
    for name, (point, span) in targets.items():
        bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = crop
        for label, (az, el) in (("front", (0, 0)), ("three_quarter", (35, 15))):
            aim(cam, point, az, el, span)
            man["crops"].setdefault(name, []).append(shoot(os.path.join(folder, f"crop-{name}-{label}.png")))
    bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = size
    setup(size, silhouette=True)
    aim(cam, centre, 0, 0, extent)
    man["silhouette"] = shoot(os.path.join(folder, "silhouette.png"))
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=2)
    print(f"rendered: {folder}")


def peers(listing, folder, opts):
    with open(listing, encoding="utf-8") as f:
        sources = json.load(f)
    os.makedirs(folder, exist_ok=True)
    heights = []
    for i, src in enumerate(sources):
        import_any(src)                                      # a fresh scene each time
        objs = meshes()
        if not objs:
            raise SystemExit(f"no mesh to render in {src}")
        lo, hi = bounds(objs)
        setup(512, color="TEXTURE")
        aim(camera(), (lo + hi) / 2, *VIEWS["front_three_quarter"], (hi - lo).length * 0.9 or 1.0)    # the diagonal: no angle cuts it off
        shoot(os.path.join(folder, f"{i}.png"))
        heights.append(round((hi - lo).z, 3))
    with open(os.path.join(folder, "heights.json"), "w", encoding="utf-8") as f:
        json.dump(heights, f)


def main():
    mode, src, out, opts = args()
    if mode == "peers":
        peers(src, out, opts)
    elif mode == "convert":
        convert(src, out)
    elif mode == "render":
        render(src, out, opts)
    else:
        raise SystemExit(f"unknown mode {mode}")


if __name__ == "__main__":
    main()
