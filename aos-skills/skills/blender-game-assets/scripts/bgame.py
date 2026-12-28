"""Headless Blender helpers for game assets (Unity-bound). Blender 4.2 or newer.

Run:  blender -b --factory-startup --python bgame.py -- <command> [options]
      (blender -b --python bgame.py -- -h lists the commands)

Commands
  info IN                          Objects, triangles, size in metres, bones, sockets of a GLB/FBX/OBJ/.blend.
  clean IN OUT                     Import, apply transforms, scale to a real size, feet or base on the floor,
                                   facing -Y in Blender (Unity +Z), decimate to a triangle budget, export.
  sockets IN OUT --add NAME:BONE[:x,y,z]   Empties parented to bones (hand and grip sockets), export.
  grip IN OUT --point x,y,z --axis x,y,z   A prop's Grip socket: on the handle axis where the hand closes.
  arms OUT                         First-person arms from a skin-modifier quad cage with subdivision: an
                                   arms-only rig with three bones per finger, a hand socket, and one grip
                                   pose per handle radius class as actions. Exports FBX and GLB.
  pose-grip IN OUT --radius R      Add one more grip action to an arms rig for a handle of radius R metres.

Every command that writes a model writes OUT (.glb, .fbx or .blend by extension) and prints one JSON line
starting with RESULT: so a session can read what was made.
"""
import argparse
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector, Matrix

# ---------------------------------------------------------------- basics

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load(path):
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
        # Newer importers keep a bone display shape in a glTF_not_exported collection: drop it, or the
        # next export carries it as a stray 2 m mesh.
        for c in [c for c in bpy.data.collections if c.name.startswith("glTF_not_exported")]:
            for o in list(c.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(c)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=True)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return list(bpy.data.objects)
    else:
        raise SystemExit(f"cannot import {ext}")
    return [o for o in bpy.data.objects if o not in before]


def save(path, anim=True):
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    if ext == ".glb":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_animations=anim,
                                  export_yup=True, export_apply=True)
    elif ext == ".fbx":
        # Unity: with -Z forward, Y up and FBX_SCALE_ALL, a model that faces Blender -Y (the Front view
        # looks at its face) arrives facing Unity +Z at scale 1, as the glTF exporter does too.
        bpy.ops.export_scene.fbx(filepath=path, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z",
                                 axis_up="Y", add_leaf_bones=False, bake_anim=anim,
                                 bake_anim_use_all_actions=anim, bake_anim_use_nla_strips=False,
                                 use_armature_deform_only=True, object_types={"ARMATURE", "MESH", "EMPTY"})
    elif ext == ".blend":
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path))
    else:
        raise SystemExit(f"cannot export {ext}")


def meshes():
    # The glTF importer keeps its bone display shape in a glTF_not_exported collection: not part of the model.
    return [o for o in bpy.data.objects if o.type == "MESH"
            and not any(c.name.startswith("glTF_not_exported") for c in o.users_collection)]


def tris(objs=None):
    n = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs or meshes():
        m = o.evaluated_get(dg).to_mesh()
        n += sum(len(p.vertices) - 2 for p in m.polygons)
        o.evaluated_get(dg).to_mesh_clear()
    return n


def bounds(objs=None):
    pts = [o.matrix_world @ Vector(c) for o in (objs or meshes()) for c in o.bound_box]
    if not pts:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def report(**kw):
    print("RESULT: " + json.dumps(kw, default=str))


def summary():
    lo, hi = bounds()
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    return {"meshes": len(meshes()), "triangles": tris(),
            "size_m": [round(v, 4) for v in (hi - lo)], "min": [round(v, 4) for v in lo],
            "bones": sum(len(a.data.bones) for a in arms),
            "sockets": sorted(o.name for o in bpy.data.objects if o.type == "EMPTY" and
                              (o.name.startswith("Socket_") or o.name.startswith("Grip"))),
            "actions": sorted(a.name for a in bpy.data.actions)}


def select_only(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]

