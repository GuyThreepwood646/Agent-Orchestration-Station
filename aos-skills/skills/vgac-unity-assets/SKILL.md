---
name: vgac-unity-assets
description: Make, change and wire 3D game assets into Unity with the user's local Video Game Asset Creator (VGAC, free Windows app on http://127.0.0.1:8765). Covers plan, prompt, build, fix checks, link projects, re-import, set up prefabs and Animators. Use whenever a Unity game needs a character, creature, enemy, NPC, weapon, item, prop, vehicle, building, plant or tileable texture, or the user says 'make me a model of', 'generate the art for', 'we need 3D assets', 'use VGAC', 'put a knight in the scene', 'replace the placeholder cubes', 'give the player a sword', even without naming VGAC. Also for assets that already exist, such as 'we already made some assets', 'link my Unity project', 'update the knight we made', 'redo the chest', 'add moves to our character', 'send it to Unity again', or a project with Assets/VGAC, VgacImport.cs or folders named like Name_1a2b3c4d.
---

# Game assets with VGAC, into Unity

VGAC turns one sentence (or one picture) into a textured, sized, rigged and animated 3D asset with LODs, collision, attachment sockets and a ready Unity prefab. It runs entirely on the user's PC, costs nothing per asset, and takes about 10 to 30 minutes of GPU time per asset. You drive it through its HTTP API; the user can watch and steer the same assets in the VGAC window at the same time.

Read this file first. Open a reference only when the task reaches it:

| File | Open it when |
|---|---|
| `references/existing-projects.md` | The game already has VGAC assets, a project needs linking or relinking, an asset is to be changed and re-sent, or the Unity project is new |
| `references/prompting-and-categories.md` | Choosing a category, look or platform, writing prompts, starting from a picture, making families of matching assets |
| `references/unity-integration.md` | The asset is finished and has to work in the game: prefab layout, Animator, sockets, hit boxes, colliders, materials, scripts |
| `references/api-and-troubleshooting.md` | A call the helper script does not cover, a paused or failed build, a check you do not understand |
| `scripts/vgac.py` | Always: the helper for every routine call (stdlib Python, no install) |

Run the helper as `python -X utf8 "<skill dir>/scripts/vgac.py" <command>`. `-h` lists the commands.

## Rules when unattended
AOS sessions cannot ask anyone: decide from the design brief and code, note the assumption, and report what is missing as a finding.
- The assets the item names are agreed: build those and no others, without waiting for a yes.
- VGAC not running, or a check only a person can clear: stop that asset and report it.

## Workflow 1: before anything: is VGAC there and ready?

1. `vgac.py health`. `ok: true` and both cards `reachable` (or one card, on a one-card PC) means go.
   - Not answering: VGAC is not running. Ask the user to open VGAC (double-click `VGAC.exe` in its install folder), or run `VGAC.exe --start` from that folder yourself if they agree. Never start the backend with a bare `uvicorn` or `run.ps1`: the tray launcher must own it.
   - A card `reachable: false`: VGAC starts its engines on demand when a step needs them. Wait; do not start ComfyUI yourself. `busy_outside: true` means another program is using the card; jobs wait for it. Leave it alone.
2. `vgac.py setup` (`--all` lists every check, including Unity, Blender and the animation packs). Any `fail` line blocks some steps; tell the user the line and its FIX, which they do in VGAC's **System** page. Unity missing is only a warning: FBX and GLB are still made, but no prefab.
3. Read the Unity project: version (`ProjectSettings/ProjectVersion.txt`; the importer needs 6000.0 or newer), render pipeline (the `m_CustomRenderPipeline` line in `ProjectSettings/GraphicsSettings.asset`: empty means Built-in, else follow the asset to URP or HDRP; the importer handles all three), input system (`activeInputHandler` in `ProjectSettings/ProjectSettings.asset`: 0 old, 1 new, 2 both), assembly definitions (`*.asmdef` under `Assets`), and the existing characters, controllers and art folders.
4. Is the Unity Editor open on that project? `Temp/UnityLockfile` exists in the project folder while it is. That decides how imports arrive (section 6).

## Workflow 2: plan the asset list before making anything

Each asset costs real GPU minutes, and the cards run one job at a time. A plan the user agrees with first saves hours.

