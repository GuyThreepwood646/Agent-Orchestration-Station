# Art bible, coherence and drift audit
What: what an art bible / style guide contains, how to make art from mixed sources (hand-made, imported, AI-generated, code-drawn) cohere, the drift-audit method, the readability pass, marketing consistency, and the style-guide addendum template.
When: open it when planning the coverage matrix (the bible skeleton gives the columns), when a project has no style guide and you must propose one, and when writing the addendum.
Evidence: the bible definitions are Via search (studio documents were unreachable); the colour-consistency rules are Fetched from Apple [S15]; the skeleton, the mixed-source method and the drift audit are inferences and are labelled so. Tags point to references/sources.md.

## Contents
1. What an art bible is and why it exists
2. A skeleton that reconciles the sources (inference)
3. Making mixed-source art cohere (inference)
4. The drift-audit method (inference)
5. The readability pass
6. Cosmetics, tiers and families
7. Marketing consistency
8. The style-guide addendum template
9. Reference libraries for comparative critique

---

## 1. What an art bible is and why it exists
- "An art bible, also called a 'Style Guide,' is a document that contains the color schemes, the style, the interface, the process of creating the assets, and explains the visuals and how they will be produced." [S43, Via search]
- A game art bible is written by the art director "to lock down a project's visual language before production scales, defining proportions, color logic, silhouette rules, material treatment, and lighting intent so that every artist touching the project builds toward the same visual target." [S44, Via search]
- It exists "to give and maintain consistency throughout the development of the game while helping artists understand the direction of the art." [S45, Via search]
- GDC's Art Direction Summit treats "when do we need to create an art bible?" and "what is really in an art bible?" as pre-production questions [S42, Via search]. A UI-specific art bible is a recognised separate artefact [S47, Via search]; a public guide with templates exists [S46].

Why it matters for an audit: the bible is the oracle. Without one, "inconsistent" is opinion; with one, each finding is "rule N says X, screen Y does Z". If the project has no bible, your first deliverable is a draft of one (section 8), because every later audit needs it.

Where to find the project's version: the profile's "Source of truth" section (design tokens / style guide, story bible or tone doc, UX doc). Read the tone doc too, because the intended aesthetic (for example a deliberately rough, handmade or retro look) changes what counts as a defect: an intentional wobble is a rule, an accidental one is drift.

## 2. A skeleton that reconciles the sources (inference)
Items 3, 4 and 6–9 are directly evidenced by platform guidance [S13–S17, S27–S29]; items 1, 2, 5 and 10 rest on the art-bible descriptions above [S42–S45].

| # | Section | What it must pin down | Machine-checkable? |
|---|---|---|---|
| 1 | Pillars and mood | 3–5 adjectives, reference boards, what the game is not | no |
| 2 | Shape language and proportion | silhouette rules, corner treatment, character proportions; silhouette test at HUD size | partly (radius tokens) |
| 3 | Colour logic | role-based palette, one meaning per colour [S15]; light, dark and increased-contrast variants; tested in bright and dim light [S15]; per-zone palettes if zones differ | yes (tokens, contrast) |
| 4 | Line, material, rendering | line weight, edge/outline treatment, texture density, gradient and shadow rules, flat vs painted vs PBR | partly |
| 5 | Lighting intent | one key-light direction for UI art and portraits; shadow direction | by eye |
| 6 | Typography | roles, families, weights, minimum sizes per platform [S14, S28] | yes |
| 7 | Iconography | grid and keylines, stroke weight, filled vs outline, one metaphor per concept | partly |
| 8 | Motion | duration bands, easing family, entrance/exit per component family, reduce-motion fallback [S13, S29] | yes (duration tokens) |
| 9 | UI components and states | button, card, row, chip, dialog, sheet; default/pressed/disabled/selected/focus; empty, loading, error states | yes |
| 10 | Do / Don't boards | paired examples per rule; Google's icon do/don't list is a platform-owner example of the form [S25] | no |
| 11 | Technical constraints | target resolutions, scale factors (@2x/@3x, dp buckets), texture budgets, safe areas [S16, S23, S19] | yes |
| 12 | Marketing | icon, screenshots, feature art rules; the listing must match the game (section 7) | by eye |

## 3. Making mixed-source art cohere (inference)
No reached source states a mixed-source method; this is inferred from the token and platform guidance [S15, S31–S35]. The principle: force every source through the same explicit rules, so coherence is a property of the pipeline rather than of whoever made the asset.

- **One palette**, as tokens, with every source quantised or graded to it. Code-drawn colours reference tokens, never literals. AI-generated and bought art gets a colour-grade or palette-map pass.
- **One line and edge treatment**: a fixed outline weight at a named display size, or none at all. Mixed outlines are the fastest tell that art came from different places.
- **One light direction** for anything shaded (portraits, item art, board pieces).
- **One radius scale** and **one icon keyline grid**.
- **One texel density / scale factor**: all UI art authored for the same reference resolution and scale bucket, so nothing is upscaled or blurred next to something crisp.
- **A shared framing device** where sources cannot be unified (a frame, card border, sticker, grain overlay, backing plate). A frame turns "different style" into "different exhibit in the same museum".
- **Provenance recorded**: for generated art keep the prompt or recipe next to the asset, and check it for off-model results (wrong character proportions, wrong palette, inconsistent resolution or lighting).
- **Do not run generators yourself**: the profile's "Tests and gates → do-not-run" list names scripts that overwrite assets. Recommend a change to the generator, do not regenerate.