# ---------------------------------------------------------------- clean

def cmd_clean(a):
    reset()
    load(a.inp)
    objs = meshes()
    roots = [o for o in bpy.data.objects if o.parent is None]
    # Turn the whole import so its front faces Blender -Y (Unity +Z); --facing says where it faces now.
    turn = {"-y": 0, "+y": 180, "+x": -90, "-x": 90}[a.facing]
    for r in roots:
        r.rotation_mode = "XYZ"
        r.matrix_world = Matrix.Rotation(math.radians(turn), 4, "Z") @ r.matrix_world
    bpy.context.view_layer.update()
    lo, hi = bounds(objs)
    size = hi - lo
    ref = {"height": size.z, "longest": max(size), "horizontal": max(size.x, size.y)}[a.axis]
    k = (a.size / ref) if a.size and ref > 0 else 1.0
    for r in roots:
        r.matrix_world = Matrix.Scale(k, 4) @ r.matrix_world
    bpy.context.view_layer.update()
    lo, hi = bounds(objs)
    shift = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))   # base centred on the origin
    for r in roots:
        r.matrix_world = Matrix.Translation(shift) @ r.matrix_world
    select_only([o for o in bpy.data.objects if o.type in ("MESH", "ARMATURE", "EMPTY")])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    before = tris(objs)
    if a.merge:
        for o in objs:
            bm = bmesh.new(); bm.from_mesh(o.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=a.merge)
            bm.to_mesh(o.data); bm.free()
    if a.remesh:
        # Voxel remesh welds a torn generated mesh into one shell, but drops UVs and textures: use it only
        # on untextured shapes, or bake the texture back afterwards.
        for o in objs:
            m = o.modifiers.new("Remesh", "REMESH"); m.mode = "VOXEL"; m.voxel_size = a.remesh
            select_only([o]); bpy.ops.object.modifier_apply(modifier=m.name)
    if a.tris and tris(objs) > a.tris:
        total = tris(objs)
        for o in objs:
            m = o.modifiers.new("Decimate", "DECIMATE"); m.decimate_type = "COLLAPSE"
            m.ratio = max(0.01, a.tris / total); m.use_collapse_triangulate = True
            select_only([o]); bpy.ops.object.modifier_apply(modifier=m.name)
    for o in objs:
        for p in o.data.polygons:
            p.use_smooth = True
    save(a.out)
    report(command="clean", out=a.out, triangles_before=before, scale=round(k, 5), **summary())

# ---------------------------------------------------------------- sockets

def _vec(s):
    return Vector(tuple(float(x) for x in s.split(",")))


