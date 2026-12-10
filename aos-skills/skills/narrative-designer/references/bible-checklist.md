# Bible checklist: what a story bible holds and how to audit against it
What this is: the bible-facts sheet you extract before auditing, the ten checks to run against every text surface, the running-gag and terminology ledgers, the text-surface list to seed the coverage matrix, and what to do when the project has no bible.
When to read it: at the start of every audit and every writing batch, right after the profile and the bible itself.
Evidence quality: mostly this skill's synthesis from practice and the deliverables named in [S4][S5]; framework hooks cite craft.md. No published "bible standard" was found, so treat the section list as a checklist, not a norm.

## Contents
1. What a bible holds (and the facts sheet to extract)
2. Surfaces to inventory
3. The ten checks
4. Ledgers: terminology, set-up/pay-off, beat log
5. When there is no bible
6. Project hooks

## 1. What a bible holds
Read the bible twice: once straight through as a reader, then again extracting this sheet. The sheet is what you check against, so a finding can cite "bible §4" instead of your memory.

| Section of the sheet | What to extract | Why |
|---|---|---|
| Premise and pillars | One paragraph; the emotional target ("warmth under desperation", "dread with relief") | The tone test for every line |
| Cast | Name, role, what they know, how they speak, what they never do, visual facts other text mentions | Continuity; voice |
| Timeline and beats | Ordered list: beat, trigger, once-only or repeatable, which act | Order and reachability checks |
| Acts / escalation dial | Per act: energy, what may be referenced, what is withheld | Escalation check |
| Props and numbers | Prices, dates, amounts, named objects and how they change | Continuity of facts that appear in several places |
| Glossary | Canonical term for each mechanic, currency, mode, unit; banned synonyms | Terminology drift |
| Voice rules | Line-level rules (joke density, exclamation use, catchphrase limits, stage-direction style) | Voice check |
| Non-negotiables | Things that are always a Blocker (money rules, never mock the player, no real brands, no real despair; whatever this bible says) | Severity |
| Length limits | Per-surface character caps and page counts | Delivery check; `string_inventory.py --cap` |
| Running gags | Each gag, where it is set up, where it pays off | Set-up/pay-off ledger |
| "Not yet" list | Surfaces the bible says have no copy yet | Opportunity findings with proposed minimum copy |

If the bible is silent on a row, write "bible silent" in the sheet: that is itself a finding for the owner when an inconsistency depends on it.

## 2. Surfaces to inventory (seed rows for the coverage matrix)
Run `scripts/string_inventory.py` for code literals, then add data-driven text the script cannot see: dialogue files (ink, Yarn, articy exports, JSON/CSV/YAML), engine string tables, scene/prefab text fields, store listing text, notification text, and any copy specified in product docs. Group into surfaces, one matrix row each:
- Story beats and cutscenes (one row per beat)
- Bark / pop-in pools (one row per trigger or pool)
- Character bios, intro quotes, lore entries
- Item, perk, ability, card, relic, quest names and descriptions
- Rules text and tutorial / coach marks / tooltips
- Onboarding, sign-in, account, settings, error and empty states
- Result, win, loss, level-up and reward screens
- Shop, store, purchase, subscription, restore, thank-you and ad copy
- Multiplayer / lobby / social copy
- Hub flavour, notes, ambient text, loading tips
- Notifications and store listing text
- Accessibility strings (screen-reader labels) if the project has them

## 3. The ten checks
Run each check against every row. Each produces findings with a bible citation.

