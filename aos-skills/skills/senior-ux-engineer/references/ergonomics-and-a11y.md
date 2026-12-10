# Ergonomics and accessibility: the numbers and the checks
What: platform-owner and WCAG numbers for touch targets, text, contrast, safe areas and motion; thumb-zone placement; screen-reader and OS-setting hooks; colour-vision guidance; a per-screen accessibility check table.
When: open while filling the layout, component and accessibility sections of a spec, and again when verifying an implementation. The project's own floors (profile: Source of truth, design tokens / style guide) win where they are stricter.
Evidence: Apple HIG, Android developer docs, WCAG Understanding documents and UnityCsReference are Fetched; Material 9 mm / 8 dp, thumb-zone data, Game Accessibility Guidelines tiers and Unity Accessibility manual pages are Via search; colour-vision prevalence and Xbox guideline details are Unverified.

## Contents
1. Touch targets and spacing
2. Text size and scaling
3. Contrast
4. Thumb zones and grip
5. Aspect ratios, safe areas, cutouts, edge-to-edge
6. Motion and Reduce Motion
7. Screen readers and OS accessibility settings
8. Colour vision
9. Guideline bodies for games (GAG, XAG)
10. Per-screen accessibility check table

---

## 1. Touch targets and spacing

| Rule | Number | Label | Source |
|---|---|---|---|
| Apple, controls | at least 44 × 44 pt | Fetched | [S10] |
| Apple HIG button size, iOS/iPadOS | default 44 × 44 pt, minimum 28 × 28 pt | Fetched | [S9][S11] |
| Apple HIG button size, other platforms | macOS 28/20; tvOS 66/56; visionOS 60/28; watchOS 44/28 (default/minimum, pt) | Fetched | [S9][S11] |
| Android recommended minimum | 48 × 48 dp for touch; precise pointers may be smaller | Fetched | [S15] |
| Material physical size | 48 dp is about 9 mm regardless of screen size | Via search | [S16] |
| Material visual vs hit area | a 24 dp icon can carry padding to a 48 dp target | Via search | [S16] |
| Material spacing | targets separated by 8 dp or more | Via search | [S16] |
| WCAG 2.5.8 Target Size (Minimum), AA | 24 × 24 CSS px, or the spacing exception: a 24 px diameter circle on each undersized target must not intersect other targets or circles; also Equivalent, Inline, User agent control, Essential exceptions | Fetched | [S17] |
| WCAG 2.5.5 Target Size (Enhanced), AAA | 44 × 44 CSS px | Fetched | [S18] |

