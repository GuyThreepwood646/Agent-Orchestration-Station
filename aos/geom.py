"""The geometry gate: deterministic checks on a 3D asset before any vision model looks at it.

Vision models miss gross anatomy faults (they say "five fingers" on six, and accept a hand built from tubes and
eggs as "a stylised hand"), so the checks that decide those faults are measured here, from the mesh itself:

    python -X utf8 <AOS>/aos/look.py geom <file.glb|gltf|obj|fbx|blend> --type character|hands|item
        [--item <item file>] [--held <node or group regex>] [--style <style sheet>] [--set name=value ...]
        [--up y|z] [--json]

No third-party packages: OBJ and glTF/GLB are read here; FBX and .blend are converted to GLB by headless Blender
first (AOS_BLENDER, else the Blender AOS finds). An OBJ has no skeleton or sockets: a capture test that exports one
writes a sidecar <file>.rig.json, {"bones": {"name": [x, y, z]}, "sockets": {"name": [x, y, z]}}, in metres, and the
gate reads it.

Every threshold is a named default in THRESHOLDS, per asset type. A style sheet (JSON, or "name: value" lines)
and --set override them. A hard failure ends the audit there: its reasons come back and no vision call is made.
"""
import base64
import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile

# ---------------------------------------------------------------------------------------------- thresholds
# Named, tunable defaults. Lengths in metres. "type" picks the column; a style sheet or --set overrides any.
THRESHOLDS = {
    "character": {
        "min_height_m": 0.5, "max_height_m": 3.0,           # outside: wrong scale (centimetres, or a toy)
        "min_tris": 2000, "max_tris": 80000,                 # below: too coarse for a hero character
        "max_islands": 30,                                   # separate pieces of a noticeable size
        "assembly_min_islands": 6,                           # with this many pieces or more ...
        "assembly_primitive_share": 0.6,                     # ... and this share of them primitive: an assembly
        "primitive_residual": 0.02,                          # code-built round shapes measure 0; sculpted 0.03+
        "require_skeleton": True, "min_joints": 15, "fingers": 5, "require_hand_socket": True,
        "head_units": 0, "head_units_tolerance": 1.0,        # 0: no target; set it from the style sheet
    },
    "hands": {                                               # first-person hands or arms
        "min_height_m": 0.1, "max_height_m": 1.2,
        "min_tris": 800, "max_tris": 40000,
        "max_islands": 12,
        "assembly_min_islands": 4,
        "assembly_primitive_share": 0.6,
        "primitive_residual": 0.02,
        "require_skeleton": True, "min_joints": 10, "fingers": 5, "require_hand_socket": True,
        "head_units": 0, "head_units_tolerance": 1.0,
    },
    "item": {                                                # a held item: tool, can, basket
        "min_height_m": 0.03, "max_height_m": 2.5,
        "min_tris": 100, "max_tris": 15000,
        "max_islands": 20,
        "assembly_min_islands": 0,                           # props may be made of simple parts
        "assembly_primitive_share": 1.0,
        "primitive_residual": 0.02,
        "require_skeleton": False, "fingers": 0, "require_hand_socket": False,
        "require_grip_socket": True,
        "head_units": 0, "head_units_tolerance": 1.0,
    },
    # Scenery and buildings: no skeleton, no sockets, no held pairing. Every piece of noticeable size must touch the
    # ground or another piece (max_floating), and no piece may be inside out (max_inside_out).
    "prop": {                                                # a small set piece: crate, barrel, sign, rock
        "min_height_m": 0.05, "max_height_m": 10.0,
        "min_tris": 12, "max_tris": 60000,                   # a low-poly crate is 12 triangles
        "max_islands": 40,
        "assembly_min_islands": 0,
        "assembly_primitive_share": 1.0,
        "primitive_residual": 0.02,
        "require_skeleton": False, "fingers": 0, "require_hand_socket": False,
        "head_units": 0, "head_units_tolerance": 1.0,
        "max_floating": 0, "floating_gap_m": 0.01,
        "max_inside_out": 0, "inside_out_ratio": -0.5,
    },
    "building": {                                            # a house, shop or tower
        "min_height_m": 2.0, "max_height_m": 60.0,
        "min_tris": 24, "max_tris": 200000,
        "max_islands": 80,
        "assembly_min_islands": 0,
        "assembly_primitive_share": 1.0,
        "primitive_residual": 0.02,
        "require_skeleton": False, "fingers": 0, "require_hand_socket": False,
        "head_units": 0, "head_units_tolerance": 1.0,
        "max_floating": 0, "floating_gap_m": 0.01,
        "max_inside_out": 0, "inside_out_ratio": -0.5,
    },
    "vehicle": {                                             # a car, cart or boat: wheels on the ground
        "min_height_m": 0.5, "max_height_m": 6.0,
        "min_tris": 40, "max_tris": 120000,
        "max_islands": 60,
        "assembly_min_islands": 0,
        "assembly_primitive_share": 1.0,
        "primitive_residual": 0.02,
        "require_skeleton": False, "fingers": 0, "require_hand_socket": False,
        "head_units": 0, "head_units_tolerance": 1.0,
        "max_floating": 0, "floating_gap_m": 0.01,
        "max_inside_out": 0, "inside_out_ratio": -0.5,
    },
    "plant": {                                               # a tree, bush or flower: leaves on a stem or branch
        "min_height_m": 0.05, "max_height_m": 15.0,
        "min_tris": 12, "max_tris": 150000,
        "max_islands": 200,                                  # a bush is many leaves
        "assembly_min_islands": 0,
        "assembly_primitive_share": 1.0,
        "primitive_residual": 0.02,
        "require_skeleton": False, "fingers": 0, "require_hand_socket": False,
        "head_units": 0, "head_units_tolerance": 1.0,
        "max_floating": 0, "floating_gap_m": 0.01,
        "max_inside_out": 0, "inside_out_ratio": -0.5,
    },
}
# A held pairing (--item or --held): how close the palm must come to the handle, and how far around it.
GRIP = {
    "max_gap_m": 0.01,              # nearest hand surface to the handle; more and the hand floats
    "max_penetration_m": 0.006,     # deepest point of the handle inside the hand (or the reverse)
    "max_inside_share": 0.02,       # share of handle points inside the hand
    "contact_m": 0.015,             # a hand point this close to the handle touches it
    "min_wrap": 0.5,                # share of the 8 directions around the handle that the hand touches
    "grip_radius_m": 0.08,          # the handle is the item within this distance of its grip socket
}
WRAP_BINS = 8                       # directions around a handle that a grip is counted in
SUBSTANTIAL = 0.02                  # an island counts when its size is at least this share of the whole asset's
FINGER_NAMES = {"thumb": ("thumb",), "index": ("index", "pointer"), "middle": ("middle",),
                "ring": ("ring",), "pinky": ("pinky", "little", "small")}
