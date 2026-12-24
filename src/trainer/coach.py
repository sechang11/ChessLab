"""From what somebody's games say to what they should do for the next hour.

The first version of this page ranked recurring patterns by total damage, and
on a real history that produced three confident pieces of bad advice at once.
Its top recommendation was "No tactic, just worse" -- the label a mistake gets
when no label fits. It called the clock the problem because rushed mistakes
cost more *each*, when only one in seventeen was rushed. And it named the
opening the player used in every game as the one doing the harm, because that
is where every game's mistakes were.

All three came from ranking whatever was biggest. So the rules here are:

* a leftover category is never advice;
* a cost is counted as points per hundred games, so that a common small thing
  and a rare large one can be compared, and each mistake is counted once;
* an opening is judged by the score it brought against the score the ratings
  predicted, and only when the shortfall is too large to be luck;
* your opponents' numbers are shown next to yours. They are playing at your
  level, so they are the only honest yardstick for what is normal.

Nothing in this module is about any particular player.
"""

from __future__ import annotations

import math
import statistics
import time
from collections import defaultdict

DAY = 86_400.0

# The diagnosis reads recent games. Somebody's play from five years ago is a
# fact about somebody else.
RECENT_GAMES = 300
MIN_GAMES = 20

WINNING = 85.0               # win% from which the point should come home
SLOW = ("rapid", "classical")

# An opening has to be this unlikely to be bad luck before it gets blamed.
MIN_OPENING = 30
OPENING_Z = -2.0

ENDGAMES = 11
MINUTES = (30, 60, 90)
DEFAULT_MINUTES = 60


def expected_score(rating: float, opponent: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((opponent - rating) / 400.0))


def _share(part: float, whole: float) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _per40(count: float, moves: float) -> float | None:
    return round(40.0 * count / moves, 2) if moves else None


# ---------------------------------------------------------------------------
# measuring
# ---------------------------------------------------------------------------

def measure(games: list[dict]) -> dict:
    """Rates over any set of games. Every one is a sum divided by a count, so
    the same function reads one week or ten years."""
    def total(key: str) -> float:
        return sum(g[key] or 0 for g in games)

    n = len(games)
    winning = [g for g in games if g["best_win"] >= WINNING]
    lost = [g for g in games if g["score"] == 0.0]
    behind = [g["opp_clock20"] - g["clock20"] for g in games
              if g["clock20"] is not None and g["opp_clock20"] is not None]
    blunders = total("blunders")
    return {
        "games": n,
        "score": _share(total("score"), n),
        "taken": None if not total("chances") else
                 round(100.0 - 100.0 * total("missed") / total("chances"), 1),
        "takenOpp": None if not total("opp_chances") else
                    round(100.0 - 100.0 * total("opp_missed") / total("opp_chances"), 1),
        "chances": int(total("chances")), "missed": int(total("missed")),
        "blunders": _per40(blunders, total("moves")),
        "blundersOpp": _per40(total("opp_blunders"), total("opp_moves")),
        "blunderCount": int(blunders), "moves": int(total("moves")),
        "calm": _share(total("calm_blunders"), blunders),
        "converted": _share(sum(g["score"] for g in winning), len(winning)),
        "winning": len(winning),
        "losses": len(lost),
        "lossesWithBlunder": _share(sum(1 for g in lost if g["blunders"]), len(lost)),
        "flagged": sum(1 for g in lost if g["ended"] == "time"),
        "flaggedPlayable": sum(1 for g in games if g["cost_clock"]),
        "clockBehind": round(statistics.median(behind)) if len(behind) >= 10 else None,
    }


def costs(games: list[dict]) -> dict:
    """Points per hundred games lost to each kind of mistake, counted once each.

    One percentage point of winning chances is a hundredth of a point, so the
    sum of win% given away divided by the number of games is already "points
    per hundred games" with nothing left to convert.
    """
    n = len(games) or 1

    def total(key: str) -> float:
        return sum(g[key] or 0.0 for g in games)

    missed, chances_missed = total("cost_missed"), total("missed")
    calm_part = missed * (total("missed_calm") / chances_missed) if chances_missed else 0.0
    return {
        "notice": round((total("cost_calm") + calm_part) / n, 1),
        "clock": round((total("cost_rushed") + (missed - calm_part) + total("cost_clock")) / n, 1),
        "small": round(total("cost_small") / n, 1),
    }


