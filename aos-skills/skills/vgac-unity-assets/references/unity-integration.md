# Using a VGAC asset in a Unity game

`<Name>` below is the export name: the asset name cut to at most 16 characters plus `_` and the first 8 of its id (`Goblin_Raider_1a2b3c4d`).

Everything here comes from VGAC's importer (`Assets/Editor/VgacImport.cs`, copied into the game project on the first import). The asset's own `unity_report.json` (in its export folder, and in `Assets/VGAC/<Name>/_incoming/` after an open-Editor import) records exactly what was built for that asset: read it rather than guessing.

## Contents

1. Where things land
2. What a prefab contains
3. Characters and creatures: Animator, speed, triggers, added moves
4. Sockets and held items
5. Hit boxes and the movement shape
6. Props, buildings and plants: collision, LODs, static flags
7. Vehicles and objects with moving parts
8. Materials and textures per render pipeline
9. Working with the files yourself (no association)
10. Checklist in Play mode
11. Code samples

## 1. Where things land

| Path in the game project | What |
|---|---|
| `Assets/<folder>/<Name>/<Name>.prefab` | The prefab to use. `<folder>` is the project's Unity folder (default `VGAC`), plus `Characters/` etc. when by-type is on |
| `Assets/<folder>/<Name>/<Name> (equipped).prefab` | Prefab variant with the character's items under their sockets (only with items) |
| `Assets/<folder>/<Name>/<Name> (drive).prefab` | Ready-to-drive vehicle (only when asked for) |
| `Assets/<folder>/<Name>/<Name>.fbx` | The model. Do not drag this into scenes: it shows the collision mesh as a white block |
| `Assets/<folder>/<Name>/<Name>.mat`, `<Name>_Hair.mat` | Materials |
| `Assets/<folder>/<Name>/<Name>.controller` | Animator controller |
| `Assets/<folder>/<Name>/clips.fbx` | The shared CC0 moves for Humanoids |
| `Assets/<folder>/<Name>/*.png` | Textures (base colour, normal, AO, metallic-smoothness, emission when present) |
| `Assets/VGAC/<Name>/_incoming/` | Hand-off inbox when the Editor was open; always under `Assets/VGAC` |
| `Assets/VGAC/_Showcase/VGAC Showcase.unity` | A lit preview scene with the last imported asset (unless turned off) |
| `Assets/Editor/VgacImport.cs`, `VgacSpringCheck.cs` | The importer (Editor only, not in builds) |
| `Assets/VgacScripts/VgacSpringBones.cs`, `VgacDrive.cs` | Runtime scripts the prefabs use |
| `Assets/VgacShaders/VgacHair*.shader` | Hair shaders (Built-in pipeline) |

Re-importing the same export name overwrites its folder and keeps its GUIDs; components added to the VGAC prefab are lost, so wrap it in a prefab of the game's own. Renaming the asset or changing the Unity folder setting imports a second copy and leaves the old one (`existing-projects.md`).

Menu items: **Tools > VGAC > Import pending assets** (process the `_incoming` inbox now), **Tools > VGAC > Fix move facing** (re-import shared clips imported by an older importer).

## 2. What a prefab contains

- **Root**: the asset, `+Z` forward, `+Y` up, pivot at the feet or base centre, real-world metres, saved in its bind pose.
- **LODGroup** on the root with `<Name>_LOD0..3` renderers; switch heights come from the platform (PC mid: 0.6, 0.3, 0.12). Foliage cross-fades.
- **Animator** with an Avatar and controller (rigged assets and anything with moves).
- **Skeleton** under the root (Mixamo names, `mixamorig:Hips` and so on, for people; generic names for creatures).
- **Sockets**: empty transforms named `Socket_*` under bones.
- **Hit boxes**: `Hit_*` children of bones with trigger colliders.
- **Movement shape**: a CapsuleCollider (or BoxCollider) on the root for characters and creatures.
- **Colliders** child: convex MeshColliders (hull or several decomposed parts) for props, buildings and vehicles; hidden meshes.
- **VgacSpringBones** on the root when the character has hanging chains (`Spring_*` bones: ponytail, cape, tail).

The report says what this one has: `lodCount`, `humanoidValid`, `bones`, `sockets`, `hitboxCount`, `movementShape`, `colliderKinds`, `clips`, `controller`, `warnings`.

## 3. Characters and creatures

### The controller

