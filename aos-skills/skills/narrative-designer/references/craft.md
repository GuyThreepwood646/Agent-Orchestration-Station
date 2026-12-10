# Craft: the role, the frameworks, and comedy structure
What this is: the thinking tools behind the audit and the writing: the writer/narrative-designer split, the four narrative layers, ludonarrative dissonance, content-selection structures (storylets, salience), and joke structure, each turned into a check you can run.
When to read it: before planning an audit (to generate checks beyond the checklist) and before writing a batch of lines (to pick the structure each line needs).
Evidence quality: framework definitions are Via search [S1]–[S11], [S20]–[S21]; the ink primitives are Fetched [S15]. Every "Check:" line is this skill's own inference from the framework, not a quoted rule.

## 1. Two halves of one job
- The **game writer** owns the words: dialogue, item descriptions, lore, VO scripts [S3]. The **narrative designer** owns how the story reaches the player through play: "the rules that govern how the narrative is expressed in the game", the bridge between design and writing [S2], the player's experience of the story rather than the plot [S1]. On small teams one person does both [S3].
- Named deliverables across postings and briefs: narrative documentation (the bible) kept current; dialogue structures, cutscene flows, narrative collectibles; bark sheets with word counts, voice-talent notes and asset IDs [S4][S5]; and "localization-friendly writing" [S4].
- Editing and triage are their own discipline: a narrative editor reads for consistency and cuts, not only for prose [S52].
- Why this matters for an audit: a prose-only read misses most defects. The auditable surface of the designer half is bible fidelity, story-to-mechanic coherence, delivery (what fires when, for how long, how often) and pipeline hygiene (keys, tables, caps). Audit both halves.

## 2. Four layers of game narrative (Jenkins) and two sources (Salen & Zimmerman)
Jenkins proposes treating designers "less as storytellers and more as narrative architects" and names four modes [S7]:

| Mode | What it is [S7] | Where it lives in a typical game | Check |
|---|---|---|---|
| Evoked | The space calls up a story the player already knows (genre, parody, a familiar world) | Setting, art, names, title | Does the evoked source match the bible's tone, and is it evoked, not copied (see compliance.md, trademark)? |
| Enacted | The player performs the story through actions | Run structure, quests, boss fights, win/lose | Does the action the player takes *mean* what the story says it means? (Section 3) |
| Embedded | Pre-authored content placed in the play space, discovered by the player | Cutscenes, story beats, bios, lore, item text, notes on a wall | Continuity, order, once-only, reachability |
| Emergent | Story that arises from rules and play | Barks reacting to game state, logs, rivalries | Pool depth, repeats, salience, tone at the extremes |

Salen & Zimmerman's split is the practical one for tooling: **embedded** narrative is pre-generated and motivates play; **emergent** narrative arises from the rules, and "most moment-to-moment narrative play in a game is emergent" [S8]. Jenkins adds that mixing enacted and embedded elements balances interactivity with pre-authored coherence [S7].

Checks from the layers:
- For each layer, list which surfaces carry it (this becomes rows of the coverage matrix). A layer carried by one surface is fragile; a layer carried by nothing is an Opportunity.
- Ask where a beat should be a mechanic (the player could *do* the thing the cutscene tells) and where a mechanic needs a line (the player does something meaningful and the world is silent).
- Environmental storytelling in 3D games sits across evoked and embedded. This skill's sources do not cover the environmental-storytelling craft literature, so treat props and set dressing with the embedded checks.

