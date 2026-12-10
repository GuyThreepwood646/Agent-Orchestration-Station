# Compliance: ratings, store rules, purchase copy, trademark, localization readiness
What this is: the rules that in-game and store text must survive: age ratings on gambling themes, Apple and Google Play policy on objectionable content, purchases and gambling, trademark and parody basics, and localization readiness (string tables, placeholders, plurals, expansion).
When to read it: when the matrix reaches the Compliance or Localization columns, before writing any purchase, store or monetization copy, and whenever a name or joke borrows from a real brand, person, game or group.
Evidence quality: Apple text is Fetched [S25] (re-fetch before a submission: it was revised Feb 6 and June 8, 2026 [S27]); Google Play, IARC and PEGI are Via search (hosts blocked) [S22]–[S24][S28]–[S32]; ESRB descriptor names are Unverified [S50]; trademark is Via search and US-only [S33]–[S36]. This is a checklist for flagging, not legal advice: route real questions to counsel.

## Contents
1. Age ratings and gambling themes
2. Apple App Review Guidelines (fetched text)
3. Google Play policy (via search)
4. Purchase and monetization copy checklist
5. Gambling-adjacent vocabulary
6. Trademark, parody and real entities
7. What a legal read of the text should cover
8. Localization readiness (engine-named sections)

## 1. Age ratings and gambling themes
- **IARC** runs one developer questionnaire that yields ratings across many authorities and storefronts [S22]. It asks about gambling, including any simulation of betting or casino mechanics; simulated gambling usually raises the rating; answers that do not match the content get caught [S22]. The text you audit is part of "the content".
- **PEGI** separates *themes*: a game that "prominently references gambling" gets PEGI 12; *simulation* of casino-style games of chance gets PEGI 18; the criteria changed in 2020 [S23].
- **Precedent:** PEGI's Complaints Board moved *Balatro* (and *Luck Be A Landlord*) from PEGI 18 to PEGI 12 on appeal: the game explains poker hands but has "mitigating fantastical elements" [S24]. Card mechanics alone are not simulated gambling; framing can push a game either way.
- **ESRB** descriptors that commonly apply to comedic or card games include Simulated Gambling, Crude Humor, Comic Mischief, Mild Language, Mature Humor, and interactive elements In-Game Purchases / In-Game Purchases (Includes Random Items) [S50, Unverified: check the live guide].
- Audit consequence: flag every string whose framing (wagering words, casino imagery, "the house") could change a questionnaire answer, and list the questionnaire answers the text implies so the owner can check them against what was filed. The rating itself comes from the profile or the owner; ask if unknown.

## 2. Apple App Review Guidelines (fetched text [S25])
- **1.1** "Apps should not include content that is offensive, insensitive, upsetting, intended to disgust, in exceptionally poor taste, or just plain creepy."
- **1.1.1** "Defamatory, discriminatory, or mean-spirited content, including references or commentary about religion, race, sexual orientation, gender, national/ethnic origin, or other targeted groups, particularly if the app is likely to humiliate, intimidate, or harm a targeted individual or group. Professional political satirists and humorists are generally exempt from this requirement."
- **1.1.2** "'Enemies' within the context of a game cannot solely target a specific race, culture, real government, corporation, or any other real entity."
- **1.1.5** "Inflammatory religious commentary or inaccurate or misleading quotations of religious texts."
- **2.3.1(a)** "marketing your app in a misleading way, such as by promoting content or services that it does not actually offer ... or promoting a false price, whether within or outside of the App Store, is grounds for removal."
- **2.3.2** Interstitial ads "must clearly indicate that they are an ad, must not manipulate or trick users into tapping into them, and must provide easily accessible and visible close/skip buttons."
- **3.1.1** Unlocking features or content (subscriptions, in-game currencies, levels, premium content, full version) "you must use in-app purchase." "Any credits or in-game currencies purchased via in-app purchase may not expire, and you should make sure you have a restore mechanism for any restorable in-app purchases." Loot boxes "must disclose the odds of receiving each type of item to customers prior to purchase." Trials: before the trial starts the app "must clearly identify its duration, the content or services that will no longer be accessible when the trial ends, and any downstream charges."
- **3.1.3** Apps "cannot, within the app, encourage users to use a purchasing method other than in-app purchase, except for apps on the United States storefront and as set forth in 3.1.1(a) and 3.1.3(a)."
- **3.2.2(x)** "Apps must not force users to rate the app, review the app, download other apps, or other store-related actions in order to access functionality, content, or use of the app. Apps may otherwise incentivize users to take specific actions within apps (e.g. completing a level, watching an ad)."
- **4.5.4** "Push Notifications should not be used for promotions or direct marketing purposes unless customers have explicitly opted in."
- **5.3** Gaming, gambling and lotteries are "generally the most regulated offerings on the App Store" [S26, via search]. **5.3.1–5.3.2** sweepstakes and contests must be developer-sponsored, with official rules in the app that "make clear that Apple is not a sponsor". **5.3.3** "Apps may not use in-app purchase to purchase credit or currency for use in conjunction with real money gaming of any kind." **5.3.4** real-money gaming apps need licensing, geo-restriction and a free download; "Illegal gambling aids, including card counters, are not permitted on the App Store."
- No rule on countdown timers or scarcity language was found in the fetched text.

