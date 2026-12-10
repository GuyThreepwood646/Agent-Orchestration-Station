# Unity rendering facts that change how art looks on device (engine-specific: Unity)
What: Unity-only facts an art audit needs: Canvas Scaler, safe area, Device Simulator limits, TextMeshPro fallback and missing glyphs, Font Asset Creator settings, sprite import settings, plus a "why does it look wrong on device" checklist.
When: open it only when the profile says `engine: unity`, when contact sheets show blur, wrong scale, clipped HUD, or square boxes in text, or when you trace a visual finding to import or canvas settings.
Evidence: Canvas Scaler, Device Simulator, TMP Settings and Font Asset Creator are Fetched from Unity package documentation mirrors; safe-area, TMP lookup order and sprite import details are Via search (docs.unity3d.com was blocked); texture-compression practice is Unverified. For Godot, Unreal or web builds, no equivalent facts were researched: see the game-playtest-harness engines reference and the unity-engineer skill for engine depth, and do not transfer these numbers.

## Contents
1. Canvas Scaler (uGUI)
2. Safe area
3. Device Simulator: what it does and does not show
4. TextMeshPro: fallback chain and missing glyphs
5. Font Asset Creator (SDF atlases)
6. Sprite import settings
7. Unverified practice (label it if you use it)
8. Checklist: why does the art look wrong on device (inference)
9. Where Unity projects hide the look

---

## 1. Canvas Scaler (uGUI) [S48, S49]
- UI Scale Modes: **Constant Pixel Size** "Makes UI elements retain the same size in pixels regardless of screen size"; **Scale With Screen Size** "Makes UI elements bigger the bigger the screen is"; **Constant Physical Size** "Makes UI elements retain the same physical size regardless of screen size and resolution."
- **Reference Resolution**: the resolution the UI is designed for. **Screen Match Mode**: Match Width or Height (blended by the Match slider, 0 = width, 1 = height), Expand (canvas never smaller than the reference), Shrink (never larger).
- **Reference Pixels Per Unit**: "If a sprite has this 'Pixels Per Unit' setting, then one pixel in the sprite will cover one unit in the UI." If sprite PPU differs from this, sprites render off-scale. **Dynamic Pixels Per Unit** sets text/bitmap density for world-space canvases.
- The scaler "controls the overall scale and pixel density of UI elements in the Canvas… affecting everything under the Canvas, including font sizes and image borders" [S49, Via search], so a type-size finding must be stated after scaling, at a named screen size.
- The exact match formula (a log-space blend of width and height ratios) is commonly quoted from the source code but was not verified [S62].

## 2. Safe area [S50, Via search]
- `Screen.safeArea` returns a `Rect` "of the safe area's bounds in device pixels, with values that are device-specific and orientation specific"; origin is bottom-left.
- UI Toolkit uses a top-left origin, so its safe-area code must invert Y; a UI Toolkit panel that hugs the wrong edge is a classic symptom.
- Unity 6.6 added a uGUI SafeArea component that fits a RectTransform to `Screen.safeArea`, with an Alignment option that mirrors the larger inset to keep content centred on asymmetric landscape notches. Projects on earlier versions typically have their own safe-area fitter; find it rather than assuming.

## 3. Device Simulator: what it does and does not show [S51]
- Simulates auto-rotation, the screen safe area, default orientation, full-screen mode, resolution scaling and graphics API; mouse clicks become touches; "Device definitions describe the device to simulate."
- It "does not provide an accurate representation of how your application will run on a device": no CPU/RAM or rendering fidelity, no platform `#define`s (such as `UNITY_IOS`), no gyroscope, single touch only.
- Consequence for an audit: layout, safe-area bands and scale can be judged in the simulator; colour, compression artefacts, text crispness at real pixel density and frame pacing are "Needs device check" unless you have a device capture.
- The simulator's feature list above does not include the system accessibility settings a game should honour (Reduce Motion, Increase Contrast, text size [S13]); on iOS, Apple maintains Unity plug-ins that include accessibility integration [S56], so ask whether the project reads those settings before recording "no Reduce Motion path".
- How the agent sets sizes and drives the Editor is environment knowledge: take it from the profile ("Engine and launch → sizes, driver") and the game-playtest-harness skill.