HAND_SOCKET_RE = r"(hand|palm|weapon|tool|item|held).*(socket|attach|slot|mount|holder|point)|(socket|attach|slot|mount).*(hand|palm)"
GRIP_SOCKET_RE = r"(grip|handle|hold).*(socket|point|attach|anchor|pivot)?$|(socket|attach|anchor).*(grip|handle)"
FIXES = {
    "scale": "Export in metres (Unity and glTF are 1 unit = 1 m); fix the import scale, do not scale in the scene.",
    "min_tris": "Too coarse for a hero asset: regenerate it as a sculpted or generated mesh, or take a library base mesh.",
    "max_tris": "Decimate or retopologise to the budget; keep the silhouette and the hands.",
    "max_islands": "Join the parts into one continuous surface (remesh or retopologise), or regenerate.",
    "primitive_assembly": "Built from primitives joined at their ends: regenerate as one continuous body (Blender "
                          "sculpt/retopo, a generated mesh) or replace it with a library base mesh. Do not tune the parts.",
    "skeleton": "Rig it: a skinned skeleton with finger bones (a library rig or auto-rig), so hands can pose and grip.",
    "fingers": "Each hand needs its finger bones (thumb plus the fingers the style sheet asks for), named by finger and side.",
    "hand_socket": "Add a hand socket (an empty or bone named like hand_r_socket) where a held item's grip goes.",
    "grip_socket": "Add a grip socket (an empty named grip or handle_socket) at the centre of the handle.",
    "head_units": "Proportions off the style sheet: rescale the head against the body to the target head units.",
    "gap": "The hand floats: move the grip socket onto the palm, or pose the fingers closed on the handle.",
    "penetration": "The handle passes through the hand: open the grip pose or move the socket out of the palm.",
    "wrap": "The fingers do not wrap the handle: pose them around it (curl so they meet the far side).",
    "gltf": "Fix the file so the Khronos glTF validator reports no errors.",
    "floating": "A piece floats: it touches neither the ground nor another piece. Move it onto the part it is "
                "fixed to (a roof onto its walls, a leaf onto its branch, a wheel onto the ground), or join it.",
    "inside_out": "A piece is inside out: its faces point into it. Flip its normals (recalculate outside) and export "
                  "again; check the winding of any mesh built by hand or by a script.",
}
# What a failed check suggests the next round does, from mildest to strongest.
DECISION_ORDER = ("pass", "repair", "regenerate", "replace_with_library")
DECISION_OF = {"scale": "repair", "max_tris": "repair", "hand_socket": "repair", "grip_socket": "repair",
               "head_units": "repair", "gap": "repair", "penetration": "repair", "wrap": "repair", "gltf": "repair",
               "floating": "repair", "inside_out": "repair",
               "min_tris": "regenerate", "max_islands": "regenerate", "primitive_assembly": "regenerate",
               "skeleton": "replace_with_library", "fingers": "replace_with_library"}


class GeomError(Exception):
    pass


# ---------------------------------------------------------------------------------------------- small maths
def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _ident():
    return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]


def _apply(m, p):
    x, y, z = p
    return (m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
            m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
            m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3])


