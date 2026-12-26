"""The fun sheet: the one set of eight questions AOS plans games with and reviews them by.

The review (a playtest) gives each question a level from 0 to 4 with its evidence. That says whether a build is
ready for people; only a person's rating says it is fun (goalrun.py). This module is the only source of the
questions: the playtest brief gets sheet_text() in place of {fun_sheet}, and the skills read the same text from
aos-skills/skills/game-playtester/references/fun-sheet.md, which `python -m aos.funsheet` writes.
"""
import os
import re

UNSEEN, NOT_AIMED = "not seen", "not aimed for"
UNSEEN_OK = 2                           # aimed questions, none of the core ones, that may be "not seen" in a ready build
REAL_GAIN = 2                           # reviewers differ by a level: a smaller fall in the shortfall is noise
FLAT_LIMIT = 2                          # playtests in a row without a real gain before the owner is asked to play

# key, question, level 0, level 2, level 4, the evidence that counts
QUESTIONS = (
    ("goal", "Does the player always want something they can nearly reach?",
     "nothing to want is shown", "a next thing is shown, but is far off for long stretches",
     "a near goal and a further one are always in view",
     "what the screen names as next"),
    ("hands", "Is there usually something worth doing?",
     "mostly waiting", "busy in bursts, with regular waits and nothing worth doing in them",
     "nearly always something worth doing; rest is the player's choice",
     "idle time for each kind of player, less what the script causes"),
    ("choice", "Does the best move change with the situation?",
     "one move is always best", "options compete at times, usually with the same answer",
     "the best move changes, and a poor pick costs something",
     "what was picked and why"),
    ("novelty", "Does something new arrive before the last thing goes stale?",
     "nothing new after the start", "new things come, but after the last has gone stale",
     "each new thing comes while the last is fresh, and asks for something new",
     "when each new action, item or event first came"),
    ("payoff", "Does each success look, sound and feel good, bigger wins bigger?",
     "a success changes only a number", "small wins are felt, but big ones feel the same",
     "every success is seen and heard at once, and bigger wins are clearly bigger",
     "burst sheets, sounds played"),
    ("mastery", "Can a player get better at it?",
     "skill changes nothing", "practice saves a little time",
     "a practised player does visibly better and can tell why",
     "what a mistake teaches"),
    ("growth", "Do rewards change how you play, not only the numbers?",
     "rewards only raise numbers", "some rewards change what you do", "most rewards change what you do or plan",
     "what the player does before and after each reward"),
    ("surprise", "Is there something to laugh at or tell a friend about?",
     "nothing to retell", "one or two moments, soon repeated", "different moments keep turning up",
     "the moments, each with its time or picture"),
)
KEYS = tuple(q[0] for q in QUESTIONS)
# Measures that suggest a level: key, question, what is measured, whether less is better. The values that reach levels 1, 2,
# 3 and 4, and whose numbers count, are in the profiles (funprofile.py). A question with two takes the lower.
MEASURES = (
    ("goal_gap", "goal", "longest stretch without reaching a goal, minutes", True),
    ("idle_share", "hands", "time with nothing useful to do, %", True),
    ("idle_longest", "hands", "longest idle stretch, seconds", True),
    ("plan_changes", "choice", "situations where the best plan differs from the usual one, %", False),
    ("lazy_loss", "choice", "how much less the best one-item or lazy player earns than the sensible one, %", False),
    ("new_gap", "novelty", "longest gap between new actions, items or events, minutes", True),
    ("answered", "payoff", "successes both seen and heard within 0.1 s, %", False),
    ("bigger", "payoff", "bigger wins with a clearly bigger response, %", False),
    ("skill_gain", "mastery", "how much more the sensible player earns than the slow one, %", False),
    ("unlocks_new", "growth", "unlocks that change what the player does, %", False),
    ("odd_moments", "surprise", "different unusual moments for each 30 minutes played; in a longer session, all the different ones divided by its half hours (a weak measure)", False),
)
USUAL = "the sensible player's, from the middle one of its seeds"
MEASURE_LINE = "MEASURES: " + ", ".join(f"{m[0]} <value>" for m in MEASURES)
CAPS = {0: 3.0, 1: 5.0, 2: 7.0}          # the estimate's ceiling by the lowest level of a core question
NOT_A_RATING = "an estimate, not a rating by people"
ENOUGH_RATINGS = 5                      # ratings beside an estimate before a correction is proposed
WORTH_CORRECTING = 0.5                  # a smaller average error is left alone
SHEET_LINE = "FUN SHEET: " + ", ".join(f"{k} <n>" for k in KEYS)
_LINE = re.compile(r"^\W*FUN SHEET\W*:\s*(.+?)\s*$", re.M | re.I)
_LEVEL = re.compile(r"^[\s:=]*(?:([0-4])(?:\s*/\s*4)?|(not[ -]seen)|(not[ -]aimed(?:[ -]for)?))\s*$", re.I)
_MEASURES = re.compile(r"^\W*MEASURES\W*:\s*(.+?)\s*$", re.M | re.I)
_FEEL = re.compile(r"^\W*FEEL\s*#(\d+)\W*:\W*(keep|change|undo)\b\W*(.*?)\s*$", re.M | re.I)
_FEEL_MARK = re.compile(r"^\W*FEEL\W*:\s*(.+?)\s*$", re.M)