def system_name(white: bool, line: str, setup: str) -> str:
    """"…g6, …Bg7 and …d6 against 1.e4", which is how somebody would say it."""
    first, _, reply = line.partition(" ")
    moves = setup.split() if setup else ([first[2:]] if white else [reply])
    if not white:
        moves = ["…" + m for m in moves]
    said = " and ".join([", ".join(moves[:-1]), moves[-1]] if len(moves) > 1 else moves)
    # Never capitalised to start a sentence: a "B4" is not a "b4".
    return f"1.{said}" if white else f"{said} against {first}"


def openings(games: list[dict]) -> list[dict]:
    """How each system scores against what the ratings predicted."""
    rated = [g for g in games if g["rating"] and g["opp_rating"]]
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for g in rated:
        groups[(g["white"], g["line"], "")].append(g)
        if g["setup"]:
            groups[(g["white"], g["line"], g["setup"])].append(g)
    out = []
    for (white, line, setup), rows in groups.items():
        if len(rows) < MIN_OPENING:
            continue
        over = [g["score"] - expected_score(g["rating"], g["opp_rating"]) for g in rows]
        mean = statistics.fmean(over)
        error = statistics.stdev(over) / math.sqrt(len(over)) or 1e-9
        evals = [max(-800, min(800, g["eval10"])) for g in rows if g["eval10"] is not None]
        out.append({
            "white": white, "line": line, "setup": setup, "games": len(rows),
            "name": system_name(white, line, setup),
            "score": round(100 * statistics.fmean(g["score"] for g in rows), 1),
            "expected": round(100 * statistics.fmean(
                expected_score(g["rating"], g["opp_rating"]) for g in rows), 1),
            "over": round(100 * mean, 1), "z": round(mean / error, 2),
            "eval10": round(statistics.fmean(evals) / 100, 2) if evals else None,
            "cost": round(-100.0 * mean * len(rows) / len(rated), 1),
        })
    out.sort(key=lambda o: o["z"])
    return out


# ---------------------------------------------------------------------------
# advising
# ---------------------------------------------------------------------------

def _number(value: float) -> str:
    return f"{value:.0f}" if value >= 10 else f"{value:.1f}"


def _worth(cost: float) -> str:
    return (f"Costs up to {_number(cost)} points per 100 games. "
            f"Cutting it by a third could be worth {_number(cost / 3)}.")


