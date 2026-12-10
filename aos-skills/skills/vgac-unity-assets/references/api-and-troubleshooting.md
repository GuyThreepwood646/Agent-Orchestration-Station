# VGAC API, settings and troubleshooting

Base URL `http://127.0.0.1:8765`, JSON everywhere, ids are uuid strings. The full contract is `docs/API.md` in the VGAC folder (search it rather than reading it whole). The backend refuses requests that carry a foreign `Origin` header: call it from scripts or curl, not from a web page.

## Contents

1. Objects you will see
2. The calls that matter
3. Step settings (params)
4. Checks: reading and fixing them
5. Common situations and what to do
6. Things never to do

## 1. Objects

- **Project**: `{id, name, style_lock {preset, prompt_block, model, loras, palette, negative, rules}, platform_target, unity_project_path, unity_settings {folder, by_type, by_folder, preview_scene}}`.
- **Asset**: `{id, project_id, name, category, style_preset, platform_target, prompt, parts, size, make_it_move, movement, hover, hair, equipment, held_item, selected {stage: version id}, stages {stage: [Version]}, autopilot}`.
- **Stages in order**: `concept` (1 Describe), `turnaround` (2 Check all sides), `mesh` (3 Build the 3D model), `prep` (4 Clean up), `rig` (5 Make it move), `export` (6 Hand off). `material` assets skip `turnaround`; still props skip `rig`.
- **Version**: `{id, stage, parent_version_id, status: queued|running|done|error|rejected, params, resolved, files {key: library path}, metrics {checks [...], ...}, selected, error}`. Files are served at `GET /api/library/<path>`.
- **Autopilot state**: `{status: idle|running|paused|done|error, stage, reason, stages_done, until_stage, stop_on, stage_params, stopped_by_user}`.
- **Job**: `{id, instance: a|b|host, status, progress 0..1, message, error}`.

## 2. Calls

