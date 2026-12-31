---
name: asset-review-3d
description: "Review of made 3D game assets: characters, first-person hands and arms, and held items. Proportions in head units, silhouette test, readability at play distance, grip and contact, topology basics, AOS's geometry gate (look geom), review set (look views) and critic (look critic), and the decision rules pass, repair, regenerate or replace with a library asset. Use for any check of a 3D character, hand, glove, arm, creature or prop that is held, even one picture: 'do the hands look right', 'is this character good enough', 'the model looks like balloons', 'the hand floats beside the can'."
---

# 3D asset review

## Rules under AOS
- Gate before eyes: run `look geom` on the asset file first. A hard failure decides the round; no vision call can overrule it.
- Judge only through `look critic` (a fresh call): never your own impression, never the maker's, never integration-check screenshots.
- Characters and hands are judged against a reference (`--ref`): the art bible's picture or a library asset of the target quality.
- Proportion in head units: adults about 7 to 8, heroic 8, stylised 4 to 6, chibi 2 to 3. The style sheet's number rules; off by more than 1 is a defect.
- Hands: a palm broader than the wrist, a thumb rooted low on its side, fingers with two knuckle bends and a taper. Tubes of even width or eggs joined end to end are the build method failing, not a style.
- Grip: fingers wrap the handle and meet it; no gap between palm and handle, nothing passing through the hand.
- Silhouette: the solid black outline alone reads as what it is, front and side, at the play distance's size.
- Topology: one continuous surface for a body; loops around joints; triangle budget per asset type; real-world metres.
- Decide: pass only with no critical or major defect. repair for local fixes (socket, pose, scale). regenerate when the method shows (primitives, tubes, balloons). replace_with_library when a ready base asset fits.
- A maker's FAIL stands; you cannot downgrade it. After two failed rounds with one method, the next round must switch method.

## Workflow
0. The reference and style sheet: `docs/look/concept/<asset>/front.png` (`hands.png` for hands and first-person arms) and its `sheet.md`, unless the art bible names another folder. No concept yet: a library asset of the target quality.
1. `look geom <file> --type character|hands|item [--item <held item>] [--style <style sheet>]`: on GEOM: FAIL, report its checks and fixes and stop.
2. `look views <file> --type <type> --ref <reference> [--prev <previous best>]`: six grey views, full-size hand and face crops, silhouette, sheet, panel. For engine captures use the in-game view, `look crop` for hands and face (never shrunk), and the silhouette the capture test wrote.
3. `look critic --views <folder> --type <type> --ref <reference> [--prev <previous best>] [--held] [--mesh <file>]`: blind look, defects first, counted checklist, pairwise comparison in both orders.
4. Report the CRITIC line as printed, each defect with region, severity, evidence view and fix, and the decision.
5. Outline overlay, for a VGAC asset with an input picture: `python -X utf8 scripts/front_overlay.py <review folder>/silhouette.png <out>/overlay.png --input docs/look/concept/<asset>/front.png`. It prints the IoU of the model's front silhouette against the input picture's, and saves the overlay (red model only, blue input only, purple both). Include the number and the overlay picture in your report as a warning only, never a fail. With no input picture it prints "no input picture": say so and move on.

## Traps
- Vision models count fingers badly and forgive "stylised" primitives: trust the gate and the counted checklist, not a score.
- An absolute 1 to 10 score says little; a pairwise "worse than the previous best" in both orders says much more.
- A picture from far away hides the hands: always send the crops.
- Do not retune parts of a primitive build; change the method.