def add_socket(name, arm, bone, offset=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"; e.empty_display_size = 0.05
    bpy.context.scene.collection.objects.link(e)
    if arm is not None and bone:
        e.parent = arm; e.parent_type = "BONE"; e.parent_bone = bone
        # A bone parent puts the child at the bone's tail; offset is in the bone's own axes from there.
        e.matrix_parent_inverse = Matrix.Identity(4)
    e.location = Vector(offset)
    return e


def cmd_sockets(a):
    reset()
    load(a.inp)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    made = []
    for spec in a.add:
        parts = spec.split(":")             # a bone name may hold a colon (mixamorig:RightHand)
        has_off = len(parts) > 2 and parts[-1].count(",") == 2
        name, bone = parts[0], ":".join(parts[1:-1] if has_off else parts[1:])
        off = _vec(parts[-1]) if has_off else Vector((0, 0, 0))
        if arm is None or bone not in arm.data.bones:
            raise SystemExit(f"no bone {bone!r}; bones: {[b.name for b in arm.data.bones] if arm else 'no armature'}")
        made.append(add_socket(name, arm, bone, off).name)
    save(a.out)
    report(command="sockets", out=a.out, added=made, **summary())


def cmd_grip(a):
    reset()
    load(a.inp)
    p, axis = _vec(a.point), _vec(a.axis).normalized()
    fwd = _vec(a.forward).normalized() if a.forward else Vector((0, 1, 0))
    fwd = (fwd - axis * fwd.dot(axis)).normalized()
    side = (-axis).cross(fwd)
    e = add_socket(a.name, None, "")
    # Same axes as Socket_Hand_R: in Unity +Z along the handle toward the working end and +Y the item's top;
    # in Blender that is local -Y along the handle and local +Z the top.
    e.matrix_world = Matrix((side, -axis, fwd)).transposed().to_4x4()
    e.matrix_world.translation = p
    e["handle_radius_m"] = a.radius
    save(a.out)
    report(command="grip", out=a.out, grip=a.name, handle_radius_m=a.radius, grip_class=grip_class(a.radius),
           **summary())

# ---------------------------------------------------------------- first-person arms

# Hand proportions as fractions of hand length (wrist crease to middle fingertip), from anthropometric
# averages: finger segment lengths proximal, middle, distal; knuckle offsets across the palm.
FINGERS = {  # name: (knuckle x across palm, knuckle y from wrist, segment lengths, radius)
    "Index":  (0.33, 0.52, (0.24, 0.14, 0.10), 0.045),
    "Middle": (0.11, 0.54, (0.26, 0.16, 0.11), 0.047),
    "Ring":   (-0.11, 0.52, (0.24, 0.15, 0.10), 0.043),
    "Pinky":  (-0.30, 0.47, (0.18, 0.11, 0.09), 0.037),
}
THUMB = ((0.30, 0.10), (0.20, 0.16, 0.13), 0.055)   # base, segments (metacarpal, proximal, distal), radius
MIXAMO = {"Index": "Index", "Middle": "Middle", "Ring": "Ring", "Pinky": "Pinky", "Thumb": "Thumb"}

# Grip classes by handle radius in metres. A tool's own pose is computed from its radius (grip_curl);
# the class names the canonical actions the rig ships with.
GRIP_CLASSES = [("Pinch", 0.006), ("Precision", 0.010), ("Tool", 0.016), ("Wide", 0.025), ("Palm", 0.045)]


def grip_class(r):
    for name, top in GRIP_CLASSES:
        if r <= top * 1.25:
            return name
    return "Palm"


def grip_curl(radius, seg_lengths, finger_r):
    """Bend per finger joint, in radians, for a power grip around a cylinder of this radius: each segment
    wraps an arc of the cylinder grown by the finger's own half-thickness, capped at a natural limit."""
    wrap = radius + finger_r
    out = []
    for i, L in enumerate(seg_lengths):
        cap = math.radians((90, 100, 80)[i])
        out.append(min(cap, L / wrap * 0.9))
    return out


def _skin_hand_graph(side, H, upper, fore, root_z):
    """Vertices (position, radius) and edges of a skin-modifier skeleton for one arm, in metres, built
    with the camera at the origin looking down +Y, Z up (build_arms turns it to look down -Y, which is
    Unity's +Z). side +1 right arm, -1 left."""
    s = side
    sh = Vector((0.20 * s, -0.10, root_z))            # shoulder, behind and beside the camera
    el = sh + Vector((0.05 * s, upper * 0.80, -upper * 0.55))
    wr = el + Vector((-0.04 * s, fore * 0.95, fore * 0.20))
    V, E = [], []

    def add(p, r):
        V.append((p.copy(), r)); return len(V) - 1

    i_sh = add(sh, 0.055); i_el = add(el, 0.042); i_wr = add(wr, 0.030)
    E += [(i_sh, i_el), (i_el, i_wr)]
    # palm plane: hand points along +Y, palm faces inward (toward -X for the right hand)
    palm_c = add(wr + Vector((0, H * 0.28, 0)), H * 0.09)
    E.append((i_wr, palm_c))
    tips = {}
    for name, (kx, ky, segs, fr) in FINGERS.items():
        base = wr + Vector((0, H * ky, kx * H * 0.55 * 1.0))
        prev = palm_c
        j = add(base, fr * H)
        E.append((prev, j)); prev = j
        p = base.copy()
        for L in segs:
            p = p + Vector((0, L * H, 0))
            j = add(p, fr * H * (0.92 if L != segs[-1] else 0.80))
            E.append((prev, j)); prev = j
        tips[name] = prev
    (tx, ty), tsegs, tr = THUMB
    tb = wr + Vector((-0.03 * s * H, H * ty, tx * H * 0.55))
    j = add(tb, tr * H); E.append((i_wr, j)); prev = j
    p = tb.copy()
    d = Vector((-0.45 * s, 0.75, 0.45)).normalized()
    for L in tsegs:
        p = p + d * (L * H)
        j = add(p, tr * H * 0.8); E.append((prev, j)); prev = j
    return V, E, {"shoulder": sh, "elbow": el, "wrist": wr}


def _bones_for_arm(eb, side, H, joints, parent):
    s = "Right" if side > 0 else "Left"
    sh, el, wr = joints["shoulder"], joints["elbow"], joints["wrist"]

    def bone(name, head, tail, par, roll_up=Vector((0, 0, 1))):
        b = eb.new(name); b.head = head; b.tail = tail; b.parent = par
        b.align_roll(roll_up)
        return b

    ua = bone(f"{s}Arm", sh, el, parent)
    fa = bone(f"{s}ForeArm", el, wr, ua); fa.use_connect = True
    hand = bone(f"{s}Hand", wr, wr + Vector((0, H * 0.45, 0)), fa); hand.use_connect = True
    for name, (kx, ky, segs, fr) in FINGERS.items():
        base = wr + Vector((0, H * ky, kx * H * 0.55))
        prev, p = hand, base.copy()
        for i, L in enumerate(segs):
            q = p + Vector((0, L * H, 0))
            b = bone(f"{s}Hand{MIXAMO[name]}{i + 1}", p, q, prev)
            b.use_connect = i > 0
            prev, p = b, q
    (tx, ty), tsegs, tr = THUMB
    p = wr + Vector((-0.03 * side * H, H * ty, tx * H * 0.55))
    d = Vector((-0.45 * side, 0.75, 0.45)).normalized()
    prev = hand
    for i, L in enumerate(tsegs):
        q = p + d * (L * H)
        b = bone(f"{s}HandThumb{i + 1}", p, q, prev); b.use_connect = i > 0
        prev, p = b, q
    return hand


def _seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return (p - (a + ab * t)).length


def weight_by_nearest_bone(ob, rig, keep=2, power=4):
    """Skin weights from the distance to each deform bone's segment: the nearest two bones share each
    vertex, weighted by 1/d^power. Deterministic, and it never fails the way bone heat does on small or
    self-touching meshes (a skin-modifier cage touches itself at every branch)."""
    bones = [(b.name, rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local)
             for b in rig.data.bones if b.use_deform and b.parent is not None]
    groups = {n: ob.vertex_groups.new(name=n) for n, _, _ in bones}
    mw = ob.matrix_world
    for v in ob.data.vertices:
        p = mw @ v.co
        near = sorted(((max(_seg_dist(p, h, t), 1e-5), n) for n, h, t in bones))[:keep]
        w = [1.0 / d ** power for d, _ in near]
        tot = sum(w)
        for (d, n), x in zip(near, w):
            groups[n].add([v.index], x / tot, "REPLACE")
    ob.parent = rig
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = rig
    return sum(1 for v in ob.data.vertices if not v.groups)


def build_arms(H=0.19, upper=0.30, fore=0.27, root_z=-0.12, subdiv=2):
    reset()
    sc = bpy.context.scene
    allV, allE, joints, roots = [], [], {}, []
    for side in (1, -1):
        V, E, j = _skin_hand_graph(side, H, upper, fore, root_z)
        off = len(allV)
        roots.append(off)                       # the shoulder: each separate arm needs its own skin root
        allV += V; allE += [(a + off, b + off) for a, b in E]
        joints[side] = j
    me = bpy.data.meshes.new("FP_Arms")
    me.from_pydata([p for p, _ in allV], allE, [])
    ob = bpy.data.objects.new("FP_Arms", me)
    sc.collection.objects.link(ob)
    skin = ob.modifiers.new("Skin", "SKIN")
    skin.use_smooth_shade = True
    for i, (_, r) in enumerate(allV):
        ob.data.skin_vertices[0].data[i].radius = (r, r * 0.85)
    for i in roots:
        ob.data.skin_vertices[0].data[i].use_root = True
    sub = ob.modifiers.new("Subdivision", "SUBSURF"); sub.levels = subdiv; sub.render_levels = subdiv
    select_only([ob])
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    # Armature: root at the camera (parent the whole rig to the camera in Unity), Mixamo-style names.
    ad = bpy.data.armatures.new("FP_Arms_Rig")
    rig = bpy.data.objects.new("FP_Arms_Rig", ad)
    sc.collection.objects.link(rig)
    select_only([rig])
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ad.edit_bones
    root = eb.new("ArmsRoot"); root.head = (0, 0, 0); root.tail = (0, 0.05, 0)
    for side in (1, -1):
        _bones_for_arm(eb, side, H, joints[side], root)
    bpy.ops.object.mode_set(mode="OBJECT")
    unweighted = weight_by_nearest_bone(ob, rig)
    # Turn the built rig half a turn so the arms reach toward Blender -Y, Unity's +Z, with the right arm on
    # Unity's +X; applying it bakes the turn into the bones, so the root stays at identity.
    rig.rotation_euler = (0, 0, math.pi)
    select_only([rig, ob])          # not the sockets: applying a turn to an empty loses it
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    # Hand sockets at the grip centre: in front of the palm, between the fingers' first joints.
    for side, s in ((1, "R"), (-1, "L")):
        e = add_socket(f"Socket_Hand_{s}", rig, ("RightHand" if side > 0 else "LeftHand"))
        # Bone axes, from the hand bone's tail: on past the knuckles to the middle of the first finger
        # segments, and in front of the palm by a tool handle's radius plus a finger's thickness.
        e.location = Vector((-0.035 * side, H * 0.15, 0))
        # Socket axes, VGAC's convention as Unity sees it: +Z along the handle out of the thumb side, +Y the
        # way the open hand points. In Blender that is local -Y along the handle (bone +Z, up) and local +Z
        # along the hand (bone +Y); the FBX and glTF export turn Blender -Y into Unity +Z.
        e.rotation_mode = "QUATERNION"
        e.rotation_quaternion = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0))).to_quaternion()
    return ob, rig, unweighted