How to apply: spec every interactive control at the platform default (44 pt / 48 dp), not the minimum, because the minimum is for exceptional cases and a thumb on a moving phone is not a precise pointer. Where a visual element must be small (a card edge, a map pin), enlarge the hit area, not the art [S16]. Never go under the WCAG 24 px floor for anything tappable [S17]. Convert to the engine's units using the project's scaling rule (profile: Engine and launch, sizes; or the project's own dp/metric helper if discovery finds one).

## 2. Text size and scaling

- Apple: text at least 11 pt to be legible without zooming [S10]; HIG text sizes iOS/iPadOS default 17 pt, minimum 11 pt; tvOS 29/23; visionOS 17/12; watchOS 16/12 [S9][S11].
- Apple: let people enlarge text by at least 200 percent (140 percent on watchOS) [S11].
- Apple, games: let players customise type size, control mapping, motion intensity and sound balance [S9]. For Unity games with custom fonts, Apple points to its Unity plug-ins for Dynamic Type, or to another in-game text-size control [S14].
- Auto-shrinking text needs a floor: whatever sizing mechanism the engine uses, its minimum must not fall below the project's minimum legible size (profile or tokens; else the platform minimum above). Engine specifics: unity-ui-implementation.md section 5.

## 3. Contrast

| Rule | Normal text | Large text | Label | Source |
|---|---|---|---|---|
| WCAG 1.4.3 (AA) | 4.5:1 | 3:1; large = 18 pt, or 14 pt bold (1 pt = 1.333 px, so about 24 px / 18.5 px) | Fetched | [S19] |
| Apple HIG | up to 17 pt: 4.5:1 | 18 pt and above: 3:1; bold text of any size: 3:1 | Fetched | [S11] |
| Android | under 18 sp, or bold under 14 sp: 4.5:1 | all other text: 3:1 | Fetched | [S15] |

Exceptions in WCAG 1.4.3: decorative text, logos, inactive UI components, incidental text [S19]. Note the sources disagree on bold: Apple applies 3:1 to bold text of any size; WCAG and Android need 14 pt / 14 sp bold. Use the stricter WCAG/Android rule unless the project documents otherwise, because it satisfies all three.

Measuring contrast across the whole visual system is art-director's job; this skill measures the pairs its own spec introduces and records the ratio in the accessibility table.

## 4. Thumb zones and grip

Hoober observed over 1,300 people using phones: 49% one-handed, 36% cradled (one thumb doing most of the work), 15% two-handed; about 75% of interactions are thumb-driven. Zones: easy (bottom third), stretch (middle third), hard (top third) [S21]. The primary article was unreachable; figures are as reported by secondary sources.

Placement rules that follow:
- Primary and frequently repeated actions in the bottom third.
- Rare, destructive or navigation-away actions can live in the top third, where an accidental tap is less likely.
- Content the player reads (board, cards, status) can sit in the middle and top; controls that act on it sit below it.
- Check both hands: a bottom-right primary button is easy for a right thumb and a stretch for a left thumb. A centred or full-width primary avoids picking a side.
- Landscape two-thumb games: controls hug the lower left and right corners; keep the centre for content.

## 5. Aspect ratios, safe areas, cutouts, edge-to-edge

- Apple, games: in-game menus must adapt to aspect ratios such as 16:10, 19.5:9 and 4:3; use dynamic layouts with relative constraints, avoid fixed layouts; rely on platform safe areas [S9].
- Apple, layout: the safe area is the part of the window not covered by hardware features or bars; respect it so system UI and features like the Dynamic Island do not obstruct content. Base layout on size classes, not device type; even a landscape-only game must resize well [S12].
- Android: cutout information comes from `WindowInsetsCompat.getDisplayCutout()` (safe insets plus bounding rectangles); `layoutInDisplayCutoutMode` has DEFAULT, ALWAYS, SHORT_EDGES and NEVER, and an app targeting SDK 35 on Android 15 gets ALWAYS as the only allowed mode for non-floating windows [S22].
- Android: edge-to-edge is enforced on Android 15 (API 35) and higher once the app targets SDK 35; apps must handle insets. Inset types include `systemBars()`, `displayCutout()` and `systemGestures()` [S23].

Consequences for every spec: each screen root sits inside a safe-area container; backgrounds may bleed to the edge, controls and text may not; safe area is re-read on orientation or resolution change; the verification matrix includes the three Apple ratios plus the project's smallest supported phone (profile: Engine and launch, sizes). Engine implementation: unity-ui-implementation.md section 4.

## 6. Motion and Reduce Motion

Apple's Reduce Motion guidance (Fetched) [S11]: when the setting is on, reduce automatic and repetitive animation including zooming, scaling and peripheral motion. Specifically:
- tighten animation springs to reduce bounce;
- track animations directly with the player's gesture;
- avoid animating depth changes in z-axis layers;
- replace x, y and z transitions with fades;
- avoid animating into and out of blurs.

Apple Motion (Fetched) [S13]: make motion optional; do not use it as the only way to convey important information; keep feedback animations brief and precise; avoid motion on frequent interactions; let people cancel motion. (visionOS adds: avoid sustained oscillation around 0.2 Hz.)

WCAG 2.3.3 Animation from Interactions (AAA, Fetched) [S20]: motion from interactions can cause dizziness, nausea and headaches for people with vestibular disorders; approaches are to remove non-essential animation, offer a control, or honour the OS/browser reduced-motion preference (`prefers-reduced-motion` on the web).

Spec rule: every motion row in a spec has a Reduce Motion column. Provide an in-game Reduce Motion setting and default it from the OS setting where the engine or a native plug-in can read it (Unity's fetched `AccessibilitySettings` exposes no reduce-motion property; see section 7).

## 7. Screen readers and OS accessibility settings

Platform requirements (Android, Fetched) [S15]: give each UI element a content description (unique within lists), expose roles, and pass null for decorative elements so the reader skips them.

**Unity (engine-specific).** The Accessibility module lets a game talk to native screen readers and read system settings; its `AccessibilityHierarchy` is a separate data model from the UI hierarchy, navigated depth-first; supported readers are TalkBack, VoiceOver (iOS), Narrator and VoiceOver (macOS), with the desktop pair added in Unity 6.3 [S41] (Via search). From the source (Fetched):
- `AssistiveSupport.isScreenReaderEnabled`; `AssistiveSupport.activeHierarchy` (set to null automatically when the screen reader turns off, except in the Editor; switching hierarchies is costly on iOS/macOS and scales with size); `notificationDispatcher` for announcements, page-scrolled, screen-changed and layout-changed notifications; `screenReaderStatusChanged` event on the main thread. Platforms: Android 8.0+ (API 26+), iOS, macOS, Windows Player [S42].
- `AccessibilitySettings.fontScale`, `isBoldTextEnabled` (Android 12+/API 31 only; may fail on OEM-modified Android), `isClosedCaptioningEnabled`; events `fontScaleChanged`, `boldTextStatusChanged` (iOS only; Android restarts the app), `closedCaptioningStatusChanged`. These APIs are Android and iOS only [S43].
- No reduce-motion property was found in the fetched `AccessibilitySettings` source; whether a later 6.x adds one is Unverified [S43].

Spec rules: every screen lists its screen-reader nodes (label, role, state, order) and the announcements it makes on state changes (turn changes, errors, results). When the project already has an accessibility port or announcer (discovery: search for "Accessibility", "Announce", "AssistiveSupport"), specify against it rather than calling the engine API directly; if the port has no production implementation, say so as a gap rather than assuming speech works.

Other engines: map the same four needs (labels and roles, order, announcements, OS text/motion settings) to the engine's facilities; this skill has no sourced API facts for them, so look them up and cite what you use.

## 8. Colour vision

Rule (Fetched): never convey information by colour alone; add distinct shapes, icons, text or patterns [S11]; Apple repeats this for games ("avoid relying solely on color to convey an important detail") [S9].

Background, commonly cited but Unverified this round [S44]: colour-vision deficiency is often quoted at roughly 1 in 12 men and 1 in 200 women, and the Okabe–Ito palette is a commonly recommended colour-blind-safe categorical set. Unity's Accessibility module tree contains `VisionUtility.cs`, historically the home of a colour-blind-safe palette helper; its current behaviour was not verified [S43].

Checks: for every colour-coded state in the spec (team, suit, rarity, valid/invalid, owned/locked), name the second channel (icon, shape, label, position). Review the screen in greyscale; if two states merge, the spec fails.

## 9. Guideline bodies for games

- **Game Accessibility Guidelines** (since 2012; Via search) [S39]: three tiers. Basic: easy, wide-reaching, applies to almost all mechanics. Intermediate: some planning, often just good design. Advanced: complex adaptations for profound impairments or niche mechanics. Categories: motor, cognitive, vision, hearing, speech, general; each guideline carries rationale, tips and shipped examples. Use the tiers to prioritise: a spec should meet the Basic items that apply before anything else. Specific item wording was not verified; read the live list when citing an item.
- **Xbox Accessibility Guidelines** exist and cover text display, contrast, additional channels for visual/audio information, subtitles and more; numbering and numeric minimums were Unverified this round [S40]. Cite them only after reading the live page.

## 10. Per-screen accessibility check table

Copy into every spec; at least these rows, each with threshold, source, and how it will be verified (measured / seen at size / test / screen reader on device).

| # | Check | Threshold | Source |
|---|---|---|---|
| A1 | Every tappable control's hit area | ≥ 44 pt / 48 dp (never < 24 px) | [S10][S15][S17] |
| A2 | Gap between adjacent targets | ≥ 8 dp or WCAG spacing circle | [S16][S17] |
| A3 | Body text size at default setting | ≥ project floor, else ≥ 11 pt minimum / 17 pt default (iOS) | [S10][S11] |
| A4 | Text at maximum scaling | layout survives 200% (or documented cap with scroll) | [S11] |
| A5 | Text contrast, each new pair | 4.5:1 normal, 3:1 large | [S19][S11][S15] |
| A6 | Colour-only information | none; second channel named | [S11][S9] |
| A7 | Safe area | no control or text outside it at every matrix size | [S12][S23] |
| A8 | Aspect ratios | 16:10, 19.5:9, 4:3 plus smallest supported phone | [S9] |
| A9 | Primary action placement | bottom third / thumb easy zone unless justified | [S21] |
| A10 | Reduce Motion | every motion row has a non-motion alternative | [S11][S20] |
| A11 | Motion as sole carrier | none | [S13] |
| A12 | Screen reader | every control labelled with role and state; decorative nodes excluded; order matches visual order | [S15][S41] |
| A13 | Announcements | state changes the player must know about are announced | [S42] |
| A14 | Audio-only information | has a visual equivalent (captions/icons) | [S9] |
| A15 | Settings reachable | text size, motion, audio balance reachable from this screen's context | [S9] |