def focus(now: dict, cost: dict, systems: list[dict]) -> list[dict]:
    """What to fix, most expensive first. Every claim carries its number."""
    out = []
    if now["chances"] >= 15 or now["blunderCount"] >= 15:
        out.append({
            "id": "notice", "cost": cost["notice"],
            "title": "Notice what their last move changed",
            "why": "These mistakes came with time on the clock, so they were not "
                   "scrambles. Either the other side blundered and it went "
                   "unpunished, or a natural-looking move walked into something.",
            "evidence": [e for e in (
                now["taken"] is not None and
                f"{now['missed']} of {now['chances']} chances missed; you take "
                f"{now['taken']:.0f}%, your opponents take {now['takenOpp'] or 0:.0f}%",
                now["calm"] is not None and
                f"{now['calm']:.0f}% of your big blunders came with time to think",
                now["lossesWithBlunder"] is not None and
                f"{now['lossesWithBlunder']:.0f}% of your losses had a big blunder in them",
            ) if e],
            "worth": _worth(cost["notice"]),
            "actions": [{"label": "Train critical moments", "href": "#/moments"},
                        {"label": "Drill your blunders", "href": "#/drills"}],
        })
    if cost["clock"] >= 3 and now["games"] >= MIN_GAMES:
        behind = now["clockBehind"]
        out.append({
            "id": "clock", "cost": cost["clock"],
            "title": "Keep enough time for the end",
            "why": "Mistakes made short of time, and games lost on the clock from "
                   "positions that were still playable. The time goes in ordinary "
                   "positions, so that is where to save it: the quiet ones in a set "
                   "of critical moments are practice at seeing that nothing is there "
                   "and moving on. An increment helps too.",
            "evidence": [e for e in (
                behind is not None and abs(behind) >= 3 and
                f"By move 20 you have {abs(behind)} seconds "
                f"{'less' if behind > 0 else 'more'} than your opponent, typically",
                now["flagged"] and
                f"{now['flagged']} of {now['losses']} losses were on time, "
                f"{now['flaggedPlayable']} from a playable position",
            ) if e],
            "worth": _worth(cost["clock"]),
            "actions": [{"label": "Practise deciding sooner", "href": "#/moments"},
                        {"label": "See your games", "href": "#/review"}],
        })
    bad = next((o for o in systems if o["z"] <= OPENING_Z and o["cost"] > 0), None)
    if bad is not None:
        # The narrower description, when the first four moves are the trouble.
        better = max((o for o in systems if o["white"] == bad["white"]
                      and o["line"] == bad["line"] and o["setup"]
                      and o["setup"] != bad["setup"] and o["over"] > 0),
                     key=lambda o: o["over"], default=None)
        evidence = [f"{bad['score']:.0f}% from {bad['games']} games, where the "
                    f"ratings predicted {bad['expected']:.0f}%"]
        if bad["eval10"] is not None:
            evidence.append(f"{bad['eval10']:+.1f} from your side after ten moves, on average")
        if better is not None:
            evidence.append(f"{better['name']} scored {better['score']:.0f}% where "
                            f"{better['expected']:.0f}% was predicted, in {better['games']} games")
        out.append({
            "id": "opening", "cost": bad["cost"],
            "title": f"Change one opening: {bad['name']}",
            "why": "This is the system doing worse than your results elsewhere say "
                   "it should, by more than luck explains."
                   + (" You already play something better against the same move."
                      if better else ""),
            "evidence": evidence,
            "worth": f"Costs about {_number(max(bad['cost'], 0.1))} points per 100 games.",
            "actions": [{"label": "Explore the line", "href": "#/openings"}],
        })
    out.sort(key=lambda f: -f["cost"])
    return out


# ---------------------------------------------------------------------------
# the path
# ---------------------------------------------------------------------------

def _toward(before: float | None, share: float = 1 / 3) -> float | None:
    """A third of the way from here to perfect."""
    return None if before is None else round(before + (100.0 - before) * share, 0)


def path(before: dict, since: dict, trained: dict, practice: list[dict],
         systems: list[dict]) -> list[dict]:
    """The same road for everybody, with each person's own numbers on it.

    Ordered by what undoes what. There is no point polishing an opening for
    somebody who will hang a rook on move twenty, and no point teaching an
    ending that the last blunder stopped them reaching. The gates are relative
    to where the player started, because "one blunder a game" is an ambition at
    one level and a disaster at another.
    """
    def gate(label: str, value, target, have: float, need: float,
             lower: bool = False, unit: str = "%") -> dict:
        enough = have >= need
        met = bool(enough and value is not None and target is not None
                   and (value <= target if lower else value >= target))
        return {"label": label, "value": value, "target": target, "unit": unit,
                "lower": lower, "met": met,
                "progress": f"{int(have)} of {int(need)}" if not enough else None}

    endings = {p["ref"] for p in practice if p["kind"] == "endgame" and p["passed"]}
    studies = [p["score"] for p in practice if p["kind"] == "study" and p["score"] is not None]
    goal_blunders = None if before["blunders"] is None else round(before["blunders"] * 2 / 3, 1)
    bad = [o for o in systems if o["z"] <= OPENING_Z and o["cost"] > 0]

    stages = [
        {"id": "see", "name": "See it in training",
         "about": "Learn to ask what the last move changed, until the answer is "
                  "there before the question.",
         "gates": [
             gate("Critical positions found", trained["found"], 70,
                  min(trained["critical"], 40), 40),
             gate("False alarms", trained["falseAlarms"], 35,
                  min(trained["quiet"], 15), 15, lower=True),
         ]},
        {"id": "keep", "name": "See it in your games",
         "about": "The same habit with a clock running and nobody telling you to look.",
         "gates": [
             gate("Chances taken", since["taken"], _toward(before["taken"]),
                  since["chances"], 20),
             gate("Big blunders per 40 moves", since["blunders"], goal_blunders,
                  since["games"], 20, lower=True, unit=""),
         ]},
        {"id": "finish", "name": "Bring won games home",
         "about": "Technique: the clock, the endings, and not giving a won "
                  "position a second chance.",
         "gates": [
             gate("Winning positions won", since["converted"], 90, since["winning"], 15),
             gate("Standard endings played right", len(endings), ENDGAMES,
                  ENDGAMES, ENDGAMES, unit=""),
         ]},
        {"id": "understand", "name": "Understand your positions",
         "about": "Openings chosen for the middlegames they give you, and master "
                  "games guessed through a move at a time.",
         "gates": [
             gate("Openings scoring below your level", len(bad), 0, 1, 1, lower=True, unit=""),
             gate("Given away per move in Study",
                  round(statistics.fmean(studies[-5:]), 1) if studies else None, 5,
                  min(len(studies), 5), 5, lower=True),
         ]},
    ]
    reached = False
    for stage in stages:
        stage["met"] = all(g["met"] for g in stage["gates"])
        stage["now"] = not stage["met"] and not reached
        reached = reached or stage["now"]
    return stages