## 3. Google Play policy (via search; re-check the live pages)
- Real money: only licensed or authorized gambling apps may offer real-money gambling; they must be free, not use Play billing, and block minors and unauthorized locations. Other apps may not let users "wager, stake, or participate using real money to obtain a prize of real world monetary value". Social casinos "cannot offer anything of monetary value." No real-money gambling ads inside simulated-gambling apps [S28].
- Minors: an Oct 28, 2025 update requires real-money gambling, games and contests apps to block minors with Play Console features, full enforcement January 28, 2026 [S32].
- Families program apps cannot include real or simulated gambling [S30].
- Deceptive behavior: no "deceptive or manipulative purchase experiences"; subscription terms, pricing and cancellation disclosed before purchase; listed violations include auto-renewing subscriptions that do not say so, annual plans shown mainly as monthly cost, and SKU names that misdescribe the product; store metadata "must precisely reflect the app's functionality" [S29]. A secondary source reports a late-2025 sweep against pre-checked upgrades, hidden trial end dates and deep cancellation flows [S31, caution].

## 4. Purchase and monetization copy checklist
Run on every string on a real-money path: store, product names, prices, confirmations, restore, thank-you, errors, subscription and trial screens, rewarded-ad offers, notifications. Each item cites its basis.
- [ ] States what the purchase does and nothing it does not (2.3.1(a) [S25]; Play deceptive behavior [S29]). A "remove ads" item that leaves rewarded ads should say so.
- [ ] No expiry language on purchased currency (3.1.1 [S25]).
- [ ] A restore path exists and its copy is findable (3.1.1 [S25]).
- [ ] Trial copy states duration, what is lost, and later charges before the trial starts (3.1.1 [S25]); subscriptions state renewal and cancellation (Play [S29]).
- [ ] Randomized paid items disclose odds before purchase (3.1.1 [S25]).
- [ ] No gating content on rating or reviewing the app (3.2.2(x) [S25]).
- [ ] No steering to outside payment except where allowed (3.1.3 [S25]).
- [ ] Ads are labelled as ads with a visible close (2.3.2 [S25]).
- [ ] Promotional push copy only for opted-in players (4.5.4 [S25]).
- [ ] No pressure, guilt or pleading aimed at non-buyers, and no in-fiction need (hunger, eviction, a character in danger) tied to buying; Google's "manipulative purchase experiences" standard reaches this (inference from [S29]), and many bibles forbid it outright. Check the bible's money rules first.
- [ ] The line between play currency and real-money currency is clear on every screen where both appear.

## 5. Gambling-adjacent vocabulary
Inference from [S22]–[S24][S25 5.3.4][S28]: in a game with no real-money wagering, the risk is *framing*. Flag, in context, and judge whether the line reads as wagering or as ordinary game talk:
- Wagering: bet, wager, stake, ante, all-in, double or nothing, place your bets.
- Money-out: cash out, payout, winnings, jackpot, prize (when it implies real value).
- Casino: the house, house edge, casino, slots, spin to win, odds (outside a loot-box disclosure), comps, high roller.
- Aids: any tip that helps count cards or beat real gambling (5.3.4 bans "card counters" as apps [S25]).
Keep genre-neutral scoring words ("points", "score", "win") unflagged. A single wagering joke in a comedic register is usually a Minor with a replacement; a store, reward or currency named in casino terms is a Major because it feeds the rating questionnaire.