## 4. The drift-audit method (inference)
No published design-system audit methodology was reached; this method is an inference from the token format [S31–S33] and Apple's rule to audit colour by role [S15].

1. **Parse the tokens**: find the token source from the profile (DTCG file, a design doc's frontmatter, a static tokens class, a theme resource). List roles: colour, type, spacing, radius, elevation, duration, easing.
2. **Inventory literals**: run `scripts/color_inventory.py <src roots> --tokens <token file>` for colour; grep for font sizes, radii, durations and easing literals in UI code, scenes/prefabs/levels, stylesheets and layout builders. Include editor-time layout builders: code that builds or restyles UI at edit time defines the look as much as runtime code does.
3. **Diff against tokens**: exact match for dimensions and durations; for colour, the nearest token by OKLab distance (the script prints it). A literal that is a near-duplicate of a token (small distance) is drift; a literal far from every token is either a missing token or an off-palette colour.
4. **Count per role**: "7 distinct greys for secondary text", "5 corner radii on buttons". Counts are the finding, because a count shows the scale of the problem and makes the fix measurable.
5. **Check semantics**: the same colour used for two meanings, or two colours for one meaning [S15]. Example: the accent colour marks both interactive buttons and static headings.
6. **Check floors**: every token pair actually used as text-on-fill must pass the contrast floor; every control built from the component tokens must meet the target size (references/standards.md section 6).
7. **Report**: literals with no token, tokens never used, semantic collisions, floor failures, each with file:line and the smallest fix (use token X; add token Y; merge A and B).

## 5. The readability pass
- **Smallest target first**: render at the smallest and narrowest supported size from the profile, because that is where auto-shrink, clipping and density fail.
- **Squint / blur test** [S58]: blur or downscale the shot; the primary action, current state (score, health, turn) and the most important object must still separate from the background. The squint test comes from general UX practice, not a game standard.
- **Greyscale and colour-blind simulation**: desaturate, then simulate deuteranopia, protanopia and tritanopia. Anything colour-coded must survive via shape, icon, label or pattern [S1, S13]. The Game UI Database offers greyscale and colour-blind viewers for comparison [S57].
- **Measure**: text heights against the platform floor and contrast with `scripts/contrast_sample.py` (references/standards.md section 10 for conversions).
- **Motion legibility**: numbers that change while moving (damage, score tallies, timers) must be readable at their on-screen speed; capture a burst of frames to check.
- **HUD density**: the HUD is read while the player is busy; count simultaneous elements at the busiest moment (most players, most effects) and check nothing important overlaps.
- **Lighting**: Apple advises testing under bright and dim conditions because colours shift [S15]; a phone game should be checked at low screen brightness at least once.

## 6. Cosmetics, tiers and families
Cosmetic sets (skins, boards, backs, avatars, frames) are a small visual system of their own:
- Do the items in one family share a rendering style, line weight, lighting and palette logic?
- Do tiers (earned, premium, event) read as tiers at a glance, by a consistent device (frame, glow, material) rather than by random variation?
- Is the store or collection preview faithful to how the item looks in play, at play size? A preview that flatters the item is a trust problem.
- Does each cosmetic keep gameplay information readable (a piece skin that loses 3:1 against a board fails 1.4.11 [S4])?

## 7. Marketing consistency
The store listing is a promise; the first screens must keep it.
- Put the icon, feature graphic and store screenshots on the same contact sheet as the first three in-game screens. Same character model, palette, line treatment and type?
- Screenshots must match the current build; flag any that show retired UI.
- Check platform rules for each asset in references/platform-assets.md (Play: no ranking or deal text on the icon [S25]; App Store: no alpha channels in screenshots [S21]).
- A real-money store screen should look as trustworthy as any platform purchase sheet: plain, legible prices, no stylisation that obscures what is being bought. Stylised flourishes belong around it, not on the price.

## 8. The style-guide addendum template
Deliver this in the report so the team can paste it into their own style guide. Start from the project's existing rules (the profile's design-tokens / style-guide entry) and mark each Keep / Change / Add with evidence. If there is no guide, every rule is Add.

```markdown
## Style guide addendum (<date>)
| # | Rule | Status | Evidence (shot / file:line / measurement) | Token(s) |
|---|---|---|---|---|
| 1 | Body text on dark fills uses ink.onDark; never below 4.5:1 | Change | shots/12_shop.png: 2.2:1 measured | color.ink.onDark |
| 2 | Corner radii: 4 / 8 / 16 only | Add | 5 radii found in UI code (list) | radius.sm/md/lg |
| … | | | | |

### Tokens to add or merge
(role, proposed value, replaces which literals)

### Do / Don't pairs
(one pair per changed rule, citing two shots)
```
Rules should be short, testable and phrased as the positive behaviour, because the person applying them is deciding one asset at a time.

## 9. Reference libraries for comparative critique
- **Game UI Database** (Edd Coates): a free library of "tens of thousands of screenshots and videos" filterable by platform, genre, screen type, HUD element, pattern and hex colour, with greyscale, contrast, colour-blind and CRT viewers and a "Settings: UI & Accessibility" category [S57, Via search]. Compare a screen with exemplars of the same screen type from the same genre before calling a pattern wrong.
- Interface In Game is often mentioned alongside it; it was not reached in research, so treat its scope as unknown.
