# Worked examples: two real games
What this is: the skill's shapes (premise and controlling idea, engine, cast table, structure family, surface map, Skipper walk and retell, reveal ledger, narrator map, keep / question / cut, option sheet) applied to two shipped, well-regarded games: *The Curse of Monkey Island* (LucasArts, 1997; comedy adventure) and *Outer Wilds* (Mobius Digital, 2019; exploration adventure). They show what working architecture looks like when the shapes are filled honestly. A diagnosis of a struggling project compares against them (does my silent spine carry the premise the way these do?); it does not copy them. Neither game is a template; both are evidence that the tests in this skill describe real, successful work.

Plot facts come from the games as documented in `sources.md` [A29]–[A49]; design intent comes from developer interviews and talk descriptions where they exist. Anything not verifiable is marked Unverified or left out. Each section ends with one honest weakness the game was criticised for, because an example that only admires teaches nothing about judgement.

## Contents
1. The Curse of Monkey Island (1997)
2. Outer Wilds (2019)
3. Reading the two side by side

---

## 1. The Curse of Monkey Island

### 1.1 Premise and controlling idea
- **Premise** (Kaplan form [A3]): a hopeless, cheerful pirate wannabe accidentally turns the woman he loves into a gold statue with a cursed ring, and must cross the Caribbean to find a ring good enough to undo it, with no competence except persistence.
- **Controlling idea** (inferred, value plus cause [A4]): love and sheer refusal to quit beat power, because every powerful figure in the game (LeChuck, the pirate barbers, Rottingham, the smuggler king) is undone by Guybrush simply not going away.
- **Owner's words, had this been a project**: the designers' stated aim was comedy first and kindness to a stuck player: Ackley's rule was to "treat you kindly while you are stuck by writing a joke for absolutely everything" [A31]. That is a tone decision written down, which is what the architecture document asks for.

### 1.2 Engine
The game of the scene [A11]: Guybrush confidently applies a plan that no sane pirate would try, the world's genuine pirates and monsters take him seriously anyway, and it works by accident. Five scenes it generates with no new premise: the bumper-car castaway drifts into a naval battle; a caber toss is won by rigging the caber; a theatrical agent's back is used as a map; a sword duel is won by rhyming rather than fencing; a demon pirate is defeated with a pepper mill. Heightening is by consequence and strangeness, not volume [A12]: each part raises what Guybrush's incompetence costs (a fiancee turned to gold, a stolen map, a wrecked ship, his own body shrunk to a child's).

Straight line and wavy line [A3]: Guybrush is the wavy line; Elaine is the straight line (competent, exasperated, in love anyway), which is why she must be present even while a statue. Murray is a second wavy line used sparingly, always opposite Guybrush, who becomes the straight line for those scenes.

### 1.3 Cast table (main characters only)
| Character | Want (external) | Need (internal) | Obstacle | Fixed trait (never changes) | Relationship that generates scenes |
|---|---|---|---|---|---|
| Guybrush Threepwood | Undo the curse and marry Elaine | None that the story lets win; comedy keeps the trait fixed [A10] | Every competent person and monster in the Caribbean | Unearned confidence, total persistence | With Elaine (he must prove himself to someone who already chose him) |
| Elaine Marley | Stay free of LeChuck; marry Guybrush on her terms | None shown; she is the straight line | LeChuck's pursuit; Guybrush's gift | Competence, exasperation | With Guybrush; with LeChuck (the forced bride plot) |
| LeChuck | Make Elaine his undead bride; destroy Guybrush | None; a comic villain does not learn | Guybrush, repeatedly, by accident | Grandiosity, returning from every death in a new form | With Guybrush (the recurring villain and comic reset) |
| Murray | Rule the world as an all-powerful demonic skull | None | Has no body | Delusional menace | With Guybrush (threats that cannot be carried out) |

The Elaine row shows a design choice this skill flags: she spends most of the game as a statue, so the romance's push and pull is carried by Guybrush's motive and the ending, not by scenes between them. It works because the genre is comedy, not romance; the primary promise is laughter [genres.md §7].

### 1.4 Structure family and why it fits
**Episodic chaptered quest with a recurring villain and comic reset** [structures.md §5.2, §6 quest pattern]. Six parts, each a title card the player cannot miss [A34]:
1. The Demise of the Zombie Pirate LeChuck
2. The Curse Gets Worse
3. Three Sheets to the Wind
4. The Bartender, the Thieves, his Aunt and her Lover
5. Kiss of the Spider Monkey
6. Guybrush Kicks Butt Once Again

