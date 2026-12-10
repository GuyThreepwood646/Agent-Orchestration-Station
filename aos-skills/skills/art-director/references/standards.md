# Standards: the exact numbers
What: WCAG 2.2 criteria text and thresholds, Apple HIG and Android accessibility numbers, game-specific text guidance, Material 3 type/shape/motion tokens, and the DTCG 2025.10 token format.
When: open it while building the coverage-matrix columns (to know which floor each column checks) and again when writing any finding that cites a threshold.
Evidence: WCAG, Apple, Android and Material token values are Fetched from primary sources; Xbox and Game Accessibility Guidelines numbers are Via search or a community mirror, and conflict with each other (noted). Tags point to references/sources.md.

## Contents
1. How to use these numbers in an audit
2. WCAG 2.2: criteria that apply to game visuals
3. Apple Human Interface Guidelines
4. Android
5. Game-specific text and motion guidance (Xbox, Game Accessibility Guidelines)
6. A defensible floor stack for a phone game (inference)
7. Material 3 reference tokens: type, shape, motion
8. Motion rules and a reduced-motion pattern
9. DTCG 2025.10 token format
10. Measuring: formulas and conversions

---

## 1. How to use these numbers in an audit
- Quote the criterion number and level with every threshold (for example "WCAG 1.4.3 AA, 4.5:1"), because the developer fixing it needs to know whether it is a legal-style floor (A/AA), a stretch goal (AAA), or a platform convention.
- WCAG is written for web content in CSS pixels; games are not bound by it, but it is the most precise public vocabulary for contrast, flashing and target size, which is why platform owners reuse its numbers (Apple's Accessibility Inspector contrast table is "values from WCAG Level AA" [S13]). Say "WCAG-derived" when applying it to a game surface.
- When two sources disagree, report both numbers and which one you applied; the conflicts are listed at the end of references/sources.md.
- The project may set its own floors (a tokens file, an accessibility section in a UX doc). Read them from the profile's "Source of truth" section; a project floor stricter than the standard wins, and one looser than the standard is itself a finding.

## 2. WCAG 2.2: criteria that apply to game visuals
All Fetched from the w3c/wcag source [S1–S12]. Publication as a W3C Recommendation in October 2023 is commonly stated but was not verified in research [S59].

| SC | Level | Rule (exact wording where quoted) | Numbers | Game surfaces it hits |
|---|---|---|---|---|
| 1.4.1 Use of Color [S1] | A | "Color is not used as the only visual means of conveying information, indicating an action, prompting a response, or distinguishing a visual element." | none | Team/seat colours, suit or element colours, rarity tiers, valid/invalid move tint, health bars |
| 1.4.3 Contrast (Minimum) [S2] | AA | "The visual presentation of text and images of text has a contrast ratio of at least 4.5:1" | 4.5:1; large text 3:1; no requirement for incidental text (inactive UI, pure decoration, invisible, part of a picture with significant other content) or logotypes | All HUD text, buttons, chips, tooltips, subtitles |
| 1.4.6 Contrast (Enhanced) [S3] | AAA | same shape | 7:1; large text 4.5:1 | Stretch target for body copy and subtitles |
| 1.4.11 Non-text Contrast [S4] | AA | UI components and graphical objects "have a contrast ratio of at least 3:1 against adjacent color(s)" | 3:1; exceptions: inactive components, user-agent-determined appearance, essential presentation | Button edges, card borders, icons, tokens and pieces on a board, focus rings, meters |
| 1.4.4 Resize Text [S5] | AA | "text can be resized without assistive technology up to 200 percent without loss of content or functionality" | 200 % | Text-size settings, auto-shrink text, fixed-size panels |
| 1.4.12 Text Spacing [S6] | AA | no loss of content when the user sets line height ≥1.5× font size, paragraph spacing ≥2×, letter spacing ≥0.12×, word spacing ≥0.16× | 1.5 / 2 / 0.12 / 0.16 | Long-form text panels, tutorials, codex/lore |
| 2.2.2 Pause, Stop, Hide [S7] | A | automatically moving, blinking or scrolling content that "lasts more than five seconds" needs a way to pause, stop or hide it unless essential | 5 s | Looping marquee, ambient menu animation, auto-scrolling tickers |
| 2.3.1 Three Flashes or Below Threshold [S8] | A | nothing "flashes more than three times in any one second period, or the flash is below the general flash and red flash thresholds" | ≤3 flashes/s | Hit flashes, critical/jackpot bursts, screen-wide colour pulses |
| 2.3.3 Animation from Interactions [S9] | AAA | "Motion animation triggered by interaction can be disabled, unless the animation is essential" | none | Card flips, screen shake on tap, parallax, camera moves |
| 2.5.5 Target Size (Enhanced) [S10] | AAA | "at least 44 by 44 CSS pixels" | 44×44 | Primary actions |
| 2.5.8 Target Size (Minimum) [S11] | AA | a "solid 24 by 24 CSS pixel square" fits in the target; spacing exception: an "imaginary 24 CSS pixel diameter circle" centred on each undersized target does not intersect another target or circle | 24×24 | Every tappable control; the Understanding doc recommends aiming for 2.5.5 on important controls |

**Large text** [S12]: "at least 18 point or 14 point bold or font size that would yield equivalent size for Chinese, Japanese and Korean (CJK) fonts"; notes put 14 and 18 pt at roughly 1.2 and 1.5 em (120 % / 150 %) of default body size, measured as delivered, not after user resize. The CSS-pixel equivalents often quoted (24 px and 18.67 px) are commonly stated but were not verified in research [S60]; on a phone, use the platform thresholds in sections 3 and 4 instead.

## 3. Apple Human Interface Guidelines
### Hit targets [S13, S17]
| Platform | Default | Minimum |
|---|---|---|
| iOS, iPadOS | 44×44 pt | 28×28 pt |
| macOS | 28×28 pt | 20×20 pt |
| tvOS | 66×66 pt | 56×56 pt |
| visionOS | 60×60 pt | 28×28 pt |
| watchOS | 44×44 pt | 28×28 pt |

Padding: "about 12 points of padding around elements that include a bezel. For elements without a bezel, about 24 points of padding." [S13]. visionOS button centres "at least 60 points apart" [S19].

### Contrast (Accessibility Inspector, "values from WCAG Level AA") [S13]
| Text | Minimum ratio |
|---|---|
| Up to 17 pt | 4.5:1 |
| 18 pt and larger | 3:1 |
| Any bold text | 3:1 |

Note the Apple table treats any bold weight as 3:1, which is looser than WCAG's "14 pt bold" rule; state which you applied.

### Text sizes [S14]
| Platform | Default | Minimum |
|---|---|---|
| iOS, iPadOS | 17 pt | 11 pt |
| macOS | 13 pt | 10 pt |
| tvOS | 29 pt | 23 pt |
| visionOS | 17 pt | 12 pt |
| watchOS | 16 pt | 12 pt |

"Avoid light font weights" (Ultralight, Thin, Light); a thin custom font should be used "larger than recommended sizes" [S14].

### iOS/iPadOS Dynamic Type, "Large" (default) size [S14]
| Style | Size pt | Leading pt | Emphasized weight |
|---|---|---|---|
| Large Title | 34 | 41 | Bold |
| Title 1 | 28 | 34 | Bold |
| Title 2 | 22 | 28 | Bold |
| Title 3 | 20 | 25 | Semibold |
| Headline | 17 | 22 | (Headline itself is Semibold) |
| Body | 17 | 22 | Semibold |
| Callout | 16 | 21 | not recorded |
| Subhead | 15 | 20 | not recorded |
| Footnote | 13 | 18 | not recorded |
| Caption 1 | 12 | 16 | not recorded |
| Caption 2 | 11 | 13 | not recorded |

Base weights recorded in research: Large Title and Body Regular, Headline Semibold; check the HIG page for the rest before quoting them.

This is a ready-made reference scale: a game type scale whose smallest role is under 11 pt on iOS is below Apple's minimum.

### Accessibility settings a game should honour [S13, S17]
- **Reduce Motion**: reduce "automatic and repetitive animations, including zooming, scaling, and peripheral motion"; tighten springs, track gestures directly, avoid z-axis depth animation, "Replace transitions in x-, y-, and z-axes with fades", avoid animating into or out of blurs.
- **Increase Contrast**: "ensure it at least provides a higher contrast color scheme when the system setting Increase Contrast is turned on."
- **Differentiate Without Color**: "Offer visual indicators, like distinct shapes or icons, in addition to color."
- Games: "Provide options to reduce motion intensity"; "Don't rely solely on motion for gameplay communication"; let players customise type size, control mapping, motion intensity and sound balance [S17].

### Colour rules [S15]
- "Avoid using the same color to mean different things. Use color consistently throughout your interface, especially when you use it to help communicate information like status or interactivity."
- "If you use your brand color to indicate that a borderless button is interactive, using the same or similar color to stylize noninteractive text is confusing."
- Test under varied lighting: "In bright surroundings, colors look darker and more muted. In dark environments, colors appear bright and saturated."
- "Make sure all your app's colors work well in light, dark, and increased contrast contexts."
- Colour spaces: sRGB "produces accurate colors on most displays"; Display P3 at 16 bits per channel exported as PNG; "Gradients that use P3 colors can also sometimes appear clipped on sRGB displays."
- System colour values may change between releases, so do not hard-code them; audit by role, not by literal value.

### Games-specific layout [S17]
- "Prefer resolution-independent textures and graphics."
- Use relative constraints, not fixed layouts, across aspect ratios such as 16:10, 19.5:9 and 4:3.
- In-game menus must "remain legible and easy to use across all devices and orientations" and "not obscure game content."
- Motion: "consistent frame rate of 30 to 60 fps typically results in a smooth, visually appealing experience" [S18].

## 4. Android
- "Minimum touch target size: 48dp × 48dp" [S22].
- Contrast: text smaller than 18 sp, or bold text smaller than 14 sp, needs at least 4.5:1; all other text at least 3:1; verify with Accessibility Scanner [S22].
- Units: `sp` only for text (it scales with the user's text-size preference), `dp` for everything else [S23].
- Density conversion: `px = dp × (dpi / 160)`; buckets are listed in references/platform-assets.md [S23].

## 5. Game-specific text and motion guidance
| Source | Guidance | Label |
|---|---|---|
| XAG 101 Text display [S37] | goal: text readability "for all players… by displaying text at minimum default sizes and spacings and providing configurable style and color options"; applies to labels, sub-labels, descriptor text, interaction prompts | Via search |
| XAG 102 Contrast [S38] | goal: "enough contrast between visual elements and their backgrounds" for low-vision players | Via search |
| Microsoft accessibility metadata [S39] | console text ≥26 px at 1080p and 52 px at 4K; resizable to 200 %; large text (52 px at 1080p / 104 px at 4K) 3:1, other text and important visuals 4.5:1; offer reduce-motion modes that limit FOV shifts and camera shake; ≤3 flashes per second | Via search |
| XAG V3.2 test methodology, community mirror [S40] | font size ≥18 px at 1080p / 36 px at 4K measured ascender to descender (an outline counts only at ≥2:1 contrast); 200 % text-size option; blocks over two lines: ≤80 characters per line, line spacing 1.5, paragraph spacing 2× line spacing, letter 0.12×, word 0.16× | Fetched (not official) |
| Game Accessibility Guidelines [S41] | 28 px minimum at 1080p (from 10-foot UI guidance), "a minimum rather than a target"; letting players choose size is ideal; larger defaults matter on mobile | Via search |

Conflict: 26 px [S39] versus 18 px [S40] at 1080p for Xbox. Apply the larger figure as the safe target and say the official page could not be read to settle it.

## 6. A defensible floor stack for a phone game (inference)
Assembled from sections 2–5; it is an inference because no single source states it, but every row traces to a fetched number.

| Attribute | Floor | Why |
|---|---|---|
| Body text size | ≥11 pt iOS (17 pt default); Android: smallest Material role is 11 sp, body 12–16 sp | [S14, S28] |
| Text contrast | 4.5:1 below 18 pt/sp (below 14 sp bold on Android); 3:1 at or above | [S2, S13, S22] |
| Non-text contrast | 3:1 for icons, piece/board, card edges, control boundaries, focus | [S4] |
| Touch target | 44×44 pt iOS, 48×48 dp Android (both exceed WCAG 24 px AA and meet its 44 px AAA) | [S10, S11, S13, S22] |
| Colour-coded info | backed by shape, icon, label or pattern | [S1, S13] |
| Flashing | ≤3 per second | [S8] |
| Auto motion >5 s | pausable, or stops | [S7] |
| Reduce Motion | a path exists; spatial transitions become fades; shake/parallax/zoom gated | [S9, S13, S17] |
| Text resize | 200 % without loss, or a text-size option | [S5, S39] |
| Light weights | none at small sizes | [S14] |

## 7. Material 3 reference tokens
Values from Google's material-web token source, version v0_192 [S27–S29]. Use them as a sane reference scale when the project has none, not as a requirement.

### Type scale [S28]
rem values as published; the sp column is an inference at 16 px per rem. A dash means the value was not recorded in research, not that it is absent.

| Role | Size rem | Line rem | Weight | Tracking rem | ≈ size/line sp |
|---|---|---|---|---|---|
| display-large | 3.5625 | 4 | regular | −0.015625 | 57/64 |
| display-medium | 2.8125 | 3.25 | — | — | 45/52 |
| display-small | 2.25 | 2.75 | — | — | 36/44 |
| headline-large | 2 | 2.5 | — | — | 32/40 |
| headline-medium | 1.75 | 2.25 | — | — | 28/36 |
| headline-small | 1.5 | 2 | — | — | 24/32 |
| title-large | 1.375 | 1.75 | regular | — | 22/28 |
| title-medium | 1 | 1.5 | medium | 0.009375 | 16/24 |
| title-small | 0.875 | 1.25 | medium | 0.00625 | 14/20 |
| body-large | 1 | 1.5 | regular | 0.03125 | 16/24 |
| body-medium | 0.875 | 1.25 | regular | 0.015625 | 14/20 |
| body-small | 0.75 | 1 | regular | 0.025 | 12/16 |
| label-large | 0.875 | 1.25 | medium | 0.00625 | 14/20 |
| label-medium | 0.75 | 1 | medium | 0.03125 | 12/16 |
| label-small | 0.6875 | 1 | medium | 0.03125 | 11/16 |

### Shape (corner radius) [S27]
none 0 px · extra-small 4 · small 8 · medium 12 · large 16 · extra-large 28 · full 9999. Directional variants exist (for example corner-large-top = 16 16 0 0).

### Motion durations [S29]
| Family | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| short | 50 ms | 100 | 150 | 200 |
| medium | 250 | 300 | 350 | 400 |
| long | 450 | 500 | 550 | 600 |
| extra-long | 700 | 800 | 900 | 1000 |

A search summary of m3.material.io gave extra-long2 as 1400 ms [S30]; the fetched token file says 800 ms. Prefer 800 and note the conflict if cited.

### Easing (cubic-bezier) [S29]
| Token | Curve |
|---|---|
| linear | 0, 0, 1, 1 |
| standard | 0.2, 0, 0, 1 |
| standard-accelerate | 0.3, 0, 1, 1 |
| standard-decelerate | 0, 0, 0, 1 |
| emphasized | 0.2, 0, 0, 1 (CSS export; Material describes it as a path) |
| emphasized-accelerate | 0.3, 0, 0.8, 0.15 |
| emphasized-decelerate | 0.05, 0.7, 0.1, 1 |
| legacy | 0.4, 0, 0.2, 1 |
| legacy-accelerate | 0.4, 0, 1, 1 |
| legacy-decelerate | 0, 0, 0.2, 1 |

Material guidance: "Emphasized easing is recommended for use in most transitions"; standard easing "when you want to prioritize practicality or speed" [S30].

## 8. Motion rules and a reduced-motion pattern
Hard limits: ≤3 flashes/s [S8]; pause/stop/hide after 5 s [S7]; interaction-triggered motion can be disabled (AAA) [S9].

Apple's qualitative rules [S18]: "Add motion purposefully… Gratuitous or excessive animation can distract people and may make them feel disconnected or physically uncomfortable"; "Make motion optional… supplement visual feedback by also using alternatives like haptics and audio"; "Aim for brevity and precision in feedback animations"; "generally avoid adding motion to UI interactions that occur frequently"; "Let people cancel motion… don't make people wait for an animation to complete." visionOS: avoid oscillation around 0.2 Hz.

A practical motion token set (inference from S18, S29, S36; label it as such in a style guide):
| Use | Duration | Easing |
|---|---|---|
| Micro feedback (press, toggle, hover) | 50–150 ms | standard-accelerate / standard-decelerate |
| Component enter / exit | 200–300 ms | emphasized-decelerate in, emphasized-accelerate out |
| Screen transition | 300–500 ms | emphasized |
| Reward / celebration | up to ~1000 ms, skippable | emphasized |
| Reduce Motion on | ~100 ms crossfade replaces slides, zooms, shake, parallax | linear or standard |

The reduced-motion collapse (300 and 600 ms to 100 ms, and treating anything longer than about 200 ms as deliberate motion) comes from a public proposal, not a standard [S36]. The classical animation principles (anticipation, follow-through, squash and stretch) are commonly cited as UI-feedback craft but no source was reached [S63]; use them as vocabulary, not as a rule.

## 9. DTCG 2025.10 token format
The W3C Design Tokens Community Group Format Module "Version 2025.10 (Stable)" was published 28 October 2025 [S31]. Recommend it when a project's tokens live only in code or prose, because a machine-readable file makes drift checkable.

- Files: `.tokens.json`. Token properties: `$value`, `$type`, `$description`, `$extensions`, `$deprecated`. Aliases: `{group.token}` [S31, S32].
- Primitive types [S32]: `dimension` = `{ "value": number, "unit": "px" | "rem" }`; `fontFamily` = string or ordered array; `fontWeight` = 1–1000 or names (thin/hairline 100, extra-light 200, light 300, normal/regular/book 400, medium 500, semi-bold 600, bold 700, extra-bold 800, black 900, extra-black 950); `duration` = `{ "value": number, "unit": "ms" | "s" }`; `cubicBezier` = four numbers [P1x, P1y, P2x, P2y], x in [0, 1]; `number`; `color` is defined by the separate Color module.
- Composite types [S33]: `strokeStyle`, `border` {color, width, style}, `transition` {duration, delay, timingFunction}, `shadow` {color, offsetX, offsetY, blur, spread, inset}, `gradient` [{color, position 0–1}], `typography` {fontFamily, fontSize, fontWeight, letterSpacing, lineHeight}. Sub-values may be references.
- Color module [S34]: supports sRGB, Display-P3, OkLCH and other spaces; values carry a `components` array, `alpha` and a `hex` fallback. This schema came from a directory summary; read color-type.md before generating a file that depends on it.
- Resolver module [S35]: sets, modifiers and a resolution order for "theme variations (light/dark mode) or layout parameters (density settings)", in `.resolver.json`. Use it for light/dark/increased-contrast variants instead of duplicating tokens.

Minimal example (dimension and duration shapes per S32; colour shown as an alias only, to avoid depending on the unread colour schema):
```json
{
  "space": { "md": { "$type": "dimension", "$value": { "value": 16, "unit": "px" } } },
  "motion": {
    "enter": { "$type": "duration", "$value": { "value": 250, "unit": "ms" } },
    "ease-out": { "$type": "cubicBezier", "$value": [0.05, 0.7, 0.1, 1] }
  },
  "color": { "role": { "action": { "$value": "{color.palette.accent.500}" } } }
}
```

## 10. Measuring: formulas and conversions
- Contrast ratio: (L1 + 0.05) / (L2 + 0.05) with relative luminance from linearised sRGB (0.2126 R + 0.7152 G + 0.0722 B). `scripts/contrast_sample.py` implements it for hex pairs or two screenshot pixels. Sample anti-aliased text at the stroke centre, not the edge, because edge pixels blend with the background and understate contrast.
- Points to pixels on Apple: @1x 1 px = 1 pt; @2x and @3x multiply [S16]. So the 11 pt iOS minimum is 22 px at @2x and 33 px at @3x (arithmetic, not a quoted number).
- dp to px on Android: `px = dp × (dpi / 160)` [S23]; a 48 dp target is 144 px at xxhdpi (3.0×).
- In a screenshot taken at a simulated resolution, convert measured pixels back to pt/dp using that device's scale factor before comparing to a floor. Say which device profile you used.