def _crit(crit):
    """The criteria (funprofile.resolve), or the general ones."""
    from .funprofile import resolve                     # it reads this module's questions
    return crit or resolve("Genre: general")


def sheet_text(crit=None):
    """The sheet as every session reads it, with the values this game is judged by."""
    crit = _crit(crit)
    from .funprofile import judged_as
    own = {k.split(".")[0] for k, v in crit["from"].items() if v.startswith("the design brief") and k.endswith(".values")}
    out = ["Give each question a level: 0, 2 and 4 are described; 1 and 3 lie between."]
    for k, ask, zero, two, four, ev in QUESTIONS:
        if not crit["questions"][k]["aimed"]:
            out.append(f"- {k}: not aimed for in this game. Write \"not aimed for\".")
            continue
        ways = "; ".join(f"{key} ({what}{', ' + m['whose'] if m['whose'] else ''}): "
                         + ", ".join(f"{v:g}" for v in m["values"]) + (" (this game's own)" if key in own else "")
                         for key, q, what, _ in MEASURES if q == k and (m := crit["measures"][key])["used"])
        out.append(f"- {k}: {ask} 0: {zero}. 2: {two}. 4: {four}. Evidence: {ev}." + (f" Measure {ways}." if ways else ""))
    out.append(f"A measure's number is {USUAL}, unless the measure says otherwise. With one seed, give that one and say so; "
               "with an even count, the worse of the two middle ones. Never the best or worst seed.")
    out.append("After each measure stand the values that reach levels 1, 2, 3 and 4: starting judgements, not facts. "
               "Start from the level a measure gives (the lower of two) and move it by at most 1, with the reason. "
               "Without a measure, judge the level and say so.")
    out.append('Write "not seen" when the evidence cannot show it; never guess a level. Doing the same thing again is not '
               "a fault by itself: judge it by goal, hands and payoff.")
    p = crit["playtest"]
    out.append(f"Judged as: {judged_as(crit)}. Sessions of about {p['minutes']} minutes; where play is scripted, as these "
               f"players: {', '.join(p['players'])}, {p['seeds']} seeds each."
               + (f" Genre guide: the game-playtester skill's references/{crit['guide']}." if crit["guide"] else ""))
    return "\n".join(out)


def document():
    """The skills' copy of the sheet (fun-sheet.md)."""
    return ("# The fun sheet\n\n<!-- Written by `python -m aos.funsheet` from aos/funsheet.py. Change it there. -->\n\n"
            "What: the eight questions a stretch of play is planned with and reviewed by.\n"
            "When: before designing new play (say how the design reaches level 3 on each question, and which two are "
            "weakest), and when reviewing a build.\n"
            "The review says when a build is ready for people. Only people say it is fun.\n\n" + sheet_text() + "\n")


