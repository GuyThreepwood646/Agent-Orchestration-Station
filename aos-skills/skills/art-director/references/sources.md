# Sources
What: the numbered sources behind every number, threshold, version and quote in this skill; the [S#] tags elsewhere point here.
When: open it when you cite a standard in a report, or when a number looks surprising and you need to check its provenance.
Evidence: each entry is labelled Fetched (page content read directly), Via search (only a search snippet or third-party summary was reached), or Unverified (background knowledge, no source reached). Accessed during research in September 2026 unless a date is given.

## Contents
- WCAG 2.2 (S1–S12)
- Apple (S13–S21, S56)
- Android and Google Play (S22–S26)
- Material 3 tokens (S27–S30)
- Design tokens / DTCG (S31–S36)
- Game accessibility guidelines (S37–S41)
- Art bible and style guide craft (S42–S47)
- Unity rendering (S48–S55)
- Readability and references (S57–S58)
- Unverified leads (S59–S63)
- Conflicts to report rather than resolve

## WCAG 2.2 (normative text read from the w3c/wcag GitHub source; w3.org itself was blocked)
| # | Source | Supports | Label |
|---|---|---|---|
| S1 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/use-of-color.html | 1.4.1 Use of Color (A): colour not the only visual means | Fetched |
| S2 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/contrast-minimum.html | 1.4.3 Contrast (Minimum) (AA): 4.5:1, large text 3:1, incidental and logotype exceptions | Fetched |
| S3 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/contrast-enhanced.html | 1.4.6 Contrast (Enhanced) (AAA): 7:1, large text 4.5:1 | Fetched |
| S4 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/21/non-text-contrast.html | 1.4.11 Non-text Contrast (AA): 3:1 against adjacent colours | Fetched |
| S5 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/resize-text.html | 1.4.4 Resize Text (AA): 200 percent | Fetched |
| S6 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/21/text-spacing.html | 1.4.12 Text Spacing (AA): 1.5 / 2 / 0.12 / 0.16 | Fetched |
| S7 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/pause-stop-hide.html | 2.2.2 Pause, Stop, Hide (A): more than five seconds | Fetched |
| S8 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/20/three-flashes-or-below-threshold.html | 2.3.1 Three Flashes or Below Threshold (A) | Fetched |
| S9 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/21/animation-from-interactions.html | 2.3.3 Animation from Interactions (AAA) | Fetched |
| S10 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/sc/21/target-size-enhanced.html | 2.5.5 Target Size (Enhanced) (AAA): 44 by 44 CSS px | Fetched |
| S11 | https://raw.githubusercontent.com/w3c/wcag/main/understanding/22/target-size-minimum.html | 2.5.8 Target Size (Minimum) (AA): 24 by 24 CSS px, 24 px circle spacing exception; recommends aiming for 2.5.5 on important controls | Fetched |
| S12 | https://raw.githubusercontent.com/w3c/wcag/main/guidelines/terms/20/large-scale.html | "Large scale" = at least 18 pt or 14 pt bold (≈1.2 and 1.5 em notes) | Fetched |

## Apple
| # | Source | Supports | Label |
|---|---|---|---|
| S13 | https://developer.apple.com/design/human-interface-guidelines/accessibility | Hit-target table (default/minimum per platform), bezel padding 12 pt / 24 pt, contrast table used by Accessibility Inspector, Reduce Motion, Increase Contrast, Differentiate Without Color | Fetched |
| S14 | https://developer.apple.com/design/human-interface-guidelines/typography | Default/minimum text sizes per platform, Dynamic Type "Large" table, avoid light weights | Fetched |
| S15 | https://developer.apple.com/design/human-interface-guidelines/color | One meaning per colour, light/dark/increased contrast, lighting conditions, sRGB and Display P3, avoid hard-coding system colours | Fetched |
| S16 | https://developer.apple.com/design/human-interface-guidelines/images | Scale factors @1x/@2x/@3x per platform, file naming, formats, colour profiles | Fetched |
| S17 | https://developer.apple.com/design/human-interface-guidelines/designing-for-games | Resolution independence, aspect ratios 16:10 / 19.5:9 / 4:3, legible menus, reduce-motion options, do not rely on motion alone, target tables repeated | Fetched |
| S18 | https://developer.apple.com/design/human-interface-guidelines/motion | Purposeful, optional, brief, cancellable motion; 30–60 fps for games; no numeric durations | Fetched |
| S19 | https://developer.apple.com/design/human-interface-guidelines/layout | Safe-area definition, tvOS 60/80 pt insets, visionOS 60 pt button spacing | Fetched |
| S20 | https://developer.apple.com/design/human-interface-guidelines/app-icons | 1024×1024 layered unmasked icons, tvOS 800×480, watchOS 1088×1088, six appearances, no pre-masking or baked effects, Icon Composer | Fetched |
| S21 | https://developer.apple.com/help/app-store-connect/reference/screenshot-specifications | App Store screenshot sizes, 1–10 per device, no alpha, 6.5" required if 6.9" absent, auto-scaling | Fetched |
| S56 | https://github.com/Apple/UnityPlugins | Apple-maintained Unity plug-ins (accessibility, Game Center and others) | Fetched |

## Android and Google Play
| # | Source | Supports | Label |
|---|---|---|---|
| S22 | https://developer.android.com/guide/topics/ui/accessibility/apps | 48dp × 48dp minimum touch target; text contrast 4.5:1 below 18 sp (or bold below 14 sp), 3:1 otherwise; Accessibility Scanner | Fetched |
| S23 | https://developer.android.com/training/multiscreen/screendensities | Density buckets and scale factors, px = dp × (dpi / 160), sp for text only, launcher icon px per bucket | Fetched |
| S24 | https://developer.android.com/develop/ui/views/launch/icon_design_adaptive | Adaptive icon 108 dp, 66 dp safe zone, 18 dp margins, monochrome layer (API 33+), logo 48–66 dp | Fetched |
| S25 | https://developer.android.com/distribute/google-play/resources/icon-design-specifications | Play icon 512×512 32-bit PNG sRGB ≤1024 KB, full square, Play applies 30 % radius and shadow, do/don't list | Fetched |
| S26 | https://appscreens.com/google-play-screenshot-sizes ; https://appradar.com/blog/android-app-screenshot-sizes-and-guidelines-for-google-play ; https://devcove.dev/en/articles/google-play-feature-graphic-size/ | Feature graphic 1024×500, screenshot limits 320–3840 px, aspect ≤2:1, 2–8 per device type, no alpha; keep key content central (third-party summaries of Google's help page, 2025–2026) | Via search |

## Material 3 tokens (Google's material-web token source, version v0_192)
| # | Source | Supports | Label |
|---|---|---|---|
| S27 | https://raw.githubusercontent.com/material-components/material-web/main/tokens/versions/v0_192/_md-sys-shape.scss | Corner radius tokens 0/4/8/12/16/28/9999 px | Fetched |
| S28 | https://raw.githubusercontent.com/material-components/material-web/main/tokens/versions/v0_192/_md-sys-typescale.scss | Type scale in rem (size, line height, weight, tracking) | Fetched |
| S29 | https://raw.githubusercontent.com/material-components/material-web/main/tokens/versions/v0_192/_md-sys-motion.scss | Duration tokens 50–1000 ms and easing cubic-beziers | Fetched |
| S30 | https://m3.material.io/styles/motion/easing-and-duration/tokens-specs | "Emphasized easing is recommended for use in most transitions"; standard easing for speed; a summary also gave extra_long2 = 1400 ms (conflicts with S29) | Via search |

## Design tokens (W3C Design Tokens Community Group)
| # | Source | Supports | Label |
|---|---|---|---|
| S31 | https://github.com/design-tokens/community-group | Format Module "Version 2025.10 (Stable) — Published October 28, 2025"; `.tokens.json`; `$value` `$type` `$description` `$extensions`; curly-brace aliases | Fetched (repo README; designtokens.org blocked) |
| S32 | https://raw.githubusercontent.com/design-tokens/community-group/main/technical-reports/format/types.md | Primitive types: dimension, fontFamily, fontWeight, duration, cubicBezier, number | Fetched |
| S33 | https://raw.githubusercontent.com/design-tokens/community-group/main/technical-reports/format/composite-types.md | Composite types: strokeStyle, border, transition, shadow, gradient, typography | Fetched |
| S34 | https://github.com/design-tokens/community-group/tree/main/technical-reports/color | Color module: colour spaces, `components` + `alpha` + `hex` fallback (from a directory-view summary; check color-type.md before relying on the schema) | Fetched (summary level) |
| S35 | https://github.com/design-tokens/community-group/tree/main/technical-reports/resolver | Resolver module: sets, modifiers, resolution order for theme and density variants; `.resolver.json` | Fetched |
| S36 | https://github.com/google-labs-code/design.md/issues/47 | Proposal (not a standard): motion tokens with reduced-motion fallback; "animations longer than roughly 200ms register as deliberate motion"; 300 and 600 ms collapse to 100 ms | Fetched |

## Game accessibility guidelines
| # | Source | Supports | Label |
|---|---|---|---|
| S37 | https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/101 | XAG 101 Text display goal: minimum default sizes and spacings, configurable style and colour | Via search |
| S38 | https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/102 | XAG 102 Contrast goal | Via search |
| S39 | https://learn.microsoft.com/en-us/gaming/game-publishing/concepts/metadata-accessibility | Console text ≥26 px at 1080p / 52 px at 4K; resizable to 200 %; large text 52 px / 104 px at 3:1; 4.5:1 otherwise; reduce-motion modes; ≤3 flashes per second | Via search |
| S40 | https://raw.githubusercontent.com/anevins12/xag-methodology/main/101-Text-Display.md | Community XAG V3.2 test methodology (not official): 18 px at 1080p / 36 px at 4K measured ascender to descender; 200 % resize; ≤80 characters per line; 1.5 line spacing | Fetched (mirror) |
| S41 | https://gameaccessibilityguidelines.com/use-an-easily-readable-default-font-size/ | Game Accessibility Guidelines: 28 px minimum at 1080p, "a minimum rather than a target"; larger defaults matter on mobile | Via search |

## Art bible and style guide craft
| # | Source | Supports | Label |
|---|---|---|---|
| S42 | https://gdcvault.com/play/1034593/Art-Direction-Summit-Pre-Production | GDC Art Direction Summit "Pre-Production: The Lies We Tell": when to create an art bible and what is in it | Via search |
| S43 | https://dusthandler.github.io/Art_Bible/ | Art bible = style guide: colour schemes, style, interface, asset process | Via search |
| S44 | https://nastyrodent.com/game-art-bible/ | Art bible locks proportions, colour logic, silhouette rules, material treatment, lighting intent | Via search |
| S45 | https://laiapachon.github.io/Art-Bible/ | Art bible maintains consistency through development | Via search |
| S46 | https://github.com/kiwitrek/ArtBible | Public art-bible guide and templates (UPC thesis) | Fetched (repo page only) |
| S47 | https://designcaitlin.substack.com/p/how-to-write-a-ui-art-bible | A UI art bible is a recognised separate artefact (content not read) | Via search |

## Unity rendering (engine-specific)
| # | Source | Supports | Label |
|---|---|---|---|
| S48 | https://raw.githubusercontent.com/needle-mirror/com.unity.ugui/master/Documentation~/script-CanvasScaler.md | Canvas Scaler modes, Reference Resolution, Screen Match Mode, Reference Pixels Per Unit | Fetched (package docs mirror) |
| S49 | https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/script-CanvasScaler.html | Canvas Scaler affects font sizes and image borders under the Canvas | Via search |
| S50 | https://docs.unity3d.com/ScriptReference/Screen-safeArea.html ; https://docs.unity3d.com/6000.6/Documentation/Manual/WhatsNewUnity66.html | `Screen.safeArea` pixel Rect, bottom-left origin; UI Toolkit must invert Y; Unity 6.6 uGUI SafeArea component | Via search |
| S51 | https://raw.githubusercontent.com/needle-mirror/com.unity.device-simulator/master/Documentation~/index.md | Device Simulator simulates safe area, orientation, resolution; not an accurate representation of on-device rendering or performance | Fetched (older standalone package docs) |
| S52 | https://raw.githubusercontent.com/needle-mirror/com.unity.textmeshpro/master/Documentation~/Settings.md | TMP Settings: default font asset, global fallbacks, missing-glyph replacement (default 0, a square outline) | Fetched (package docs mirror) |
| S53 | https://docs.unity3d.com/Packages/com.unity.textmeshpro@4.0/manual/Settings.html | TMP lookup order: primary → local fallbacks recursively → global fallbacks | Via search |
| S54 | https://raw.githubusercontent.com/needle-mirror/com.unity.textmeshpro/master/Documentation~/FontAssetsCreator.md | Font Asset Creator: sampling size, padding, atlas resolution, render modes | Fetched (package docs mirror) |
| S55 | https://docs.unity3d.com/2022.3/Documentation/Manual/texture-type-sprite.html ; https://docs.unity3d.com/ScriptReference/TextureImporterSettings.html | Sprite Pixels Per Unit, Filter Mode Point/Bilinear/Trilinear, mipmap generation | Via search |

## Readability and references
| # | Source | Supports | Label |
|---|---|---|---|
| S57 | https://www.gameuidatabase.com/index.php | Game UI Database (Edd Coates): free library of game UI screenshots filterable by screen type, HUD element and hex colour; greyscale, contrast, colour-blind and CRT viewers | Via search |
| S58 | https://aguayo.co/en/blog-aguayo-user-experience/squint-test-ux-ui/ | Squint test: reduce clarity to judge organisation and hierarchy (UX blog, not a game-specific standard) | Via search |

## Unverified leads (phrase as "commonly stated"; never as a sourced number)
| # | Claim | Label |
|---|---|---|
| S59 | WCAG 2.2 became a W3C Recommendation on 5 Oct 2023 (errata update Dec 2024) | Unverified |
| S60 | CSS-pixel equivalents of large text: 18 pt ≈ 24 CSS px, 14 pt bold ≈ 18.67 CSS px (said to be in Understanding 1.4.3, not the glossary) | Unverified |
| S61 | Unity mobile texture practice: ASTC (for example 6×6) for UI, mipmaps and Read/Write off for UI sprites, UI packed into Sprite Atlases to cut draw calls | Unverified |
| S62 | Canvas Scaler match formula `scale = 2^lerp(log2(w/refW), log2(h/refH), match)` from CanvasScaler.cs | Unverified |
| S63 | Classical animation principles (anticipation, follow-through, squash and stretch) as UI feedback craft | Unverified |

## Conflicts to report rather than resolve
- Xbox minimum text size: 26 px at 1080p [S39] versus 18 px at 1080p measured ascender to descender [S40]. The official page was unreadable; the mirror targets XAG V3.2, so the gap may be a version change. Cite the larger figure as the safe target and name the conflict.
- Material 3 extra-long2 duration: 800 ms in the token source [S29] versus 1400 ms in one search summary of m3.material.io [S30]. Prefer the fetched token file and note the conflict if it matters.
- Material "emphasized" easing: the CSS token export gives cubic-bezier(0.2, 0, 0, 1) [S29], while the Material site describes emphasized as a path rather than a single bezier [S30].
- Minimum game text size is not one number: Apple iOS 11 pt minimum and 17 pt default [S14], Material's smallest role label-small at 0.6875 rem (11 sp at 16 px per rem) and body-small at 0.75 rem (12 sp) [S28], GAG 28 px at 1080p [S41], Xbox 26 or 18 px at 1080p [S39, S40]. Each applies to its own platform and viewing distance.
