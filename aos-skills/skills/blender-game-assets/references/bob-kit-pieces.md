# Kit pieces with Bob

Bob (github.com/bndrwe/bob, MIT, free) is a small modelling program built for agents. You write a short script and Bob reports, for every part, whether it is one closed solid, its holes, volume and size. It suits hard-surface kit pieces, crates, walls, doors, trims, blockouts and collision shapes. A trial on Bob 1.4 built a crate, a wall and a door that pass `look geom`, from about a quarter of the script bmesh needed (17 lines against 121). The triangle counts are similar, a little higher than bmesh (crate 220 against 188).

Use it only when the owner has installed it and `bob version` runs. AOS does not install it. Otherwise script the piece in bmesh as before.

**Never** use it for characters, hands, first-person arms or held items with character. Bob builds those from tubes and spheres, which the geometry gate rejects as primitive assembly.

## Commands

```
bob spec                      # the language on one screen; bob spec NAME for one topic (bob spec bevel)
bob eval --full --out piece.glb --render piece.png piece.pipe     # checks per part, GLB, a preview
bob eval --scene --out kit.glb kit.pipe                           # every part, not only the last
bob eval --out-dir out --variant w=1 --variant w=2 wall.pipe      # sizes or variants in one run
bob inspect --json file.glb   # closed solid, pieces, holes, size of any GLB, STL or OBJ
```

Quote the part's line from `--full` (faces, watertight, components, genus, bbox) in the report, as you would a `RESULT:` line.

## Axes and output

- Z up, metres, base on z=0 (`z0=0` on the shape). The front faces -Y, as in Blender, so the GLB arrives facing Unity +Z. The GLB is Y up, as glTF is.
- Put `| mat(...) | unwrap()` last on each part, so it gets one named material and UVs.
- After Bob, run `soften` and `real-size-uv` as for any kit piece. Also run the review steps the item names: `look geom --type prop` or `--type building`, then `look views`.

## Traps (found in the trial)

1. **Recessed panels on a bevelled box.** `inset()` refuses a box whose edges are already bevelled, even with one face picked ("no room for a border"). Bevelling after `inset()` moves the outer faces about 3 mm inward and lifts the piece off the floor. Cut the recesses with thin boxes instead: `cut([box(0.48, 0.04, 0.48, at=[(0, 0.3, 0.3), (0, -0.3, 0.3)]), ...])`. Check `bbox_min` z is 0.
2. **Bob's own render is not the game look.** Wood grain, marble and other procedural shaders appear only in Bob's picture. The GLB carries the flat base colour. Judge the look from `look views` on the GLB, never from Bob's PNG.
3. **Colours are sRGB**, as in CSS: `color=(0.63, 0.58, 0.51)` or `"#a19482"`. Do not convert them to linear.
4. **A cutter must pass right through** the part, or it leaves a thin skin. Solids that touch only along an edge leak: overlap them.
5. **`--out` writes only the last part.** Earlier parts count as build steps; use `--scene` for a kit file.
6. **One material per part.** `add()` keeps the first part's material and warns. Keep differently coloured pieces as separate parts.
7. **Windows build.** Bob's Linux program is the proved one, and its Windows `bob.exe` is experimental. If a result looks wrong, check it with `bob inspect` and the gate before trusting it.