| Parameter | Type | Use |
|---|---|---|
| `Speed` | Float | Metres per second of the character's ground speed, every frame. Drives the Locomotion blend: idle at 0, walk at the walk clip's measured speed (about 0.8 to 1.4 m/s), run at about 3.5 m/s |
| `Attack` | Trigger | One-off attack, returns to Locomotion |
| `Jump` | Trigger | Jump, then Jump Land |
| `Hit` | Trigger | Flinch |
| `Die` | Trigger | Death; no way back (respawn by resetting the Animator: `animator.Rebind()`) |
| `TurnLeft`, `TurnRight` | Trigger | Turn on the spot, where the asset has turn clips |
| `Flying` | Bool | Winged creatures: true takes off and flies, false lands |
| `<MoveName>` | Trigger or Bool | Each added move: one-off moves are triggers, looping ones bools (`SetTrigger("CastSpell")`, `SetBool("SitChair", true)`) |

Not every asset has every parameter: read `controller.parameters` in the report or the `unity_howto` lines from `vgac.py result`.

- **Triggers fire from Locomotion.** `Attack`, `Jump` and added one-off moves start only from Locomotion; `Hit` also interrupts an attack; `Die` comes from the action states too. A trigger set mid-action waits until the state returns, so reset it (`animator.ResetTrigger`) when it should not queue.
- **Root motion is off and clips are in place.** Your code moves the transform (CharacterController, Rigidbody or NavMeshAgent) and sets `Speed` to the real speed. Feet stop sliding when the value you pass equals the speed you move at.
- **A game that moves faster than the clips** (a run at 6 m/s against a 3.5 m/s run clip): keep `Speed` honest up to the run speed and speed the animation up beyond it, so feet keep pace:
  `animator.SetFloat("Speed", Mathf.Min(speed, runClipSpeed)); animator.speed = speed > runClipSpeed ? speed / runClipSpeed : 1f;`
  Reset `animator.speed` to 1 for one-off moves if they should not speed up. Above about 1.5 times the clip speed it looks hurried; then ask whether the game speed or the moves should change.
- **Measured speeds**: `anim_clips.json` holds `speed_mps` per clip and the report's `controller.speedSource` explains it. To make a character walk faster without sliding, raise the move speed and let Locomotion blend toward run; do not scale the Animator speed unless you also scale movement.
- **Attack hit frame**: the report's `controller.attackHit` gives the moment of the swing's peak; no animation event is added. Add one yourself or time the damage in code.
- **More moves**: about 36 extra library clips sit in a "More moves" sub-state machine for people; play one with `animator.Play("<state name>")` or add a trigger and transition yourself.

### Humanoid retargeting

People import as a valid Humanoid (`humanoidValid: true`, explicit mapping by Mixamo names). Any Humanoid clip from the game's other packs, Mixamo or the Asset Store plays on them: put it in your own controller or an override controller. Creatures are Generic and only play their own clips.

If `humanoidValid` is false the import fell back to Generic; the library moves are then missing. Tell the user, and rebuild step 5 (`vgac.py redo <asset> --from rig`).

### Swapping the controller

The generated controller is a starting point. For a player character with many states, make an **AnimatorOverrideController** on top of it, or copy the clips into the game's own controller. Re-importing the asset rewrites `<Name>.controller`, so do not hand-edit it in place.

## 4. Sockets and held items

People carry 9 sockets: `Socket_Hand_R`, `Socket_Hand_L`, `Socket_Forearm_R`, `Socket_Forearm_L` (shields), `Socket_Back`, `Socket_Hip_L`, `Socket_Hip_R`, `Socket_Head`, `Socket_Chest`. Creatures carry `Socket_Head`, `Socket_Back` (saddle or pack over the spine) and `Socket_Mouth` (something carried in the jaws) when a head is found. The report's `sockets` lists what this asset has. A tool VGAC did not make as an item has its pivot at its base, not its grip: give it a hand-tuned local position and rotation under the socket. Each socket's forward is `+Z` along the grip and up `+Y`, so an item whose pivot is at its grip (every VGAC item is exported that way) sits right with a zero local offset.

- Equip at runtime: `item.transform.SetParent(socket, false);` (see samples).
- Items made through VGAC's item flow already have the equipped prefab with their fitted offset; to swap weapons at runtime, use the bare prefab plus separate item prefabs and parent them in code, copying the offset from `attachments.json` when it is not zero.
- Item prefabs have their own colliders; when equipped by VGAC they are turned into triggers so they do not push the character. Do the same when you parent items yourself.

## 5. Hit boxes and the movement shape