Each part is one location or one journey with one goal, stated at its start and closed at its end (escape the ship; get ship, crew and map; cross the sea; find the ring; undo the child spell; stop LeChuck). The quest pattern (ship, crew, map, then an island with a fetch structure) gives the player a visible checklist inside a comedy that otherwise has no plot pressure. The reset: LeChuck is apparently destroyed in Part 1, returns for the finale, and is buried again, so the series can continue [A29][A35]. Why it fits: a point-and-click comedy is played in long sittings but with the player stuck for stretches; part titles restate the status quo at every return, and the goal of each part is small enough to hold while stuck.

### 1.5 Surface map (excerpt)
| Surface | Trigger and gate | Once or repeat | Skippable | Dwell | Speaker drawn | Attention | Layer [A13] |
|---|---|---|---|---|---|---|---|
| Part title card ("Part II: The Curse Gets Worse") | Start of each part | Once per part | No (brief, unskippable) | Seconds | No; title text only | Waiting | Evoked, silent spine |
| Guybrush's diary voice-over (opening) | Game start | Once | Cut-scene, skippable | About a minute | Yes, Guybrush drawn writing | Watching | Embedded |
| Verb-coin dialogue trees | Every conversation | Repeat | Player chooses lines; can exit | Minutes | Yes, both portraits in scene | Deciding, reading | Enacted |
| Insult swordfighting (rhyming comebacks, Part 3) | Ship-to-ship combat, then Rottingham | Repeat until learned | Optional: the player may let the crew fight the ships, but must face Rottingham [A29] | Minutes | Yes | Deciding | Enacted |
| Inventory object names and art (the ring, the gold statue, the map) | Pickup | Persistent | Cannot be missed; required | Glance, repeatedly | n/a | Deciding | Silent spine |

### 1.6 Skipper walk excerpt and the three-sentence retell
A Skipper of this game clicks through cut-scenes and skims dialogue, choosing lines by the first few words. What they still get, in order, after Part 1 and the start of Part 2:
| Moment | Surface | What they meet | Who is talking to me | What is happening | Why does this character care | What do they want from me | What changed |
|---|---|---|---|---|---|---|---|
| Opening | Cut-scene skipped; title card | A pirate in a bumper car at sea; a sea battle; a fort | Guybrush (drawn) | A pirate is being attacked by an undead ship | Unknown | Escape | n/a |
| Hold of the ship | Dialogue skimmed | A tiny pirate guard; a cannon; a glowing cannonball | Guybrush and a small pirate | I must get out of the hold | Unknown | Get out | n/a |
| End of Part 1 | Scene partly skipped | A proposal, a ring, a woman turning to gold | Guybrush, Elaine | My gift turned her to gold | He loves her (the proposal is in the art) | Fix this | Elaine is a statue |
| Part 2 title | Title card | "The Curse Gets Worse" | The game | The curse is the story | n/a | Undo the curse | Status quo restated |

Retell after Part 2's opening (Skipper): "I'm a pirate who gave my girlfriend a cursed ring and she turned into gold. A skull talks to me in a swamp. I need a ship, a crew and a map to go fix it." What the design intended by then: exactly that, plus LeChuck's plan for Elaine and the fact that the ring came from LeChuck's hoard. Grade: Full on characters, want and the last change. Why the silent spine carries it: the curse is an object (a ring) and a visible state (a gold statue in the inventory and on screen), the goal is three nouns (ship, crew, map) each tied to a drawn character, and every part is titled. Nothing essential lives only in a line of dialogue.