def key_grip(rig, name, radius, hands=("Right", "Left")):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create(); rig.animation_data.action = act
    select_only([rig]); bpy.ops.object.mode_set(mode="POSE")
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"; pb.rotation_euler = (0, 0, 0)
    for s in hands:
        sgn = 1 if s == "Right" else -1            # the right palm faces -X, the left +X
        for fname, (kx, ky, segs, fr) in FINGERS.items():
            curls = grip_curl(radius, [L * 0.19 for L in segs], fr * 0.19)
            for i, c in enumerate(curls):
                pb = rig.pose.bones.get(f"{s}Hand{MIXAMO[fname]}{i + 1}")
                if pb:   # bone +Y along the finger, +Z up: a turn about Z closes it toward the palm
                    pb.rotation_euler = (0, 0, c * sgn)
        tc = grip_curl(radius, [L * 0.19 for L in THUMB[1]], THUMB[2] * 0.19)
        for i, c in enumerate(tc):
            pb = rig.pose.bones.get(f"{s}HandThumb{i + 1}")
            if pb:
                pb.rotation_euler = (c * 0.3, 0, c * 0.6 * sgn)
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_euler", frame=1)
    bpy.ops.object.mode_set(mode="OBJECT")
    act["handle_radius_m"] = radius
    return act


