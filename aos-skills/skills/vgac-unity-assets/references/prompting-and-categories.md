# Choosing what to make, and describing it so it builds well

## Contents

1. Game role to category
2. Looks and platforms
3. Writing the prompt
4. Starting from a picture or a model
5. Size
6. Families that match: variants, rules, items
7. Moves: what each category gets, and adding more
8. What VGAC does not make (plan around it)

## 1. Game role to category

The category decides the skeleton, the moves, the collision, the default size and the Unity folder. Choose by how the thing must behave in the game.

| Game role | Category | What the game gets |
|---|---|---|
| Player, NPC, humanoid enemy, robot that walks on two legs | `humanoid` | Unity Humanoid (Mixamo names), idle, walk, run, attack, jump, hit, death and about 80 library moves, 9 sockets (hands, forearms, back, hips, head, chest), 13 trigger hit boxes, a movement capsule |
| Wolf, horse, dog, boar, four-legged monster | `quadruped` | Generic rig, idle, walk, run and creature clips when the animal clips pack is installed, hit boxes |
| Spider, crab, insect, many-legged monster | `multileg` | Generic rig, made-by-rule gait |
| Bird, bat, dragon, flying enemy | `winged` | Generic rig; idle, walk, flap, glide, take-off, land, attack, hit, death; Animator has a `Flying` bool |
| Snake, eel, fish, worm | `serpent` | Generic rig, travelling-wave moves; sized by length |
| Pickup, weapon, tool, furniture, debris, collectible | `prop_rigid` | Static mesh, convex collision (or several shapes), LODs; no moves unless `--make-it-move` |
| Chest with a lid, door, lever, turret on a base | `prop_articulated` | Moving parts you declare (and mark at step 5) become separate pieces; Animator bools per part |
| Car, cart, tank, boat, hovercraft, mech | `vehicle` | Wheels cut and spinning (parameter per wheel set; only `wheels` and `rails` get spinning parts), optional ready-to-drive prefab with WheelColliders, hover bob for floating craft (a craft that only hovers is drawn with hover pads, no wheels); sized by length |
| House, wall, ruin, tower, market stall, scenery piece | `environment` | Static mesh, collision that keeps doorways open when asked, static flags; quoted words become signs ("a shop sign reading \"BAKERY\"") |
| Tree, bush, flower, mushroom cluster | `foliage` | Static mesh with LOD cross-fade; no moves (add wind in your own shader) |
| Ground, wall or floor surface; terrain layer | `material` | Seamless tile with base colour, normal, height, roughness maps (a zip and the PNGs); no Unity prefab |

Run `vgac.py looks` for the live list; categories can be added in newer VGAC versions.

Edge cases:
- A **statue, mannequin or corpse** that never moves is `prop_rigid`, even when it looks like a person.
- A **turret that only rotates** is `prop_articulated` with a part named `turret`; a turret on a tank is a `vehicle` part.
- A **weapon for a character** is made through the character's items (section 6), not as a loose prop, so its grip lands in the hand. Only the recognised item words work that way (`vgac.py item-check`); other tools are loose `prop_rigid` assets you parent in Unity.
- **Clothing or armour on its own** is `prop_rigid`: it shows worn by no one and is not fitted to characters. To dress a character, describe the outfit in the character's own prompt.
- A **lidded bin, crate or cupboard** is `prop_rigid` unless the game opens it; `prop_articulated` costs a manual marking step.
- A **modular kit** (wall, corner, floor): make each piece as its own `environment` asset with the same prompt wording and the same size; check they line up in Unity before making twenty.

## 2. Looks and platforms

| Look id | Reads as | Good for |
|---|---|---|
| `painted` | Hand-painted fantasy, soft colour | RPGs, adventure, most stylised 3D games |
| `cel` | Clean cartoon, flat bright colour | Casual, kids, toon-shaded games |
| `retro64` | Low-detail late-90s console | Retro and nostalgia games, PS1/N64-style projects |
| `lowpoly_flat` | Faceted, flat-coloured | Mobile, puzzle, minimalist and strategy games |
| `realistic_pbr` | Photographic, real materials | Realistic shooters, sims; heaviest on detail |
| `clay` | Stop-motion clay toy | Whimsical and toy-like games |

Match the look to the art already in the Unity project; screenshots or the project's materials usually settle it. A project's look is fixed for all its assets: make a second VGAC project if the game really has two styles (a realistic world with a toy-like minigame).

