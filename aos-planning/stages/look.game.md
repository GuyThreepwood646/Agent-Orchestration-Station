# Look: Unity game

Two files. docs/planning/ux.md says what the player reads and presses outside the action; docs/art-bible.md says what everything looks like. Usually 4 to 6 questions. Ask first for two games, films or pictures with the right feel, and what about them. Fit the look to who makes the art: for a small game with no artist, simple shapes with strong light and colour beat drawn art that never gets done.

## docs/planning/ux.md, 4,000 to 8,000 characters

1. **Screen map**: one line per screen, overlay and HUD: its purpose, the way in and the way out, its requirement ids. The fewest that work: a one-screen game needs no menu.
2. **HUD**: a section of its own. Each thing shown, why the player needs it at that moment, where it is, its size as a share of screen height, and how it changes when it matters (oil under 20 percent). What the player can read from the world itself is not on the HUD.
3. **A section per other screen**: what is on it, what is selected first, what each input does, the exact words, and how long until the player can act. Restart takes one press.
4. **Reading the action**: for each danger, the sign before it, its shape and its sound, and how it differs from everything else without colour.
5. **States and errors**: pause, focus lost, pad unplugged, no save, a broken save.
6. **Access and input**: every screen by keyboard and by pad, text at least 1/30 of screen height, flash and shake limits, what can be turned off.

## docs/art-bible.md, under 3,000 characters

Every art, scene and screen session gets this file whole. Values, not moods.

- **Palette**: 5 to 8 colours as hex, each with its one job (player, danger, reward, ground, sky, text). Danger's colour is used for nothing else. Say which pairs must differ in brightness, not only in hue.
- **Shapes**: the shape language of player, danger and reward, so each is known by outline at its real size on screen.
- **Lighting**: main light, its colour, angle and strength, and how light shows what matters.
- **Camera**: kind, angle, view size in units, movement and limits. The same numbers as the game design.
- **Scale**: the height of the player and of each main thing in units and as a share of the screen; the drawn size is the size the rules use.
- **UI tokens**: font, 3 sizes, text and panel colours, spacing.
- **References**: 2 or 3 by name, with exactly what to take from each and what not. Then three things to avoid.

Rules: headings are unique, under 60 characters, with no ";", "#" or numbering. Use the game design's words and numbers. If a screen needs a rule no requirement covers, do not invent it: put it in "matters" as a risk due design, blocking, naming the missing requirement, and say that Readiness settles it by changing the product file: the user edits nothing.

What this document promises is built only once a requirement names it: the Epics stage gives each promise one. So write promises it can find and count: rows, lists and numbers, not a mood in prose.
