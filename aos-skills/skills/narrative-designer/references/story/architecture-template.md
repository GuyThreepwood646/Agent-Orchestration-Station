# Architecture template: the difference axes, the option sheet, the architecture document, the hand-offs
What this is: the deliverable shapes for Workflow B and C and the ledger for Workflow A. Copy the headings; fill every field; never leave a field blank when "OPEN, default: ..." or "SLOT" would be honest.

## Contents
1. Difference axes (for "genuinely different")
2. The option sheet
3. The architecture document
4. Markers: DECIDED / OPEN / SLOT
5. Hand-off list formats
6. The keep / question / cut ledger

## 1. Difference axes
Two or three options are genuinely different when they differ on at least two of these. Say which axes each pair differs on.
| Axis | Examples of positions |
|---|---|
| Engine | Game of the scene vs. mystery question vs. pressure on a want vs. withheld thing |
| Protagonist and point of view | The player; a mascot; the absent author; an ensemble; a frame narrator |
| Structure family | Sitcom reset; serialized season; three acts; loop and grow; anthology (`structures.md` §10) |
| How the medium carries meaning | Text-led; silent-spine-led (names, art, systems); mechanics-led (a system is the story) |
| Extension over time | Each season re-proves the idea with a new disruption; a series question runs for years; each unit is a fresh cast |
| Tone ceiling | How real the serious subject may get; how dark the comedy; how safe the horror |

Variations of one option (same engine, same protagonist, dials turned) do not count. List them under "rejected or folded in".

## 2. The option sheet
One per option. Keep each field to a few lines; the owner is choosing, not reading a bible.

```
## Option <letter>: "<title>"
Premise: <one sentence, Egri or Kaplan form>
Controlling idea: <value> because <cause>
Engine: <one sentence>; five scenes it generates: 1. 2. 3. 4. 5.; fatigue estimate: <n units>
Cast: (table) Character | Want | Need | Obstacle | Fixed trait | Relationship that generates scenes
Structure family: <name> (structures.md §); unit = <what one unit is: run, chapter, season>
Spine: status quo | disruption pattern | turning points or loop steps | heightening ladder (rungs, ceiling) | what stays after each unit
Order of revelation: what the audience learns in unit 1, 2, 3; which threads are suspense, which mystery; the one-time pay-offs and their surfaces
Skipper's story: the three-sentence retell from the silent spine alone; the carriers (title, names, art, systems, stamps, results)
Narrator and voice: who speaks on which surfaces; layered voices intentional or cut; signals
Genre promise: what it is; where it is made (unit 1, surface); tone ceiling
Extension: one line each for the next two seasons / books / chapters; does unit 1 stand alone?
Forward walks: Reader, Skipper, Returner (and Veteran / Joiner) after sittings 1, 3, first return: three-sentence retell each
Risks: tone; fatigue; promise; production; churn (what existing text survives)
Cost: S / M / L with the main items
What would make this the wrong choice: <one or two lines>
```

## 3. The architecture document
Lives beside the bible and becomes its backbone; the bible is rewritten to agree with it. Every section carries a marker (section 4).

```
# Story architecture: <work>
Status: <draft | owner-approved <date>>; supersedes <bible sections>; owner's inputs quoted in §0.

## 0. Owner inputs (verbatim: goals, likes, dislikes) and how each was resolved
## 1. Premise and controlling idea            [DECIDED | OPEN]
## 2. Cast table                              [DECIDED per row]
## 3. Engine and heightening ladder           [DECIDED]; ceiling [DECIDED]; fatigue estimate
## 4. Structure family and the unit           [DECIDED]; what one unit is; what stays after each unit
## 5. Spine                                    status quo; disruption pattern; turning points or loop; pay-offs and their surfaces
## 6. Order of revelation                      reveal ledger (fact | first shown | needed by | how | who knows); per-persona versions
## 7. Silent spine                             element -> carrier(s); elements with no carrier are SLOTs
## 8. Narrator map                             per surface (voice-and-narrator.md §2); layered voices: intentional (rules) or cut
## 9. Genre promise and tone ceiling           [DECIDED]
## 10. Extension pattern                       what every new season/chapter must restate; may assume; must add; the SLOT list for future units
## 11. Risks accepted                          with the owner's words
## 12. Hand-offs                               narrative-designer list; mechanics list; surface/UX list; engineering list; legal list
## 13. Open questions                          each with recommended default and what changes if the owner picks otherwise
## 14. Change log
```

Rules:
- Quote the owner; mark your inferences "(inferred)".
- A section is not DECIDED because you are confident; it is DECIDED because the owner said so or because it follows necessarily from something the owner said (and you say which).
- The reveal ledger in §6 is run for the Reader and the Skipper separately.
- §10 is what makes the document usable for years: a later writer must be able to fill a SLOT without re-deciding the spine.

## 4. Markers
| Marker | Meaning | What it must carry |
|---|---|---|
| `DECIDED` | Fixed; later work follows it | The owner's words or the necessary inference, and the date |
| `OPEN` | Needs the owner | The question, the recommended default, what changes under each answer; work proceeds on the default |
| `SLOT` | Deliberately empty for later (a future season, an unbuilt surface) | The filling rule: what the slot must do, what it may not do, which spine rules bind it |

Never leave a section without a marker. A section with mixed status is split until each part has one.

## 5. Hand-off list formats
**narrative-designer** (ordered by audience impact):
| # | Surface or bible section | What must change | Governing rule (architecture §) | Voice row | Set-ups available |

**game-mechanics-designer**:
| Stake the story names | Mechanic that should express it | Current state (agrees / silent / disagrees) | Proposed change |

**senior-ux-engineer / art-director / editor**:
| Surface | Carrier or signal needed | For which architecture element | Notes (size, placement, once-only) |

**engineering**:
| Gate or flag | Current behaviour | Required behaviour (fires in audience order, once per audience member, syncs) |

**legal read**: names, parodies, real people, real marks that the architecture introduces or keeps.

## 6. The keep / question / cut ledger
One row per element of the bible and the shipped story: premise, each character, each act or season, each beat, each gag or device, each surface's voice, each named rule.
| Element | Where it lives (bible §, surface) | Column | Reason (one line) | If Question: the question and the default | Owner input? |

Column rules (judge every element on merit; the "Owner input?" column records what the owner said, it does not decide the column):
- **Keep**: does a job the controlling idea, the engine or an owner goal needs.
- **Question**: might do a job, or does one badly; the owner decides; your default is stated and the design proceeds on it.
- **Cut**: does no job, or works against the controlling idea, the genre promise, an owner goal or a delivery rule.
- Where your verdict disagrees with the owner's stated like or dislike, the element goes to Question, never silently to Keep or Cut. Make the case in a sentence or two: for a liked element, why it is weak and what would serve the owner's goal better; for a disliked element, what job it does, what the story loses without it, and whether the job could survive in another form. The owner rules; record their answer.
