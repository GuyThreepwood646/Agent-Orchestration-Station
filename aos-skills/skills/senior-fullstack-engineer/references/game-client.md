# Game client projects
What it is: the game-only parts of the story job: wiring serialized fields and scenes in an engine client, the seeded-simulation gate, game hand-offs to the game skills, and the game reading of "done means reachable".
When to read it: when the project is a game (Unity, Godot, Unreal or another engine client, from the profile's "Engine and launch" section or the project's folders), before wiring a player-facing control, and before closing a game story.
Evidence quality: Unverified synthesis [S50] for the process rules; engine API facts are in csharp-and-unity.md and must be checked against the engine version the project pins.

## Contents
1. Wiring in a game
2. Game gate and balance
3. Hand-offs for a game project
4. Game definition of done

## 1. Wiring in a game
- Serialized fields (Unity inspector fields, Godot exported properties, Unreal UPROPERTY): assign them in the scene or prefab, or the component reads null at runtime. An EditMode test that asserts the reference is set (for example `RewardPanel_ClaimButton_IsAssigned`) proves it without a device.
- Scenes in the build list (Unity) or the engine's equivalent: every scene key the code loads must map to a scene in the build. A registry test that checks each declared key has a scene is the cheapest guard, because a key with no scene is a runtime crash.
- Composition root in a game: a bootstrap scene or installer that registers the ports (csharp-and-unity.md section 11 for Unity containers). A static locator is tolerable only at that boundary, as architecture-and-testing.md section 3 says.
- Done means reachable, in games: a serialized field nobody assigns, a scene key with no scene, a port nobody registers, and the gate can pass while the player still gets nothing. Check each new field and key by opening the scene or prefab, or by a test that fails when the reference is missing.
- Editor-only steps (assigning fields, adding scenes to the build list) that you cannot do from here: say so in the handoff, hand the engine part to unity-engineer if it is available, and record the gap in the known-gaps file under this story.

## 2. Game gate and balance
- Seeded simulations in the test suite: they assert bands (win rates, run lengths). A rule change that moves a band is a design question. Stop and hand it to systems-balance-analyst instead of widening the band.
- A band or reference vector is a fixed expectation of the project. Do not change it to make a story pass.
- Per-frame code paths: keep allocation-free, as csharp-and-unity.md section 6 describes, and confirm with the profiler before optimizing.

## 3. Hand-offs for a game project
Hand these off by name and keep going on your part:
- Building or repairing the project profile, driving a running build, collecting screenshots: **game-playtest-harness**.
- Whether a feature is fun or feels good: **game-playtester**.
- Tuning numbers, simulation bands, economy balance: **systems-balance-analyst**.
- Designing or changing a mechanic or rule the AC leave open: **game-mechanics-designer**.
- Writing or approving player-facing copy against the story bible: **narrative-designer**.
- Visual style, colour, icons, store art: **art-director**.
- Game screen flows and mobile ergonomics: **senior-ux-engineer** (game-UX theory is in its game references).
- Unity version, package upgrades, CLI and CI setup, Editor scripting, mobile performance deep dives: **unity-engineer**.
- Platform certification checks before a store submission: **qa-engineer** and **release-triage**.

## 4. Game definition of done
On top of review-checklist.md section 5:
- the change is reachable by a player in the scene or prefab it belongs to (section 1), not only in a test;
- every device-only behaviour (touch, safe areas, performance on a phone, store sandbox purchase) is either checked on a device and recorded, or listed in the known-gaps file under this story;
- the Editor pass the project's rules require has been done, or the gap is recorded.