Platforms: `mobile_low` (phones, many units on screen, top-down cameras), `pc_mid` (most PC and console games, the default), `high` (close-up heroes, cinematic third-person). The platform sets triangle and texture budgets and the LOD switch heights; it also limits the hair library on phones.

## 3. Writing the prompt

The app builds the full picture prompt as: look's style words + your sentence + the category's pose and studio block (plain light grey background, even light, whole subject in frame, A-pose for people) + project rules. So your sentence carries only the subject.

**Formula:** `A/An <style-neutral adjective> <what it is>, <two or three visible features with materials>, <main colours>.`

Good:
- `A stocky dwarf blacksmith with a braided red beard, a soot-stained leather apron and heavy iron bracers.`
- `A rusty iron-banded wooden treasure chest with a curved lid and a brass lock plate.`
- `A small two-seat electric city car, rounded pale blue body, black wheels and a white roof.`
- `A gnarled old oak tree with a thick twisted trunk and a wide dark green canopy.`
- `Mossy cobblestone pavement with irregular grey stones and green moss in the gaps.` (material)

Avoid, with the reason:

| Avoid | Why |
|---|---|
| Scenes, backgrounds, "in a forest" | The 3D builder needs one cut-out subject; scenery becomes geometry or is cut away badly |
| Poses ("running", "swinging a sword", "sitting") | Rigging needs the neutral pose the app asks for; a posed body rigs badly and animates worse |
| Camera and light words ("close-up", "dramatic lighting", "from above") | They fight the app's studio block and bake shadows into the texture |
| Style words ("Pixar style", "in the style of <artist or game>") | The look supplies style; names of studios, games or artists are refused by policy and add nothing |
| Several subjects ("a knight and his horse") | Make them as two assets |
| Very thin, busy or loose parts (piles of paper, chains, nets, hair strands, fine fences) | Step 3 can run out of GPU memory or fuse them; simplify or leave out |
| Text and logos, except on `environment` signs in quotes | Lettering comes out garbled on most categories |
| Long lists of tiny details | Only two or three features survive at game resolution; pick the ones that read in play |

Light: people and buildings have painted-on light evened out afterwards, so do not ask for glossy highlights or shading. Lit windows and neon signs glow in buildings; ask for them lit if the game needs the glow, and check it (it can miss or over-light). A lid that opens (`prop_articulated` or `prop_rigid` with a declared lid) gets a hollow inside.

Buildings: describe solid walls and a closed roof; open railings, lattices and lookouts come out holed.

People: say build, clothing layers, hair and one distinguishing feature. For a bald or helmeted character say so (it disables library hair). For armour, say which parts are metal.

Creatures: name the animal or the closest real one ("a wolf-like beast with...") so the skeleton plan fits.

Vehicles: say how it moves (wheels, tracks, hover) and pass `--movement`, so the first picture shows the wheels clearly and they can be cut out.

## 4. Starting from a picture or a model

