# UI implementation: tokens to code, and the Unity UI stack
What: how a spec becomes UI code. Part 1 is engine-agnostic (discovery, DTCG design tokens). Part 2 is labelled Unity: uGUI vs UI Toolkit, Canvas Scaler, safe area, TextMeshPro, UI Toolkit runtime and binding, accessibility hooks, motion tokens, verification. Part 3 is a short note for other engines.
When: Entry B (implement a screen or flow), and while choosing token names in Entry A. Read Part 1 first every time; read Part 2 only for Unity projects (profile: Engine and launch).
Evidence: DTCG spec, Unity's agent-plugin skills and UnityCsReference are Fetched; Unity Manual pages (UI comparison, Canvas Scaler, TSS, Screen.safeArea) and community patterns are Via search; conventions with no official source are labelled as convention.

## Contents
Part 1 (any engine)
1. Discover before you build
2. Design tokens: the DTCG format and a pipeline
Part 2 (Unity)
3. Choosing uGUI or UI Toolkit
4. uGUI layout: Canvas Scaler, anchors, layout groups, raycasts
5. Safe area in uGUI and UI Toolkit
6. TextMeshPro: auto-size floors and performance
7. UI Toolkit runtime: PanelSettings, data binding, PanelRenderer
8. Tokens in Unity
9. Accessibility hooks in code
10. Motion tokens and Reduce Motion in code
11. Verifying: Device Simulator, tests, evidence
Part 3
12. Other engines

---

# Part 1: any engine

## 1. Discover before you build

A project that already has a UX doc, token file or responsive components has made decisions you must not silently re-make, because two token systems or two safe-area components drift apart and the players see both. Start from the profile (Source of truth: product docs, design tokens / style guide; Engine and launch: sizes, safe-area method; Modes and surfaces: the screen map). Then confirm by searching the repo:

| Looking for | Search for (adapt to the repo) |
|---|---|
| UX / experience doc | files named like `EXPERIENCE`, `UX`, `ux-spec`, `DESIGN`, `style-guide`; numbered UX requirements (IDs such as `UX-…`, `DR-…`) |
| Token source | `*.tokens.json`, `*.tokens`, a `tokens/` folder, front-matter tokens in a design doc, a static `DesignTokens`/`Theme`/`Palette` class, a Theme ScriptableObject, `.uss`/`.tss` files with `--` custom properties |
| Scaling rule | a dp/metric helper, a custom Canvas Scaler, reference resolution constants |
| Safe area | `safeArea`, `SafeArea`, `cutouts`, `WindowInsets` |
| Responsive helpers | orientation or breakpoint components, "cramped"/scroll fallbacks, content-column width clamps |
| Accessibility | contrast helpers, an announcer or accessibility port, font-scale handling, a Reduce Motion setting |
| UI builders | Editor scripts that build or restyle UI, runtime factories for rows and buttons |
| Analytics | an analytics port or service, an event-name constants file |
| Story / spec shape | the project's story template or an existing story with UI acceptance criteria |

Record what you found in the spec's "Inherited decisions" section. Reuse beats reinvention: extend the existing token set and components, and propose a change to them only with a reason.

## 2. Design tokens: the DTCG format and a pipeline

The W3C Design Tokens Community Group format reached a stable version **2025.10 on 2025-10-28**; tools may use dates as versions [S27]. Its rules (Fetched) [S28]:
- Files are JSON with extension `.tokens` or `.tokens.json`; MIME type `application/design-tokens+json` (plain `application/json` acceptable as fallback).
- Any object with `$value` is a token. Names must not start with `$` and must not contain `{`, `}` or `.`.
- `$type` is required, either on the token or inherited from its group; `$description` is optional; `$deprecated` may be `true`, a reason string, or `false`; `$extensions` holds tool-specific data under reverse-domain keys.
- Aliases: `{group.token}` resolves to the target token's `$value` and can only target whole tokens; JSON Pointer `$ref` (e.g. `#/group/token/$value`) reaches sub-properties; references must not be circular.
- Primitive types: `color` (object with `colorSpace`, `components`, optional `alpha`, `hex`); `dimension` (`{value, unit}` with unit `px` or `rem`); `fontFamily`; `fontWeight` (1–1000 or a named weight); `duration` (`{value, unit}` with `ms` or `s`); `cubicBezier` (`[P1x, P1y, P2x, P2y]`); `number`. Composite types (typography, shadow, border, transition, gradient, strokeStyle) exist; their exact shapes were not fetched, so check the spec before using them.

Figma announced native DTCG variable import/export (Schema 2025), and exporter plugins exist; Style Dictionary v4 is a common transform step (all Via search) [S29].

