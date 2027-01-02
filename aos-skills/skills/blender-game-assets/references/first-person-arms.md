# First-person arms and grips

A held item looks right when it is a rig and pose problem, not a mesh problem. The hand must close around the handle, and the item must hang from a socket in the hand. Vertex-baked grips and items placed beside a mitten never look right.

## The asset

- **Arms only**, no body: two arms from the shoulders, rigged as a Generic rig. The root `ArmsRoot` sits at the eye point. In Unity the arms prefab is a child of the camera at local zero, so it follows the look.
- **Bones** (Mixamo names without the prefix, so finger poses can be shared with the full-body character):
  `ArmsRoot` > `RightArm` > `RightForeArm` > `RightHand` > `RightHandThumb1..3`, `RightHandIndex1..3`, `RightHandMiddle1..3`, `RightHandRing1..3`, `RightHandPinky1..3`; the same for `Left...`. That makes 37 bones. Three bones per finger are the minimum for a grip that reads.
- **Sockets**: `Socket_Hand_R` and `Socket_Hand_L`, empties parented to the hand bones at the grip centre. That point is in front of the palm, over the middle of the first finger segments, a handle's radius plus a finger's thickness out. Axes (as Unity sees them, the same as VGAC's sockets): +Z runs along the handle out of the thumb side of the fist, and +Y points the way the open hand points. In Blender that is local -Y along the handle and local +Z along the hand. `bgame.py` converts for you.
- **Grip poses**: one action per handle class, all keyed on frame 1. Finger bends come from the handle radius: each segment wraps an arc of the handle grown by half a finger's thickness (`grip_curl` in `bgame.py`).

| Action | Handle radius | Examples |
|---|---|---|
| `Grip_Pinch` | up to 6 mm | seed, pencil, small key |
| `Grip_Precision` | 6 to 10 mm | brush, thin stake, wand |
| `Grip_Tool` | 10 to 16 mm | trowel, hand fork, hammer, sword grip |
| `Grip_Wide` | 16 to 25 mm | broom, watering can handle, bat |
| `Grip_Palm` | over 25 mm, or flat | pot, jar, tray, held from below |
| `Grip_Open` | none | empty hand, reaching |

A tool that falls between classes gets its own action: `bgame.py pose-grip arms.blend arms.fbx --radius 0.019`.

## Making it

1. **Preferred: an MPFB2 human** (real anatomy, CC0 output; installed in the portable Blender 5.2.3, recipe in `characters-and-props.md`). Make the human from `sheet.md` (height, build, gender sliders), add the `game_engine` rig (it has finger bones), and delete the vertices below the shoulders except the arms (select by vertex groups of the arm and hand bones, invert, delete). Then rename the bones to the list above, parent the arms to an `ArmsRoot` at eye height, and run steps 3 to 5.
2. **No-install fallback**: `bgame.py arms OUT.fbx --hand-length <m> --upper <m> --fore <m> --tris 12000`. It builds a skin-modifier quad cage with Subdivision 2, nearest-bone weights (0 unweighted vertices), both sockets and the six grip actions, and writes `.fbx`, `.glb` and `.blend`. The shape is plain anatomy without sculpted detail. Shape it against `hands.png` afterwards: proportional edit on knuckles, palm pad, thenar and nails, or sleeves and gloves as separate meshes skinned to the same bones.
3. **Textures**: sleeves, gloves and skin take a texture from the concept (project from the hand sheet or paint). They are never flat vertex colours on a primitive.
4. **Check**: `bgame.py info` (bones 37 or more, both sockets, all grip actions, triangles within budget). Then render from the eye point (camera at `ArmsRoot`, looking toward -Y in Blender) with `Grip_Open` and `Grip_Tool`, so the review compares the hand with `hands.png` as the player sees it.
5. **Export FBX** to the game's model folder.

## Held items

- Every held item has a `Grip` empty on its handle axis, where the hand's centre goes. Its axes follow the same rule as the hand socket: in Unity, +Z along the handle toward the working end and +Y the item's top. Items VGAC makes through its item flow already have their pivot at the grip with these axes. Add it with `bgame.py grip ITEM OUT --point x,y,z --axis x,y,z --radius r`. The radius picks the grip action.
- A two-handed item also has `Grip_Off` where the off hand goes.
- In VGAC, unrecognised carried items are made as their own `prop_rigid` asset. Then they get a `Grip` socket here and are attached in Unity as below. They are never painted into the hand.

## Unity

- Import the arms FBX as a Generic rig with the Avatar created from this model. Import the item FBX with its `Grip` child.
- **Attach**: parent the item to `Socket_Hand_R`, then line up its grip with the socket:
  ```csharp
  void Attach(Transform item, Transform grip, Transform handSocket) {
      item.SetParent(handSocket, false);
      item.localRotation = Quaternion.Inverse(grip.localRotation);
      item.localPosition = -(item.localRotation * grip.localPosition);
  }
  ```
  Never hand-tune an offset per item: fix the `Grip` empty instead.
  Then play the item's grip state (`Grip_Tool`, ...) on a finger-only Avatar Mask layer, so walking and looking clips do not fight the fingers.
- **Off hand**: add the Animation Rigging package (`com.unity.animation.rigging`), a Rig Builder on the arms, and a Rig with a **Two Bone IK Constraint**. Root `LeftArm`, Mid `LeftForeArm`, Tip `LeftHand`, Target the item's `Grip_Off`, Hint an empty below and behind the elbow. Weight 1 while holding a two-handed item, 0 otherwise.
- **Clipping**: render the arms and held item on their own layer with a second camera (or a URP Render Objects feature) at a narrower field of view and near plane 0.01. Then they never pass into walls.
- **Third person**: the full-body character uses the same socket names and grip actions, so one item prefab and one `Attach` call serve both views.