- **A picture** (`make --image file.png`): one subject, plain or simple background, whole body in view, front or three-quarter view, at least about 400 px tall. Concept art, a sketch the user drew, a turnaround front view or a photo of a toy all work. PNG, JPEG or WebP, up to 25 MB; metadata is stripped.
  - People: a candid photo works but a front-facing, arms-away, full-body picture builds best.
  - A picture of only part of the subject (a bust, the front of a car) or a rough sketch: VGAC can draw the whole, finished subject from it, but only in looks and categories where that has been switched on (the window's **Start from** choices show what is offered; today, in the Painted look: a drawing of a vehicle, or part of a photo of a solid object or a building; `GET /api/categories` `complete` is the live list, and the API field is `build`). The build then pauses for the user to check the drawing. Otherwise give a whole-subject picture; a sketch is used as drawn.
  - Several photos of one subject (face, outfit, item): `features` combines them into one starting picture (API reference); anything that is not a character comes out with no person in it.
  - Photos of real people: ask the user to confirm the person agreed and read the use note (`docs/PHOTOS-OF-PEOPLE.md` in the VGAC folder) first.
- **A 3D model the user already has** (GLB, glTF, FBX, OBJ or a zip with textures): it can replace step 3, and VGAC then does clean-up, rigging, moves, LODs, collision and the Unity prefab. `POST /api/assets/{aid}/stages/mesh/upload?name=<file name>` with the raw file as the body; see the API reference.
- **The user's own side and back views**: they can replace drawn views at step 2 (`provided_views`), useful when consistency matters for a hero.

## 5. Size

Typical sizes to start from: mouse 0.1 m long, cat 0.5, raccoon 0.7 to 0.9, dog 0.9, wolf 1.4, horse 2.4 long; child 1.2 m tall, adult 1.7 to 1.8, ogre 2.5 to 3; sword 1.0 long, chair 0.9 tall, bench 1.6 to 1.8 long, wheelie bin 1.0 tall, door 2.1 tall, car 4.2 long. Animals and vehicles measure `horizontal` (length nose to tail, without the tail if it is long and thin), people and furniture `height`.

Defaults per category (person 1.8 m tall, quadruped 1.5 m, solid object 0.6 m, vehicle 4.5 m long, building 3 m, plant 2.5 m, serpent 2 m long). VGAC also reads sizes written in the prompt ("a 30 cm potion bottle", "a tiny mouse"). Set it explicitly when it matters for gameplay (door heights, pickup scale, a giant boss): `--size 3.2 --size-axis height`. Axes: `height`, `horizontal` (length), `longest`. Check the scale against the game's player in the first test asset; changing it later means redoing step 4 onward.

## 6. Families that match

- **Same project** gives the same look, palette and budgets.
- **Variants** (`POST /api/assets/{aid}/variants {"change": "winter cloak with fur trim"}`) copy a finished asset's picture and change one thing: enemy tiers, team colours, seasonal skins. A variant keeps the base's category, size and settings and runs its own build.
- **Project rules** (`--rule` at project creation, or `style_lock.rules` with a category scope) add words to every picture: "muted earth tones", "all characters wear a blue sash".
- **Items**: recognised item words in the prompt are made automatically (SKILL.md section 4). To add one later: `POST /api/assets/{aid}/items {"type": "sword"}` or `{"description": "a round wooden shield"}` on a finished character makes the item, attaches it at the usual socket (sword in the right hand, shield on the left forearm, backpack on the back) and rebuilds the export with an `(equipped)` prefab. An item made once can go on several characters (`item_asset_id`). Item types: sword, dagger, axe, mace, bow, crossbow, quiver, shield, staff, wand, spear, backpack, bag, satchel, hat, helmet, crown, lantern, torch (live list: `GET /api/item-words`). A description outside them is refused (400).
- **Hair from the library** (humanoids in most looks): a couple of dozen clean hairstyles fitted to the head instead of hair built from the picture. Better strands and a proper hair shader; the user picks the style in the window, or pass `hair: "library"` when creating.

## 7. Moves

| Category | Moves out of the box |
|---|---|
| humanoid | Idle (own or library), walk, run, attack, jump, hit, death, crouch and about 80 library moves (two CC0 Quaternius packs) under a "More moves" state; any Humanoid clip the game already has also retargets |
| quadruped | Idle, walk, run, plus the creature clips pack (attack and more) when installed |
| winged | Idle, walk, flap, glide, take-off, land, attack, hit, death (made by rule) |
| serpent, multileg | Made-by-rule idle and locomotion suited to the body |
| vehicle | Wheel spin per wheel set, hover bob for floating craft |
| prop_articulated | Open and close per declared moving part |
| prop_rigid, environment | None, unless Make it move is on (then a hover loop or declared parts) |
| foliage | None |

Adding moves to a finished humanoid: `GET /api/moves/library` lists clip ids (`ual1:<action>`, `ual2:<action>`); `POST /api/assets/{aid}/moves {"add": ["ual1:Idle_Talking_Loop"]}` makes a new rig version in about a minute and the next export wires it into the Animator as a trigger (one-off) or bool (loop), named in PascalCase. The user's own FBX, GLB or BVH animation files can be added through the window (**Add a move**) or `POST /api/my-moves/upload`.

## 8. What VGAC does not make

Plan around these; do not promise them:
- Finger animation is limited (finger bones are capped; hands read as mittens in close-ups).
- No facial animation or blend shapes; no lip sync.
- No cloth simulation; capes and ponytails get spring bones only.
- No 2D sprites as a main product (an optional sprite-sheet render of a 3D asset exists: export params `sprites`, `sprite_directions`, `sprite_size`).
- No UI art, icons or full scenes; one object per asset.
- Quad topology for subdivision is not produced; meshes are game triangles.
- Godot output exists (`_godot.glb`) but is not the focus; Unreal needs manual import of the FBX.