Minimal example (shape per [S28]):

```json
{
  "color": {
    "$type": "color",
    "surface": { "base": { "$value": { "colorSpace": "srgb", "components": [0.07, 0.09, 0.12], "hex": "#12171F" } } },
    "action": { "primary": { "$value": { "colorSpace": "srgb", "components": [0.98, 0.76, 0.2], "hex": "#FAC233" } } },
    "text": { "on-action": { "$value": "{color.surface.base}" } }
  },
  "space": { "$type": "dimension", "2": { "$value": { "value": 8, "unit": "px" } } },
  "motion": {
    "duration": { "$type": "duration", "ack": { "$value": { "value": 80, "unit": "ms" } } },
    "ease": { "$type": "cubicBezier", "out": { "$value": [0.2, 0, 0, 1] } }
  }
}
```
(The values are placeholders; the token names show a three-level role naming: category, role, variant.)

Pipeline (convention, not a standard): design tool variables → DTCG `.tokens.json` in the repo (the single source) → a generator → engine-native encodings (Part 2 section 8 for Unity). Name tokens by role (`color.action.primary`), not by value (`color.yellow`), because roles survive a re-skin. When the project keeps tokens somewhere else (a design doc's front matter, a static class), treat that as the source and do not introduce a second one; propose migration as a separate decision.

---

# Part 2: Unity (engine-specific)

## 3. Choosing uGUI or UI Toolkit

First rule: use the stack the project already uses for this surface (profile or discovery). Mixed projects are normal. For a new surface:

- Unity's own agent guidance (Fetched) [S31]: **uGUI is the default** for new runtime/game UI when there is no framework preference, for projects with mobile or performance constraints, for pre-6.0 Unity, and for existing Canvas-based projects. **UI Toolkit** is recommended for Unity 6.0+ projects, projects already using `.uxml`/`.uss`, and when CSS-like styling is wanted.
- Unity Manual comparison page for 6000.1 (Via search) [S36]: uGUI listed as recommended for runtime UI, UI Toolkit as the alternative; UI Toolkit recommended for multi-resolution menus and HUD in intensive UI projects; uGUI for world-space, VR, and UI needing custom shaders and materials; UI Toolkit not yet at feature parity. Later 6.x pages may word this differently.
- Practitioner guidance (Via search) [S38]: UI Toolkit for heavy data-driven screens (runtime data binding, virtualised lists); uGUI for world-space, custom shaders, and Animator/Timeline-driven UI.

## 4. uGUI layout

Canvas Scaler (Unity agent guidance, Fetched) [S32]:
- UI Scale Mode **Scale With Screen Size** by default; Constant Pixel Size only for pixel-art or fixed-resolution games.
- Reference Resolution per the project standard (the guidance's example is 1920×1080).
- **Match Width Or Height = 0.5** as the default.
- If a Canvas already uses Constant Pixel Size, ask before changing it, because every child layout was tuned against it.

The manual describes the match modes Match Width or Height, Expand and Shrink (Via search) [S37]. Portrait games usually swap the reference resolution (for example 1080×1920); layouts that are height-critical (stacked content that must fit vertically) are often biased toward matching height. Those two points are practice, not documented rules: decide per orientation and verify on the aspect-ratio matrix. If the project has its own scaler or unit helper (discovery), use it; do not add a second.

Also from the same guidance [S32]: TextMeshPro for all text, not legacy Text; anchors and Layout Groups rather than absolute pixel positions; `Raycast Target = false` on non-interactive graphics (fewer raycast hits, fewer accidental blocks of taps).

Layout rules that follow from Unity's text guidance (isolate volatile elements on their own Canvas [S34]): keep frequently changing elements (timers, counters, scores) off Canvases that hold large static layouts; avoid nested Layout Groups and Content Size Fitters on elements that change every frame. Hit area: size the RectTransform of the Button (or a transparent child with Raycast Target on) to the target size from ergonomics-and-a11y.md, even when the art is smaller.

## 5. Safe area

Unity's official NotchSafeAreaSample demonstrates `Screen.safeArea` and `Screen.cutouts` with the Device Simulator; its script reads and draws them and does not itself anchor a RectTransform (Fetched) [S24]. The Scripting API notes that the safe-area origin is the **bottom-left** of the screen, so UI Toolkit (top-left origin) needs the y coordinate inverted (Via search) [S25].

**uGUI pattern** (community convention; widely shared as a `SafeArea` component) [S26]. Put it on a full-stretch child of the Canvas that parents all interactive content; backgrounds stay outside it so they still bleed to the edges.

```csharp
using UnityEngine;

[RequireComponent(typeof(RectTransform))]
public sealed class SafeAreaFitter : MonoBehaviour
{
    RectTransform _rect;
    Rect _lastSafe;
    Vector2Int _lastSize;

    void Awake() { _rect = (RectTransform)transform; Apply(); }

    void Update()   // safe area changes with orientation and resolution
    {
        if (Screen.safeArea != _lastSafe || Screen.width != _lastSize.x || Screen.height != _lastSize.y)
            Apply();
    }

    void Apply()
    {
        _lastSafe = Screen.safeArea;
        _lastSize = new Vector2Int(Screen.width, Screen.height);
        if (Screen.width <= 0 || Screen.height <= 0) return;
        // Screen.safeArea and RectTransform anchors both use a bottom-left origin.
        Vector2 min = _lastSafe.position, max = _lastSafe.position + _lastSafe.size;
        _rect.anchorMin = new Vector2(min.x / Screen.width, min.y / Screen.height);
        _rect.anchorMax = new Vector2(max.x / Screen.width, max.y / Screen.height);
        _rect.offsetMin = Vector2.zero;
        _rect.offsetMax = Vector2.zero;
    }
}
```

**UI Toolkit.** Derive insets from `Screen.safeArea` in screen pixels, inverting y: left = `x`; right = `Screen.width - (x + width)`; bottom = `y`; top = `Screen.height - (y + height)`. Convert those pixels to panel units using the panel's scaling (look up the conversion API for the project's Unity version), then apply them as padding on the root element. The Manual snippet as quoted in search results used `Screen.height - Screen.safeArea.y` for y [S25]; that expression is the bottom edge in top-left coordinates, so derive from the formulas above and verify on the Device Simulator rather than copying the snippet.

## 6. TextMeshPro

From Unity's TMP optimisation guidance (Fetched) [S34]:
- **Disable Auto Size at runtime once layout is locked.** Auto Size causes CPU spikes when text changes often (timers, counters, chat); keep it for static labels only.
- Parent frequently changing TMP elements to their own Canvas to scope rebuilds.
- Static fonts: SDF16 atlas at sampling point size 72+; sampling point sizes roughly 70–90 for Latin and 36–50 for CJK; padding about 10% of the sampling size; dynamic atlases 512–1024; Font Asset Scale 1.0; enable Clear Dynamic Data On Build on dynamic fallbacks; use Material Presets rather than duplicate font assets; `Atlas Population Mode = Dynamic OS` (TMP 3.2.0-pre.3+) to use system fonts on iOS/Android.
- TMP's changelog notes Auto Size Min/Max are clamped to 0–32767 and auto-size line spacing iterates less (Via search) [S35].

**Auto-size floors.** Wherever Auto Size stays on, set Font Size Min to the project's minimum legible size (token), never lower, because auto-shrink otherwise produces text below every platform floor on small phones. Check it at the smallest supported device: rendered pixels = font size in canvas units × the Canvas scale factor; divide by the device's pixel density to compare against 11 pt minimum / 17 pt default (iOS) or the project floor [S10][S11]. If the text does not fit at the floor, the fix is layout (wrap, truncate with full text available, scroll), not a smaller floor.

## 7. UI Toolkit runtime

From Unity's UI Toolkit agent guidance (Fetched) [S33]:
- A `PanelSettings` asset is required; runtime UI does not render without it.
- Runtime data binding: mark source properties `[CreateProperty]`; bind with `DataBinding` and a `dataSourcePath` built from `new PropertyPath(nameof(...))`; modes `ToTarget` (default), `ToSource`, `TwoWay`; call `SetBinding()` in `OnEnable` and `ClearBinding()` in `OnDisable`; UXML supports `<Bindings><engine:DataBinding data-source-path="..."/></Bindings>`.
- **Unity 6.6+: `PanelRenderer` replaces `UIDocument`** for runtime UI with bindings and offers `RegisterUIReloadCallback()`. Check the project's Unity version (profile: Engine and launch) before choosing between them.

## 8. Tokens in Unity

- **UI Toolkit**: USS custom properties (`--color-action-primary: #FAC233;`) used with `var(--color-action-primary)`; Theme Style Sheets (`.tss`) are USS files treated as a theme asset, usually `@import` shared sheets, and can be switched at runtime for themes or platform variants (Via search) [S30]. Generate a variables sheet from the DTCG file; keep light/dark or seasonal themes as TSS files that assign those variables.
- **uGUI/TMP** (convention; no official Unity guidance found): a generated static class of constants, or a Theme ScriptableObject, read by components that apply colour, spacing and font sizes. Prefer whatever the project already has. A small "token applier" component per element (colour role, text style) keeps scenes and prefabs pointing at roles rather than raw values, so a token change reaches every screen.
- Units: express DTCG dimensions in `px` for Unity; the research found no `rem` equivalent in USS (verify against the project's version). DTCG `duration` maps to USS `transition-duration` values and to tween durations in code.
- Map colours through the project's contrast helper if one exists, and add a test that every text/background token pair used by the spec meets its ratio (section 11).

## 9. Accessibility hooks in code

API facts are in ergonomics-and-a11y.md section 7 (`AssistiveSupport`, `AccessibilitySettings`) [S42][S43]. Implementation pattern:
- **Text scaling**: read `AccessibilitySettings.fontScale` at boot and on `fontScaleChanged`, combine it with the in-game text-size setting, and apply it through the typography tokens (one multiplier), capped at what the layout was verified for. Apple asks for at least 200% [S11]; Apple's Unity plug-ins support Dynamic Type for custom fonts [S14].
- **Screen reader**: when `AssistiveSupport.isScreenReaderEnabled` is true, build an `AccessibilityHierarchy` mirroring the screen's nodes from the spec (label, role, state, order) and set it active; rebuild or update on screen change and send a screen-changed notification; send announcements through `notificationDispatcher` for the events the spec lists. Switching hierarchies is costly on iOS/macOS, so update nodes rather than swapping whole hierarchies on every change [S42].
- **Reduce Motion**: no Unity property was found [S43]; implement an in-game setting and read the OS value through a native plug-in where the project has one.
- If the project has an accessibility port or announcer, implement against the port so Application-level code stays engine-free, and flag a missing production implementation as a gap.

## 10. Motion tokens and Reduce Motion in code

Route every UI animation through a small motion service that reads duration and easing tokens and a `ReduceMotion` flag. With the flag on, the service substitutes the spec's alternative (fade, instant state change, no shake, no zoom, no parallax) per Apple's list [S11]. The first acknowledgement of a tap (pressed visual, sound, haptic) is not a tween: set it on the same frame as the input event so it lands inside the feedback budget in game-ux-theory.md section 5 [S50].

## 11. Verifying

- **Device Simulator** for safe area, cutouts and aspect ratios (the official sample exists for this purpose) [S24]. Cover 16:10, 19.5:9, 4:3 [S9] plus the profile's smallest phone and tablet sizes.
- **Automated checks** in the project's test framework (profile: Tests and gates): token pair contrast ratios; minimum hit-area size of interactive prefabs at the reference resolution; Auto Size Min ≥ floor on every TMP component in the screen's prefabs; every scene or screen key registered; presence of the safe-area container at each screen root. These fail a gate without a human.
- **Wiring**: a serialized field, scene key or new control is not shipped until the scene or prefab references it. If the project wires scenes through Editor builders or an operator pass, say which, and do not call the work done until that has happened or the gap is recorded where the project records deferred work (profile: Source of truth, known gaps).
- **Evidence**: screenshots at each matrix size, taken through game-playtest-harness, attached to the implementation report.

---

# Part 3: other engines

The same decisions apply everywhere: one token source with engine-native encodings; a safe-area root container; a scaling rule tied to physical size; text sizing with a floor; a motion layer with a reduce-motion switch; a screen-reader node model; analytics behind a port. This skill has no sourced API facts for Godot, Unreal or web engines beyond the web's `prefers-reduced-motion` preference named in WCAG 2.3.3 [S20]. Look up the engine's current equivalents, cite them in the spec, and keep the Part 1 structure.

# Part 4: Unity project conventions and worked examples (moved from SKILL.md)

## 13. Choosing a UI system: defaults

Unity's own guidance defaults to uGUI for new mobile runtime UI with no framework preference, and recommends UI Toolkit for Unity 6.0+ projects, projects already on UXML/USS, or when CSS-like styling is wanted [S31][S36]. Use the UI system the surface already uses. Details are in section 3.

## 14. Builder-generated scenes and prefabs

If scenes or prefabs are generated or restyled by builder code, change the builder and re-run it (per the profile's do-not-run list), not the generated scene by hand.

## 15. Worked examples (Entry B, Unity)

**Weak:** "Built the reward panel; tests pass."

**Good:**
- Built in uGUI (this surface's existing stack) under the existing safe-area component; every colour, size and duration bound to tokens (grep for literals: none).
- Auto Size off on the count-up; title floor set to `type.min`.
- Verification matrix 12/12 cells captured (paths listed); the reduced-motion path matches the spec; screen-reader pass not run on a device, recorded in the known-gaps file.
- New Editor check fails if the Claim hit area falls below the target token or any text pair drops under its ratio.
- Panel wired into the scene by the project's layout builder (commit listed).