# ---------------------------------------------------------------------------
# today
# ---------------------------------------------------------------------------

def _today(at: float | None, now: float) -> bool:
    return at is not None and time.localtime(at)[:3] == time.localtime(now)[:3]


def session(minutes: int, games: list[dict], trained: dict, practice: list[dict],
            cards_due: int, now: float | None = None) -> dict:
    """An hour, or whatever there is, spent in the right order.

    Two kinds of day take turns. On a playing day the middle is one slow game,
    reviewed while the thinking is still fresh; on a study day it is an ending
    and a master game. Playing without the review is just playing, and study
    without the games never gets tested.
    """
    now = time.time() if now is None else now
    slow = [g for g in games if g["speed"] in SLOW and g["played_at"]]
    last_slow = slow[-1] if slow else None
    reviewed = {p["ref"] for p in practice if p["kind"] == "review"}
    unreviewed = bool(last_slow and last_slow["game_id"] not in reviewed
                      and now - last_slow["played_at"] < 4 * DAY)
    played_today = bool(last_slow and _today(last_slow["played_at"], now))

    # What kind of day it is gets settled by the days before it. Judged on
    # everything so far, playing an ending out in the morning would turn a
    # playing day into a study day and take the game off the list.
    midnight = time.mktime((*time.localtime(now)[:3], 0, 0, 0, 0, 0, -1))
    last_study = max((p["at"] for p in practice
                      if p["kind"] in ("endgame", "study") and p["at"] < midnight), default=0.0)
    last_game = max((g["played_at"] for g in slow if g["played_at"] < midnight), default=0.0)
    # Whichever was done less recently is next, and a week without a slow game
    # settles it whatever else has happened.
    play_day = played_today or last_study > last_game or now - last_game > 6 * DAY

    def done_today(kind: str) -> bool:
        return any(p["kind"] == kind and _today(p["at"], now) for p in practice)

    moments = {
        "id": "moments", "minutes": 12, "title": "One set of critical moments",
        "how": "Twelve positions. Say whether something is there before you move.",
        "done": trained["today"] >= 10, "href": "#/moments", "action": "Start the set"}
    cards = {
        "id": "drills", "minutes": 8,
        "title": f"{min(cards_due, 10)} cards from your own mistakes" if cards_due else "Cards",
        "how": "Positions you got wrong, coming back until they stick.",
        "done": cards_due == 0, "href": "#/drills", "action": "Open the cards"}
    review_href = ("#/review?game=" + last_slow["game_id"]) if last_slow else "#/review"
    review = {
        "id": "review", "minutes": 15, "title": "Review that game before the engine does",
        "how": "Mark the moments that mattered and who stood better. Then reveal.",
        # Reviewing some other game does not review this one.
        "done": last_slow["game_id"] in reviewed if played_today else done_today("review"),
        "href": review_href, "action": "Open the review"}
    game = {
        "id": "game", "minutes": 30, "title": "One slow game, 10+5 or longer",
        "how": "On your usual site. Before each move: what did their last move change?",
        "done": played_today, "href": "#/profile", "action": "Played it? Bring it in"}
    ending = {
        "id": "endgame", "minutes": 12, "title": "Play one ending out",
        "how": "Against the engine, until you get the result it should give.",
        "done": done_today("endgame"), "href": "#/endgames", "action": "Pick an ending"}
    study = {
        "id": "study", "minutes": 25, "title": "Guess through a master game",
        "how": "One side's moves are hidden. What your choices give away is the score.",
        "done": done_today("study"), "href": "#/masters", "action": "Choose a game"}

    if minutes <= 30:
        middle = [review] if unreviewed else ([ending] if not play_day else [])
        steps = [moments, *middle, cards]
    elif play_day:
        steps = [moments, game, review] + ([cards] if minutes > 60 else [])
        if minutes > 60:
            steps.append(ending)
    elif unreviewed:
        steps = [moments, review, study, cards] + ([ending] if minutes > 60 else [])
    else:
        steps = [moments, study, ending, cards]
        if minutes > 60:
            steps.append({**review, "title": "Review an old loss blind",
                          "href": "#/review", "action": "Pick a loss"})
    # A step with nothing in it is not a step.
    steps = [s for s in steps if not (s["id"] == "drills" and cards_due == 0)]
    return {
        "minutes": minutes, "kind": "play" if play_day else "study",
        "steps": steps, "done": sum(s["done"] for s in steps),
        "total": sum(s["minutes"] for s in steps),
    }