## 6. Trademark, parody and real entities
US law, via search; not legal advice.
- **Rogers test**: an expressive use of a mark is protected if it has some artistic relevance and is not explicitly misleading; courts have applied it to games [S33].
- **Jack Daniel's v. VIP (2023)**: Rogers does not apply when the mark is used "as a designation of source" for your own goods; the parody exclusion from dilution applies only when not used as a source identifier [S34]. On remand, commentary notes even a successful parody can be liable for dilution by tarnishment [S35].
- **Nominative fair use**: refer to another's product by name only as much as needed, with no implied endorsement [S36].
- Audit consequence: a fictional in-world brand that riffs on a real one is expressive use; the same riff in the game's title, icon, store listing, product/SKU name or marketing is source use and loses Rogers. Flag every proper noun and slogan for (a) real marks, (b) near-miss knockoffs of real marks, (c) real people, (d) real games and franchises, and say which of expressive or source use each is.
- Apple 1.1.2: enemies cannot *solely* target a real race, culture, government, corporation or other real entity [S25].

## 7. What a legal read of the text should cover
Hand the owner this list with your flagged strings under each, for their counsel: (1) purchase and subscription copy against Apple 3.1.x and Play deceptive-behavior; (2) any wager, prize or odds language against Apple 5.3, Play real-money rules and the IARC gambling questions; (3) every proper noun and slogan for third-party marks, source-identifier use, disparagement and tarnishment; (4) humor about protected groups or real entities (Apple 1.1.1, 1.1.2); (5) religious quotations (1.1.5); (6) consistency between the filed rating answers and the shipped text.

## 8. Localization readiness
Why it is in a narrative audit: "localization-friendly writing" is part of the job [S4], and the writing decisions (whole sentences, named placeholders, context notes, room to grow) are the writer's to make. "Hardcoded strings are localization's biggest enemy"; the common loc bugs are overflow, encoding, hardcoded strings, broken concatenation and RTL layout [S44].

### Engine-agnostic checks
- [ ] Player-facing text lives in a table or dialogue file with a stable key, not as literals in code (`string_inventory.py` finds the literals).
- [ ] No sentence built by concatenating fragments: word order differs by language; use whole sentences with named placeholders [S45].
- [ ] Plurals go through the plural mechanism, not `count == 1 ? a : b`: English has two forms, Polish four, Arabic six [S46].
- [ ] Each string has a context note for translators when a word is ambiguous (a verb or a noun, who speaks, to whom).
- [ ] Room to grow: at least 30–40% [S47]; expansion by language in delivery-and-barks.md §3.
- [ ] Pseudo-localize before translating so overflow shows up while the fix is still a layout change [S48].
- [ ] Jokes that depend on English wordplay carry a loc note explaining the joke, so translators can replace it rather than translate it.
- [ ] Rich-text tags and icons inside strings are documented, because translators will otherwise break or move them.

### Unity (Localization package)
String Table Collections share key names and Ids across per-locale String Tables; Smart Strings (a modified SmartFormat) handle plurals, gender, lists and conditionals, e.g. `{count:plural:an Apple|{} apples}`; character sets for font atlases can be generated from table contents [S42]. "Localize" on a Text component adds a Localize String component bound to a table entry [S43]. Finding shape: literal in a Presentation/UI script → move to a table entry; `+` concatenation → one Smart String with named variables.

### Godot
`tr("KEY")` translates a key; `tr_n(singular, plural, n)` handles plural forms; `tr(text, context)` disambiguates identical source strings; Button and Label auto-translate text that matches a key (per-node Auto Translate mode); prefer `String.format` with named placeholders over concatenation; the engine has built-in pseudolocalization [S49].

### Dialogue tools
Yarn Spinner: `#line:` IDs, auto-added, become the table key with Unity Localization [S40]. ink: `#` tags carry metadata; the docs have no localization section [S15], so check how the project maps lines to translations. articy:draft X: Excel round-trip for text and VO [S41].

### Unreal
The usual wrappers are `FText` with the `LOCTEXT` / `NSLOCTEXT` macros and `FText::Format` [S53, Unverified: host blocked; confirm in Epic's text-localization page before advising]. `string_inventory.py` treats those macros as "wrapped".