## 3. Ludonarrative dissonance and consonance (Hocking)
Hocking coined the term in October 2007 about *BioShock*: the gap between what a work is about "as a game and what it is about as a story"; the story preached selflessness while play rewarded self-interest, breaking immersion [S6]. Consonance is the aligned case. (Hocking's "ludic contract / narrative contract" phrasing is commonly attributed to the original post but was not verified [S6].)

The consonance test, per claim:
1. Extract every claim the text makes about value, stakes or meaning ("winning pays the rent", "the enemy is desperate", "every choice matters", "we're a family").
2. For each, name the mechanic the player can feel that expresses it (a number, a gate, a reward, a loss).
3. Classify: **consonant** (the mechanic says it too), **silent** (no mechanic touches it: fine for flavour, an Opportunity for a key stake), **dissonant** (the system rewards the opposite, or the text calls something by the wrong mechanic's name).
4. For dissonance, propose both fixes: change the words (writer's fix, yours) and change the mechanic (designer's fix, hand to game-mechanics-designer), and say which is cheaper.

Common dissonance patterns (inference): text promises a consequence the system never applies; stakes line quotes a number unrelated to any on-screen number; a character praises fair play while the scoring rewards exploiting a rule; a comforting line fires after a loss the system punishes heavily; a currency or unit is called three names in three screens.

Talks on this seam exist as a recognised practice topic ("Storytelling with Verbs", "Let Players Break Your Story") [S11].

## 4. Choosing which line fires: storylets, qualities, salience
Emily Short frames the problem as "how to choose which piece of narrative content to show the player next" and names structures beyond branching [S9]:
- **Quality-based narrative (storylets)**: small units of content (a paragraph or two plus a choice) unlocked by the player's qualities (stats, flags). Term from Failbetter Games [S9].
- **Salience-based narrative**: a drama manager picks, among eligible lines, the most specific one for the current state [S9].
- **Waypoint narrative**: a third structure that steers toward fixed points [S9].
- On choice count, Short's own games typically offer two to four dialogue options so players can plan an approach rather than react [S10].

Checks:
- For each bark trigger, write its eligibility conditions (state, act, flags) and its fallback. A trigger whose specific line and generic line can both fire in the same moment is a salience bug: the generic one may win.
- Check the most specific moments get the most specific lines (the rare big event should not draw from the generic pool).
- Storylet gates that reference a quality the player cannot have yet produce unreachable content; gates that forget a quality produce out-of-order content.

## 5. Comedy structure
Craft sources here are general stand-up and writing references, not game-specific ones [S20][S21]. No game-comedy talk or book was retrieved, so treat game-specific applications as inference.

| Device | Definition | Check in a game |
|---|---|---|
| Setup / punch | The setup creates an expectation; the punch breaks it with a surprise [S21] | Every joke line has an identifiable turn; if you cannot point to the word where it turns, it is a statement, not a joke |
| Tag | An extra punch right after, no new setup [S21] | Tags stack best on one screen; across separate barks a "tag" arrives without its punch |
| Callback | Rewards the audience for remembering something [S21] | The referenced thing must be something *this player* has seen: gate callbacks on the set-up having fired (seen-flag), not on progress alone |
| Rule of three | Two items set a pattern; the third breaks it; three is the smallest pattern [S20] | Lists in one line; also across a sequence (two straight beats, the third turns) |
| Escalation | Heightening across repeats | Not found as a named rule in the retrieved sources; use the bible's own dial if it defines one, and the pool-swap-by-progress practice as the sourced analogue [S12] |

Line-level checks (inference from the devices):
- One joke per line on short surfaces; a second joke in a 60-character bark usually kills the first.
- The funniest word goes last; put placeholders and numbers before it, because translation may move them.
- A running gag must be set up before it is paid off *in the order a real player meets content*, not in file order or design-doc order. Build the ledger in bible-checklist.md.
- Frequency kills a catchphrase: count each catchphrase per scene and per pool.
- Punch at the world, the character or the situation, not at the player for losing, and never at a protected group (Apple 1.1.1 quoted in compliance.md [S25]).
- A joke that could be read as a real rule, a real charge or a real threat at reading speed is an ambiguity defect first and a joke second.

## 6. Authoring tools you may meet (for reading the project, not choosing one)
- **ink** (inkle, MIT) [S37]; Unity integration compiles `.ink` files on import and supports Unity 2022.3 LTS and above [S38]: sequences, once-only, cycles and shuffles for variation; `#` tags carry metadata the player does not see [S15]. No localization section in the docs [S15]; teams commonly pair a line-ID tag with an external table (practice, not a documented feature).
- **Yarn Spinner** (Secret Lab, MIT) [S39]: `#line:` IDs, auto-added, exported as language/id/text; with Unity Localization the key is the line ID [S40].
- **articy:draft X**: commercial; Excel export and reimport for text and VO, per-character word counts per language [S41].
- **Engine string tables**: see compliance.md, localization readiness.
When the project uses one of these, read its files directly: they are the inventory, and IDs there are what findings should cite.

## 7. Further reading
Skolnick, *Video Game Storytelling*; Despain (ed.), *Professional Techniques for Video Game Writing*; Bateman (ed.), *Game Writing: Narrative Skills for Videogames* [S51].