1. **Read the game.** Genre, camera (first or third person, top-down; when the docs and the code disagree, ask), how many characters are on screen at once, target devices, existing art. A top-down mobile game or a crowd of 30 or more characters needs Mobile low budgets; a third-person PC game with a few characters can take PC mid; High is for close-up heroes.
2. **Look for what already exists** before spending GPU time: `vgac.py find-in-unity <game folder>` shows the linked VGAC projects, what the game already holds and where it is used; `vgac.py assets <project id>` lists what was made, and the game's own model folders may hold a usable bin or crate. Reuse first.
3. **Write the list** as a table: asset name, what the game uses it for, category, size in metres, moves it needs, items it holds, where it lands in Unity. Map gameplay roles to categories with the table in `references/prompting-and-categories.md`.
4. **One VGAC project per game.** The project fixes the look and platform for every asset in it, which is what makes a set match, and its Unity settings fix where every asset lands. Reuse the game's project every time; never make a second one for a batch, a category or a test. Under AOS the project is pinned for you (`AOS_VGAC_PROJECT`), and the helper refuses any other.
5. **Order:** make one representative asset first (the hero or the most common enemy), check it in Unity with the user, then queue the rest. Problems with look, scale or animation show on the first one.
6. **Show the plan to the user** and get a yes before queueing more than two or three builds. A request that names the assets is a yes for those assets, but still show the table (category, size, items) before building, because those choices are yours. Count builds, not assets: every carried item is its own build. Say the time: about 15 to 30 minutes per build, one after another.
7. **Replacing an existing character or prop**: VGAC makes a new prefab beside the old one; it never touches the game's own prefabs. Swap it in by hand (keep the old prefab's gameplay components, replace the model child and Animator) and tell the user what you changed.

## Workflow 3: set up the VGAC project

```
vgac.py looks                                   # look ids, platforms, categories
vgac.py projects                                # reuse the game's project if it exists
vgac.py project-create --name "<Game name>" --look painted --platform pc_mid \
    --unity "D:/Games/MyGame" --unity-folder "Game/Art" --by-folder --no-by-type
vgac.py folders <project id> --add Characters Creatures Props Items Buildings
```

**Land assets where the game keeps its art, sorted into folders, once.** Point `--unity-folder` at the game's own art folder (read `Assets` first: `Game/Art` with `Characters/`, `Props/` and so on) and turn on `--by-folder`. Then make one project folder per category folder the game already has, named exactly like it, and give every asset its folder with `make --folder <name>`. The asset lands at `Assets/<unity folder>/<folder>/<Name>_<id8>/`, ready for the game to use: nothing is moved or copied afterwards, which is what makes duplicates. Choose the folder by what the asset is in the game (a creature in `Fauna`, a pickup in `Items`), not by its VGAC category. Add a folder (`--new-folder`) only when none fits, and say so.

- **Look** (`painted`, `cel`, `retro64`, `lowpoly_flat`, `realistic_pbr`, `clay`): pick from the game's existing art or the user's words. Ask when there is no art and no hint; it cannot be changed per asset without breaking the set.
- **Platform** (`mobile_low` 5k triangles a character and 1k a prop at 1024 px textures; `pc_mid` 20k and 5k at 2048; `high` 60k and 20k at 4096).
- **`--unity`** associates the Unity project (the folder holding `Assets` and `ProjectSettings`). Every finished asset is then imported into it. `--unity-folder` is the folder under `Assets` (default `VGAC`; never `Editor` or `Resources`), `--by-type` adds `Characters/`, `Creatures/`, `Props/`, `Vehicles/`, `Environment/`.
- `--rule "<words>"` adds words to every picture prompt (a recurring palette or motif). Use sparingly.
- An asset made without a folder, or in the wrong one: `vgac.py asset-folder <asset> --folder <name>`, then move its Unity folder (with the `.meta`) to the place it prints, in Unity or with `git mv`, so the next import overwrites it rather than making a copy.
- For an existing project: `vgac.py project-unity <project id> [--unity <path> | --unlink] [--unity-folder <folder>] [--[no-]by-type] [--[no-]by-folder] [--[no-]showcase]`. Settings change only future imports, and moving the folder duplicates assets the game already has.

Changing an asset that is already in a game, or joining a game to assets made earlier: follow `references/existing-projects.md`, not sections 4 to 6 alone. Do not rename such an asset, and run `vgac.py resend <asset> --dry-run` before anything lands.

