# Games that already have VGAC assets, and new Unity projects

## Contents

1. Find out what the game has
2. How a file in the game is tied to a VGAC asset
3. Improve an existing asset and re-send it
4. What a re-import keeps and what it replaces
5. Link a VGAC project to another Unity project
6. Assets from another PC, or with no VGAC project
7. A new Unity project
8. When an old asset is worth redoing

## 1. Find out what the game has

```
vgac.py find-in-unity "D:/Games/MyGame"     # read-only; --no-hash is faster
vgac.py assets <project id>                 # kept steps, Hand off date, Unity import state, failed checks
vgac.py status <asset id>                   # each step's checks
vgac.py result <asset id>                   # files, prefab path, Unity how-to lines
```

`find-in-unity` lists the VGAC projects linked to that folder, every VGAC asset whose files are in `Assets`, the evidence, the files that use each one, and the project's assets that have no files in the game. Also read the game's own notes (`CLAUDE.md`, design docs) for VGAC rules; where they disagree with the live app, trust the app and tell the user.

No project linked but the user says there is one: `vgac.py projects` and match by name, then check with `assets`. Several projects can share one game folder (one per look); each asset belongs to exactly one, and assets cannot be moved between projects.

To see an asset before changing it, open the export's `beauty` render (`GET /api/library/<files.beauty>` of the kept export, or look in the VGAC window).

## 2. How a file in the game is tied to a VGAC asset

| Evidence | What it proves |
|---|---|
| Folder, FBX and prefab are named `<asset name, cut short>_<8 hex>` | The 8 characters are the start of the asset id. The strongest link, and it survives moving the folder |
| The game's FBX is byte for byte a Hand off's FBX | Exactly which version the game holds (`game's FBX:` line) |
| `Assets/VGAC/<Name>/_incoming/vgac_import.done.json` | `source_version` is the export version, `prefab` where it was built. Only after an import into an open Editor; the inbox is always under `Assets/VGAC` even when the prefab is elsewhere |
| `vgac_import.json` still in `_incoming` | Sent but not imported yet: Unity has not had focus |
| The prefab's GUID (its `.meta`) inside `.unity`, `.prefab` or `.asset` files | Where the game uses it (`used by`). An Addressables group counts |

`used by 0 file(s)` does not prove it is unused: code may load it by name (`named in code:`) or by a string built at run time.

## 3. Improve an existing asset and re-send it

First `status`, and look at it. Then take the cheapest route that fixes the problem. A linked project imports into the game **by itself** at the end of every Hand off, so add `--until rig` (or `--until prep`) when the user should see it before it lands, and run `redo --from export` after their yes.

| Change | How | Cost |
|---|---|---|
| Lighter or darker colours | `adjust <a> --stage prep --params '{"tint":20}'` then `resume <a>` | seconds, no card |
| Even out painted-on light | `redo <a> --from prep --params '{"even_finish":true}'` | clean-up and later |
| Real size | `PUT /api/assets/{id} {"size":{"size_m":2.2,"axis":"height"}}`, then `redo <a> --from prep` | clean-up and later |
| Add or drop moves (people only) | `moves <a> --library`, `moves <a> --add ual1:Idle_Talking_Loop`, then `redo <a> --from export` | about a minute each |
| LODs, collision, drive prefab, formats | `redo <a> --from export --params '{"collider":"decompose"}'` | minutes, no card |
| Moving parts, hover | `PUT /api/assets/{id}` with `parts` or `hover`, then `redo <a> --from rig`; parts need points placed in the window | |
| New 3D shape from the same picture | `redo <a> --from mesh` | most of a build |
| New design | `redo <a> --from concept`, or a variant (`POST /api/assets/{id}/variants`) to keep the old one | full build |
| A new weapon or item | `POST /api/assets/{id}/items {"type":"sword"}` | the item is its own build |

Rules:
- **Hand work is at stake.** Paint, reshaping and Touch up edits on a clean-up are not replayed onto a rebuilt one. Check the version's history and ask before `redo --from mesh` or `prep` on a painted asset. Added moves, placed points and a chosen front are carried over.
- `redo` sets the old results of that step and later ones aside; they stay in the history, and `POST /api/versions/{id}/restore` then `/select` brings one back.
- A version made by `adjust`, `refine`, `describe` or a single step run is **not kept** until `POST /api/versions/{id}/select`. The `adjust` and `moves` helpers keep it for you.
- Renaming an asset is safe: its Unity files keep the name from the first Hand off (a VGAC from 2026-12-07 or older makes a second folder instead).
- Changing the category, the Unity folder settings or (with by-folder) the asset's folder still makes a second folder, and the game stays on the old one.

Re-sending without a rebuild (new importer, render pipeline changed, files deleted in the game):

