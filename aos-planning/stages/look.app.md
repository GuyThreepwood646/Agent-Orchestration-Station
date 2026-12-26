# Look: web app

Two files. docs/planning/ux.md says what each screen does; docs/ui-guide.md says what everything looks like. Usually 4 to 6 questions. Start from what the user likes: ask for one or two apps or places whose look fits, and what about them.

## docs/planning/ux.md, 5,000 to 9,000 characters

1. **Screen map**: one line per screen: its purpose, the way in and the way out, its requirement ids. The fewest screens that do the main job. Every requirement a person can see is on one.
2. **A section per screen**, named as the map names it, 1,500 characters at most:
   - What is on it, top to bottom, on a phone and on a wide window. Which one thing the eye goes to first.
   - What each control does, and what the person sees within a moment of using it.
   - Its states: first use with nothing in it, loading if it waits, full, error, offline, refused. Write the exact words of empty and error messages: what happened, and what to do now.
3. **States and errors**: only what holds on every screen (how a message appears, how long it stays, what undo covers).
4. **Access and input**: tab order, keys, where focus goes after a dialog closes or a row is deleted, target sizes, how dragging is done without a mouse, reduced motion.

Walk the main job through the screens once with the user, tap by tap, and count the taps. Take out what is not needed.

## docs/ui-guide.md, under 3,000 characters

Every screen's builder and reviewer gets this file whole. Values, not adjectives.

- **Tokens**: names and values for light and, if wanted, dark: background, surface, text, muted text, border, accent, danger, success. Give the contrast of text on each background; 4.5 to 1 or more.
- **Type scale**: the fonts (system fonts unless there is a reason) and 4 to 5 sizes with weight and line height.
- **Spacing**: one scale of 5 to 7 steps, corner radius, page width, breakpoints.
- **Components**: the 4 to 7 this product uses, each with its size and its states (rest, hover, focus, pressed, disabled, error).
- **Focus and contrast**: the focus ring as a value, and that colour is never the only sign.
- **Avoid**: three things this product must not look like, each something a reviewer can see.

Offer two directions that really differ (mood, density, one accent colour each) and let the user pick. The product's own subject gives the character: not a purple gradient and rounded cards.

Rules: headings are unique, under 60 characters, with no ";", "#" or numbering. Use the product file's words for things. If a screen needs behaviour that no requirement covers, do not invent it: put it in "matters" as a risk due design, blocking, naming the missing requirement, and say that Readiness settles it by changing the product file: the user edits nothing.

What this document promises is built only once a requirement names it: the Epics stage gives each promise one. So write promises it can find and count: rows, lists and numbers, not a mood in prose.