Reference: `GET /api/health`, `/api/setup` (`?refresh=1`), `/api/categories`, `/api/style-presets`, `/api/platforms`, `/api/stages` (every step's settings with ranges and help), `/api/models` (picture models), `/api/suggest?category=&style=&platform=` and `/api/stages?category=` (time estimates), `/api/check-tiers`, `/api/item-words`.

Projects: `GET|POST /api/projects`, `GET|PUT /api/projects/{id}` (PUT is partial, but `style_lock` is replaced whole). Do not DELETE.

Assets:
- `POST /api/projects/{pid}/assets` `{name, category, style_preset, prompt, platform_target?, image?, items?: separate|keep, make_it_move?, size? {size_m, axis}, movement?, hover?, parts? [{name, kind: separate|sway}], hair?: model|library, folder_id?}`. With `image` (a `data:image/png;base64,...` string) the answer also holds `upload {job, version}` and step 1 is the picture. `features: [{role: face|body|outfit|other, image}]` (up to 6; not for material, environment or foliage) combines several photos of one subject into the step 1 picture.
- `GET /api/projects/{pid}/assets`; `GET /api/assets/{id}`; `PUT /api/assets/{id}` (name, prompt, category, size, parts, make_it_move, movement, hover, platform_target, folder_id). Renaming moves its next Unity import to a new folder.
- `hover {bob_x, bob_y, bob_z, tilt, circle, speed}`, each 0 to 1 except `circle`; `bob_z` is up and down, `bob_y` forward and back.
- `build {shows: part|whole, drawing: bool, what?, details?}` with `image`: draw the whole subject from part of it or from a drawing, only where `GET /api/categories` `complete` lists the look.
- `POST /api/assets/{aid}/variants {change, name?}`.

Building:
- `POST /api/assets/{aid}/autopilot {until_stage?, stop_on?: block|warn|never, stage_params? {stage: params}, from_stage?, fix? {stage, params, op?: refine, instruction?}}`. Re-posting with no body resumes a paused build and keeps stored settings.
- `GET /api/assets/{aid}/autopilot`; `POST /api/assets/{aid}/autopilot/stop` (only for builds you started).
- `POST /api/assets/{aid}/stages/{stage}/run {parent_version_id?, params?, count?}`: one step by hand (concept may make up to 4).
- `POST /api/versions/{vid}/refine {instruction, view?|views?, mask_png?}`: change a picture in words (steps 1 and 2; one-picture TRELLIS builds at step 3).
- `POST /api/versions/{vid}/adjust {params}`: same step, new settings.
- `POST /api/versions/{vid}/select` (keep), `/reject`, `/restore`. Versions from adjust, refine, describe or a single run are not kept until selected.
- `POST /api/versions/{vid}/describe {instruction, mask_png, view}` on a clean-up: change a marked area in words (the window is easier: it makes the mask).
- `POST /api/versions/{vid}/read-change {text}` on a done prep or rig version: what a typed change would do, without doing it.

Items, moves, Unity:
- `GET /api/assets/{aid}/items`; `POST /api/assets/{aid}/items {type?|description?|item_asset_id?, socket?, build: true}`.
- `GET /api/moves/library`; `GET /api/assets/{aid}/moves`; `POST /api/assets/{aid}/moves {add?: [clip ids], remove?: [names], copy_from?: asset id}` (people only; the new skeleton version is kept, the Hand off is not remade).
- `POST /api/versions/{export vid}/send-to-unity` (202, a job): import a finished asset into the project's Unity project again.
- `POST /api/assets/{aid}/stages/mesh/upload?name=<file>` with the raw model file as the body (`application/octet-stream`): the user's own model replaces step 3.
- `GET /api/gallery`: every finished asset with its export version, delivered folder, FBX and GLB.

Watching: poll `GET /api/assets/{aid}` (or the helper's `wait`) every 15 to 30 seconds; `WS /api/ws/events` pushes job and version events if you need them live.

## 3. Step settings

Pass them as `stage_params` when starting the build, or with `vgac.py redo --from <stage> --params`. Only set what you have a reason to change; the recipe chooses good defaults per look, category and platform.

| Step | Settings worth knowing |
|---|---|
| concept | `seed`, `model` (picture model id), `prompt_override` |
| turnaround | `views`, `turn_method` (`standard`; `sheet` for people; `shadow_free` for solid objects), `auto_reroll` |
| mesh | `builder` (`pixal3d` four-view, default for people; `trellis2` one-picture), `engine` (`trellis`; `hy3d` adds licence conditions), `target_faces`, `texture_size`, `input_view` (`concept`, `front`, `quarter`), `seed` |
| prep | `size_m`, `face_yaw` (turn the front), `symmetric`, `pivot` (`base` or `center`), `smooth_angle`, `delight` (`auto` or remove painted-on shadows), `even_finish` (even out light on the finished colours; left empty it is on for `humanoid` and `environment`, off for the rest), `tint` (-50 to 50 in tens: lighter or darker; changing only this takes seconds, needs no card and keeps painted work) |
| rig | `template` (`auto`, `mixamo`, `generic`, `none`), `bend_test` |
| export | `lods` (ratios, e.g. `[0.5, 0.25, 0.1]`), `collider` (`auto`, `hull`, `decompose`, `mesh`, `none`), `collider_max_parts` (1 to 32), `formats` (`fbx`, `glb`), `unity`, `clips_library` (`ual1`, `ual2`, `none`), `drive_prefab` (vehicles), `sprites`, `sprite_directions`, `sprite_size` |

`GET /api/stages` gives the live list with ranges; a value out of range is a 400 with a plain sentence.

## 4. Checks

Each version's `metrics.checks` entry: `{id, passed, severity: block|warn, tier: likely|look|advice, message, help, fix?}`.

- `severity: block` stops the autopilot (with `stop_on: block`). `warn` never stops it.
- `tier: likely` is probably a real defect; `look` needs eyes on the picture or model; `advice` is minor or a near miss (within 5 percent of its limit).
- `fix {stage, params}` (or `{stage: concept, op: refine, instruction}`) is the app's own remedy. Apply it once with `vgac.py resume <asset> --fix-stage ... --fix-params ...`; if the same check fails again, stop and show the user rather than looping.
- New warnings: `see_through` (holes in a building's walls or roof: rebuild step 3 with another seed; an open railing can set it off), `hair_grows_from_skin` (rebuild step 3 or paint by hand), `face_after_light` (evening the light changed the face: `redo --from prep` with `even_finish: false`), `model_whole` (torn or melted model).
- "not measured" checks, and the notes `paint_even`, `wheels_left` and `views_even`, are not failures.
- A non-humanoid step 2 view that fails only the colour check by far is kept as drawn and stays flagged (`redraw_skipped`); that is expected, not a reason to redo.

Common checks: `triangle_budget`, `manifold`, `watertight` (mesh health); `silhouette_iou` (3D model matches the picture); `one_subject`, `in_frame`, `big_enough`, `arms_away` (step 1 picture ready for 3D; fix is a redraw); `texture_sharp`, `texture_colour_matches_picture`; `weight_coverage`, bend tests (rig); `lod_outline_kept_LOD<n>`; `openings_clear` (collision fills a doorway; fix `collider: decompose`); `item_clear_of_body` (fix "Fit it for me"); `added_moves`.

## 5. Situations

| You see | Do |
|---|---|
| `health` does not answer | VGAC is not running; ask the user to start it (`VGAC.exe`). Do not start the backend another way |
| A job message "Starting the graphics engine on <card> (about a minute)" | Normal; wait |
| A job waiting long with "Waiting for <card> to be turned back on" or a held job on low memory | A card is off or RAM is below the floor; tell the user (System page). Do not change card settings yourself |
| A job waiting while `health` shows `busy_outside: true` | Another program is using the card; the job runs when it frees. Wait |
| Autopilot paused with a point-marking request (moving parts, body marks) | The user does it in the VGAC window, or resume to carry on without it |
| Autopilot `error` | Read the failed version's `error`; one retry of that step (`redo --from <stage>`) is fine; twice the same error means stop and report. `GET /api/report?job_id=<id>` gives a pasteable report with the log tail |
| Step 3 out of GPU memory on a busy subject | Simplify the prompt (fewer loose thin parts) and redo from concept |
| The model faces sideways or backwards | Redo from prep; if the picture itself is angled, redo from concept with a clearer front view |
| Colours too dark or too light overall | Redo from prep with `{"tint": 20}` (or negative); fast, no card |
| Shadows or highlights painted into the colours | Redo from prep with `even_finish: true` (already the default for people and buildings); a face can keep a little side shading |
| A building has holes you can see through | Redo from mesh (new seed) |
| Wrong size in the game | Set `size` on the asset (`PUT /api/assets/{id} {size: {size_m, axis}}`) and redo from prep |
| Character not Humanoid in Unity (`humanoidValid: false`) | Redo from rig; report if it persists |
| A weapon fused into the hand | The item was kept in the picture: make a variant or redo from concept with `items: separate` and the item named |
| `unity_project_import.state: "sent"` and nothing appears | The Editor is open: click into Unity, or Tools > VGAC > Import pending assets |
| Autopilot paused right after step 1 drew a whole subject from a partial picture or a sketch | By design: show the user the drawn picture; resume only on their yes |
| `unity_project_import.ok: false` with "not compile" | The game project has compile errors; Unity cannot run the importer until they are fixed |
| Pink materials | The pipeline changed after import; `resend` |
| Two copies of an asset in the game | It was renamed or the Unity folder settings changed; `find-in-unity` shows which one the game uses (`existing-projects.md`) |
| Known rough edges | Very busy pictures can fail at step 3; on buildings some real lights (displays, marquees) can stay dark, and with no free card fewer lights glow; library hair and hover are not yet verified in a real game project (`docs/KNOWN-ISSUES.md`) |

## 6. Never

- Never delete projects, assets or versions, and never stop, cancel or restart work you did not start: the user or another agent may be using VGAC.
- Never restart the backend, ComfyUI or the graphics cards, change card settings, or kill VGAC processes. If something is stuck, report `health` and the job message.
- Never edit VGAC's own files (`backend/`, `local/machine.json`, `library/`) from a game project session.
- Never hand-copy files into `Assets/VGAC/<Name>/_incoming/`; that is the importer's inbox.
- Never accept model licence terms or download model sets for the user; those ask the user to type a confirmation in the window.
