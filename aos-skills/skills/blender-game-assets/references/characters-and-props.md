# Characters and props: from references to a Unity-ready mesh

## 1. Concept first

Nothing is modelled before the references exist and are approved:

- `front.png`, `side.png`, `back.png`: the same character in an A-pose (arms about 45 degrees down, palms down, feet apart), on a plain light grey background. Use an orthographic-looking camera at mid-body height, with the same scale and feet line in all three. Hands are open, and no item is held (items are their own assets).
- `hands.png`: open palm, back of hand, relaxed, fist, and a grip on a cylinder, all the same hand.
- `sheet.md`: height in metres and in heads, shoulder width, hand length, triangle budget, and each held item's handle radius.

They live in `docs/look/concept/<asset>/` (or the art bible's folder). The build and the review (`look --ref`) both read them. The comfyui-game-art skill makes them on the local ComfyUI: Z-Image for the front, then a Qwen-Image-Edit turnaround for side and back. VGAC makes the same sheet when an asset is started with `--until turnaround`.

## 2. Characters

**VGAC humanoid (default).** `vgac.py make --category humanoid --image docs/look/concept/<asset>/front.png --name ...`. VGAC draws the other sides, builds the mesh with Pixal3D four-view (TRELLIS.2 one-picture as an alternative; both MIT) and rigs it with SkinToken. The result is a Unity Humanoid with Mixamo bones, 9 sockets, hit boxes and moves. Limits: finger bones are capped, so hands read as mittens close up. First-person arms therefore use their own asset (`first-person-arms.md`), never the third-person hands.

**MPFB2 (real anatomy, scriptable, never fails).** A free Blender add-on (GPL code; its MakeHuman system assets are CC0, so the output can ship). On this PC MPFB2 2.0.18 and the system assets are installed in the portable Blender 5.2.3 (`F:/Tools/blender-5.2.3-windows-x64/blender.exe`, settings in its `portable` folder); Blender 3.4 cannot run it. Use its Python services, not `bpy.ops.mpfb.*` (operators need a UI context). Tested headless recipe:
```python
from bl_ext.blender_org.mpfb.services.humanservice import HumanService
bm = HumanService.create_human(scale=0.1)          # 1.66 m base human, feet on the ground
HumanService.add_builtin_rig(bm, "mixamo_unity")   # 64 bones, 30 finger bones, mixamorig: names
# or "game_engine" (53 bones, index_01_l style names, 30 finger bones)
```
1. Set the macro sliders (gender, age, muscle, weight, height, proportions) to match `sheet.md` (`create_human(macro_detail_dict=...)`, or the target properties on the basemesh), then add the clothes and hair proxies the concept shows (`HumanService.add_mhclo_asset`) or model them on the base mesh.
2. Decimate to budget (`bgame.py clean`).
3. Add sockets on the hand bones: `bgame.py sockets IN OUT --add hand_r_socket:mixamorig:RightHand --add hand_l_socket:mixamorig:LeftHand` (a bone name may hold a colon; an offset goes last as `:x,y,z`).
4. Export GLB or FBX and run `look geom OUT --type character`. A base human with sockets passes the gate.

**CC0 rigged bases** (Quaternius Universal Base Characters, KayKit): use them only where the project allows ready-made bases, check the licence file in the download, and restyle them to the concept.

**Never**: tubes, eggs or capsules in C# or a Unity scene as the character. A primitive stand-in is named `*_Placeholder` and is listed in the report.

## 3. Held items and props

- Organic or detailed (a trowel with a worn handle, a watering can, a plant pot with moulding): VGAC `prop_rigid` from a concept picture. Then `bgame.py clean` (size and budget) and `bgame.py grip` (the `Grip` socket and handle radius).
- Hard-surface, measured or modular (kit pieces, crates on a grid, collision): Bob when it is installed (`bob-kit-pieces.md`), else script it in bmesh with bevels and arrays.
- Pivot at the base (or at the `Grip` for a hand tool, if the game asks). Real metres, facing Blender -Y.

## 4. Cleaning image-to-3D output

TRELLIS.2, Pixal3D and Hunyuan3D give a dense textured triangle soup:
1. `bgame.py clean IN OUT --size <m> --axis height --facing <where it faces> --tris <budget>`.
2. Holes or torn shells on an untextured shape: add `--remesh 0.005` (this drops the UVs).
3. Look at the render sheet the review step makes. Fused fingers, a melted face or a fused item mean the model goes back to its builder from a better concept, not to Blender.

## 5. MPFB2 setup on this PC (done 2026-12-31)

- MPFB2 2.0.18 and the MakeHuman system assets (CC0) are installed in the portable Blender 5.2.3 at `F:/Tools/blender-5.2.3-windows-x64/`. Its `portable` folder holds that copy's settings and add-ons, so nothing lands on C: and no environment variable is needed. VGAC uses the same copy.
- A project that wants MPFB2 sets `tools.blender.exe` to that `blender.exe` in its AOS settings.
- Check: `blender -b --python-expr "import addon_utils; print([m.__name__ for m in addon_utils.modules() if 'mpfb' in m.__name__])"` lists it.
