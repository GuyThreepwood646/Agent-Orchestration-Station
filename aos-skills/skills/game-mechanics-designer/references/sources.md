# Sources for game-mechanics-designer
What it is: the numbered source list behind every tag like [S7] in this skill, with URL, what it supports, date and evidence label.
When to read it: before quoting a number, name, date or attributed line to a team, or when a claim looks load-bearing enough to verify.
Evidence quality: weak on provenance. No page was fetched when this skill was written (the research session's egress proxy blocked every host below), so nothing is labelled Fetched. Before relying on an entry, open its "Verify at" URL in a session that can reach it.

## Labels
- **Via search**: taken from web-search result summaries of the page named, on 2026-09-30. The page exists and said roughly this; the exact wording is not guaranteed.
- **Unverified**: training knowledge, not confirmed against any page. The skill phrases these as "commonly attributed to" or "commonly described as". Do not quote them to a team as fact.
- **Synthesis**: this skill's own combination of the sources, not a claim that any one source says it.

## Contents
- Process and documentation: S1–S6
- Frameworks: S7–S17
- Genre craft (card games, rogue-lites): S18–S32
- Difficulty, telemetry, balance research: S33–S41
- Specs, acceptance criteria and QA: S42–S44
- Unverified and synthesis entries: S45–S57
- Priority verification list for a local session

## Process and documentation

**[S1]** Stone Librande, "One-Page Designs", GDC 2010. Via search.
Verify at: https://gdcvault.com/play/1012356/One-Page ; recording also at https://archive.org/details/one-page-designs-gdc-2010 ; event page https://mediax.stanford.edu/event/one-page-designs/
Supports: long GDDs and wikis go unread and wikis "break the core relationships between elements"; a one-page design is exactly one page, modelled on blueprints, placemats, schematics and timelines; examples included a Blizzard prototype, a paper prototype for The Simpsons Hit & Run, and Spore systems. Librande's specific layout rules were not confirmed.

**[S2]** Game Developer, "'The goal of design is to efficiently communicate ideas'" (report on Librande's talk). Via search.
URL: https://www.gamedeveloper.com/design/-the-goal-of-design-is-to-efficiently-communicate-ideas-
Supports: distilling a system to one page "forces designers to deeply understand their own concepts and makes collaboration across disciplines far more effective".

**[S3]** Document360, "Game Design Document: Steps & Best Practices for 2025". Via search. Secondary (vendor blog).
URL: https://document360.com/blog/write-game-design-document/
Supports: no single correct GDD format; the key is that people read and update it; GDDs moved from 100-page Word files to wikis/Notion/Confluence; teams start with a one-page document and add detail as prototypes prove the game; docs fall out of sync and stop being read if not updated.

**[S4]** Ziva, "How to Write a Game Design Document That You Will Actually Use"; also Featurebase and GameDesignerX GDD guides. Via search. Secondary (blogs).
URLs: https://ziva.sh/blogs/game-design-document ; https://www.featurebase.app/blog/how-to-write-a-game-design-document ; https://gamedesignerx.com/blog/game-design-document
Supports: "small indie teams of 2–6 people typically use a lean living GDD of 5–15 pages"; "A 200-page GDD that nobody reads is worse than a 10-page document that everyone uses"; "Write the minimum that keeps everyone aligned, and not one page more." These numbers are blog guidance, not survey data.

**[S5]** Senior game designer job descriptions (aggregators). Via search.
URLs: https://www.4cornerresources.com/job-descriptions/game-designer/ ; https://www.ziprecruiter.com/e/What-is-a-Senior-Game-Designer-job
Supports: responsibilities "designing, improving, and balancing core gameplay systems", "developing detailed documentation of game design specifications", "writing and updating design documentation, running playtests, analyzing feedback and metrics, and iterating"; collaboration with artists, programmers, producers; mentoring; a typical requirement of at least 5 years in game design.

**[S6]** Studio postings: Riot Games, Senior Game Designer, Competitive Systems (VALORANT); Digital Extremes, Senior Game Designer. Via search.
URLs: https://www.riotgames.com/en/work-with-us/job/7012037/senior-game-designer-competitive-systems-valorant-los-angeles-usa ; https://www.digitalextremes.com/careers/position/5240933007
Supports: the same end-to-end ownership (concept, documentation, prototype, playtest, metrics, iteration). Postings expire; the wording may be gone.

## Frameworks

**[S7]** Hunicke, LeBlanc, Zubek, "MDA: A Formal Approach to Game Design and Game Research", 2004. Via search.
Verify at: https://users.cs.northwestern.edu/~hunicke/MDA.pdf ; also https://en.wikipedia.org/wiki/MDA_framework and https://www.gamedeveloper.com/design/revisiting-the-mda-framework
Supports: definitions of Mechanics, Dynamics, Aesthetics; designer builds M→D→A while the player meets A→D→M; the eight aesthetics (Sensation, Fantasy, Narrative, Challenge, Fellowship, Discovery, Expression, Submission).

**[S8]** Jesse Schell, The Art of Game Design: A Book of Lenses, Third Edition, CRC Press, 31 July 2019, 652 pp., ISBN 9781138632059. Via search.
URL: https://books.google.com/books/about/The_Art_of_Game_Design.html?id=gXumDwAAQBAJ
Supports: edition, date, "over 100" lenses (sets of questions); the 3rd edition adds VR/AR, F2P, hybrid and transformational examples; a companion Deck of Lenses exists. Individual lens names are not confirmed here (see S48).

**[S9]** Tracy Fullerton, Game Design Workshop: A Playcentric Approach to Creating Innovative Games, Fourth Edition, CRC Press, 2018, ISBN 9781138098770. Via search.
URLs: https://www.amazon.com/Game-Design-Workshop-Playcentric-Innovative/dp/1138098779 ; https://www.routledge.com/Game-Design-Workshop-A-Playcentric-Approach-to-Creating-Innovative-Games/Fullerton/p/book/9781032607009 ; https://en.wikipedia.org/wiki/Game_Design_Workshop
Supports: chapter structure (Structure of Games; Working with Formal Elements; Dramatic Elements; System Dynamics; Conceptualization; Prototyping; Digital Prototyping; Playtesting; Functionality, Completeness, and Balance); based on the USC curriculum. Conflict: the Routledge listing carries a different ISBN (9781032607009), which may mean a newer edition; only the 4th (2018) is confirmed. Check before citing an edition.

**[S10]** Raph Koster, A Theory of Fun for Game Design, 10th-anniversary edition, 2013. Via search.
URL: https://theoryoffun.com/
Supports: "games are basically pattern learning machines"; fun is "a neurochemical reward to encourage us to keep trying".

**[S11]** Koster, "Theory of Fun: 10 Years Later", GDC Online 2012, and Game Developer's report. Via search.
URLs: https://www.raphkoster.com/gaming/gdco12/Koster_Raph_Theory_Fun_10.pdf ; https://www.gamedeveloper.com/design/raph-koster-s-theory-of-fun-ten-years-on
Supports: the talk exists and restates the learning thesis.

**[S12]** Sid Meier, "Interesting Decisions", GDC 2012, as reported by Game Developer. Via search.
Verify at: https://www.gamedeveloper.com/design/gdc-2012-sid-meier-on-how-to-see-games-as-sets-of-interesting-decisions ; talk video https://www.youtube.com/watch?v=WggIdtrqgKg ; summary https://forums.civfanatics.com/threads/interesting-decisions-sid-meiers-gdc-2012-lecture.459731/
Supports: "Games are a series of interesting decisions"; if a player always picks the first of three choices, or picks at random, it is probably not an interesting choice; use the lens at design time; it fits rhythm/input puzzle games poorly.

**[S13]** Daniel Cook, "The Chemistry of Game Design", Gamasutra, 2007. Via search.
URL: https://www.gamedeveloper.com/design/the-chemistry-of-game-design
Supports: the skill atom as "a self-contained atomic feedback loop": action, simulation, feedback, model; the atom is often looped several times before the player understands it; atoms chain into skill chains. Academic use: https://adamsmith.as/papers/18102-78731-1-PB.pdf (dynamic tutorials built on skill atoms); Project Horseshoe 2008 multiplayer atoms https://www.projecthorseshoe.com/reports/ph08/ph08r5.htm

**[S14]** Daniel Cook, "Loops and Arcs", Lost Garden, 30 April 2012. Via search.
URL: https://lostgarden.com/2012/04/30/loops-and-arcs/
Supports: loops (repeatable learning structures) versus arcs (one-shot content such as story).

**[S15]** Ernest Adams, "The Designer's Notebook: Machinations, A New Way to Design Game Mechanics", Game Developer. Via search.
URL: https://www.gamedeveloper.com/design/the-designer-s-notebook-machinations-a-new-way-to-design-game-mechanics
Supports: gameplay is determined by the flow of tangible and abstract resources; diagrams foreground feedback structures that "largely determine the dynamic behavior of games"; the tool lets designers visualise and simulate mechanics without code or a spreadsheet and collect statistics.

**[S16]** Joris Dormans, "Simulating Mechanics to Study Emergence in Games", AAAI. Via search.
URL: https://cdn.aaai.org/ojs/12477/12477-52-16005-1-2-20201228.pdf
Supports: the academic basis for simulating mechanics diagrams.

**[S17]** Ernest Adams and Joris Dormans, Game Mechanics: Advanced Game Design, New Riders, 2012. Via search.
URLs: https://www.goodreads.com/book/show/13705461-game-mechanics ; https://research.hva.nl/en/publications/game-mechanics-advanced-game-design/
Supports: mechanics are "the rules, processes, and data at the heart of a game that define how play progresses, what happens when, and what conditions determine victory or defeat"; the book has a design-pattern library of economy structures and feedback loops. Pattern names are not confirmed (see S50).

## Genre craft (card games, rogue-lites)

**[S18]** Richard Garfield on luck versus skill, Board Game Design Lab podcast, May 2018; plus interviews. Via search.
Verify at: https://podcastaddict.com/episode/104867971 ; https://gamecenter.nyu.edu/game-designers-in-detail-richard-garfield/ ; https://boardgamegeek.com/thread/843509/interview-i-conducted-with-richard-garfield-april ; related essay https://www.gamedeveloper.com/design/luck-vs-skill-the-false-dichotomy
Supports: luck defined as "uncertainty in outcome"; designers tend to design luck out because they like games that highlight their own skill; for a broad audience "luck will have a place"; luck "will always be better if it feels like the player is in control".

**[S19]** Mark Rosewater, "Twenty Years, Twenty Lessons", GDC, 17 March 2016. Via search.
Verify at: https://gdcvault.com/play/1023186/Twenty-Years-Twenty ; https://www.gamedeveloper.com/design/video-20-lessons-learned-from-20-years-of-making-magic-the-gathering ; summary https://elitegamedevelopers.substack.com/p/magic-the-gathering-twenty-years-twenty-lessons-learned ; view count https://x.com/maro254/status/1755337926920278395
Supports: five lessons confirmed in search content: "Fighting against human nature is a losing battle"; "Aesthetics matter"; "Leave room for the player to explore"; "You don't have to change much to change everything"; "Restrictions breed creativity". Video passed 1,000,000 views by February 2024.

**[S20]** Rosewater, "Twenty Years, Twenty Lessons" Making Magic columns, Part 1 (30 May 2016) and Part 2 (6 June 2016). Via search (existence only).
Verify at: https://magic.wizards.com/en/news/making-magic/twenty-years-twenty-lessons-part-1-2016-05-30 ; https://magic.wizards.com/en/news/making-magic/twenty-years-twenty-lessons-part-2-2016-06-06
Supports: the full text of all twenty lessons. The fifteen lessons not in S19 are Unverified until checked here.

**[S21]** Anthony Giovannetti (Mega Crit), "'Slay the Spire': Metrics Driven Design and Balance", GDC 2019, Wednesday 20 March 2019, 10:30–11:00. Via search.
Verify at: https://www.gdcvault.com/play/1025731/-Slay-the-Spire-Metrics ; schedule https://schedule2019.gdconf.com/session/slay-the-spire-metrics-driven-design-and-balance-/865113
Supports: "every card should have its place"; avoid overpowered effects to keep strategies diverse; an internal Slack channel and a metrics server; "metrics can be misleading if not carefully interpreted"; weekly updates, Discord feedback, Ascension levels and streamer observation shaped balance; over 1M copies sold in the first year of Early Access.

**[S22]** Giovannetti, GDC 2019 slides (PDF). Via search (existence only).
Verify at: https://media.gdcvault.com/gdc2019/presentations/Giovannetti_Anthony_SlayTheSpire.pdf
Supports: the primary place to confirm which metrics were collected and how they were segmented (see S52).

**[S23]** Game Developer, "How Slay the Spire's devs use data to balance their roguelike deck-builder", and GDC 2019 preview. Via search.
URLs: https://www.gamedeveloper.com/design/how-i-slay-the-spire-i-s-devs-use-data-to-balance-their-roguelike-deck-builder ; https://www.gamedeveloper.com/design/learn-i-slay-the-spire-i-s-metrics-driven-approach-to-game-balancing-at-gdc-2019
Supports: the same process points as S21 (weekly Early Access updates, metrics server, community channels).

**[S24]** TouchArcade, Balatro interview with LocalThunk, 18 March 2024. Via search.
URL: https://toucharcade.com/2024/03/18/balatro-interview-mobile-port-localthunk-dlc-plans-updates-new-jokers-demo-feedback/
Supports: "a very long beta/demo process for like seven months, releasing a card or Joker and then seeing if it was way too overpowered, nobody takes it, or it's too niche, and more often, if the effect just isn't good, he just gets rid of it."

**[S25]** Game Informer, "Balatro Was Almost Called Joker Poker...", 21 March 2024. Via search.
URL: https://gameinformer.com/interview/2024/03/21/balatro-was-almost-called-joker-poker-and-other-details-from-its-creator
Supports: working title "Joker Poker"; inspiration from the card game Big 2 and videos of Luck Be a Landlord, aiming at "facing off against the score requirement".

**[S26]** Rogueliker Balatro interview; DayOne interview, 9 March 2024; Rolling Stone interview. Via search.
URLs: https://rogueliker.com/balatro-interview/ ; https://playday.one/2024/03/09/there-is-a-lot-more-design-to-explore-within-balatro/ ; https://www.rollingstone.com/culture/rs-gaming/balatro-localthunk-interview-1235214060/
Supports: Chips × Mult scoring, which LocalThunk "really didn't know where this idea came from but it seemed very natural"; jokers as the main way to alter scoring (chips, mult, mult multipliers, money, card creation, hand/discard counts).

**[S27]** LocalThunk, "The Balatro Timeline" (blog), and PC Gamer's report on it. Via search.
Verify at: https://localthunk.com/blog/balatro-timeline-3aarh ; https://www.pcgamer.com/games/card-games/the-official-balatro-timeline-documents-the-history-of-2024s-biggest-game-as-its-developer-went-from-obsessed-with-making-it-to-shocked-at-the-reception/
Supports: first concept December 2021; about three years of development; released February 2024, published by Playstack. The Timeline is the primary to check for unlock and Stake rationale.

**[S28]** GDC, "Balatro plays winning hand at GDCA 2025, receiving Game of the Year". Via search.
URL: https://gdconf.com/article/-balatro-plays-winning-hand-at-gdca-2025-receiving-game-of-the-year/
Supports: GDCA 2025 (March 2025) Game of the Year, Best Debut, Best Design and Innovation Award. Search found no GDC design talk by LocalThunk.

**[S29]** Matthew Davis (Subset Games), "'Into the Breach' Design Postmortem", GDC 2019. Via search.
Verify at: https://www.gdcvault.com/play/1025772/-Into-the-Breach-Design ; recap https://80.lv/articles/gdc-2019-an-inside-look-at-into-the-breach ; https://www.gamedeveloper.com/design/video-how-subset-games-designed-i-into-the-breach-i-
Supports: four years of development after FTL; the talk covered years of cut content and iteration, how to decide what to cut, borrowing design elements while staying original, choosing the right difficulty, and how much RNG to use.

**[S30]** Greg Kasavin and Darren Korb, "Breathing Life into Greek Myth: The Dialogue of 'Hades'", GDC 2021; GDC Podcast ep. 16. Via search.
URLs: https://gdcvault.com/play/1027149/Breathing-Life-into-Greek-Myth ; https://gdconf.com/article/dive-into-the-dialogue-of-hades-at-gdc-2021/ ; https://gdconf.com/article/roguelikes-and-narrative-design-with-hades-creative-director-greg-kasavin-gdc-podcast-ep-16/
Supports: over 22,000 lines of dialogue; Early Access "turned out to be beneficial" for the narrative even though EA does not usually suit story games.

**[S31]** Game Developer, "Supergiant's fourth outing Hades introduces a more mature, organized dev process". Via search.
URL: https://www.gamedeveloper.com/design/supergiant-s-fourth-outing-i-hades-i-introduces-a-more-mature-organized-dev-process
Supports: Hades was built in Early Access with a more organised process than earlier Supergiant titles. Search found no Supergiant mechanics talk on Hades.

**[S32]** Wikipedia, "Roguelike deck-building game"; Wikipedia, "Netrunner". Via search.
URLs: https://en.wikipedia.org/wiki/Roguelike_deck-building_game ; https://en.wikipedia.org/wiki/Netrunner ; https://20thcenturygames.substack.com/p/netrunner
Supports: the genre is recognised, with a lineage through Dream Quest, Slay the Spire and Balatro; Netrunner (1996) was Garfield's second attempt to fix Magic's problems, and in it experienced players could have a tense game with a random starter deck.

## Difficulty, telemetry, balance research

**[S33]** Game Developer, "Balancing Inverse Difficulty Curves in Game Design". Via search.
URL: https://www.gamedeveloper.com/design/balancing-inverse-difficulty-curves-in-game-design
Supports: rogue-lites commonly use exponential difficulty curves; some use an inverse curve that starts hard and eases as meta-power accrues.

**[S34]** Echoes of Myth devblog, "Roguelite Meta-Progression and Difficulty Curves", February 2025; Medium, "Designing Fair RNG in Roguelikes"; Design the Game, "Mastering the Difficulty Curve". Via search. Secondary, blog quality.
URLs: https://echoesofmyth-devblog.blogspot.com/2025/02/roguelite-meta-progression-and.html ; https://medium.com/@JeongHyeonUk/designing-fair-rng-in-roguelikes-balancing-luck-and-skill-7b967230e961 ; https://www.designthegame.com/learning/tutorial/balance-mastering-difficulty-curve-game-design
Supports: act bosses test both skill and meta-power and "should become completable within a few attempts"; include pure skill-check rooms; alternate high intensity with respite; few games reward skill growth as much as lucky finds.

**[S35]** IntechOpen, "Dynamic Difficulty Adjustment in Games: Concepts, Techniques, and Applications". Via search.
URL: https://www.intechopen.com/chapters/1228576
Supports: covert or monetisation-driven DDA can manipulate emotion, add spending pressure and distort perceived fairness; recommendations to disclose adaptive systems, avoid frustration-based monetisation, and let players toggle or limit DDA.

**[S36]** Medium / Design Bootcamp, "Dynamic Difficulty Adjustment and Behavioral Control in Games"; arXiv 2007.07220 (2020); arXiv 2510.04615 (2025). Via search.
URLs: https://medium.com/design-bootcamp/product-design-and-psychology-the-use-of-dynamic-difficulty-adjustment-in-video-game-design-7a1e2d919b96 ; https://arxiv.org/pdf/2007.07220 ; https://arxiv.org/pdf/2510.04615
Supports: adaptation without transparency or consent "risks becoming manipulative"; invisible intensity shifts can add stress; concern for perceived competence; adaptive systems should consider intent, not only performance.

**[S37]** Robin Hunicke, "The case for dynamic difficulty adjustment in games", 2005. Via search (existence only).
URL: https://www.researchgate.net/publication/220982524_The_case_for_dynamic_difficulty_adjustment_in_games
Supports: the original argument for DDA, to read alongside S35–S36.

**[S38]** Salivity, "How Game Developers Use Analytics for Weapon Balancing" and "How Analytics and Telemetry Guide Game Updates"; Datawisp, "Optimizing Gameplay Using Data". Via search. Secondary, low authority.
URLs: https://salivity.github.io/game-development/article/how-game-developers-use-analytics-for-weapon-balancing ; https://salivity.github.io/game-development/article/how-analytics-and-telemetry-guide-game-updates ; https://www.datawisp.io/blog/optimizing-gameplay-using-data
Supports: pick rate as selection frequency relative to alternatives (very high suggests perceived best, low suggests weak or unsatisfying); win rate deviating significantly from a 50% baseline suggests adjustment in symmetric competitive contexts.

**[S39]** 17Lands-style card metrics, as described by DeckAI and deck-builder guides. Via search. Secondary.
URLs: https://deckai.app/en-US/guide ; https://crdeckbuilders.com/en/strategy.html ; https://statsroyale.com/deckbuilder
Supports: 17Lands tracks draft data across thousands of drafts and millions of picks; "Win Rate when Played" counts only games where the card was played, as a measure of its impact once played.

**[S40]** "Beyond Win Rates: A Clustering-Based Approach to Character Balance Analysis in Team-Based Games", arXiv 2502.01250, 2025. Via search.
URL: https://arxiv.org/pdf/2502.01250
Supports: balance analysis beyond raw win rate.

**[S41]** "Evolving the Hearthstone Meta", arXiv 1907.01623, 2019. Via search.
URL: https://arxiv.org/pdf/1907.01623
Supports: evolutionary search over decks to predict a metagame before players find it.

## Specs, acceptance criteria and QA

**[S42]** Drizz, "Acceptance Criteria: How to Write Them So QA can Test"; FullStack Labs, "Acceptance Criteria and QA". Via search. Secondary.
URLs: https://www.drizz.dev/post/acceptance-criteria ; https://www.fullstack.com/labs/resources/blog/acceptance-criteria-and-how-to-qa ; background https://en.wikipedia.org/wiki/Acceptance_testing
Supports: each criterion "should be binary, specific, and map one-to-one to a test case QA can write and automate"; a well-written criterion is both an implementation instruction and a test oracle.

**[S43]** Generalist Programmer, game testing and game QA guides (2026 editions); Unity, "Testing and QA tips"; Game Developer, "A New Approach to Games Testing". Via search. Secondary.
URLs: https://generalistprogrammer.com/tutorials/game-testing-complete-qa-guide-2025 ; https://generalistprogrammer.com/tutorials/game-qa-testing-complete-quality-assurance-guide-2025 ; https://unity.com/how-to/testing-and-quality-assurance-tips-unity-projects ; https://www.gamedeveloper.com/design/a-new-approach-to-games-testing
Supports: test cases carry preconditions, steps, expected results, acceptance criteria, priority and platform; game QA is "player experience plus spec compliance"; "'fun' is not a unit-testable metric".

**[S44]** Indie Game Academy GDD template. Via search. Secondary.
URL: https://indiegameacademy.com/free-game-design-document-template-how-to-guide/
Supports: living-doc guidance consistent with S3.

## Unverified and synthesis entries

**[S45]** Design pillars practice. Unverified.
Commonly described as three to five short statements of the intended experience, used as tie-breakers in reviews and cuts; often cited from studio postmortems. No page was reached. Verify by searching GDC Vault for "design pillars" postmortems before quoting any studio's pillars.

**[S46]** Written change proposals and design reviews in studios. Unverified.
Commonly described as a written proposal (problem, goals against pillars, proposed rules, cost, risks, metrics, rollback) reviewed by a lead before engineering starts; some live-service studios publish "design intent" notes per patch. No page was reached. This skill defers to the project's own template when one exists.

**[S47]** Fullerton's element lists and playtest stages. Unverified; verify in S9.
Commonly summarised as formal elements (players, objectives, procedures, rules, resources, conflict, boundaries, outcome), dramatic elements (challenge, play, premise, character, story), and playtesting that widens from self-testing to confidants to strangers to the target audience.

**[S48]** Schell's individual lens names (for example Meaningful Choices, Triangularity, Skill vs. Chance, Economy, Interest Curve). Unverified; verify in S8.

**[S49]** Sid Meier's decision categories and tuning rules of thumb. Unverified; verify in the S12 video.
Commonly attributed: interesting decisions come from risk versus reward, short versus long term, situational context, and personal play style; "double it or halve it" when tuning; players credit wins to skill and blame losses on luck.

**[S50]** Adams & Dormans pattern and diagram names. Unverified; verify in S17 or S15.
Commonly listed patterns: Static Engine, Dynamic Engine, Converter Engine, Engine Building, Static Friction, Dynamic Friction, Stopping Mechanism, Attrition, Escalating Challenge, Escalating Complexity, Arms Race, Playing Style Reinforcement, Multiple Feedback, Trade, Worker Placement, Slow Cycle. Diagram elements: pools, gates, sources, drains, converters, traders, registers, resource and state connections.

**[S51]** Garfield, "Lessons from Magic" and the orthogame/metagame distinction. Unverified.
Commonly attributed to his essay in The Game Design Reader (Salen and Zimmerman, eds., 2006): the orthogame is the formal game; the metagame is what players bring to, take from, and do between and around games. No page was reached.

**[S52]** Slay the Spire telemetry specifics. Unverified; verify in S22.
Commonly attributed to the GDC 2019 talk: per-run card pick rates at reward screens, win correlation, floor reached, deaths by enemy, relic picks; data cut by Ascension and player skill; Ascension as a ladder of 20 stacking modifiers added during Early Access; community stats sites fed on run history.

**[S53]** Balatro run structure. Unverified; verify by play or in S27.
Commonly described as 8 antes of three blinds (Small, Big, Boss) with boss blinds imposing a rule change; a shop between blinds; five joker slots; eight Stakes adding difficulty modifiers; unlocks that widen options rather than add power.

**[S54]** Into the Breach's information design. Unverified; verify in the S29 recording.
Commonly drawn from the postmortem: enemy intents shown and damage deterministic so that losses read as player error; short missions keep failure cheap.

**[S55]** Hades mechanics. Unverified.
Commonly described: boons from gods form build identity, with duo boons rewarding pairings; the Mirror of Night as permanent meta-progression; the Pact of Punishment ("Heat") as an opt-in, player-composed difficulty ladder unlocked after a first clear; God Mode as an assist option whose damage resistance grows with deaths; failed runs still advance story. Specific God Mode numbers are left out because no page confirmed them.

**[S56]** Telemetry set and simulate-versus-playtest heuristic. Unverified.
Commonly taught (for example in Ian Schreiber's Game Balance Concepts course, not reached): simulate questions about numbers over many trials; playtest questions about comprehension, tension, agency and fun; pick rate needs "times offered" as its denominator; A/B testing of rules is routine in live-service and mobile and rare in premium single-player.

**[S57]** The eleven-part mechanics spec, the mechanic map, the prototype ladder and the default change-proposal shape. Synthesis.
Built for this skill from S1–S4, S7, S13, S15, S17, S42, S43 and common studio practice (S45, S46). No single source prescribes them.

## Priority verification list for a local session
Open these first; they carry the claims this skill leans on hardest.
1. https://users.cs.northwestern.edu/~hunicke/MDA.pdf (S7 definitions, eight aesthetics)
2. https://www.gamedeveloper.com/design/gdc-2012-sid-meier-on-how-to-see-games-as-sets-of-interesting-decisions and https://www.youtube.com/watch?v=WggIdtrqgKg (S12, S49)
3. https://www.gamedeveloper.com/design/the-chemistry-of-game-design (S13 skill atom)
4. https://www.gamedeveloper.com/design/the-designer-s-notebook-machinations-a-new-way-to-design-game-mechanics (S15, S50)
5. https://media.gdcvault.com/gdc2019/presentations/Giovannetti_Anthony_SlayTheSpire.pdf and https://www.gdcvault.com/play/1025731/-Slay-the-Spire-Metrics (S21, S22, S52)
6. https://magic.wizards.com/en/news/making-magic/twenty-years-twenty-lessons-part-1-2016-05-30 and https://magic.wizards.com/en/news/making-magic/twenty-years-twenty-lessons-part-2-2016-06-06 (S20, all twenty lessons)
7. https://localthunk.com/blog/balatro-timeline-3aarh and https://toucharcade.com/2024/03/18/balatro-interview-mobile-port-localthunk-dlc-plans-updates-new-jokers-demo-feedback/ (S24, S27, S53)
8. https://gdcvault.com/play/1012356/One-Page and https://archive.org/details/one-page-designs-gdc-2010 (S1 layout rules)
9. https://podcastaddict.com/episode/104867971 (S18 Garfield quotes)
10. https://www.gdcvault.com/play/1025772/-Into-the-Breach-Design (S29, S54)
11. https://www.routledge.com/Game-Design-Workshop-A-Playcentric-Approach-to-Creating-Innovative-Games/Fullerton/p/book/9781032607009 (S9 edition conflict)
12. https://www.intechopen.com/chapters/1228576 (S35 DDA recommendations)
When a check succeeds, change that entry's label to Fetched with the date; when it fails or contradicts, fix the skill text that cites it.