The association writes into the Unity project: `Assets/Editor/VgacImport.cs` (the importer), `Assets/VgacScripts/` (spring bones, vehicle drive) and `Assets/VgacShaders/` (hair), all MIT. Tell the user this before the first import into a project that has none of them. These scripts compile into Unity's default assemblies; game code inside an `.asmdef` cannot reference `VgacSpringBones` or `VgacDrive` by type. Usually nothing needs to (they configure themselves); if game code must, add an asmdef for `Assets/VgacScripts` and reference it.

## Workflow 4: make each asset

```
vgac.py make --project <id> --folder Characters --name "Goblin Raider" --category humanoid \
    --prompt "A wiry green goblin raider in patched brown leather armour with a bone necklace and a red headband"
vgac.py wait <asset id>                 # prints progress; returns when done, paused or failed
vgac.py result <asset id>               # files, delivered folder, Unity prefab, how-to lines, failed checks
```

`make` creates the asset and starts the **autopilot**: Describe, Check all sides, Build the 3D model, Clean up, Make it move, Hand off. It keeps each result whose checks pass and pauses only on a failed check it cannot accept (`--stop-on block`, the default).

Rules that matter for results (detail in `references/prompting-and-categories.md`):

- **One subject, one sentence**: what it is, two or three visible features, the colours. No pose, background, camera, lighting or style words: the category adds the pose and plain grey studio setup, and the look adds the style.
- **Carried items: check the words first.** `vgac.py item-check --category humanoid --prompt "<prompt>"`. Items it recognises (sword, dagger, axe, mace, bow, crossbow, quiver, shield, staff, wand, spear, backpack, bag, satchel, hat, helmet, crown, lantern, torch) are taken out of the picture, made as linked assets automatically after the character (no extra call), and attached at their socket, with an `(equipped)` prefab beside the bare one. Anything else carried (a trash grabber, a guitar, a fishing rod, a garden trowel) is NOT recognised: never let VGAC paint it into the hand. Leave it out of the prompt and make it as its own `prop_rigid` asset. Then a Blender step gives it a `Grip` socket on its handle (`blender-game-assets` skill, `bgame.py grip`, with the handle radius), and Unity attaches it to `Socket_Hand_R` by lining up `Grip` with the socket. No hand-set offsets: its pivot is at its base, not its grip. Hand close-ups and first-person arms are their own asset (finger bones here are capped): see `blender-game-assets/references/first-person-arms.md`. `--items keep` welds recognised items into the body on purpose.
- **Pick the category by how it must move in the game**, not by what it looks like: a statue of a knight is `prop_rigid`; a door that opens is `prop_articulated`; a car that drives is `vehicle` with `--movement wheels`.
- **Set the real size** when the category default is wrong: `--size 0.3` for a 30 cm potion bottle, `--size 2.4 --size-axis height` for an ogre. Defaults: person 1.8 m tall, solid object 0.6 m, vehicle 4.5 m long.
- **Moving parts need a person.** A `prop_articulated` asset (`--parts '[{"name":"lid","kind":"separate"}]'`) or a vehicle's wheels pause at step 5 until someone clicks each part in the VGAC window. Plan that hand-off with the user, or choose `prop_rigid` when the part does not need to move in the game.
- **From a picture**: `--image path.png`. One subject on a plain background, whole body in view. When the game has approved concept references (`docs/look/concept/<asset>/front.png`, or the art bible's folder), always start from that front picture: then the build and the review compare with the same sheet. `--until turnaround` stops after the A-pose sheet so it can be approved before GPU time goes into the mesh. The prompt can then be empty or describe it. Several photos, a partial picture or a sketch: see `references/prompting-and-categories.md` section 4.
- **Still or moving**: solid objects and buildings stay still (no skeleton, step 5 skipped) unless `--make-it-move`; creatures and people always get a skeleton.

Start several assets in a row if the plan is agreed: their jobs queue per card and run in turn. More than about six at once only lengthens the wait for the first; keep one or two ahead of what the user is reviewing.

## Quality bar (step 5): review before you call it done

`vgac.py status <asset>` lists each step's kept version and its failed checks with `severity` (`block` stops the build, `warn` does not), `tier` (`likely` real problem, `look` judge by eye, `advice` minor) and, often, a ready `fix`.

1. **Paused build:** read `autopilot.reason`. If a check carries a `fix`, apply it with `vgac.py resume <asset> --fix-stage <stage> --fix-params '<json>'` (add `--instruction "<text>"` for a picture redraw fix). With no fix, or a fix that already failed once, show the user the reason; plain `vgac.py resume <asset>` accepts the result as it is.
2. **Pauses that need a person:** "Mark these moving parts in step 5 (one click on each piece)" and similar point-placing requests are done by the user in the VGAC window (asset page, step 5). Ask them, or resume to carry on without the moving parts.
3. **Look at it.** Every export has `beauty` (a studio render). Open it with the Read tool and send it to the user. Look for: wrong facing, missing limbs, a weapon fused to the hand, baked shadows, the wrong size against the game's other assets.
4. **Redo a step** when the look is wrong: `vgac.py redo <asset> --from concept` rebuilds from a fresh picture; `--from mesh` rebuilds only the 3D model; settings per step with `--params '<json>'` (keys in `references/api-and-troubleshooting.md`), `--until rig` to look before it is imported. Small changes to the picture ("make the helmet open-faced") are better done by the user with **Change something** in the window, or through `POST /api/versions/{vid}/refine`.
5. **`warn` checks of tier `advice`** (an LOD lost 3 percent of its outline, a near miss) do not need action. Mention them, do not chase them. Checks the helper marks `note` never stop a build and need no action.

Never delete projects or assets, stop other builds, restart the backend or restart ComfyUI from a skill session: the user (or another agent) may have work running. If something is stuck, show `vgac.py health` and ask.

## Workflow 6: put it in the game

When the project has a Unity project, Hand off imports the asset itself:

- **Unity Editor closed:** VGAC runs Unity in batch mode; `result` shows `unity_project_import.ok: true` and the prefab path.
- **Unity Editor open** (`Temp/UnityLockfile` exists): the files wait in `Assets/VGAC/<Name>/_incoming/` (`state: "sent"`) and import when Unity gets focus, or via **Tools > VGAC > Import pending assets**. Tell the user to click into Unity.
- **No Unity project set:** copy nothing by hand into `Assets` from `exports/`; associate the project (`project-unity`) and run `vgac.py resend <asset>` instead, so the importer builds the prefab, Avatar, controller and materials.

If a Unity MCP server is connected to the Editor, use it to run **Tools > VGAC > Import pending assets**, place the prefab and enter Play mode for the checks; otherwise ask the user to switch to Unity.

Then follow `references/unity-integration.md`. The short version:

- Use the **`.prefab`**, never the `.fbx` beside it (the FBX shows its collision mesh as a white block).
- Rigged assets have an Animator with a **`Speed`** float (metres per second; clips are in place, root motion off, so your script moves the transform; a game that moves faster than the run clip needs the recipe in the reference), triggers **`Attack`, `Jump`, `Hit`, `Die`**, and for added moves a trigger or bool named after the move in PascalCase. `result` prints the exact lines as `unity_howto`.
- People are **Humanoid** (Mixamo bone names): any Humanoid animation from the user's other packs retargets to them.
- Held items go under **`Socket_Hand_R`** and friends; hit boxes are **trigger colliders on the bones** and need a Rigidbody somewhere in the pair to fire events.
- Props carry convex collision under a `Colliders` child; characters get a capsule on the root as their movement shape.
- `+Z` is the front of every asset; the pivot is at the feet or base; the scale is real metres.

Write game code against these names, then press Play and check: it stands on the ground, faces forward, walks without sliding at the speed you set, and its triggers fire.

## 7. Report back

Tell the user, per asset: what was made, where the prefab is, which checks failed and what you did about each, what you did not verify (for example "not seen in Play mode"), and send the beauty render (with SendUserFile where that tool exists, else give the path). Name anything that needs their hands in the VGAC window.

## Licences, in one line each

What VGAC makes with its default models can be sold in a game; the files copied into Unity are MIT. Choosing the Hunyuan3D builder or the Anima picture model adds conditions (`docs/USING-YOUR-ASSETS.md` in the VGAC folder). Each export's `provenance.json` lists every model used. A real person's likeness, trademarks and named characters are the user's to clear: do not make a recognisable real person or a copyrighted character without the user confirming they hold the rights.