def cmd_arms(a):
    ob, rig, unweighted = build_arms(H=a.hand_length, upper=a.upper, fore=a.fore, subdiv=a.subdiv)
    key_grip(rig, "Grip_Open", 0.5)                       # near-flat hand
    for name, r in GRIP_CLASSES:
        key_grip(rig, f"Grip_{name}", r)
    rig.animation_data.action = bpy.data.actions["Grip_Open"]
    if a.tris and tris([ob]) > a.tris:
        m = ob.modifiers.new("Decimate", "DECIMATE"); m.ratio = a.tris / tris([ob])
        select_only([ob])
        bpy.ops.object.modifier_move_to_index(modifier=m.name, index=0)   # before the Armature modifier
        bpy.ops.object.modifier_apply(modifier=m.name)
    base = os.path.splitext(a.out)[0]
    outs = []
    for ext in (".fbx", ".glb", ".blend"):
        save(base + ext); outs.append(base + ext)
    report(command="arms", out=outs, unweighted_vertices=unweighted,
           grip_classes={n: r for n, r in GRIP_CLASSES}, **summary())


def cmd_pose_grip(a):
    reset()
    load(a.inp)
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if rig is None:
        raise SystemExit("no armature")
    act = key_grip(rig, a.name or f"Grip_{int(round(a.radius * 1000))}mm", a.radius)
    save(a.out)
    report(command="pose-grip", out=a.out, action=act.name, grip_class=grip_class(a.radius), **summary())


