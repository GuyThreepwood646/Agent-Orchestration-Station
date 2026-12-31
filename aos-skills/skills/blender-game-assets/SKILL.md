---
name: blender-game-assets
description: Make and fix real 3D game meshes headless in Blender for Unity - clean up image-to-3D output (VGAC, TRELLIS, Hunyuan), scale and orient, decimate to a triangle budget, rig with finger bones, add hand and grip sockets, build first-person arms with grip poses, and model organic shapes as a quad cage with subdivision. Use for asset-3d items, Blender scripts, bpy, first-person hands or arms, held items that must sit in the hand, characters that came out as primitive shapes, or "the hands look like balloon animals", even without naming Blender.
---

# Game meshes in headless Blender

Blender is the clean-up, rigging and socket step between a generated or modelled mesh and Unity. It is never the place to invent a character's look from nothing: that comes from the concept references.

| File | Open it when |
|---|---|
| `references/first-person-arms.md` | First-person arms or hands, grip poses, held items, sockets, Unity attach and off-hand IK |
| `references/characters-and-props.md` | A character or prop: concept references, VGAC, MPFB2 or CC0 bases, cleaning image-to-3D output |
| `references/bob-kit-pieces.md` | A kit piece, crate, wall, door or collision shape, when Bob is installed (`bob version` runs) |
| `scripts/bgame.py` | Always: the headless helper (`-h` lists the commands) |

## Rules under AOS
- Characters, hands, arms and grips are never engine primitives or C# meshes. Build them here from references, or from a VGAC or MPFB2 base.
- Read the references first: `docs/look/concept/<asset>/` (`front.png`, `side.png`, `back.png`, `hands.png`, `sheet.md`) or the folder the art bible names. Missing: report it as a finding; for a primitive stand-in, name it `*_Placeholder`.
- Run `"$AOS_BLENDER_EXE" -b --factory-startup --python <skill>/scripts/bgame.py -- <command>` (AOS sets the variable). Each command prints a `RESULT:` JSON line: quote it in the report.
- Put sources, scripts and exports in the repo (`art/source/<asset>/`, `.blend` and `.py`); exports go where the game keeps models.
- Check the triangle count against `sheet.md` and leave unweighted vertices at 0. Follow the review steps the item names.

## What a mesh needs before you start

| Input | Why | Where |
|---|---|---|
| Turnaround: front, side, back in A-pose, one scale, one feet line | Silhouette and proportions | `docs/look/concept/<asset>/` |
| Hand sheet: open palm, back, relaxed, fist, grip on a cylinder | Finger lengths, knuckle line, thumb base | `hands.png` |
| Proportion sheet in head units (height 7 to 8 heads realistic, 4 to 6 stylised; shoulders 2 heads; hand length about 0.75 head) | Numbers to place joints | `sheet.md` |
| Real size in metres | Scale | `sheet.md` or the game's tuning file |
| Triangle budget (mobile: character 5k, prop 1k; PC: 20k and 5k; first-person arms 8k to 15k) | Decimation target | `sheet.md` |
| Handle radius for every held item | Grip class and pose | `sheet.md` |

Without the references, Blender-only modelling produces tubes and eggs. Stop and report the missing input; do not guess a look.

## Routes (choose by asset)

| Asset | Route | Blender's part |
|---|---|---|
| Humanoid character | VGAC `humanoid` from the approved `front.png` (Pixal3D four-view mesh, SkinToken rig, Mixamo bones, sockets) | None, or `clean` and `sockets` on its FBX |
| Human with real anatomy, or VGAC fails twice | MPFB2 base in Blender (`references/characters-and-props.md`) | All of it |
| First-person arms | MPFB2 arms, or `bgame.py arms` (skin-modifier quad cage with subdivision) | All of it: `references/first-person-arms.md` |
| Held item, organic or detailed | VGAC `prop_rigid` from a concept | `clean`, then `grip` |
| Hard-surface or measured prop, kit piece, collision | Bob, if installed (`references/bob-kit-pieces.md`); else script it here (bmesh, bevel, arrays) | All of it, or `soften` and `real-size-uv` on Bob's GLB |
| Mesh from TRELLIS, Hunyuan or elsewhere | | `clean` (scale, facing, floor, budget), then sockets |

