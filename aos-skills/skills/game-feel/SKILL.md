---
name: game-feel
description: "Craft and measuring method for how a game action or effect feels: effects, impacts and hits, the character or vehicle the player controls, core actions such as a dash, jump or attack, camera feel, and studying a reference video clip into timing targets. Use when building or judging any of these, or when asked to make something feel like another game."
---

# Game feel: effects, impacts, control and reference timing

## Rules under AOS
- docs/feel/targets.md, where it has a section for your action or effect, is the target: build or judge against its times, and name every difference.
- No section for it: state your timings in the report as choices, not as measured facts.
- Loop: references, measure, targets, build, compare frame sequences side by side, name the three biggest differences, fix, repeat. One still picture proves nothing about motion.
- An impact reads in order: announcement, contact, stall of only what is involved, break at the end of the stall, flight from the hit and the mass, what is left.
- An effect changes over its life: brightest and smallest first, then cools, spreads, darkens and leaves something behind.
- Respond to input within about 100 ms. The controlled thing never freezes; say whether early input is buffered or dropped.
- Key poses, times and sizes are tunable data, not numbers in code. Check at 30, 60 and 144 fps.
- No sound without a visible source, no big visible event without a sound or a named audio item.
- Technique and the reason for each rule: references/techniques.md. Studying a clip: references/reference-study.md.

## When to use

Building or judging an effect, an impact, a core action, the character or vehicle the player controls, or camera feel. For whether a mode is fun, use game-playtester; its action notes are in ../game-playtester/references/genre-packs/action.md and are not repeated here.

## Method

1. **References.** Take the clips the item or an earlier research report names. If docs/feel/targets.md already has the section, skip to step 4.
2. **Measure.** Follow references/reference-study.md: a few seconds per clip, frames, a table in seconds.
3. **Targets.** Write one section per action or effect in docs/feel/targets.md, with what to take and what to ignore.
4. **Build** to the targets, with times and poses as data you can change without touching code. Read references/techniques.md for the parts your item has.
5. **Compare.** Capture your own version as numbered frames at the same moments and put the two sequences side by side (contact frame aligned with contact frame). `look sheet --frames <frames...>` tiles them.
6. **Name the three biggest differences**, largest first, as measurable statements ("our stall is 0.02 s, the target 0.08 s"), not "it feels weak".
7. **Fix and repeat** until the differences left are ones you would choose to keep; say which and why in the report.

A judge does steps 5 and 6 and fixes nothing. An agent's judgement of feel is not a player's: say what needs a human to play it.