1. **Cast and facts.** Every name, relationship, physical fact, price, date and prop matches the sheet everywhere it appears, including bios, item text and store copy. Contradictions between two in-game strings are findings even if the bible is silent.
2. **Timeline and beats.** Each beat exists, fires on its trigger, once if it should be once, in order. Trace the trigger in code and the persistence of its seen-flag: what happens on reinstall, a second account on one device, a second device, and for a veteran who passed the trigger before the beat shipped? Content that references a later beat before it plays is a Major.
3. **Escalation.** If the bible defines acts or a dial, check each pool and beat against its act: energy, what is referenced, what is withheld. Check content from a later act is not eligible earlier (gate by act, not by random draw). Swapping pools by progress is the documented practice [S12].
4. **Voice.** Per speaker, apply the bible's line rules. Count per pool: catchphrases, exclamation marks, lines over the joke-density rule, stage directions. Read the lines of one speaker in a row, out loud if you can: drift shows faster in sequence.
5. **Non-negotiables and money rules.** Every line on a real-money path (store, purchase, subscription, ads, rewarded video) against the bible's money rules and platform rules (compliance.md). Play-currency shops may follow different rules if the bible says so; check the boundary between them is clear to a player.
6. **Running gags.** For each gag in the ledger (section 4): set up before paid off in the order a real player meets content; not overused; the pay-off reachable. A pay-off before its set-up is a structural defect, not a taste note [S21].
7. **Story-to-mechanic coherence.** The consonance test in craft.md §3 on every stake the text names; plus naming consistency (one term per mechanic, per currency, per mode, per unit) and whether item/ability names live in the same world as the story or read as generic placeholders.
8. **Delivery.** Length vs cap, reading time vs auto-advance, pages per beat, skip affordance, interruption, placement, and whether the screen does what stage directions promise. Details in delivery-and-barks.md.
9. **"Not yet" surfaces.** For each surface the bible lists as not yet written, or that the inventory shows as generic system text, propose the minimum copy set in voice so the game reads as one world.
10. **Ambiguity.** Any line a new player could misread, at reading speed, as a rule, a real charge, a real deadline, or a threat. These are found fastest by reading the line with no context, as a notification would show it.

## 4. Ledgers
Keep these while you work; paste them into the report.

**Terminology log** (one row per term as it appears on screen or in a string):
| Term | Canonical (from glossary) | Where seen (surface, file:line or screen) | Count | Drift? |

**Set-up / pay-off ledger**:
| Gag or thread | Set-up (surface, trigger, earliest point a player can see it) | Pay-off(s) (same) | Order OK for a fresh player? | Order OK for a veteran / returning player? | Count |

**Beat log** (live runs only; the harness supplies the evidence rules):
| Beat | Trigger | Act / state | Pages | Seconds readable per page | What else was on screen | Stage direction honoured? | Evidence (shot) |

## 5. When there is no bible
Do not invent canon and present it as the owner's. Instead:
1. Say so at the top of the plan and the report: "No story bible found in the profile or repo; checks 1–6 run against a provisional bible reconstructed from shipped text."
2. Reconstruct a provisional facts sheet (section 1) from the most prominent shipped text: title screen, first-session beats, store listing, character names. Mark every entry "provisional (inferred from file:line)".
3. Run the checks against it; internal contradictions between strings are still real findings.
4. List the decisions only the owner can make (tone target, non-negotiables, canonical terms, caps) as open questions, each with your recommended default.
5. Offer the provisional sheet as a starting bible for the owner to accept, edit or reject. It becomes canon only when they say so.

If the bible exists but is out of date (the game has moved on), audit against it anyway, and list each divergence as either "text drifted from bible" or "bible needs updating", with your recommendation. The owner decides which way it goes.

## 6. Project hooks
- The bible path, tone doc, product docs, deferred-work file and prior audits come from the profile's **Source of truth** section.
- Report folder, naming, ID prefix and severity words come from **Report conventions**; map this skill's Blocker/Major/Minor/Opportunity onto the project's words if it has its own.
- The map of modes and screens (for matrix rows and live navigation) comes from **Modes and surfaces**.
- If the project has a story or ticket template (for turning findings into work), read one existing file of that type and follow its shape; do not invent a new one.
- If the project has rules about in-game copy (a "read before writing copy" instruction, a voice doc), those outrank this skill's defaults.