def parse(report):
    """{question: 0 to 4, "not seen" or "not aimed for"} from the report's last FUN SHEET line. None when there is
    no such line, or it leaves out, repeats or garbles a question: a sheet is read whole or not at all."""
    lines = _LINE.findall(report or "")
    if not lines:
        return None
    text = re.sub(r"[*`_]", "", lines[-1]).strip().rstrip(".")
    out = {}
    for part in re.split(r"[,;|]", text):
        m = re.match(r"\s*(?:busy\s+)?([a-z]+)\b(.*)$", part, re.I)
        key = m.group(1).lower() if m else ""
        level = _LEVEL.match(m.group(2)) if m else None
        if key not in KEYS or key in out or not level:
            return None
        out[key] = int(level.group(1)) if level.group(1) else UNSEEN if level.group(2) else NOT_AIMED
    return out if len(out) == len(KEYS) else None


def measures(report):
    """{measure: value} from the report's last MEASURES line; a part that is no known measure with a number is left
    out, which leaves its question to the reviewer's judgement."""
    lines, out = _MEASURES.findall(report or ""), {}
    for part in re.split(r"[;|]|,(?!\d)", re.sub(r"[*`]", "", lines[-1])) if lines else ():
        m = re.match(r"\s*([a-z_]+)\W*?\s*(-?\d+(?:\.\d+)?)\s*(?:%|s|sec|seconds|min|minutes)?\s*\.?\s*$", part, re.I)
        if m and m.group(1).lower() in {x[0] for x in MEASURES}:
            out[m.group(1).lower()] = float(m.group(2))
    return out


def suggested(values, crit=None):
    """{question: the level its measures give, the lower of two}, for the questions that were measured."""
    crit, out = _crit(crit), {}
    for key, q, _, less in MEASURES:
        m = crit["measures"][key]
        if key in values and m["used"]:
            level = 0
            for limit in m["values"]:
                if not (values[key] <= limit if less else values[key] >= limit):
                    break
                level += 1
            out[q] = min(level, out.get(q, 4))
    return out


def hold(sheet, values, crit=None):
    """(sheet, questions held): a level more than 1 above what was measured comes down to 1 above it. One further
    below stays: the measures never make a build look better than its reviewer says."""
    top = suggested(values, crit)
    held = [k for k in top if isinstance(sheet[k], int) and sheet[k] > top[k] + 1]
    return {**sheet, **{k: top[k] + 1 for k in held}}, held


def _points(levels, qs):
    """0 to 10 for {question: level}: halfway between the weighted mean and the mean of the two lowest levels, so that
    one bad answer shows, then no higher than the lowest core question allows (CAPS)."""
    mean = sum(qs[k]["weight"] * v for k, v in levels.items()) / sum(qs[k]["weight"] for k in levels)
    low = sorted(levels.values())[:2]
    core = [v for k, v in levels.items() if qs[k]["core"]]
    return min((mean + sum(low) / len(low)) / 2 * 2.5, CAPS.get(min(core), 10.0) if core else 10.0)


def estimate(sheet, crit=None, values=None):
    """The estimated fun score of a playtest: {"est", "low", "high", "measured", "judged", "weakest"}, or None when no
    question was seen. A question nobody saw is left out of est; low and high count it as 0 and as 4. It decides
    nothing: shortfall says whether a build is ready, and only people say it is fun."""
    crit = _crit(crit)
    qs = crit["questions"]
    aimed = {k: v for k, v in sheet.items() if qs[k]["aimed"]}
    seen = {k: v for k, v in aimed.items() if isinstance(v, int)}
    if not seen:
        return None
    ends = [_points({k: v if isinstance(v, int) else fill for k, v in aimed.items()}, qs) for fill in (0, 4)]
    est = _points(seen, qs)
    known = set(suggested(values or {}, crit))
    return {"est": round(est, 1), "low": round(min(est, *ends), 1), "high": round(max(est, *ends), 1),
            "measured": len(known & set(seen)), "judged": len(set(seen) - known),
            "weakest": sorted(seen, key=lambda k: (seen[k], -qs[k]["weight"]))[:2]}