def days_trained(history: list[dict], practice: list[dict], cards: list[float],
                 now: float | None = None) -> dict:
    """Days with any training on them. Counted by the week, because a streak
    calls somebody who trains every other day a failure every other day."""
    now = time.time() if now is None else now
    stamps = [h["at"] for h in history] + [p["at"] for p in practice] + list(cards)
    days = {time.strftime("%Y-%m-%d", time.localtime(at)) for at in stamps}
    week = {time.strftime("%Y-%m-%d", time.localtime(now - d * DAY)) for d in range(7)}
    return {"week": len(days & week), "total": len(days)}


# ---------------------------------------------------------------------------
# the whole page
# ---------------------------------------------------------------------------

def advise(games: list[dict], started: float, trained: dict, history: list[dict],
           practice: list[dict], cards_due: int, card_times: list[float],
           minutes: int = DEFAULT_MINUTES, now: float | None = None) -> dict:
    """Everything the Coach page shows, from rows that could be anyone's."""
    now = time.time() if now is None else now
    # Bullet is mostly about the mouse. It only counts if it is all there is.
    usable = [g for g in games if g["speed"] not in ("bullet", "correspondence")] or games
    old = [g for g in usable if (g["played_at"] or 0) < started]
    new = [g for g in usable if (g["played_at"] or 0) >= started]
    recent = usable[-RECENT_GAMES:]
    before = measure(old[-RECENT_GAMES:] or recent)
    since, current = measure(new), measure(recent)
    systems = openings(usable[-3 * RECENT_GAMES:])
    enough = len(recent) >= MIN_GAMES
    cost = costs(recent)
    return {
        "enough": enough, "need": MIN_GAMES,
        "basis": {
            "games": len(recent), "all": len(games), "since": len(new),
            "from": recent[0]["played_at"] if recent else None,
            "to": recent[-1]["played_at"] if recent else None,
            "slow": sum(g["speed"] in SLOW for g in games),
        },
        "now": current, "before": before, "since": since, "cost": cost,
        "focus": focus(current, cost, systems) if enough else [],
        "openings": [o for o in systems if o["setup"] or o["games"] >= MIN_OPENING][:12],
        "path": path(before, since, trained, practice, systems),
        "session": session(minutes, usable, trained, practice, cards_due, now),
        "trained": {k: v for k, v in trained.items() if k != "daily"},
        "daily": trained["daily"][-30:],
        "days": days_trained(history, practice, card_times, now),
    }