- 13 `Hit_*` trigger capsules on a person (head, chest, hips, upper arms, forearms, thighs, shins, feet); creatures get their own set. Sizes are in metres and follow the animation.
- Unity sends trigger events only when one of the two colliders has a Rigidbody. Put a kinematic Rigidbody on the weapon or projectile, or one on the character root (`isKinematic = true`).
- Put hit boxes on their own physics layer (the importer leaves them on Default): set the layer on the `Hit_*` objects in the prefab and turn off Hit-vs-Environment in the collision matrix, so they do not collide with the world.
- The root CapsuleCollider is the movement shape. With a CharacterController use the controller's own capsule instead: copy the radius, height and centre from the importer's capsule, then remove it.

## 6. Props, buildings and plants

- Collision is in the `Colliders` child: one convex hull by default, or several shapes when the step 6 setting `collider` was `decompose` (needed when the hull fills an opening: a chair seat, an arch, a doorway; the `openings_clear` check warns about this and offers the fix). `collider: mesh` gives a non-convex MeshCollider for static scenery only.
- Unity's convex MeshCollider limit is 255 triangles per part; VGAC keeps under it.
- Make pickups dynamic by adding a Rigidbody to the root; the convex colliders already qualify.
- Static scenery gets static flags where the category says so; turn them off for anything that moves.
- Glow maps (lit windows, signs) arrive as the material's emission; with baked GI they light the scene.
- A lightmap UV is not always generated; when baking lighting, tick Generate Lightmap UVs on the FBX importer if the report's `secondaryUV` is false.

## 7. Vehicles and objects with moving parts

- Each moving part (wheel set, lid, door, turret) is its own node with a convex collider and a kinematic Rigidbody, so colliders move with it.
- The controller has one layer per part: wheels `Spin` with a float such as `WheelsSpeed` (turns per second: road speed in m/s divided by the wheel circumference; `vgac.py result` prints the exact divisor), lids and doors a bool, hover a `HoverSpeed` float (0 stops it).
- `manifest.json` `moving_parts` lists each wheel with its `radius` (metres) and `place` ("front left").
- **Drive prefab** (export param `drive_prefab: true`, needs 3 or more wheels): `<Name> (drive).prefab` with a Rigidbody, a WheelCollider per wheel and `VgacDrive` (arrow keys or WASD, Space brakes). Untick **Use Keys** and set `Throttle`, `Steering` and `Brake` (-1 to 1) from your own code. It needs Unity's built-in Vehicles module.
- Hover craft and floating objects bob on a 2-second loop; raise them to the gap you want, since their lowest point is at height 0.

## 8. Materials and textures