### 1.7 Order of revelation (reveal ledger excerpt)
| Fact | First shown | Needed by | How shown | Who knows on screen | Mode |
|---|---|---|---|---|---|
| LeChuck wants Elaine as his undead bride | Part 1 (LeChuck's threats; the voodoo cannonball) | Finale | Dialogue plus action (the siege) | LeChuck, Elaine, Guybrush | Suspense (we know his aim before Elaine is at risk) [A21] |
| The ring is cursed | Part 1 end (Wally tells Guybrush after Elaine is already gold) | Part 2 | Action first (statue), explanation second | Wally | Surprise, then the whole game is the consequence |
| The cure is a matching uncursed ring from Blood Island | Part 2 start (Voodoo Lady) | Part 4 | Dialogue, exposition as ammunition [A4]: she is sending him on the errand | Voodoo Lady | Set-up |
| Big Whoop is a gateway to the underworld; LeChuck hexed Guybrush into believing he was a child in the previous game | Part 5 (LeChuck's monologue) | Never, mechanically; it closes the previous game's loose end | Dialogue | LeChuck | Retrospective explanation [A30][A36] |

Note for diagnosis: the one fact delivered as a report rather than ammunition is the Monkey Island 2 explanation in Part 5. It is also the part reviewers liked least (1.10). The ledger predicts the complaint.

### 1.8 Narrator and voice
| Surface | Speaker | Person | May say "I"? | Signal | Reliability |
|---|---|---|---|---|---|
| Opening diary | Guybrush | First | Yes | Drawn writing; his voice (Dominic Armato) [A29] | Unreliable by self-deception: he narrates his heroic plight while supplies float past (a sight gag the drawn scene corrects) [A39] |
| All dialogue | Named characters | First, in character | Yes | Portrait in scene; distinct voice cast | Reliable within the joke |
| Part titles | The game (system voice, comic register) | None | No | Title card only | Reliable; the only place the system voice jokes |
| Murray | Murray | First | Yes | A skull with a voice; always physically placed where he cannot act | Unreliable by self-deception (the delusional optimist the designers rewrote him into [A31]) |

How the player always knows who is speaking: there is one layered voice in the game (Guybrush narrating versus Guybrush acting) and it is confined to one surface, the opening, with a drawn speaker and a visual corrective channel. Murray's origin shows the keep / question / cut ledger working in production: he was planned for the first part only and expanded because test players liked him [A29], and his lines were rewritten from plain menace to impotent grandiosity so that the player rolls their eyes rather than recoils [A31]. That is "intentional, with rules" rather than "keep it loose" [voice-and-narrator.md §5].

### 1.9 Transferable lessons
1. Put the premise in an object and a visible state (the ring, the gold statue), so the Skipper's retell contains it [game-delivery.md §4].
2. Title every unit and let the title restate the goal; the title card is the cheapest silent-spine carrier a game has [structures.md §5.2 check on restating the status quo].
3. Make the quest a short list of nouns tied to drawn characters (ship, crew, map), so a stuck player always knows what they are stuck on [structures.md §6 quest pattern check: the spine visible from any module].
4. Keep the engine's heightening in consequences (what incompetence costs) and keep the straight line on screen even when she is a statue [structures.md §3, §9].
5. Write the tone rule down before writing lines; a joke for every failure is a tone ceiling and a bark-pool brief in one sentence [genres.md §7].
6. A recurring villain plus a comic reset lets a series continue without a climax that ends the show, but every return must be shown, not reported [structures.md §5.2].

### 1.10 Honest weakness
The ending. Computer Gaming World called the ending the game's only real disappointment, GameSpot and Just Adventure criticised it, and Adventure Gamers later described it as anticlimactic [A29]; the Digital Antiquarian, who otherwise rates the game among his favourite LucasArts adventures, finds the climax rushed and truncated and the second half more sparsely implemented, attributing both to the 1997 Christmas deadline [A30]. A harsher retrospective argues the game has only one dimension, humour, and that LeChuck becomes a caricature with none of the earlier games' menace [A37]. In this skill's terms: Parts 5 and 6 compress the reveal ledger (the Monkey Island 2 explanation arrives as a monologue), the engine's ladder runs out of rungs (the child spell and the roller coaster are stranger but not costlier), and the villain's fixed trait leaves the genre promise of comedy intact while removing any second promise. Also noted by contemporaries: Next Generation found the narrative pull weak [A29]. None of this stops the architecture being sound; it shows a sound architecture can still be under-delivered at the end.

---

## 2. Outer Wilds

### 2.1 Premise and controlling idea
- **Premise**: a newly qualified astronaut from a small campfire culture wakes on launch day, dies with their solar system when the sun explodes 22 minutes later, and wakes again on launch day, able to carry only what they know; they must learn why the loop exists and what to do with it [A41].
- **Controlling idea** (inferred): curiosity is its own reward and endings are not failures, because the only thing that persists is understanding, and the right use of understanding here is to let the universe end well rather than to save it.
- **Designer's words**: Alex Beachum's stated goal was exploration where "the sole purpose of exploration is to answer questions about the world" [A42]; the emotional prototype that fixed the tone was roasting a marshmallow while the sun exploded [A41][A42].

### 2.2 Engine
A mystery engine [genres.md §4] with fair placement: every ruin asks a question that another ruin answers, and the player's only resource is knowledge, so every scene is a trip to somewhere a text pointed at. Five scenes it generates with no new premise: a statue in a museum turns to look at you; a planet's crust falls into a black hole and the inside is where the text is; a cave fills with sand on a timer, so the text at the bottom can only be read early in the loop; a tower on one planet is a warp pad to another when they align; a distant traveller's harmonica can be heard from space and followed. Progress is measured solely by knowledge: there are no upgrades, no stats, no new tools after the opening [A41][A44]. The 22-minute reset exists, per Beachum, so that irreversible processes (a collapsing planet, flowing sand) can be designed at all, since they would make no sense without resetting the clock [A42].

### 2.3 Cast table (main characters only)
| Character | Want (external) | Need (internal) | Obstacle | Fixed trait | Relationship that generates scenes |
|---|---|---|---|---|---|
| The Hatchling (player) | Fly; then understand the loop; then reach the Eye | To accept that the ending cannot be prevented, only met well | 22 minutes; a dying sun; a solar system that rearranges itself on a timer | Curiosity | With the Nomai (a conversation across time, one side dead) |
| The Nomai (collectively, through their writing) | Find the source of a signal older than the universe (the Eye) | Patience against impossible odds; their last project was never finished by them | A failed power source, then extinction by ghost matter from the Interloper | Scientific curiosity, affection for one another | With one another (their texts are arguments, jokes and memorials, not reports) |
| Solanum | To know what the Eye is | n/a (a Nomai caught between states on the Quantum Moon) | Her own impossible condition | Gentleness | With the Hatchling (the one living conversation with a Nomai) |
| The travellers (Riebeck, Chert, Gabbro, Esker, Feldspar) | Each has their own small want: to study, to meditate, to be found | n/a | Distance; the loop (Gabbro alone also remembers it) [A49] | Each a different temperament, each an instrument | With the Hatchling at campfires; with each other at the end |

### 2.4 Structure family and why it fits
**Loop and grow** [A16; structures.md §6] inside an **open map**, with the reveal ledger run per route rather than per act [structures.md §8, §10]. The unit is one loop; what grows is the ship log; what stays after each reset is knowledge and nothing else. Why it fits: the story being told is finished before the player arrives (the Nomai are dead), so there is no causal chain the player can break by visiting places out of order. Every discovery is a fact about the past; facts can be learned in any order and still add up. The design was built explicitly to be nonlinear: the writer's talks describe telling a linear story through a nonlinear delivery [A43][A46], and the team prototyped the narrative as paper, tabletop and a 2D text adventure to test that it held in any order [A42]. The ending is gated on knowledge alone: the player must know where the warp core is, where the Vessel is, how to navigate Dark Bramble, and the Eye's coordinates [A41][A48]. Removing the warp core also ends the loop, which turns the final run into a one-life whole-work climax inside a loop structure [A49, Via search].

### 2.5 Surface map (excerpt)
| Surface | Trigger and gate | Once or repeat | Skippable | Dwell | Speaker drawn | Attention | Layer [A13] |
|---|---|---|---|---|---|---|---|
| Nomai wall text (spiral conversations, read through the translator) | Proximity; nothing gated but reachability | Persistent; re-readable every loop | Entirely skippable; nothing forces reading | Minutes | Named Nomai authors in the text; no portrait | Reading, often with a timer running (sand, collapse) | Embedded |
| Ship log: map mode and rumour mode, with markers on locations that still hold unfound information | Auto-updates on discovery; persists across loops | Repeat | The player can ignore it, but it is the only progress display | Minutes, between loops | The system, neutral | Planning | Emergent record of the embedded story [A49] |
| Hearthian campfire dialogue (Slate at launch; the five travellers) | Proximity | Repeat per loop, with variations | Yes | Minutes | Yes, drawn characters | Resting | Enacted / embedded |
| Instruments heard through the signalscope | Always; audible from orbit | Repeat | Cannot be missed if the signalscope is used | Seconds to minutes | Audio only | Searching | Silent spine (audio) |
| The sun, visibly swelling; the supernova; the statue's eyes; the loop-start wake-up | Every loop | Repeat | Cannot be skipped | Seconds | None | Any | Silent spine |

### 2.6 Skipper walk excerpt and the three-sentence retell
A Skipper here reads no Nomai text at all (the game allows it) and skims campfire talk. What they still get, loops 1 to 3:
| Moment | Surface | What they meet | Who is talking to me | What is happening | Why do they care | What do they want from me | What changed |
|---|---|---|---|---|---|---|---|
| Loop 1 start | Campfire, launch tower, museum | A village of four-eyed people; a rocket; a statue that turns to look at me | Villagers (drawn) | I am about to fly for the first time | They are proud of me | Launch | n/a |
| Loop 1 end | The sky | The sun swells and explodes; everything dies | Nobody | The end of the world | n/a | n/a | Death |
| Loop 2 start | Campfire again; the statue's eyes in a vision | The same morning | The same villagers, unaware | It is launch day again; only I remember | n/a | Launch again | I am in a loop |
| Loop 2-3 | Ship log; a planet whose surface is falling into a hole; a harmonica heard from orbit | A log filling with places and question marks | The log (neutral) | Places I have been are recorded; some say there is more | n/a | Go back where the marker says | The log grew |

Retell after loop 3 (Skipper): "I'm an astronaut on my first flight and the sun blows up every 22 minutes and I start over. Something about a statue put me in the loop. My ship's log remembers where I've been and tells me where there's more." What the design intended by then: exactly that; the Nomai's purpose is meant to be unknown at this point. Grade: Full on want, stakes and the last change. Why the silent spine carries it: the premise is an event the player cannot avoid witnessing (the supernova), the loop is a repeated unskippable scene (the wake-up), and progress is a screen that visibly fills. What the Skipper cannot get is the ending: the final sequence needs facts that exist only in Nomai text [A41]. That is a deliberate architecture decision, not a defect: the game is a mystery, and a mystery's promise is that the answer is there for whoever looks [genres.md §4]. The ship log's markers are the fair-play device that tells a Skipper exactly where they stopped reading.

### 2.7 Order of revelation (reveal ledger excerpt)
The ledger is sorted by dependency, not by unit, because there is no fixed unit order.
| Fact | Where shown (one of several) | Needed by | How shown | Mode |
|---|---|---|---|---|
| The sun will explode in 22 minutes and the loop resets | Every loop | Everything | Action, unskippable | Suspense: the player knows more than every Hearthian except Gabbro [A21][A49] |
| The Nomai were looking for a signal older than the universe (the Eye) | Several ruins | The ending | Nomai text | Mystery, fair: multiple copies of the clue [A18] |
| The Nomai built a project to send a probe's findings 22 minutes back in time, powered by a supernova | Ash Twin, the probe cannon, the Sun Station | Understanding the loop | Nomai text plus a visible mechanism (the probe launches every loop) | Mystery; the probe launch is the silent-spine corroboration |
| The Sun Station failed; the Nomai died of ghost matter from the Interloper before finishing | Sun Station, Interloper | Emotional, not mechanical | Text plus bodies and a frozen comet | Retrospective; the Nomai did not know what killed them, the player works it out [A41] |
| The sun's natural death triggered the project; the probe found the Eye on this loop | Probe Tracking Module | Coordinates for the ending | Text and a diagram | Set-up paid off: the thing the Nomai wanted happened after they died |
| Removing the warp core ends the loop | Ash Twin Project | The ending | Text and action (the next death is final) | One-way door, signalled in advance |

Every fact has more than one location that states or corroborates it, so no route misses it, and nothing mechanically required lives in a single skippable line. That is the open-map check in `structures.md` §6 passed in production.

### 2.8 Narrator and voice
| Surface | Speaker | Person | Signal | What it may know | Reliability |
|---|---|---|---|---|---|
| Nomai text | Named Nomai, in conversation with each other, long dead | First, addressed to one another, never to the player | Spiral script, translator reading, author names in the text | Only what the Nomai knew when writing; never the loop, never the player | Reliable but limited (they are wrong about what killed them) |
| Hearthians | Named living characters | First, addressed to the player | Drawn, voiced by instrument, at campfires | The present, launch day; Gabbro alone knows the loop | Reliable, folksy |
| Ship log | The system | None | A computer screen; neutral phrasing; no "I" | Only what the player has seen | Reliable; the corrective channel for everything else |
| The world | Nobody | None | Physics on a timer; the sun; the probe launch | n/a | The ground truth |

How the player always knows who is speaking: three voices, three containers, no overlap. The Nomai never address the player, so their text can be read in any order without a knowledge leak. The Hearthians never know the Nomai's answer, so they can never spoil it. The ship log says only what the player already knows, so it can be trusted as memory. There is no layered voice and no narrator with a want, which is why the game has no narrator-type failures to list [voice-and-narrator.md §7].

### 2.9 Transferable lessons
1. If the story is about a finished past, the player can learn it in any order; a reveal ledger sorted by dependency replaces act order [structures.md §8, §10 open map row].
2. Make the premise an unskippable event and the progress a visible screen; the Skipper's retell then holds without a line read [game-delivery.md §4].
3. Give each voice its own container and forbid cross-knowledge (the dead cannot know the present; the living cannot know the answer), and nonlinear delivery stops leaking [voice-and-narrator.md §2, §3].
4. Corroborate every required fact in more than one place and with at least one silent-spine carrier (the probe launch, the collapsing planet), so fair play survives any route [genres.md §4].
5. Let the mechanic be the claim: knowledge is the only thing that persists, so knowledge is the only progression; story and system say the same sentence [A28; game-delivery.md §4].
6. Design the reset so something irreversible is possible inside it (a planet that falls apart) and the loop stops reading as "nothing happens" [structures.md §5.2 small-trace check, §6 loop and grow].
7. The emotional prototype (a marshmallow under an exploding sun) is a tone ceiling and a genre promise in one image; find yours before writing [architecture-template.md §1 tone axis].

### 2.10 Honest weakness
Reviewers at Destructoid, PC Gamer and Jeuxvideo.com reported getting stuck at progression bottlenecks with no clear cue; Game Informer, GameSpot and Polygon criticised unfair deaths and loop failures from unclear consequences [A41]. Cubed3's reviewer scored it 5/10, calling late progression an exercise in repetition with too little in-game information to go on and no reward beyond knowing [A47]; other reviews name the specific pain of waiting on a planet for the right moment in the loop [A47, Via search]. In this skill's terms: a knowledge-only progression has a cliff when the player holds every fact but one, because the ship log can mark a place as unfinished without saying what is missing, and the loop makes each retry cost up to 22 minutes. The architecture accepts this cost deliberately (a quest list would have killed the mystery); a diagnosis should still record it as a risk accepted, with the owner's words, not pretend it is free. On the expansion: *Echoes of the Eye* (2021) adds a new location and civilisation with the same ledger method and was praised for scale, but its stealth-horror sections were criticised by GameSpot and IGN as the weakest part [A41]; a Workflow C extension that imports a second genre's promise into a mystery architecture needs the tone ceiling re-decided, not assumed.

---

## 3. Reading the two side by side
| Shape | Curse of Monkey Island | Outer Wilds |
|---|---|---|
| Engine | Comic game: confident incompetence, taken seriously, wins by accident | Mystery: every text points at a place; knowledge is the only resource |
| Structure family | Episodic chaptered quest, recurring villain, comic reset | Loop and grow in an open map; ledger per route |
| Premise carrier for the Skipper | An object and a state (ring, gold statue) plus part titles | An unskippable event (the supernova) plus a filling log |
| Order of revelation | Linear, one fact per part; a reported explanation at the end is the weak spot | Dependency-sorted; every required fact in several places |
| Voices | One layered voice (Guybrush narrating), confined to one surface with a drawn speaker | Three voices, three containers, no cross-knowledge |
| Mechanic as claim | Verb coin and insult duels say that talking is how you win; the story agrees | Knowledge-only progression says that understanding is all that lasts; the story agrees |
| Criticised for | Rushed, anticlimactic ending; humour with no second dimension | Bottlenecks and unfair deaths; repetition when stuck |

Use the table as a comparison axis for a diagnosis: name which column a struggling project resembles on each row, and where it has no entry at all. A project with no premise carrier for the Skipper and no mechanic-as-claim row has an architecture problem whatever its lines say.