def cmd_info(a):
    reset()
    load(a.inp)
    report(command="info", inp=a.inp, **summary())

# ---------------------------------------------------------------- CLI

def main(argv):
    p = argparse.ArgumentParser(prog="bgame.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info"); s.add_argument("inp"); s.set_defaults(fn=cmd_info)
    s = sub.add_parser("clean"); s.add_argument("inp"); s.add_argument("out")
    s.add_argument("--size", type=float, default=0, help="real size in metres (0 keeps the size)")
    s.add_argument("--axis", choices=["height", "longest", "horizontal"], default="height")
    s.add_argument("--facing", choices=["-y", "+y", "+x", "-x"], default="-y",
                   help="where the model's front points now, in Blender axes (-y: already right)")
    s.add_argument("--tris", type=int, default=0, help="triangle budget")
    s.add_argument("--merge", type=float, default=0.0001, help="weld vertices closer than this (m)")
    s.add_argument("--remesh", type=float, default=0, help="voxel size (m); drops UVs")
    s.set_defaults(fn=cmd_clean)
    s = sub.add_parser("sockets"); s.add_argument("inp"); s.add_argument("out")
    s.add_argument("--add", nargs="+", required=True, help="NAME:BONE[:x,y,z]")
    s.set_defaults(fn=cmd_sockets)
    s = sub.add_parser("grip"); s.add_argument("inp"); s.add_argument("out")
    s.add_argument("--point", required=True, help="x,y,z on the handle axis where the hand's centre goes")
    s.add_argument("--axis", required=True, help="handle direction x,y,z (toward the working end)")
    s.add_argument("--forward", default="", help="the item's top x,y,z, across the handle (default +Y)")
    s.add_argument("--radius", type=float, required=True, help="handle radius in metres")
    s.add_argument("--name", default="Grip")
    s.set_defaults(fn=cmd_grip)
    s = sub.add_parser("arms"); s.add_argument("out")
    s.add_argument("--hand-length", type=float, default=0.19, help="wrist crease to middle fingertip (m)")
    s.add_argument("--upper", type=float, default=0.30); s.add_argument("--fore", type=float, default=0.27)
    s.add_argument("--subdiv", type=int, default=2); s.add_argument("--tris", type=int, default=12000)
    s.set_defaults(fn=cmd_arms)
    s = sub.add_parser("pose-grip"); s.add_argument("inp"); s.add_argument("out")
    s.add_argument("--radius", type=float, required=True); s.add_argument("--name", default="")
    s.set_defaults(fn=cmd_pose_grip)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
