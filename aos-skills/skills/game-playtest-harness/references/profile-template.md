# Playtest profile template
What this is: the generic `.claude/playtest-profile.md` format (profile-version 1) that carries every project fact the game-dev skills need, with notes on how to fill each line.
When to read it: when the project has no profile, when the profile is missing a section your pass needs, or when you propose updates to it after a pass.
Evidence quality: this is a format, not a claim about the world. The discovery hints point at what `scripts/probe_env.py` can detect and what only a human can answer.

## Rules for the profile
- It lives at `<repo root>/.claude/playtest-profile.md` and is committed, so every agent and human reads the same facts.
- Every skill reads it first. A skill never hard-codes a project fact; when it needs one, it names the profile section.
- An empty section means "discover or ask", never "assume". Discovered facts go back into the profile as a proposed edit for the owner to accept; do not silently overwrite a line the owner wrote.
- Facts only, each with the file or command behind it. Opinions and findings belong in reports.
- Keep it short enough to read in one sitting. Link to long docs instead of copying them.

## Template

```markdown
# Playtest profile: <Game name>
profile-version: 1

## Engine and launch
- engine: unity | godot | unreal | web | other   (version)
- driver: how an agent drives the build (e.g. Unity MCP tools; Godot --headless; Playwright)
- entry: scene/level/URL to start from and why (e.g. Bootstrap registers services)
- sizes: phone/tablet resolutions to test; how to set them (helper/API); safe-area method
- accounts: how to sign in for testing (dev project, anonymous, test users); what must never be touched
- money: how purchases behave in the test build (fake store / sandbox); never real money

## Rigging and state
- rigged scenarios: where they live and how to reach them
- persistence keys: prefixes to clear/set for fresh-device vs veteran; where saves live
- reset recipe: exact steps for a clean slate

## Tests and gates
- suites: commands and expected baseline counts
- gate: what must be green before "done"
- do-not-run: generators or scripts that overwrite assets

## Source of truth
- product docs: PRD/UX/epics paths
- story bible / tone doc
- design tokens / style guide
- architecture doc
- known gaps: deferred-work file
- prior audits: paths and ID prefixes

## Report conventions
- report folder and naming (e.g. `<docs>/<role>-audit-<date>.md`)
- ID prefixes per role
- severity vocabulary if the project has one

## Modes and surfaces
- one line per mode/screen with the file behind it (the game map)
```

## Filling it: line by line

| Line | probe_env.py finds | A human or a discovery pass must supply |
|---|---|---|
| engine | engine and version from ProjectVersion.txt, project.godot, *.uproject, package.json | nothing, unless several engines are present |
| driver | MCP packages in the manifest, MCP server names in `.mcp.json` / settings, engine binaries on PATH | which driver the owner actually runs, and whether the Editor is normally open |
| entry | first enabled scene in Unity Build Settings; Godot `run/main_scene` | why that entry matters (what breaks if you start elsewhere) |
| sizes | nothing | the sizes the team designs for, and the helper or API to set them (engines.md, section 5) |
| accounts | Firebase or other SDK folders | test project names, sign-in steps, what must never be touched |
| money | IAP package presence | sandbox or fake-store behaviour, test accounts |
| rigged scenarios | nothing reliable | dev menus, debug scenes, seeds, cheat commands and how to open them |
| persistence keys | Unity Company/Product/bundle id, turned into concrete locations (persistence.md) | the key prefixes and save files the game uses |
| reset recipe | nothing | the exact steps, tested once |
| suites | csproj test projects, Unity test asmdefs, GUT/gdUnit4 addons, Playwright config, npm test scripts, Unreal automation command | baseline counts from the last green run |
| gate | agent-rule files (CLAUDE.md, AGENTS.md, README) to read | the rule, quoted from those files |
| do-not-run | nothing | generators, importers, migration scripts that overwrite assets or data |
| source of truth | Markdown/YAML files whose names look like PRD, epics, UX, bible, tokens, architecture, deferred/known gaps, audits, status | which of those is authoritative when they disagree |
| report conventions | existing `*audit*.md` files show the folder and naming in use | ID prefixes and severity words the team uses |
| modes and surfaces | Unity Build Settings scenes, Godot main scene | what the player does on each, and the file behind each |

## Project conventions the profile should point at
Real projects have their own process artefacts. The profile does not copy them; it says where they are so each skill can follow them:
- the story or ticket template the team uses (sections, status words, acceptance-criteria style), so a finding can be turned into a story in the team's shape;
- the status tracker and what "done" means there (some teams do not accept UI work as done until it is wired in the scene and seen, not just tested);
- the known-gaps or deferred-work file, so accepted gaps are not re-reported as new bugs;
- the test-framework split (for example one framework for engine-free logic, another inside the engine), so proposed tests land in the right place;
- files that must never be committed (engine caches, credentials, local tool state).

## Proposing a profile
When none exists, run `python3 scripts/probe_env.py <repo root>`, fill what you can confirm by reading the files it lists, mark every guess `TODO confirm`, and hand the draft to the owner as a file to place and commit. Do not write it into the repo yourself unless asked, because the profile governs every later agent's behaviour and the owner should approve it.