def estimate_text(e, add=0.0):
    """One line for the owner. add: the correction they accepted."""
    at = lambda v: f"{min(10.0, max(0.0, v + add)):.1f}"
    return (f"Estimated fun {at(e['est'])}" + (f", {at(e['low'])} to {at(e['high'])} depending on what the review could not see" if e["high"] > e["low"] else "")
            + f" ({NOT_A_RATING}" + (f"; corrected by {add:+.1f} from your ratings" if add else "") + "). Weakest: "
            + " and ".join(e["weakest"]) + f". Levels: {e['measured']} measured, {e['judged']} only judged.")


def past_error(pairs):
    """{"n", "off": the mean size of the error, "add": the mean of rating less estimate} over [{"score", "est"}]."""
    if not pairs:
        return None
    gaps = [p["score"] - p["est"] for p in pairs]
    return {"n": len(gaps), "off": round(sum(map(abs, gaps)) / len(gaps), 1), "add": round(sum(gaps) / len(gaps), 1)}


def _gaps(sheet, crit):
    """{question: levels missing below its floor}, for the questions the game aims for. A "not aimed for" that
    the criteria do not name counts as not seen."""
    out, unseen = {}, 0
    for k, q in _crit(crit)["questions"].items():
        if not q["aimed"]:
            continue
        if isinstance(sheet[k], int):
            out[k] = max(0, q["floor"] - sheet[k])
        elif q["core"]:
            out[k] = max(1, q["floor"])
        else:
            unseen += 1
            out[k] = max(1, q["floor"]) if unseen > UNSEEN_OK else 0
    return out


def shortfall(sheet, crit=None):
    """Levels missing before the build is ready for people, over all questions; 0 is ready. It only tells a real
    gain from none (progress): never show it as a score; estimate is what people see."""
    return sum(_gaps(sheet, crit).values())


def unseen(sheet, crit=None):
    return [k for k, q in _crit(crit)["questions"].items() if q["aimed"] and not isinstance(sheet[k], int)]


def weakest(sheet, crit=None):
    """The two questions to work on first: the furthest below their floor, then the lowest level. One that nobody
    saw is among them only when it holds the build back."""
    gaps = _gaps(sheet, crit)
    seen = [k for k in gaps if isinstance(sheet[k], int) or gaps[k]]
    return sorted(seen, key=lambda k: (-gaps[k], sheet[k] if isinstance(sheet[k], int) else -1))[:2]


def progress(state, short):
    """The run's record of real gains after one more playtest: {"best": shortfall, "flat": playtests in a row
    without one}. A gain is a build that is ready, or a shortfall REAL_GAIN or more below the best so far."""
    if not state or "best" not in state:
        return {"best": short, "flat": 0}
    if short == 0 or state["best"] - short >= REAL_GAIN:
        return {"best": min(short, state["best"]), "flat": 0}
    return {"best": state["best"], "flat": int(state.get("flat", 0)) + 1}


def stalled(state):
    return int((state or {}).get("flat", 0)) >= FLAT_LIMIT


def line(sheet):
    return ", ".join(f"{k} {sheet[k]}" for k in KEYS)


def feel_marks(pass_mark):
    """What an item's pass mark says it should feel like (its FEEL lines), joined."""
    return "; ".join(_FEEL_MARK.findall(pass_mark or ""))[:300]


def feel_answers(report):
    """[(item id, keep|change|undo, what was seen)] of a playtest report."""
    return [(int(i), v.lower(), " ".join(t.split())[:200]) for i, v, t in _FEEL.findall(report or "")]


DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aos-skills", "skills",
                   "game-playtester", "references", "fun-sheet.md")

if __name__ == "__main__":
    with open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(document())
    print(DOC)
