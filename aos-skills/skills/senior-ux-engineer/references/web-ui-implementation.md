# Web UI implementation: HTML, focus, contrast, layout, tokens, states, forms, motion, checks

What: practical rules for building web UI (pages, apps, web views inside desktop or mobile shells) from a spec.
When: Entry B for any web surface; Entry A when choosing token names or writing state and control rows for a page.
Evidence: WCAG 2.2 numbers are from the W3C Recommendation (S62); CSS and ARIA patterns point to MDN and the ARIA Authoring Practices (S63 to S65). Breakpoints and the 320 px check are conventions, labelled as such. Sources are listed in sources.md.

## Contents
1. Semantic HTML and landmarks
2. Keyboard and focus order
3. Visible focus
4. Contrast and target size (WCAG 2.2 AA)
5. Responsive layout and breakpoints
6. Design tokens as CSS custom properties
7. Component states
8. Forms and error messages
9. Reduced motion
10. Checking each item with screenshots

## 1. Semantic HTML and landmarks

- Use the native element first: `button` for actions, `a` with `href` for navigation, `label for` for inputs, `ul`/`ol` for lists, `table` with `th` for tabular data. A `div` with a click handler is not a button.
- One `h1` per page. Headings go in order with no skipped levels; use them to structure the page, not to size text.
- Landmarks: one `header`, one `nav` per navigation block (give repeated ones an `aria-label`), one `main`, one `footer`. Use `aside` only for related content.
- First focusable element is a "Skip to main content" link.
- Images: meaningful images get `alt` text; decorative images get `alt=""`.

## 2. Keyboard and focus order

- Every control works with the keyboard: Tab and Shift+Tab move between controls; Enter or Space press buttons; arrow keys move inside composite widgets (menus, tabs, listboxes) following the ARIA Authoring Practices pattern [S65].
- Focus order matches the visual reading order. Check the DOM order, not only the look. Never use a positive `tabindex`.
- No keyboard traps. Escape closes menus and dialogs and returns focus to the element that opened them.
- Dialogs: move focus inside on open, keep Tab inside while the dialog is modal, restore focus on close.
- Keyboard-only pass is part of every Entry B check (section 10).

## 3. Visible focus

- Never `outline: none` without a replacement. Keep the browser focus ring or draw a clearer one with `:focus-visible`.
- Aim for a ring at least 2 CSS px wide with 3:1 contrast against the adjacent colours. This is a practical target; the AAA criterion 2.4.13 sets a stricter size.
- Focus must not be hidden under sticky headers, cookie banners or chat widgets (WCAG 2.2 2.4.11, AA).

## 4. Contrast and target size (WCAG 2.2 AA)

- Body text: 4.5:1. Large text (18 pt, which is 24 CSS px, or 14 pt bold, about 18.7 CSS px): 3:1 [S62]. Placeholder text counts as text.
- Interactive component boundaries and focus indicators that carry meaning: 3:1 (WCAG 1.4.11).
- Target size: at least 24 x 24 CSS px (2.5.8), with the spacing and other exceptions in the criterion. Aim for 44 x 44 CSS px on primary touch controls (the AAA criterion 2.5.5 [S18]).
- Record every measured ratio in the accessibility table. Measure the real colours, not the design file's intent.

## 5. Responsive layout and breakpoints

- Build mobile first: base styles for the narrowest screen, then `min-width` queries.
- Layout with CSS Grid and Flexbox. Use relative units (`rem`, `%`, `ch` for measure) for text and widths; avoid fixed pixel heights on text containers.
- Starter breakpoints (a convention, not a standard): 480, 768, 1024 and 1280 CSS px. Match them to the test viewports in section 10.
- Reflow: content must work at 320 CSS px wide with no horizontal scrolling, except data tables, maps and diagrams (WCAG 1.4.10, AA) [S62].
- Text resize: the layout must hold at 200% text size (WCAG 1.4.4, AA) [S62].
- Components that sit in different slots use container queries, so they adapt to their slot rather than the window (convention).
- Do not hide content at one breakpoint without an equivalent path for keyboard and screen-reader users.
- Phones: `viewport-fit=cover` and `env(safe-area-inset-*)` padding on edge-to-edge layouts.

