# Platform assets: icons, scale factors, safe areas, store listings
What: Apple app-icon and screenshot specs, image scale factors and safe areas; Android adaptive icon, density buckets and Google Play icon specs; Play feature graphic and screenshot rules.
When: open it when auditing the icon, launcher icons, store listing art or asset resolution buckets, or when a finding depends on a device's scale factor or safe area.
Evidence: Apple and developer.android.com numbers are Fetched; Google Play feature-graphic and screenshot rules are Via search from third-party summaries (Google's help page was blocked). Tags point to references/sources.md. Store rules change often: re-check the live page before a submission.

## Contents
1. Apple app icons
2. Apple image scale factors and formats
3. Apple safe areas and aspect ratios
4. App Store screenshots
5. Android adaptive and launcher icons
6. Android density buckets
7. Google Play store icon
8. Google Play feature graphic and screenshots
9. Audit checklist (inference)

---

## 1. Apple app icons [S20]
| Platform | Canvas | Shape / layers |
|---|---|---|
| iOS, iPadOS, macOS | 1024×1024 px | square layers, system-masked to a rounded rectangle; layered |
| tvOS | 800×480 px | landscape rectangle, 2–5 parallax layers |
| visionOS | 1024×1024 px | circular mask; background plus 1–2 foreground layers |
| watchOS | 1088×1088 px | circular mask |

- Appearances: Default, Dark, Clear light, Clear dark, Tinted light, Tinted dark.
- "Produce appropriately shaped, unmasked layers. The system masks all layer edges to produce an icon's final shape." Do not pre-mask.
- Do not bake drop shadows, bevels, glows or blur; the system applies specular highlights, refraction and translucency ("Liquid Glass").
- Prefer SVG or PDF layers; PNG only for mesh gradients or raster art. Foreground layers need clearly defined edges. Avoid text unless essential to the brand.
- Icon Composer ships with Xcode for iOS, iPadOS, macOS and watchOS. Colour spaces: sRGB, Gray Gamma 2.2, Display P3.
- "The system automatically scales your icon to produce smaller variants", so check legibility at the smallest variant (home screen, settings, notifications) by downscaling your master yourself.

## 2. Apple image scale factors and formats [S16]
- iOS: @2x and @3x. iPadOS and watchOS: @2x. visionOS: @2x or higher. macOS and tvOS: @1x and @2x. "@1x: 1 pixel = 1 point". Name files `image@2x.png`, `image@3x.png`.
- "Design images at the lowest resolution and scale them up"; keep vector control points on whole values so @1x aligns at @2x/@3x.
- "Include a color profile with each image." Formats: de-interlaced PNG for raster; 8-bit palette PNG where 24-bit is not needed; JPEG or HEIC for photos; PDF or SVG for flat interface icons and scalable art.
- Wide colour: Display P3 at 16 bits per channel, exported as PNG; P3 gradients can clip on sRGB displays [S15].

## 3. Apple safe areas and aspect ratios
- "A safe area defines the area within a window that isn't covered on the edge by a hardware feature or another view within the window, like a toolbar, tab bar, or status bar. Respecting the safe area is essential to make sure system UI and hardware features like the Dynamic Island don't obstruct content and controls." [S19]
- tvOS: "Inset primary content 60 points from the top and bottom of the screen, and 80 points from the sides." [S19]
- Games should handle aspect ratios such as 16:10, 19.5:9 and 4:3 with relative constraints and use Apple Design Resources templates with safe-area guides [S17].
- The HIG Layout page does not give a device-dimension table in points; get device sizes from the profile's "sizes" entry or the engine's device simulator definitions.

## 4. App Store screenshots [S21]
General: 1–10 per device size; .jpeg, .jpg or .png; screenshots "cannot include alpha channels or transparencies"; missing sizes are auto-scaled from larger device screenshots.

| Device | Portrait px (landscape is the swap) | Note |
|---|---|---|
| iPhone 6.9" | 1260×2736 | |
| iPhone 6.5" | 1284×2778 | "required if 6.9" display screenshots aren't provided" |
| iPhone 6.3" | 1179×2556 | |
| iPhone 6.1" | 1170×2532 | |
| iPhone 5.5" | 1242×2208 | |
| iPhone 4.7" | 750×1334 | |
| iPad 13" | 2064×2752 | iPad screenshots required if the app runs on iPad |
| iPad 12.9" | 2048×2732 | |
| iPad 11" | 1668×2420 | |
| iPad 10.5" | 1668×2224 | |
| iPad 9.7" | 1536×2048 | |
| Mac (16:10) | 1280×800, 1440×900, 2560×1600, 2880×1800 | landscape |
| Apple TV | 1920×1080 or 3840×2160 | |
| Vision Pro | 3840×2160 | |
| Apple Watch | e.g. Ultra 422×514; Series 10–12 416×496; Series 7–9 396×484 | |

Check with any image tool: exact pixel size, no alpha channel (`python3 -c "from PIL import Image; im=Image.open('s.png'); print(im.size, im.mode)"`; mode RGBA or LA means alpha is present).

## 5. Android adaptive and launcher icons [S24, S23]
- Adaptive icon: 108×108 dp total; 66×66 dp safe zone centred, "never clipped by device masks"; 18 dp reserved margin each side.
- Layers: foreground and background (vector preferred); optional monochrome layer for themed icons on Android 13 (API 33) and later.
- Logo sizing: "Minimum 48×48 dp, Maximum 66×66 dp". "Clean edges with no masks or background shadows."
- Declared with `<adaptive-icon>` XML in `res/mipmap-anydpi-v26/`.
- Legacy launcher icon: 48 dp, which is 48 / 72 / 96 / 144 / 192 px at mdpi / hdpi / xhdpi / xxhdpi / xxxhdpi in `mipmap-*` folders [S23].
- Engines usually generate these slots from import settings (for Unity, Player Settings icon slots); audit the generated output, not only the source art, because an engine can crop or pad differently from the design.

## 6. Android density buckets [S23]
| Bucket | ~dpi | Scale |
|---|---|---|
| ldpi | 120 | 0.75× |
| mdpi | 160 | 1.0× |
| hdpi | 240 | 1.5× |
| xhdpi | 320 | 2.0× |
| xxhdpi | 480 | 3.0× |
| xxxhdpi | 640 | 4.0× |

`px = dp × (dpi / 160)`. A phone-first game's UI reference should be point/dp based, with assets at least at @2x/@3x (iOS) and xxhdpi/xxxhdpi (Android); this is an inference from the scale tables.

## 7. Google Play store icon [S25]
- 512×512 px, 32-bit PNG, sRGB, maximum 1024 KB.
- "Full square (no rounded corners)" and no shadow: Google Play applies rounded corners with "Radius equivalent to 30% of icon size (~154px for a 512px icon)" and a drop shadow dynamically.
- Keyline grid for logo-based icons; full-bleed artwork is acceptable. The legacy mode (art at 75 % of the keyline, 384 px) was deprecated in the 2019 migration.
- Do: fill with full-bleed artwork, use keylines to position logos, keep lighting and shadows inside the artwork, use opaque backgrounds.
- Don't: add drop shadows or rounded corners, include ranking or deal text, add misleading graphics, or distort the brand to fill the square.

## 8. Google Play feature graphic and screenshots (Via search) [S26]
- Feature graphic: 1024×500 px, JPEG or 24-bit PNG, no alpha; mandatory. Google may overlay the icon or name and crop edges in some placements, so keep the key visual and any text central.
- Screenshots: JPEG or 24-bit PNG, no alpha; each side 320–3840 px; the long side at most twice the short side; 2–8 per device type.
- Featuring eligibility (for example a minimum count of 16:9 or 9:16 screenshots at 1080 px or more) and the exact 7-inch and 10-inch tablet rules were not verified; check the Play Console help page before advising on them.

## 9. Audit checklist (inference)
Apple's system mask, Android's 66 dp safe zone (about 61 % of the 108 dp width) and Play's 30 % corner radius all mean the same thing for an audit: ship unmasked, shadow-free square art with the meaningful content well inside the edges.

| Check | Pass condition | Source |
|---|---|---|
| Icon master | 1024×1024, unmasked, no baked shadow/bevel/glow | [S20] |
| Icon content | key shape inside the central 66/108 of the canvas; survives a circle and a rounded-square mask | [S24, S25] |
| Icon small sizes | recognisable when downscaled to launcher size (48 dp) | [S23] |
| Play icon | 512×512 32-bit PNG ≤1024 KB, full square, no ranking/deal text | [S25] |
| Themed icon | monochrome layer present if the team wants Android 13+ themed icons | [S24] |
| Feature graphic | 1024×500, no alpha, key content central | [S26] |
| Store screenshots | exact sizes for each declared device; no alpha; current build | [S21, S26] |
| In-game asset scale | UI art exists at the highest bucket targeted (@3x / xxxhdpi) or is vector/SDF | [S16, S23] |
| Brand match | icon character, palette and type match the first in-game screens | references/art-bible.md section 7 |