```
vgac.py resend <asset> --dry-run     # where it lands, who uses it, anything that would break
vgac.py resend <asset>               # stops on any CHECK line; --force overrides after the user agrees
```

After it, open the scene that uses the asset and check it. With `state: "sent"`, the user clicks into Unity.

## 4. What a re-import keeps and what it replaces

Importing the same export name into the same folder keeps every GUID, and the prefab's internal ids, so scenes, wrapper prefabs and Addressables stay connected (measured on a humanoid with importer 33).

It **replaces** the VGAC prefab, `.mat`, `.controller`, FBX and textures. Lost: components or children added to the VGAC prefab itself, material tweaks, controller edits, import settings changed by hand. A rebuilt model can also have a different size, triangle count and clip list, so check colliders and any code that names states.

So game code and gameplay components go on the game's own prefab that holds the VGAC prefab as a child, and Animator changes go in an AnimatorOverrideController. When `find-in-unity` shows `LOST ON RE-IMPORT`, move those components to a wrapper first (and say what you moved).

## 5. Link a VGAC project to another Unity project

A VGAC project points at one Unity project at a time.

```
vgac.py project-unity <project id> --unity "D:/Games/NewGame" --unity-folder VGAC
vgac.py resend <asset id>            # once per asset the new game needs
```

Nothing is imported until `resend` or the next Hand off. If the old game still uses this VGAC project, switch back afterwards (`--unity <old path>`), or later builds land in the new one; note the old path and settings before changing them. `--unlink` removes the link. Copying the asset's folder with its `.meta` files between Unity projects by hand also works, but then the new project lacks the importer and `Vgac*` scripts, so prefer `resend`.

A character with items: send the character; its items come with the equipped prefab.

## 6. Assets from another PC, or with no VGAC project

- **Imported while no project was linked** (made here): nothing is in the game yet. Link it (section 5) and `resend`.
- **Files copied in by hand from `exports/`**: the names still carry the id, so `find-in-unity` ties them to the asset. `resend` imports a proper copy at the project's folder; references to the hand-made one must be moved over by hand.
- **`no asset with this id`** (another PC, or deleted): the game's files work as they are, but this VGAC cannot rebuild them. `provenance.json` and `manifest.json` (prompt, look, category, size) exist only in the export folder on the PC that made it; ask for it. To bring the model back under VGAC, make a new asset with the same category and upload the game's FBX as step 3 (`POST /api/assets/{id}/stages/mesh/upload?name=x.fbx`, zip it with its textures), then build on. That gives a new name, so swap references by hand. Moving the whole VGAC library between PCs is the user's job in the app, not yours.

## 7. A new Unity project

1. The project must exist: the user creates it in Unity Hub (6000.0 or newer; a URP template unless they want otherwise), or with their yes run `Unity.exe -batchmode -quit -createProject "<path>"` (Built-in pipeline). Close the Editor or leave it open; both work.
2. Check `ProjectSettings/ProjectVersion.txt`, the pipeline line in `GraphicsSettings.asset`, `activeInputHandler`. Set the pipeline **before** the first import; changing it later means `resend` for every asset.
3. `vgac.py setup --all` should show Unity as ok on this PC.
4. `vgac.py project-create ... --unity <path>` (or `project-unity` for an existing VGAC project).
5. First asset or `resend`, then confirm the prefab opens with no pink material and no console error.
6. The importer adds `Assets/Editor/VgacImport.cs`, `Assets/VgacScripts/`, `Assets/VgacShaders/` as needed. Commit them with the assets.

## 8. When an old asset is worth redoing

Compare the Hand off date (`assets`) with these. Redo only assets the player sees up close or that show the fault; look first.

| Built before | What is better now | Redo from |
|---|---|---|
| 2026-12-02 (people) | Unity keeps the bind pose and socket turn | `export` |
| 2026-12-03 (people) | Painted-on light is evened out by default | `prep` |
| 2026-12-04 | Faces and hair: hair strands keep their colour, faces lit from one side are found, flaps by the eyes folded, no metal sheen near the face | `prep` |
| 2026-12-04 | Stiff shins when walking | `rig` |
| 2026-12-04 | Chest and box lids open onto a hollow inside | `rig` |
| 2026-12-04 (hover) | Hover axes changed (Z is up) and a speed setting: check the asset's `hover` values | `rig` |
| 2026-12-06 (buildings) | Painted-on light is evened out by default | `prep` |
| 2026-12-06 (props, creatures) | The colours follow the picture more often | `prep` |
| 2026-12-07 (people) | Evening the light no longer washes out the face | `prep` |

A newer app may have changed more than this table says; `git log` in the VGAC folder is the record.