## 6. Design tokens as CSS custom properties

- Declare primitives (`--blue-600`) and role tokens (`--color-action-primary`) on `:root`. Components use role tokens only; primitives appear only in the token file.
- Names come from the DTCG source: `color.action.primary` becomes `--color-action-primary` [S28][S63].
- Cover colour, spacing, radius, font size, line height, duration and easing with variables, not only colour.
- Dark theme: swap the role tokens under `prefers-color-scheme` or a `data-theme` attribute. Do not write dark-mode overrides into each component.
- Gate check: fail the build when a component file contains a literal colour or a literal spacing value outside the token file.

## 7. Component states

Each component handles every state its spec row names. The usual set:

- default, hover, `focus-visible`, active, selected (if any), disabled, busy (loading), empty, error, success.
- Disabled: prefer a visible reason next to the control over a silently greyed one. Use the native `disabled` attribute, or `aria-disabled` when the control must stay focusable.
- Loading: mark the region `aria-busy="true"`, reserve its final size to prevent layout shift, and announce completion.
- Empty: say what is missing and offer the next action.
- Error: say what went wrong and how to fix it, in place, not only in a toast.
- Long text: wrap by default (`overflow-wrap: anywhere` for long words); set `min-width: 0` on flex children so text cannot push controls off screen; if truncating, state the limit, and keep the full text available to keyboard and screen-reader users.
- Test fixtures for every list and label: a 120-character label and a 40-character unbroken word.

## 8. Forms and error messages

- Every input has a visible `label`. Placeholder text is never the only label.
- Personal fields carry an `autocomplete` value that matches their purpose (WCAG 1.3.5, AA).
- Required fields are marked in words ("required"), not only with an asterisk; explain the marker once.
- Validate on submit, or on blur for fields the user has finished. Do not flag errors on every keystroke.
- Each error: text next to the field, in plain words, saying what to change. Link it with `aria-describedby` and set `aria-invalid="true"`.
- After a failed submit, move focus to an error summary at the top (links to each field) or to the first invalid field. Announce the summary with `role="alert"` or a polite live region.
- Keep what the user typed. Never clear a form on error.
- Do not signal errors by colour or icon alone (WCAG 1.4.1). Suggest a fix when one is known (WCAG 3.3.3, AA).
- Phone inputs: 16 px or larger text, so mobile browsers do not zoom on focus (convention).

## 9. Reduced motion

- Wrap every non-essential animation in `@media (prefers-reduced-motion: reduce)` [S64]: replace movement with a fade or an instant change.
- Keep progress information. A spinner can stay as a non-motion cue if a text label ("Loading") is also shown.
- No autoplay video or moving background without a pause control. Nothing flashes more than three times a second (WCAG 2.3.1, A) [S62].
- JavaScript animations check `matchMedia('(prefers-reduced-motion: reduce)')` too.
- Check: emulate reduced motion in the browser and screenshot the end state.

## 10. Checking each item with screenshots

Name viewports in the file and in the screenshot names:

| Name | Size (CSS px) | Use |
|---|---|---|
| reflow-320 | 320 x 640 | No horizontal scroll (section 5) |
| phone | 375 x 812 | Main phone check |
| tablet-portrait | 768 x 1024 | Breakpoint check |
| laptop | 1280 x 800 | Desktop layout |

Settings for each viewport: default; 200% text size; reduced motion on; dark theme if the product has one.

For each component or page, capture the states in its spec row (default, focus-visible, disabled, error, empty, loading, long-text fixture). Name files `{page}-{state}-{viewport}-{setting}.png`.

Per screenshot, check:
- nothing is cut off or overlapped; no horizontal scroll at 320 px;
- every target looks large enough and its label is readable;
- the focus ring is visible on each stop of the keyboard pass;
- the measured contrast ratio is recorded in the accessibility table;
- the state matches the spec row.

Keyboard pass: Tab through the critical flow once and screenshot the focus at each stop. Record any stop where focus is hidden or the order is wrong.

Automate what can be automated: contrast tests on token pairs, an accessibility scanner run in the test suite (for example axe-core), and a grep-style gate for literal values. Screenshots and the keyboard pass stay manual evidence; say in the report which cells were not captured.