- The importer picks the shader from the project's pipeline: URP Lit, HDRP Lit, or Standard on Built-in. No setting needed.
- Assigned: base colour, normal (off in looks without bumps), occlusion, the packed metallic-smoothness map (`T_<Name>_MetallicSmoothness.png`: RGB metallic, A smoothness), emission when present.
- Base colour imports BC7 on desktop and ASTC 4x4 on Android and iOS, anisotropic 8, at its own size (up to 4096 on High). For a mobile game with many assets, lower Max Size on the textures (1024 or 512 for small props) per platform override.
- HDRP uses a mask map (metallic, AO, detail, smoothness); the importer's HDRP path is not fully verified. If metal looks wrong in HDRP, build a mask map from `T_<Name>_ORM.png` (R occlusion, G roughness, B metallic; smoothness is 1 minus G).
- Library hair uses `VGAC/Hair` or `VGAC/HairCutout` on Built-in and the Lit shader with alpha clipping on URP and HDRP (not verified in a real game project yet: check it in the game's lighting).
- Repeating surfaces (`material` category) are not imported as prefabs: make a Lit material from the PNGs in the export zip (base colour sRGB; normal as Normal map; others linear) or a TerrainLayer, and set tiling from the tile size.

## 9. Working with the files yourself

Prefer the association: the importer sets up Avatar, clip loops, facing, controller, LODs, sockets, colliders and texture settings that are tedious to reproduce. If the user refuses the association, the export folder (`exports/<project>/<asset>/`) still has the FBX, textures and sidecars. Then:

- Copy the FBX and textures together into `Assets/...`.
- FBX import: Scale Factor 1, Convert Units on; Rig: Humanoid for people (Avatar from this model), Generic for creatures; Animation: tick Loop Time on idle, walk, run and every `_Loop` clip.
- The meshes `<Name>_LOD0..n` make a LODGroup on import; collision meshes are named `<Name>_collider_NN`: hide their renderers and add MeshColliders (convex) from them.
- Sockets arrive as empties under the bones; `sockets.json` (glTF space, metres, `+Z` forward) has their exact placement.

## 10. Checklist in Play mode

1. It stands on the ground (pivot at the feet), at the expected size next to the player or a 1 m cube.
2. It faces the way it moves (`+Z`). If a move plays backwards, run Tools > VGAC > Fix move facing.
3. Walk and run do not slide at the speeds your code uses.
4. One-off triggers play once and return to Locomotion.
5. Hit boxes fire `OnTriggerEnter` against a kinematic-Rigidbody test object.
6. Held items stay in the hand through attack and run, and do not cut through the body.
7. Props: the player cannot walk into them, and can walk through doorways meant to be open.
8. Materials: metal looks metallic and nothing is pink (a pink material means the shader does not match the pipeline: re-import with `vgac.py resend <asset>` after the pipeline is set up).
9. Phones: frame time and texture memory with ten or more of the asset on screen.

When Unity can be driven through an MCP server or batch mode, run these checks yourself and capture a screenshot; otherwise list them for the user.

## 11. Code samples

Minimal mover for a VGAC character (CharacterController, camera-relative WASD):

```csharp
using UnityEngine;

[RequireComponent(typeof(CharacterController))]
public class VgacMover : MonoBehaviour
{
    public float walkSpeed = 1.4f, runSpeed = 3.5f, turnSpeed = 720f, gravity = -9.81f;
    CharacterController cc; Animator animator; float vy;
    static readonly int SpeedId = Animator.StringToHash("Speed");
    static readonly int AttackId = Animator.StringToHash("Attack");

    void Awake() { cc = GetComponent<CharacterController>(); animator = GetComponentInChildren<Animator>(); }

    void Update()
    {
        var input = new Vector3(Input.GetAxisRaw("Horizontal"), 0f, Input.GetAxisRaw("Vertical"));
        if (Camera.main) input = Quaternion.Euler(0f, Camera.main.transform.eulerAngles.y, 0f) * input;
        input = Vector3.ClampMagnitude(input, 1f);
        float speed = input.magnitude * (Input.GetKey(KeyCode.LeftShift) ? runSpeed : walkSpeed);
        if (input.sqrMagnitude > 0.001f)
            transform.rotation = Quaternion.RotateTowards(transform.rotation, Quaternion.LookRotation(input), turnSpeed * Time.deltaTime);
        vy = cc.isGrounded ? -1f : vy + gravity * Time.deltaTime;
        cc.Move((input.normalized * speed + Vector3.up * vy) * Time.deltaTime);
        animator.SetFloat(SpeedId, speed, 0.1f, Time.deltaTime);   // metres per second, damped
        if (Input.GetButtonDown("Fire1")) animator.SetTrigger(AttackId);
    }
}
```

This sample uses the old Input Manager. With the new Input System only (`activeInputHandler: 1`) it throws; read input the way the game's own controller does, for example:

```csharp
// using UnityEngine.InputSystem;
var k = Keyboard.current;
var input = new Vector3((k.dKey.isPressed ? 1 : 0) - (k.aKey.isPressed ? 1 : 0), 0f, (k.wKey.isPressed ? 1 : 0) - (k.sKey.isPressed ? 1 : 0));
bool run = k.leftShiftKey.isPressed, attack = Mouse.current.leftButton.wasPressedThisFrame;
```

Better still, feed `Speed` and the triggers from the game's existing player controller instead of adding a second mover.

Equip an item at a socket (works for any rig):

```csharp
public static Transform FindSocket(Transform root, string socket)
{
    foreach (var t in root.GetComponentsInChildren<Transform>(true))
        if (t.name == socket) return t;
    return null;
}

public static GameObject Equip(GameObject character, GameObject itemPrefab, string socket = "Socket_Hand_R")
{
    var s = FindSocket(character.transform, socket);
    var item = Object.Instantiate(itemPrefab, s, false);   // zero offset: VGAC items have their pivot at the grip
    foreach (var c in item.GetComponentsInChildren<Collider>()) c.isTrigger = true;
    foreach (var rb in item.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;
    return item;
}
```

Damage from hit boxes (on the attacker's weapon, which has a kinematic Rigidbody):

```csharp
void OnTriggerEnter(Collider other)
{
    if (!other.name.StartsWith("Hit_")) return;
    var target = other.GetComponentInParent<Health>();        // your own component on the character root
    if (target != null && target.transform != transform.root)
        target.TakeDamage(other.name == "Hit_Head" ? 2f * damage : damage);
}
```

Spin a vehicle's wheels from its speed (parameter name and divisor from `vgac.py result`):

```csharp
animator.SetFloat("WheelsSpeed", rb.linearVelocity.magnitude / wheelCircumference);   // Unity 6: linearVelocity
```
