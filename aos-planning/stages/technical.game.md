# Technical: Unity game

Write docs/planning/architecture.md: the choices that keep separately built parts fitting together. Usually 2 to 5 questions; most of this is yours to decide, with the reason. Aim for 6,000 to 10,000 characters; past 12,000, cut what a good builder would do anyway. 16,000 is the most, and later epics need room.

The builder is an AI session that mostly writes files and seldom opens the Unity editor. So: rules in plain C#, few packages, little that is wired by hand in a scene. Use a Unity version installed on this machine (named in the project's basics), and only packages that ship with it or that the user already has.

## Order

1. **Summary**: Unity version, render pipeline, platform, the main parts, how they talk. Under 1,200 characters.
2. **Decisions**, one section each, named by subject. The choice, the rule it sets for every builder, the reason, what was turned down. Only where two builders would choose differently. Nearly every game needs one on:
   - **Rules apart from the scene**: which rules live in plain C# with no Unity types, the fixed step, the order of things within a step, and who wins a tie. This must agree with the game design.
   - **Tuning**: the one place for every gameplay number, with the names the game design uses.
   - **Scenes and input**: the scenes, what is in each and what is made at run time; the input actions by name, with keys and pad buttons.
   - **Drawing and sound**: how shapes, sprites, text and sounds are made, and how a drawn size comes from the same number the rule uses.
   - **Playtest hooks**: a fixed seed, faster time, input from a script, and a record of times, deaths and inputs, so that a run can be repeated exactly. The game design's targets are measured with these.
   - **Saving**, if anything is kept: the file, its version, what a broken one does.
3. **Structure**: folder tree under game/Assets, one line each, with the assembly definitions. Work is shared out by folder, and two sessions cannot edit one scene or prefab at once: give each system its own folder and prefab, and keep scenes thin.
4. **Commands**, exactly two lines and no others:
   `- unity: <version>` / `- unity folder: game`
5. **Foundation**: what the first work item leaves behind: the boot scene in the build settings, folders and assemblies, the tuning and colour files with their starting values, packages in the manifest, one passing EditMode test, ignore rules. No gameplay. Foundation and Structure together stay under 3,000 characters: that item gets them as its brief.
6. **Shared contracts**, only for a seam two or more epics share, else "None yet.":
   `- types | Game state | owner: game/Assets/Scripts/Core | used by: game/Assets/Scripts/View | files: game/Assets/Scripts/Core/GameState.cs | change: with-users`
   The first word is api, types, schema, spec, tokens, golden or env; change is with-users, approve or free.
7. **Conventions**: units, axes, angles, naming, what a test may read. Only what is not Unity's default. Every work item gets this section.
8. **Costs and services**: licences, asset packs, store fees. What the user must do is also a task in "matters", with the epic that needs it.

## Good looks like

- Each system of the game design has a home here, and every number in it has one place in the tuning file.
- A full run can be played by a test, in seconds, twice with the same result.
- The frame rate the design asks for has a budget: how many moving things at most, and what is reused instead of made and destroyed.
- No "consider", "could" or "if needed": a choice, or an open matter with who decides and when.
- Level 2 headings, unique, under 60 characters, with no ";", "#" or numbering. Split a section over 1,500 characters into level 3 parts of 1,500 at most, 3,000 in all. Each section stands alone.
- A requirement or look document that must change is not yours to edit: put it in "matters" as a risk due design, blocking, and say Readiness settles it; the user edits nothing and reopens nothing.
- What this document adds to version 1 (saving older versions, test and playtest options, speed and memory limits, how it reaches its users) is built only once a requirement names it: the Epics stage gives each one. Write each as a list line with its number.