def _invert_rigid(m):
    """The inverse of a rotation/uniform-scale/translation matrix (a socket's transform)."""
    r = [[m[j][i] for j in range(3)] for i in range(3)]         # transpose
    s2 = sum(m[0][i] ** 2 for i in range(3)) or 1.0              # squared scale
    r = [[v / s2 for v in row] for row in r]
    t = [-sum(r[i][j] * m[j][3] for j in range(3)) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def _trs(node):
    if "matrix" in node:
        c = node["matrix"]                                       # column-major
        return [[c[0], c[4], c[8], c[12]], [c[1], c[5], c[9], c[13]], [c[2], c[6], c[10], c[14]], [0, 0, 0, 1.0]]
    tx, ty, tz = node.get("translation", (0, 0, 0))
    qx, qy, qz, qw = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    r = [[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
         [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
         [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]]
    return [[r[0][0] * sx, r[0][1] * sy, r[0][2] * sz, tx], [r[1][0] * sx, r[1][1] * sy, r[1][2] * sz, ty],
            [r[2][0] * sx, r[2][1] * sy, r[2][2] * sz, tz], [0, 0, 0, 1.0]]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    return math.sqrt(_dot(a, a))


def _eig_sym3(c):
    """Eigenvalues and eigenvectors (columns) of a symmetric 3x3 matrix, by Jacobi rotations; largest first."""
    a = [row[:] for row in c]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(50):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda ij: abs(a[ij[0]][ij[1]]))
        if abs(a[p][q]) < 1e-15:
            break
        theta = (a[q][q] - a[p][p]) / (2 * a[p][q])
        t = (1 if theta >= 0 else -1) / (abs(theta) + math.sqrt(theta * theta + 1))
        cs, sn = 1 / math.sqrt(t * t + 1), 0.0
        sn = t * cs
        for k in range(3):
            akp, akq = a[k][p], a[k][q]
            a[k][p], a[k][q] = cs * akp - sn * akq, sn * akp + cs * akq
        for k in range(3):
            apk, aqk = a[p][k], a[q][k]
            a[p][k], a[q][k] = cs * apk - sn * aqk, sn * apk + cs * aqk
        for k in range(3):
            vkp, vkq = v[k][p], v[k][q]
            v[k][p], v[k][q] = cs * vkp - sn * vkq, sn * vkp + cs * vkq
    order = sorted(range(3), key=lambda i: -a[i][i])
    return [a[i][i] for i in order], [tuple(v[k][i] for k in range(3)) for i in order]


def _pca(points):
    n = len(points)
    cx = sum(p[0] for p in points) / n
    cy = sum(p[1] for p in points) / n
    cz = sum(p[2] for p in points) / n
    c = [[0.0] * 3 for _ in range(3)]
    for p in points:
        d = (p[0] - cx, p[1] - cy, p[2] - cz)
        for i in range(3):
            for j in range(i, 3):
                c[i][j] += d[i] * d[j]
    for i in range(3):
        for j in range(i, 3):
            c[i][j] /= n
            c[j][i] = c[i][j]
    vals, vecs = _eig_sym3(c)
    return (cx, cy, cz), vals, vecs


# ---------------------------------------------------------------------------------------------- the model
class Model:
    """Triangles in world space (metres, Y up), with the name of the node or group each came from, the skeleton's
    joint positions and the sockets (named empties or joints) with their transforms."""

    def __init__(self, source):
        self.source = source
        self.points = []            # (x, y, z)
        self.tris = []              # (a, b, c) indices into points
        self.tri_names = []         # node or group name per triangle
        self.joints = {}            # name -> (x, y, z)
        self.nodes = {}             # every named node -> 4x4 world matrix (sockets are found among these)
        self.skinned = False
        self.notes = []

    def add(self, pts, tris, name):
        base = len(self.points)
        self.points.extend(pts)
        self.tris.extend((a + base, b + base, c + base) for a, b, c in tris)
        self.tri_names.extend([name] * len(tris))

    def bbox(self, idx=None):
        pts = self.points if idx is None else [self.points[i] for i in idx]
        if not pts:
            return (0, 0, 0), (0, 0, 0)
        return (tuple(min(p[i] for p in pts) for i in range(3)), tuple(max(p[i] for p in pts) for i in range(3)))

    def subset(self, keep):
        """A model of the triangles whose index is in keep (a set), with the same skeleton and nodes."""
        m = Model(self.source)
        m.joints, m.nodes, m.skinned = self.joints, self.nodes, self.skinned
        remap = {}
        for t, (tri, name) in enumerate(zip(self.tris, self.tri_names)):
            if t not in keep:
                continue
            out = []
            for v in tri:
                if v not in remap:
                    remap[v] = len(m.points)
                    m.points.append(self.points[v])
                out.append(remap[v])
            m.tris.append(tuple(out))
            m.tri_names.append(name)
        return m

    def transformed(self, mat):
        m = Model(self.source)
        m.points = [_apply(mat, p) for p in self.points]
        m.tris, m.tri_names, m.skinned = list(self.tris), list(self.tri_names), self.skinned
        m.joints = {k: _apply(mat, p) for k, p in self.joints.items()}
        m.nodes = {k: _mat_mul(mat, v) for k, v in self.nodes.items()}
        return m


def _z_up_to_y_up(m):
    return m.transformed([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])


def load_obj(path):
    m = Model(path)
    verts, name, faces = [], "default", {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                parts = line.split()
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith(("o ", "g ")):
                name = line[2:].strip() or "default"
            elif line.startswith("f "):
                idx = []
                for tok in line.split()[1:]:
                    i = int(tok.split("/")[0])
                    idx.append(i - 1 if i > 0 else len(verts) + i)
                for k in range(1, len(idx) - 1):            # fan: polygons become triangles
                    faces.setdefault(name, []).append((idx[0], idx[k], idx[k + 1]))
    m.points = verts
    for n, tris in faces.items():
        m.tris.extend(tris)
        m.tri_names.extend([n] * len(tris))
    _read_rig(m, path)
    return m


def _read_rig(m, path):
    """A capture test's sidecar next to a mesh with no skeleton: <stem>.rig.json, bones and sockets in metres."""
    side = os.path.splitext(path)[0] + ".rig.json"
    if not os.path.isfile(side):
        return
    try:
        data = json.load(open(side, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GeomError(f"Cannot read the rig sidecar {side}: {e}")
    for k, p in (data.get("bones") or {}).items():
        m.joints[str(k)] = tuple(float(v) for v in p[:3])
        m.skinned = True
    for k, p in (data.get("sockets") or {}).items():
        mat = _ident()
        mat[0][3], mat[1][3], mat[2][3] = (float(v) for v in p[:3])
        m.nodes[str(k)] = mat
    m.notes.append(f"rig from {os.path.basename(side)}")


_COMP = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_gltf(path):
    raw = open(path, "rb").read()
    bin_chunk = None
    if raw[:4] == b"glTF":
        length = struct.unpack_from("<I", raw, 8)[0]
        off, doc = 12, None
        while off < length:
            clen, ctype = struct.unpack_from("<II", raw, off)
            body = raw[off + 8: off + 8 + clen]
            if ctype == 0x4E4F534A:
                doc = json.loads(body.decode("utf-8"))
            elif ctype == 0x004E4942:
                bin_chunk = body
            off += 8 + clen
        if doc is None:
            raise GeomError(f"{path} has no JSON chunk")
    else:
        doc = json.loads(raw.decode("utf-8"))
    buffers = []
    for i, b in enumerate(doc.get("buffers", [])):
        uri = b.get("uri")
        if uri is None:
            buffers.append(bin_chunk or b"")
        elif uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            buffers.append(open(os.path.join(os.path.dirname(path), uri), "rb").read())

    def accessor(i):
        a = doc["accessors"][i]
        fmt, size = _COMP[a["componentType"]]
        n = _NCOMP[a["type"]]
        count = a["count"]
        if "bufferView" not in a:
            return [tuple([0] * n)] * count
        bv = doc["bufferViews"][a["bufferView"]]
        data = buffers[bv["buffer"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride") or size * n
        out = []
        for k in range(count):
            out.append(struct.unpack_from("<" + fmt * n, data, start + k * stride))
        return out

    m = Model(path)
    nodes = doc.get("nodes", [])
    scene = doc.get("scenes", [{}])[doc.get("scene", 0)] if doc.get("scenes") else {"nodes": list(range(len(nodes)))}
    world = {}

    def walk(i, parent):
        w = _mat_mul(parent, _trs(nodes[i]))
        world[i] = w
        for c in nodes[i].get("children", []):
            walk(c, w)

    for r in scene.get("nodes", []):
        walk(r, _ident())
    joints = set()
    for s in doc.get("skins", []):
        joints.update(s.get("joints", []))
    m.skinned = bool(joints)
    for i, w in world.items():
        name = nodes[i].get("name") or f"node{i}"
        m.nodes[name] = w
        if i in joints:
            m.joints[name] = (w[0][3], w[1][3], w[2][3])
        if "mesh" not in nodes[i]:
            continue
        mesh = doc["meshes"][nodes[i]["mesh"]]
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            pts = [_apply(w, p) for p in accessor(prim["attributes"]["POSITION"])]
            if "indices" in prim:
                flat = [v[0] for v in accessor(prim["indices"])]
            else:
                flat = list(range(len(pts)))
            bad = [v for v in flat if v >= len(pts)]
            if bad:
                raise GeomError(f"{path}: an index points past the end of its vertices ({bad[0]} >= {len(pts)})")
            m.add(pts, [tuple(flat[k:k + 3]) for k in range(0, len(flat) - 2, 3)], name)
    return m


def blender_exe():
    """The Blender AOS uses: AOS_BLENDER (the engine sets it from tools.blender), else the one AOS finds."""
    own = os.environ.get("AOS_BLENDER")
    if own and os.path.isfile(own):
        return own
    try:
        from aos import tools
    except ImportError:
        import sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from aos import tools
    return tools.detect("blender")


BLENDER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_review.py")


def _render_elsewhere(args, timeout):
    """A review render (args: render <mesh> <folder> ...) on a machine that takes blender-render and has room
    (AOS_MACHINES, set by AOS from its trusted settings: the rows, what a render reserves and this PC's headroom;
    aos/machines.py env_for_sessions, aos/remote.py). True when it ran there; False: render here."""
    rows = os.environ.get("AOS_MACHINES")
    if not rows or len(args) < 3 or args[0] != "render":
        return False
    import sys
    try:
        try:
            from aos import remote
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from aos import remote
        env = json.loads(rows)
        env = env if isinstance(env, dict) else {"rows": env}       # an older session's plain list of rows
        store = None
        if os.environ.get("AOS_JOBS_DB"):
            from aos.store import Store
            store = Store(os.environ["AOS_JOBS_DB"])
        return remote.run_render(env.get("rows") or [], BLENDER_SCRIPT, args[1], args[2], args[3:], timeout,
                                 lambda m: print(f"[aos] {m}", file=sys.stderr), store=store,
                                 need=env.get("need"), limits=env.get("limits"), project=env.get("project") or "")
    except Exception as e:                       # never worse than today: any trouble renders here
        print(f"[aos] render machine not used ({e}); rendering here", file=sys.stderr)
        return False


def run_blender(args, timeout=600, exe=None):
    if _render_elsewhere(args, timeout):
        return ""
    exe = exe or blender_exe()
    if not exe:
        raise GeomError("Blender was not found: set tools.blender.exe in Settings (or AOS_BLENDER).")
    cmd = [exe, "-b", "--factory-startup", "--python-exit-code", "1", "-P", BLENDER_SCRIPT, "--", *args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise GeomError(f"Blender did not finish within {timeout} seconds.")
    if p.returncode != 0:
        tail = "\n".join(l for l in (p.stdout + p.stderr).splitlines() if l.strip())[-800:]
        raise GeomError(f"Blender exited with {p.returncode}: {tail}")
    return p.stdout


def _work_dir():
    base = os.environ.get("AOS_SCRATCH") or tempfile.gettempdir()
    d = os.path.join(base, "look")
    os.makedirs(d, exist_ok=True)
    return d


def load(path, up="y"):
    if not os.path.isfile(path):
        raise GeomError(f"No file at {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".obj":
        m = load_obj(path)
    elif ext in (".glb", ".gltf"):
        m = load_gltf(path)
    elif ext in (".fbx", ".blend", ".dae", ".ply", ".stl"):
        out = os.path.join(_work_dir(), os.path.splitext(os.path.basename(path))[0] + "-converted.glb")
        run_blender(["convert", os.path.abspath(path), out])
        m = load_gltf(out)
        m.notes.append(f"converted by Blender to {out}")
    else:
        raise GeomError(f"Cannot read {ext} files: give .glb, .gltf, .obj, .fbx or .blend.")
    if up == "z":
        m = _z_up_to_y_up(m)
    if not m.tris:
        raise GeomError(f"{path} has no triangles.")
    return m


# ---------------------------------------------------------------------------------------------- islands
def islands(m):
    """Connected pieces, as lists of triangle indices. Vertices at the same place are one vertex (exporters split
    them at UV and normal seams)."""
    lo, hi = m.bbox()
    q = max(max(hi[i] - lo[i] for i in range(3)) * 1e-5, 1e-9)
    key = {}
    weld = []
    for p in m.points:
        k = (round(p[0] / q), round(p[1] / q), round(p[2] / q))
        weld.append(key.setdefault(k, len(key)))
    parent = list(range(len(key)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, c in m.tris:
        ra, rb, rc = find(weld[a]), find(weld[b]), find(weld[c])
        if rb != ra:
            parent[rb] = ra
        if rc != ra and find(rc) != ra:
            parent[find(rc)] = ra
    groups = {}
    for t, (a, _, _) in enumerate(m.tris):
        groups.setdefault(find(weld[a]), []).append(t)
    return sorted(groups.values(), key=len, reverse=True), weld


def primitive_residual(m, tris, weld):
    """How far one island is from a swept round shape (sphere, egg, capsule, cylinder, cone or bent tube): 0 for a
    perfect one. The rings of equal surface distance from its farthest point are fitted with ellipses; a primitive
    has elliptical rings all the way, an organic shape has rings that bulge, dent or split."""
    vid = {}
    for t in tris:
        for v in m.tris[t]:
            vid.setdefault(weld[v], v)
    ids = list(vid)
    if len(ids) < 8:
        return 0.0                                  # a handful of points: a primitive by any measure
    pos = {w: m.points[v] for w, v in vid.items()}
    adj = {w: set() for w in ids}
    for t in tris:
        a, b, c = (weld[v] for v in m.tris[t])
        adj[a].update((b, c))
        adj[b].update((a, c))
        adj[c].update((a, b))
    # The rings start from one end: the open rim there (a tube's end), else the points at the far end of the
    # long axis (a flat cap, or a pole), so that equal distance means one ring across the shape.
    centre, _, vecs = _pca(list(pos.values()))
    edges = {}
    for t in tris:
        a, b, c = (weld[v] for v in m.tris[t])
        for e in ((a, b), (b, c), (c, a)):
            k = (min(e), max(e))
            edges[k] = edges.get(k, 0) + 1
    rim = {}
    for (a, b), n in edges.items():
        if n == 1:
            rim.setdefault(a, set()).add(b)
            rim.setdefault(b, set()).add(a)
    axial = {w: _dot(_sub(pos[w], centre), vecs[0]) for w in ids}
    tip = max(ids, key=lambda w: axial[w])
    if rim:
        start = min(rim, key=lambda w: -axial[w])
        loop, todo = {start}, [start]
        while todo:
            for n in rim[todo.pop()]:
                if n not in loop:
                    loop.add(n)
                    todo.append(n)
        sources = loop
    else:
        # Closed: a pole (a fan's centre, a sphere's pole) near the far end gives exact rings; else the points at
        # the very end (a flat cap).
        span = (axial[tip] - min(axial.values())) or 1.0
        valence = sorted(len(adj[w]) for w in ids)[len(ids) // 2]
        poles = [w for w in ids if len(adj[w]) >= 1.3 * valence]
        if poles:
            sources = {max(poles, key=lambda w: (abs(axial[w]), len(adj[w])))}
        else:
            sources = {w for w in ids if axial[tip] - axial[w] <= 0.02 * span}
    # Rings by edge hops, not by length: on a swept mesh each hop is one ring however the tube bends (lengths
    # would cut a bent tube's rings on a slant, since its inner side is shorter).
    hops = {w: 0 for w in sources}
    todo = list(sources)
    while todo:
        nxt = []
        for w in todo:
            for n in adj[w]:
                if n not in hops:
                    hops[n] = hops[w] + 1
                    nxt.append(n)
        todo = nxt
    levels = max(hops.values()) + 1
    per = max(1, -(-levels // 48))                  # dense meshes: a few hop levels to a ring
    rings = {}
    for w, h in hops.items():
        rings.setdefault(h // per, []).append(pos[w])
    total, weight = 0.0, 0
    for pts in rings.values():
        if len(pts) < 6:
            continue
        c, vals, vecs = _pca(pts)
        ax, ay = vecs[0], vecs[1]                   # the ring's plane; vecs[2] is its normal
        a = math.sqrt(max(vals[0], 1e-18) * 2)
        b = math.sqrt(max(vals[1], 1e-18) * 2)
        if b < a * 1e-3:
            continue                                # a degenerate ring (a line): says nothing
        # A bin can hold two neighbouring rings of different size (an egg, a taper): the radius may change
        # linearly along the ring's normal, and only what that does not explain counts.
        rs, hs = [], []
        for p in pts:
            d = _sub(p, c)
            x, y = _dot(d, ax) / a, _dot(d, ay) / b
            rs.append(math.sqrt(x * x + y * y))
            hs.append(_dot(d, vecs[2]))
        mr, mh = sum(rs) / len(rs), sum(hs) / len(hs)
        vh = sum((h - mh) ** 2 for h in hs)
        k = sum((h - mh) * (r - mr) for h, r in zip(hs, rs)) / vh if vh > 1e-18 else 0.0
        errs = sorted(abs(r - (mr + k * (h - mh))) for h, r in zip(hs, rs))
        errs = errs[:max(5, len(errs) - max(1, len(errs) // 10))]      # the worst tenth may be a cap's centre
        sd = math.sqrt(sum(e * e for e in errs) / len(errs)) / (mr or 1.0)
        total += sd * len(pts)
        weight += len(pts)
    return total / weight if weight else 0.0


# ---------------------------------------------------------------------------------------------- names
def _side(name):
    n = name.lower()
    if "left" in n or re.search(r"(^|[._\-\s:])l($|[._\-\s\d])", n):
        return "L"
    if "right" in n or re.search(r"(^|[._\-\s:])r($|[._\-\s\d])", n):
        return "R"
    return "?"


def fingers_by_side(joints):
    """{side: set of finger names} from the skeleton's joint names."""
    out = {}
    for name in joints:
        n = name.lower()
        for finger, words in FINGER_NAMES.items():
            if any(w in n for w in words) and not re.search(r"(toe|foot)", n):
                out.setdefault(_side(name), set()).add(finger)
                break
        else:
            m = re.search(r"finger[_ .-]?([1-5])|(^|[._\s])f([1-5])[._\s]", n)
            if m:
                out.setdefault(_side(name), set()).add("finger" + (m.group(1) or m.group(3)))
    return out


def sockets(m, pattern):
    rx = re.compile(pattern, re.I)
    return {k: v for k, v in m.nodes.items() if rx.search(k)}


# ---------------------------------------------------------------------------------------------- grip
class _Grid:
    """Triangles bucketed by cell, for nearest-surface queries within a small radius."""

    def __init__(self, m, cell):
        self.m, self.cell, self.cells = m, cell, {}
        for t, (a, b, c) in enumerate(m.tris):
            pa, pb, pc = m.points[a], m.points[b], m.points[c]
            lo = [int(math.floor(min(pa[i], pb[i], pc[i]) / cell)) for i in range(3)]
            hi = [int(math.floor(max(pa[i], pb[i], pc[i]) / cell)) for i in range(3)]
            if (hi[0] - lo[0] + 1) * (hi[1] - lo[1] + 1) * (hi[2] - lo[2] + 1) > 4096:
                hi = [lo[i] + 15 for i in range(3)]           # a huge triangle: bucket its corner region only
            for x in range(lo[0], hi[0] + 1):
                for y in range(lo[1], hi[1] + 1):
                    for z in range(lo[2], hi[2] + 1):
                        self.cells.setdefault((x, y, z), []).append(t)

    def nearest(self, p, radius):
        """(distance, closest point, triangle) of the surface nearest p within radius, else None."""
        r = int(math.ceil(radius / self.cell))
        cx, cy, cz = (int(math.floor(p[i] / self.cell)) for i in range(3))
        best, seen = None, set()
        for x in range(cx - r, cx + r + 1):
            for y in range(cy - r, cy + r + 1):
                for z in range(cz - r, cz + r + 1):
                    for t in self.cells.get((x, y, z), ()):
                        if t in seen:
                            continue
                        seen.add(t)
                        a, b, c = (self.m.points[v] for v in self.m.tris[t])
                        q = _closest_on_tri(p, a, b, c)
                        d = _norm(_sub(p, q))
                        if d <= radius and (best is None or d < best[0]):
                            best = (d, q, t)
        return best

    def normal(self, t):
        a, b, c = (self.m.points[v] for v in self.m.tris[t])
        n = _cross(_sub(b, a), _sub(c, a))
        L = _norm(n) or 1.0
        return (n[0] / L, n[1] / L, n[2] / L)


def _closest_on_tri(p, a, b, c):
    ab, ac, ap = _sub(b, a), _sub(c, a), _sub(p, a)
    d1, d2 = _dot(ab, ap), _dot(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return a
    bp = _sub(p, b)
    d3, d4 = _dot(ab, bp), _dot(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return b
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        v = d1 / (d1 - d3)
        return (a[0] + v * ab[0], a[1] + v * ab[1], a[2] + v * ab[2])
    cp = _sub(p, c)
    d5, d6 = _dot(ab, cp), _dot(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return c
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        w = d2 / (d2 - d6)
        return (a[0] + w * ac[0], a[1] + w * ac[1], a[2] + w * ac[2])
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return (b[0] + w * (c[0] - b[0]), b[1] + w * (c[1] - b[1]), b[2] + w * (c[2] - b[2]))
    denom = 1.0 / (va + vb + vc)
    v, w = vb * denom, vc * denom
    return (a[0] + ab[0] * v + ac[0] * w, a[1] + ab[1] * v + ac[1] * w, a[2] + ab[2] * v + ac[2] * w)


def _inside_mesh(m, p):
    """Whether p is inside the closed surface m: a ray along +X crosses it an odd number of times (ignores the
    direction the faces point, which code-built meshes often get wrong)."""
    hits = 0
    for a, b, c in m.tris:
        pa, pb, pc = m.points[a], m.points[b], m.points[c]
        if max(pa[0], pb[0], pc[0]) < p[0]:
            continue
        if not (min(pa[1], pb[1], pc[1]) <= p[1] <= max(pa[1], pb[1], pc[1])):
            continue
        if not (min(pa[2], pb[2], pc[2]) <= p[2] <= max(pa[2], pb[2], pc[2])):
            continue
        # Moller-Trumbore with the ray direction (1, 0, 0).
        e1, e2 = _sub(pb, pa), _sub(pc, pa)
        h = (0.0, -e2[2], e2[1])
        det = _dot(e1, h)
        if abs(det) < 1e-15:
            continue
        s = _sub(p, pa)
        u = _dot(s, h) / det
        if u < 0 or u > 1:
            continue
        q = _cross(s, e1)
        v = q[0] / det
        if v < 0 or u + v > 1:
            continue
        if _dot(e2, q) / det > 1e-9:
            hits += 1
    return hits % 2 == 1


def grip_metrics(hand, item, grip_point=None, g=GRIP):
    """How a hand holds an item, both in the same space: the gap from the handle to the nearest hand surface, how
    deep the handle goes into the hand, and the share of directions around the handle the hand touches."""
    handle = [p for p in item.points
              if grip_point is None or _norm(_sub(p, grip_point)) <= g["grip_radius_m"]] or list(item.points)
    search = max(g["contact_m"] * 4, g["max_gap_m"] * 4, 0.05)
    hand_grid = _Grid(hand, search / 2)
    gap, inside, deepest = None, 0, 0.0
    for p in handle:
        hit = hand_grid.nearest(p, search)
        if not hit:
            continue
        d, q, t = hit
        if d > 1e-5 and _inside_mesh(hand, p):
            inside += 1
            deepest = max(deepest, d)
        else:
            gap = d if gap is None else min(gap, d)
    if gap is None and inside:
        gap = 0.0
    # Wrap: hand points touching the handle, by direction around the handle's long axis.
    c, _, vecs = _pca(handle) if len(handle) >= 3 else (handle[0], None, [(0, 1, 0), (1, 0, 0), (0, 0, 1)])
    axis, u = vecs[0], vecs[1]
    w = _cross(axis, u)
    item_grid = _Grid(item, search / 2)
    bins = set()
    for p in hand.points:
        hit = item_grid.nearest(p, g["contact_m"])
        if not hit:
            continue
        d = _sub(hit[1], c)
        if grip_point is not None and _norm(_sub(hit[1], grip_point)) > g["grip_radius_m"]:
            continue
        ang = math.atan2(_dot(d, w), _dot(d, u))
        bins.add(int((ang + math.pi) / (2 * math.pi) * WRAP_BINS) % WRAP_BINS)
    return {"gap_m": gap, "inside_share": inside / len(handle), "penetration_m": deepest,
            "wrap": len(bins) / float(WRAP_BINS), "handle_points": len(handle)}


# ---------------------------------------------------------------------------------------------- style sheet
# Names a concept sheet (docs/look/concept/<asset>/sheet.md) may use for a threshold.
STYLE_ALIASES = {"triangle_budget": "max_tris", "tri_budget": "max_tris", "triangles": "max_tris",
                 "fingers_per_hand": "fingers", "head_height_units": "head_units", "proportions": "head_units",
                 "handle_radius": None}


def read_style(path):
    """Threshold overrides from a style sheet: a JSON object, or "name: value" lines (other lines are ignored, so the
    art bible's own style section can be given as it is)."""
    if not path:
        return {}
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError as e:
        raise GeomError(f"Cannot read the style sheet: {e}")
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data.get("geometry", data)
    except ValueError:
        pass
    out = {}
    known = set().union(*THRESHOLDS.values()) | set(GRIP)
    for line in text.splitlines():
        mm = re.match(r"\s*[-*|]?\s*\**([a-z][a-z _-]*?)\**\s*[:=|]\s*([^#|]+)", line, re.I)
        if not mm:
            continue
        key = re.sub(r"[\s-]+", "_", mm.group(1).strip().lower())
        key = STYLE_ALIASES.get(key, key)
        if key in known:
            val = re.match(r"\s*(-?\d+(?:\.\d+)?|true|false|yes|no)", mm.group(2), re.I)
            if val:
                out[key] = _value(val.group(1))
    return out


def _value(v):
    if isinstance(v, (int, float, bool)):
        return v
    s = str(v).strip().lower()
    if s in ("true", "yes", "on"):
        return True
    if s in ("false", "no", "off"):
        return False
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return s


# ---------------------------------------------------------------------------------------------- the gate
def gate(path, asset_type="character", item_path=None, held=None, style=None, overrides=None, up="y",
         model=None, item_model=None):
    """Run every check. Returns a dict: checks (name, status PASS|FAIL|WARN|SKIP, detail, fix), failed (names),
    decision (pass or the strongest suggested by a failure), summary. model/item_model: already loaded models (tests)."""
    if asset_type not in THRESHOLDS:
        raise GeomError(f"--type is one of {', '.join(THRESHOLDS)}")
    th = dict(THRESHOLDS[asset_type])
    g = dict(GRIP)
    for k, v in {**read_style(style), **(overrides or {})}.items():
        k = k.lower()
        if k in g:
            g[k] = _value(v)
        else:
            th[k] = _value(v)
    m = model or load(path, up)
    checks = []

    def add(name, status, detail, fix_key=None):
        checks.append({"name": name, "status": status, "detail": detail,
                       "fix": FIXES.get(fix_key or name, "") if status == "FAIL" else ""})

    lo, hi = m.bbox()
    height = hi[1] - lo[1]
    size = max(hi[i] - lo[i] for i in range(3))
    groups, weld = islands(m)
    big = [t for t in groups if _island_size(m, t) >= SUBSTANTIAL * size]
    info = (f"{len(m.tris)} triangles, {len(groups)} islands ({len(big)} of noticeable size), "
            f"{len(m.joints)} joints, height {height:.3f} m" + ("; " + "; ".join(m.notes) if m.notes else ""))

    # scale
    if th["min_height_m"] <= height <= th["max_height_m"]:
        add("scale", "PASS", f"{height:.3f} m tall (allowed {th['min_height_m']:g}-{th['max_height_m']:g} m)")
    else:
        hint = " (looks like centimetres)" if height > th["max_height_m"] * 50 else ""
        add("scale", "FAIL", f"{height:.3f} m tall, outside {th['min_height_m']:g}-{th['max_height_m']:g} m{hint}")
    # triangle budget
    n = len(m.tris)
    if n < th["min_tris"]:
        add("min_tris", "FAIL", f"{n} triangles, fewer than {th['min_tris']} for a {asset_type}")
    elif n > th["max_tris"]:
        add("max_tris", "FAIL", f"{n} triangles, more than the budget of {th['max_tris']}")
    else:
        add("triangles", "PASS", f"{n} triangles (budget {th['min_tris']}-{th['max_tris']})")
    # islands and primitive assembly
    if len(big) > th["max_islands"]:
        add("max_islands", "FAIL", f"{len(big)} separate pieces of noticeable size, more than {th['max_islands']}")
    else:
        add("islands", "PASS", f"{len(big)} separate pieces of noticeable size (at most {th['max_islands']})")
    prim = []
    for t in big[:60]:
        r = primitive_residual(m, t, weld)
        if r <= th["primitive_residual"]:
            prim.append((m.tri_names[t[0]], r))
    share = len(prim) / len(big) if big else 0.0
    shown = ", ".join(f"{nm} {r:.3f}" for nm, r in prim[:6])
    if th["assembly_min_islands"] and len(big) >= th["assembly_min_islands"] and share >= th["assembly_primitive_share"]:
        add("primitive_assembly", "FAIL",
            f"{len(prim)} of {len(big)} pieces are simple round primitives (sphere, egg, capsule or tube, residual at "
            f"most {th['primitive_residual']:g}): {shown}. Built from primitives, not one sculpted mesh.")
    else:
        add("primitive_assembly", "PASS",
            f"{len(prim)} of {len(big)} pieces are simple primitives" + (f" ({shown})" if prim else ""))
    # skeleton and fingers
    fingers = fingers_by_side(m.joints)
    if th.get("require_skeleton"):
        if not m.skinned or not m.joints:
            add("skeleton", "FAIL", "no skinned skeleton: the hands cannot pose or grip")
        elif len(m.joints) < int(th.get("min_joints") or 0):
            add("skeleton", "FAIL", f"a skeleton of {len(m.joints)} joints, fewer than {th['min_joints']}: "
                                    "too few to pose arms and fingers")
        else:
            add("skeleton", "PASS", f"skeleton with {len(m.joints)} joints")
    want = int(th.get("fingers") or 0)
    if want:
        sides = {s: f for s, f in fingers.items() if s in ("L", "R")} or fingers
        if not sides:
            add("fingers", "FAIL", f"no finger bones found (need {want} per hand, named by finger and side)")
        else:
            short = {s: len(f) for s, f in sides.items() if len(f) < want}
            detail = ", ".join(f"{s}: {len(f)} ({' '.join(sorted(f))})" for s, f in sorted(sides.items()))
            add("fingers", "FAIL" if short else "PASS", f"finger bones per hand {detail}; need {want}")
    # floating pieces and inside-out pieces (the new kinds only)
    if th.get("max_floating") is not None:
        fl = floating_pieces(m, big, float(th.get("floating_gap_m", 0.01)))
        n_fl = sum(len(g) for g in fl)
        names = ", ".join(sorted({m.tri_names[g[0][0]] for g in fl})[:5])
        if n_fl > int(th["max_floating"]):
            add("floating", "FAIL", f"{n_fl} pieces of noticeable size touch neither the ground nor another piece "
                                    f"({len(fl)} loose group(s): {names}); allowed {th['max_floating']}")
        else:
            add("floating", "PASS", "every piece of noticeable size is fixed to the ground or to another piece")
    if th.get("max_inside_out") is not None:
        flipped = [t for t in big if inside_out_ratio(m, t) < float(th.get("inside_out_ratio", -0.5))]
        names = ", ".join(sorted({m.tri_names[t[0]] for t in flipped})[:5])
        if len(flipped) > int(th["max_inside_out"]):
            add("inside_out", "FAIL", f"{len(flipped)} pieces have their faces pointing inward ({names}); "
                                      f"allowed {th['max_inside_out']}")
        else:
            add("inside_out", "PASS", "no piece of noticeable size is inside out")
    # head units
    target = float(th.get("head_units") or 0)
    if target:
        hu = _head_units(m, lo, hi)
        if hu is None:
            add("head_units", "WARN", f"target {target:g} head units, but no head and neck joints to measure from")
        elif abs(hu - target) > float(th["head_units_tolerance"]):
            add("head_units", "FAIL", f"{hu:.1f} head units tall, target {target:g} +/- {th['head_units_tolerance']:g}")
        else:
            add("head_units", "PASS", f"{hu:.1f} head units tall (target {target:g})")
    # sockets
    if th.get("require_hand_socket"):
        hs = sockets(m, HAND_SOCKET_RE)
        add("hand_socket", "PASS" if hs else "FAIL",
            ("hand socket: " + ", ".join(sorted(hs)[:4])) if hs else "no hand socket node (for held items)")
    if th.get("require_grip_socket"):
        gs = sockets(m, GRIP_SOCKET_RE)
        add("grip_socket", "PASS" if gs else "FAIL",
            ("grip socket: " + ", ".join(sorted(gs)[:4])) if gs else "no grip socket node on the item")
    # held pairing
    pair = None
    if item_path or item_model or held:
        pair = _pairing(m, item_path, item_model, held, up)
    if pair:
        hand, item, gp, note = pair
        gm = grip_metrics(hand, item, gp, g)
        if gm["gap_m"] is None:
            add("gap", "FAIL", f"no hand surface within {max(g['contact_m'] * 4, 0.05):.2f} m of the handle{note}")
        elif gm["gap_m"] > g["max_gap_m"]:
            add("gap", "FAIL", f"palm-to-handle gap {gm['gap_m'] * 100:.1f} cm, more than {g['max_gap_m'] * 100:g} cm{note}")
        else:
            add("gap", "PASS", f"palm-to-handle gap {gm['gap_m'] * 100:.1f} cm{note}")
        if gm["penetration_m"] > g["max_penetration_m"] and gm["inside_share"] > g["max_inside_share"]:
            add("penetration", "FAIL", f"handle {gm['penetration_m'] * 100:.1f} cm inside the hand at its deepest, "
                f"{gm['inside_share']:.0%} of handle points inside")
        else:
            add("penetration", "PASS", f"deepest {gm['penetration_m'] * 100:.1f} cm, {gm['inside_share']:.0%} inside")
        if gm["wrap"] < g["min_wrap"]:
            add("wrap", "FAIL", f"the hand touches {gm['wrap']:.0%} of the way round the handle, need {g['min_wrap']:.0%}")
        else:
            add("wrap", "PASS", f"the hand touches {gm['wrap']:.0%} of the way round the handle")
    # glTF validator
    if os.path.splitext(path or "")[1].lower() in (".glb", ".gltf"):
        add_v = _validator(path)
        if add_v:
            add("gltf", *add_v)
    failed = [c["name"] for c in checks if c["status"] == "FAIL"]
    decision = "pass"
    for f in failed:
        d = DECISION_OF.get(f, "repair")
        if DECISION_ORDER.index(d) > DECISION_ORDER.index(decision):
            decision = d
    return {"file": path, "type": asset_type, "info": info, "checks": checks, "failed": failed,
            "decision": decision, "thresholds": th}


def _island_size(m, tris):
    idx = {v for t in tris for v in m.tris[t]}
    lo, hi = m.bbox(idx)
    return max(hi[i] - lo[i] for i in range(3))


def _island_box(m, tris):
    idx = {v for t in tris for v in m.tris[t]}
    return m.bbox(idx)


def _boxes_touch(a, b, gap):
    return all(a[0][i] <= b[1][i] + gap and b[0][i] <= a[1][i] + gap for i in range(3))


def floating_pieces(m, big, gap):
    """Pieces (lists of islands) that touch neither the ground nor any other piece. Touching is by bounding box within
    gap metres, and a group of pieces counts as fixed when any of its members reaches the ground."""
    boxes = [_island_box(m, t) for t in big]
    ground = m.bbox()[0][1]
    parent = list(range(len(big)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(big)):
        for j in range(i + 1, len(big)):
            if _boxes_touch(boxes[i], boxes[j], gap):
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(big)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for members in groups.values():
        if any(boxes[i][0][1] <= ground + gap for i in members):
            continue
        out.append([big[i] for i in members])
    return out


def inside_out_ratio(m, tris):
    """Signed volume of one piece over the sum of the absolute volumes of its tetrahedra, taken from its box centre:
    about +1 for a closed piece with faces out, about -1 for one with faces in, near 0 for an open or mixed piece."""
    lo, hi = _island_box(m, tris)
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    signed = total = 0.0
    for t in tris:
        a, b, cc = (_sub(m.points[v], c) for v in m.tris[t])
        v6 = _dot(a, _cross(b, cc))
        signed += v6
        total += abs(v6)
    return signed / total if total else 0.0


def _head_units(m, lo, hi):
    head = [k for k in m.joints if re.search(r"head", k, re.I) and not re.search(r"(end|top|tip|nub)", k, re.I)]
    neck = [k for k in m.joints if re.search(r"neck", k, re.I)]
    if not head:
        return None
    base = m.joints[min(neck, key=len)][1] if neck else m.joints[min(head, key=len)][1]
    hh = hi[1] - base
    return (hi[1] - lo[1]) / hh if hh > 1e-6 else None


def _pairing(m, item_path, item_model, held, up):
    """(hand model, item model in the same space, grip point or None, note) for a held pairing."""
    if held:
        rx = re.compile(held, re.I)
        keep = {t for t, nm in enumerate(m.tri_names) if rx.search(nm)}
        if not keep:
            raise GeomError(f"--held {held!r} matches no node or group (names: "
                            f"{', '.join(sorted(set(m.tri_names))[:12])})")
        item = m.subset(keep)
        hand = m.subset(set(range(len(m.tris))) - keep)
        gs = sockets(m, GRIP_SOCKET_RE)
        gp = tuple(next(iter(gs.values()))[i][3] for i in range(3)) if gs else None
        return hand, item, gp, " (as posed in the file)"
    item = item_model or load(item_path, up)
    hs, gs = sockets(m, HAND_SOCKET_RE), sockets(item, GRIP_SOCKET_RE)
    if not hs or not gs:
        raise GeomError("--item needs a hand socket on the hand and a grip socket on the item to place it; "
                        "or export them posed together and use --held.")
    hm, gm_ = hs[sorted(hs)[0]], gs[sorted(gs)[0]]
    placed = item.transformed(_mat_mul(hm, _invert_rigid(gm_)))
    gp = (hm[0][3], hm[1][3], hm[2][3])
    return m, placed, gp, f" (item placed at {sorted(hs)[0]})"


def _validator(path):
    exe = shutil.which("gltf_validator") or shutil.which("gltf-validator")
    if not exe:
        return ("SKIP", "Khronos glTF-Validator not installed (free: github.com/KhronosGroup/glTF-Validator); "
                        "the loader's own index checks passed")
    try:
        p = subprocess.run([exe, path, "-o"], capture_output=True, text=True, timeout=120)
        data = json.loads(p.stdout)
        errs = int(((data.get("issues") or {}).get("numErrors")) or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return ("WARN", f"glTF-Validator could not be run: {e}")
    return ("FAIL", f"glTF-Validator reports {errs} errors") if errs else ("PASS", "glTF-Validator: no errors")


def format_result(r):
    lines = [f"GEOMETRY GATE: {os.path.basename(r['file'] or 'model')} as {r['type']}", f"- {r['info']}"]
    for c in r["checks"]:
        lines.append(f"{c['status']} {c['name']}: {c['detail']}")
        if c["fix"]:
            lines.append(f"     fix: {c['fix']}")
    if r["failed"]:
        lines.append(f"GEOM: FAIL - {', '.join(r['failed'])} (suggested: {r['decision']}; no vision step)")
    else:
        lines.append("GEOM: PASS")
    return lines