## Workflow: the helper's commands (`scripts/bgame.py`, Blender 3.4 or newer, tested on 3.4.1 and 5.2.3)

```
bgame.py info IN                                    # triangles, size, bones, sockets, actions
bgame.py clean IN OUT --size 1.8 --axis height --facing -y --tris 20000 [--remesh 0.01]
bgame.py sockets IN OUT --add Socket_Hand_R:mixamorig:RightHand:0,0.08,0.03
bgame.py grip IN OUT --point 0,0,0.12 --axis 0,0,1 --forward 0,-1,0 --radius 0.016
bgame.py arms OUT.fbx --hand-length 0.19 --tris 12000     # writes .fbx, .glb and .blend
bgame.py pose-grip ARMS.blend OUT.fbx --radius 0.03      # one more grip action
```

- Axes: the model faces Blender -Y (the Front view sees its face). FBX (-Z forward, Y up, FBX_SCALE_ALL) and GLB then arrive facing Unity +Z at scale 1. Pivot at the feet or base.
- `--remesh` welds a torn generated mesh but drops UVs and textures; use it on untextured shapes only, or rebake.
- `clean` uses Decimate (collapse); textured VGAC output keeps its UVs.

## Following the game's look: `soften` and `real-size-uv`

Both read `modelling` in `docs/look/style.json` (found above IN or the current folder; else `--style`). Run them on hard-surface props and kit pieces after modelling or `clean`, and before rigging or sockets.

```
bgame.py soften IN OUT --kind prop      # --tris N overrides the record's max_tris
bgame.py real-size-uv IN OUT            # one texture unit per texel_m, for tiling materials
```

- `soften` bevels each loose part by its own size (within `edge_radius`), shades as `shading` says and keeps sharp edges. To stay under the limit it uses fewer bevel segments, then leaves the smallest parts sharp; a mesh already over the limit is decimated first.
- `soften` does nothing when `edges` is `hard` or the look is Low-poly or Retro 64. `real-size-uv` does nothing only for those two looks, which rely on palette or tiny textures; other hard-edged looks get it, since even texel density helps them too.
- `real-size-uv` replaces the first UV set, so it skips image-textured meshes (VGAC output). Flat regions and gentle curves stay one island, each at real size; islands may pass 0 to 1, so the material must tile.

## Recipes in plain bpy

- Import: `bpy.ops.import_scene.gltf(filepath=...)`, `bpy.ops.import_scene.fbx(filepath=..., automatic_bone_orientation=True)`, `bpy.ops.wm.obj_import(filepath=...)`. Delete the importer's `glTF_not_exported` collection before export.
- Budget: Decimate modifier `COLLAPSE`, `ratio = budget / current`, applied before the Armature modifier (`bpy.ops.object.modifier_move_to_index(modifier=..., index=0)`).
- Socket: an empty with `parent = rig`, `parent_type = "BONE"`, `parent_bone = "<bone>"`, `matrix_parent_inverse = Identity`; its location is in the bone's axes from the bone's tail. Never apply a rotation to an empty: it loses the turn.
- Weights: automatic weights (`parent_set(type="ARMATURE_AUTO")`) fail on small or self-touching meshes ("Bone Heat Weighting: failed"). Then use nearest-bone weights (`weight_by_nearest_bone` in `bgame.py`).
- Export: `export_scene.fbx(apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", add_leaf_bones=False, use_armature_deform_only=True, bake_anim_use_all_actions=True)`; `export_scene.gltf(export_format="GLB", export_yup=True, export_apply=True)`.
- Organic shape from scratch: build a skin-modifier skeleton (vertices at the joints from the proportion sheet, a radius per vertex from the turnaround widths, one root per separate part), add Subdivision level 2, apply both. This gives a clean quad cage that rigs well. Then sculpt or shape-key the silhouette against the turnaround (load the references as background images in a camera). `bgame.py arms` shows the whole pattern.

## Report
Per asset: the `RESULT:` line (triangles, size, bones, sockets, actions), files written, the references used, and the review steps. Also anything left a placeholder, and what you did not check in Unity.