## 4. TextMeshPro: fallback chain and missing glyphs [S52, S53]
- TMP Settings hold the Default Font Asset (its path must be under a Resources folder), a global **Fallback Font Assets** list searched "when a text object contains a character that is not in its font Asset", the **Missing glyph Replacement** character ID (default 0, which "produces the outline of a square"), Dynamic Font System settings (Disable Warnings, Get Font Features at Runtime), and the Default Sprite Asset (with an iOS emoji option) [S52].
- Lookup order: primary font asset → that asset's local fallback list, recursively → global fallbacks; an unresolved glyph draws the replacement square [S53, Via search].
- Audit: grep player-facing strings for characters outside the primary atlas (stars, arrows, suits, currency, accents, emoji, CJK if localised) and confirm each resolves somewhere in the chain. A square box on screen is a Major finding because it reads as broken, not as style. Warnings may be disabled in TMP Settings, so absence of console warnings is not evidence.

## 5. Font Asset Creator (SDF atlases) [S54]
- Sampling Point Size: Auto ("largest point size possible while still fitting all characters on the texture") or Custom.
- Padding "provides the space required to render character separately, and to generate the SDF gradient"; about 5 px is recommended for a 512×512 atlas; outlines, glows and underlays need more padding.
- "A resolution of 512 x 512 is fine for most fonts" with an ASCII set; larger character sets need larger atlases or multiple assets. For SDF, "higher resolution produces finer gradients, and therefore higher quality text."
- Render modes: SMOOTH, RASTER, SMOOTH_HINTED, RASTER_HINTED, SDF, SDFAA, SDFAA_HINTED, SDF8, SDF16, SDF32. Packing: Optimum or Fast. Kerning pairs can be imported.
- Audit: soft or wobbly edges at the largest display size, or an outline material that clips at glyph edges, point to low sampling size or padding (an inference from the padding and resolution facts above).

## 6. Sprite import settings [S55, Via search]
- Pixels Per Unit "defines the number of pixels in the sprite that correspond to one unit in world space".
- Filter Mode: Point ("blocky up close"), Bilinear ("blurry up close"), Trilinear (also blends between mip levels).
- `mipmapEnabled` controls mip generation; Mipmap Filtering appears only when Generate Mipmaps is on.
- Audit (inference): pixel art wants Point filtering and whole-number scaling; smooth UI art wants Bilinear and no mipmaps when drawn near 1:1, because mips only blur UI; colour textures should be sRGB.

## 7. Unverified practice (label it if you use it) [S61]
Commonly recommended but not verified in research: ASTC compression (for example 6×6 blocks) for UI on modern mobile; Read/Write and mipmaps off for UI sprites; UI packed into Sprite Atlases to cut draw calls. Present these as "common practice" and hand implementation questions to unity-engineer.

## 8. Checklist: why does the art look wrong on device (inference)
| # | Symptom | Check | Source for the underlying fact |
|---|---|---|---|
| 1 | UI too big/small or cropped at some aspect ratios | Canvas Scaler mode is Scale With Screen Size, Reference Resolution documented, Match value chosen for the orientation (a portrait game usually wants width-driven or Expand so nothing is cropped) | [S48] |
| 2 | Sprites at the wrong scale next to each other | Reference Pixels Per Unit equals the sprites' PPU | [S48, S55] |
| 3 | Blurry UI art | mipmaps off for UI, Bilinear filter, art authored at the reference resolution or higher | [S55] |
| 4 | Pixel art smeared | Point filter, integer scale | [S55] |
| 5 | HUD under the notch or home indicator | every HUD root inside `Screen.safeArea` (Y inverted for UI Toolkit) | [S50] |
| 6 | Square boxes in text | fallback chain covers every character used | [S52, S53] |
| 7 | Soft or clipped text effects | SDF atlas padding and sampling size fit the largest size and effects | [S54] |
| 8 | Looks fine in the Editor, wrong on phone | simulator does not model rendering; mark Needs device check | [S51] |
| 9 | Auto-sized text below the floor | read the TMP component's final size at runtime at the smallest size; compare to references/standards.md section 6 | [S14, S22] |

## 9. Where Unity projects hide the look
- Scene and prefab YAML (`m_Color`, font sizes, RectTransform sizes); `scripts/color_inventory.py` reads Unity YAML colours.
- Editor-only layout builders or menu tools that construct or restyle UI; they are often the real source of the look, and editing a scene by hand gets overwritten by them. Find them before recommending a fix location.
- Static token classes, ScriptableObject themes, USS stylesheets (UI Toolkit), materials and shaders with hard-coded colours.
- Import settings (`.meta` files) for filter mode, PPU and compression.
- The profile's "Tests and gates → do-not-run" list: generators or builders that overwrite assets. Read it before running any Editor menu item.
