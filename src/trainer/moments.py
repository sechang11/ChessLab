"""Critical moments: is there something here, and if so, what?

A puzzle tells you two things before you look at it: that there is a move to
find, and that you have not found it yet. A game tells you neither. Plenty of
players solve puzzles several hundred points above the level they play at, and
that gap is what this trains -- the half of tactics that happens before the
calculating starts.

So a set mixes three kinds of position and says nothing about which is which:

* a **chance**: the other side has just blundered;
* a **danger**: a natural move here loses, and one like it was played;
* a **quiet** one, where several moves are as good as each other.

You say whether something is there, and then you play a move. Both answers
count, because noticing everything is as useless as noticing nothing.

"Something" is defined by the engine rather than by taste: it is how much worse
the fourth-best move is than the best. When that gap is wide the choice
matters; when it is nothing, it does not. Positions in between are not used --
a question with no clear answer teaches the wrong lesson whichever way it is
marked.

The positions come from the player's own games, whoever they are, topped up
from a starter collection for anyone who has not linked an account yet.
"""

from __future__ import annotations

import json
import math
import pathlib
import random
import statistics
import time

import chess

from .changed import is_loud, what_changed
from .evalscale import MATE_CP, cp_to_win_pct
from .facts import Moment
from .mine import GameTrace

STARTER = pathlib.Path(__file__).resolve().parents[2] / "data" / "starter_moments.json"

# Best move minus fourth best, in win%. At least this much and the choice
# matters; at most this much and it does not.
CRITICAL_STAKES = 12.0
QUIET_STAKES = 4.0

CONFIRM_NODES = 250_000
GRADE_NODES = 250_000
LINES = 5

SET_SIZE = 12
# Roughly two in five positions hold nothing. Often enough that "something" is
# not a safe guess, rare enough that the set is still mostly work.
QUIET_SHARE = 0.4

DAY = 86_400.0
# When a position comes back: soon if it was missed, later each time it holds.
AGAIN_AFTER_MISS = 2 * DAY
AGAIN_AFTER_PASS = (9 * DAY, 30 * DAY)

# How many answers a trend compares. Small enough to move in a fortnight.
WINDOW = 40


# ---------------------------------------------------------------------------
# building
# ---------------------------------------------------------------------------

def _lines(board: chess.Board, analyst, nodes: int = CONFIRM_NODES) -> list[dict]:
    """The engine's top moves, each with the mover's win%."""
    out = []
    for line in analyst.analyse(board, nodes=nodes, multipv=LINES):
        win = cp_to_win_pct(line.cp)
        probe, sans = board.copy(stack=False), []
        for move in line.pv[:8]:
            if move not in probe.legal_moves:
                break
            sans.append(probe.san(move))
            probe.push(move)
        out.append({
            "uci": line.move.uci(), "san": board.san(line.move),
            "win": round(win if board.turn else 100.0 - win, 1),
            "cp": line.cp, "line": sans,
        })
    return out


def stakes_of(options: list[dict]) -> float:
    """How much it matters which move is played."""
    if len(options) < 2:
        return 0.0
    return options[0]["win"] - options[min(3, len(options) - 1)]["win"]


def confirm(
    trace: GameTrace, moment: Moment, username: str, played_at: float | None, analyst
) -> dict | None:
    """Check a candidate with a proper search. None if it is not clear-cut."""
    i = moment.ply
    if i < 1:
        return None
    board = trace.states[i]
    if board.legal_moves.count() < 4:
        return None
    options = _lines(board, analyst)
    if len(options) < 4:
        return None
    stakes = stakes_of(options)
    if moment.kind == "quiet":
        if (stakes > QUIET_STAKES or not 30 <= options[0]["win"] <= 70
                or is_loud(trace.states[i - 1], trace.moves[i - 1])):
            return None
    else:
        if stakes < CRITICAL_STAKES:
            return None
        played = next((o["win"] for o in options if o["uci"] == trace.moves[i].uci()), None)
        # Played one of the moves that hold: the first look was wrong about it.
        if played is not None and options[0]["win"] - played < 10:
            return None
    before = trace.states[i - 1]
    return {
        "id": f"{trace.game_id}:{i}", "game_id": trace.game_id, "ply": i,
        "username": username.lower(), "kind": moment.kind,
        "fen": board.fen(), "before_fen": before.fen(),
        "last_uci": trace.moves[i - 1].uci(), "last_san": trace.sans[i - 1],
        "played_uci": trace.moves[i].uci(), "played_san": trace.sans[i],
        "lost": round(moment.lost, 1), "stakes": round(stakes, 1),
        "options": json.dumps(options), "clock_left": moment.clock_left,
        "played_at": played_at,
    }


# ---------------------------------------------------------------------------
# choosing
# ---------------------------------------------------------------------------

_starter_cache: list[dict] | None = None


def starter() -> list[dict]:
    """The collection for players with no games of their own here yet."""
    global _starter_cache
    if _starter_cache is None:
        try:
            _starter_cache = json.loads(STARTER.read_text(encoding="utf-8"))["moments"]
        except (OSError, ValueError, KeyError):
            _starter_cache = []
    return _starter_cache


def find(store, moment_id: str) -> dict | None:
    if moment_id.startswith("starter:"):
        return next((m for m in starter() if m["id"] == moment_id), None)
    return store.moment(moment_id)


def _due(history: list[dict]) -> dict[str, float]:
    """moment_id -> when it should come back. Absent means never seen."""
    due: dict[str, float] = {}
    streak: dict[str, int] = {}
    for answer in history:
        key = answer["moment_id"]
        if answer["passed"]:
            streak[key] = streak.get(key, 0) + 1
            held = streak[key]
            due[key] = (answer["at"] + AGAIN_AFTER_PASS[held - 1]
                        if held <= len(AGAIN_AFTER_PASS) else math.inf)
        else:
            streak[key] = 0
            due[key] = answer["at"] + AGAIN_AFTER_MISS
    return due


def next_set(
    store, player: str | None, size: int = SET_SIZE, level: int | None = None,
    now: float | None = None, rng: random.Random | None = None,
) -> list[dict]:
    """A shuffled set: what is due, then what has not been seen, quiet ones mixed in.

    Own positions first. The starter collection fills whatever is left, picked
    near the player's level, so the page works from the first minute and gets
    more personal as games arrive.
    """
    now = time.time() if now is None else now
    rng = rng or random.Random()
    own = store.moments(player) if player else []
    due = _due(store.moment_history(player)) if player else {}

    def ready(m: dict) -> bool:
        return due.get(m["id"], 0.0) <= now

    quiet_wanted = round(size * QUIET_SHARE)
    # Vary it by one either way, or the last few answers can be counted out.
    quiet_wanted = max(1, min(size - 1, quiet_wanted + rng.choice((-1, 0, 1))))

    chosen: list[dict] = []
    per_game: dict[str, int] = {}

    def take(pool: list[dict], want: int) -> int:
        got = 0
        for m in pool:
            if got >= want:
                break
            game = m.get("game_id") or m["id"]
            if per_game.get(game, 0) >= 1 or any(c["id"] == m["id"] for c in chosen):
                continue
            per_game[game] = per_game.get(game, 0) + 1
            chosen.append(m)
            got += 1
        return got

    def order(pool: list[dict], critical: bool) -> list[dict]:
        """Due repeats first, then recent games, with enough chance in it that
        two sets in a row are not the same dozen positions."""
        def key(m: dict):
            seen = m["id"] in due
            age_months = max(0.0, now - (m.get("played_at") or 0)) / (30 * DAY)
            weight = min(m.get("lost") or 0, 60) / 20 if critical else 0
            # Missed with four seconds left says little about seeing it.
            left = m.get("clock_left")
            scramble = 3 if left is not None and left < 15 else 0
            return (0 if seen else 1, age_months / 6 - weight + scramble + rng.random() * 3)
        return sorted((m for m in pool if ready(m)), key=key)

    def nearby(pool: list[dict]) -> list[dict]:
        target = level or 1500
        pool = [m for m in pool if ready(m)]
        rng.shuffle(pool)
        return sorted(pool, key=lambda m: abs((m.get("rating") or target) - target) // 150)

    critical = [m for m in own if m["kind"] != "quiet"]
    quiet = [m for m in own if m["kind"] == "quiet"]
    need = size - quiet_wanted
    need -= take(order(critical, True), need)
    if need > 0:
        need -= take(nearby([m for m in starter() if m["kind"] != "quiet"]), need)
    quiet_need = quiet_wanted - take(order(quiet, False), quiet_wanted)
    if quiet_need > 0:
        take(nearby([m for m in starter() if m["kind"] == "quiet"]), quiet_need)

    rng.shuffle(chosen)
    return chosen


# ---------------------------------------------------------------------------
# marking
# ---------------------------------------------------------------------------

def allowance(moment: dict) -> float:
    """How far behind the best move still counts as having found it.

    Winning a queen by the second-best route is still winning the queen, so
    where a lot was at stake the answer is allowed to give a little back.
    """
    if moment["kind"] == "quiet":
        return 5.0
    return min(10.0, max(5.0, 0.25 * float(moment["stakes"])))


def mark(moment: dict, uci: str, called: str, analyst) -> dict:
    """Score one answer. Uses the stored lines, and the engine for anything else."""
    board = chess.Board(moment["fen"])
    move = chess.Move.from_uci(uci)
    if move not in board.legal_moves:
        raise ValueError(f"{uci} is not legal here")
    options = moment["options"]
    options = json.loads(options) if isinstance(options, str) else options
    best = options[0]

    known = next((o for o in options if o["uci"] == uci), None)
    if known is not None:
        win = known["win"]
    else:
        after = board.copy(stack=False)
        after.push(move)
        if after.is_checkmate():
            win = 100.0
        elif after.is_game_over():
            win = 50.0
        elif analyst is None:
            # Not among the engine's five and nobody to ask: it is behind the
            # fifth, which is all that can honestly be said.
            win = max(0.0, options[-1]["win"] - 0.1)
        else:
            lines = analyst.analyse(after, nodes=GRADE_NODES, multipv=1)
            white = cp_to_win_pct(lines[0].cp) if lines else 50.0
            win = white if board.turn else 100.0 - white
    lost = max(0.0, best["win"] - win)
    passed = lost <= allowance(moment)
    something = moment["kind"] != "quiet"
    call_right = (called == "something") == something

    if something:
        headline = ("Found it" if passed and call_right else
                    "Right move, though you called it quiet" if passed else
                    "You saw something was there, but not this" if call_right else
                    "Missed it")
    else:
        headline = ("Nothing there, and a sound move" if passed and call_right else
                    "A sound move, but there was nothing special here" if passed else
                    "Nothing was there, and that move gave something away")

    before = chess.Board(moment["before_fen"])
    return {
        "kind": moment["kind"], "passed": passed, "callRight": call_right,
        "headline": headline, "lost": round(lost, 1), "win": round(win, 1),
        "yourSan": board.san(move), "best": best, "options": options[:4],
        "stakes": moment["stakes"],
        "changed": what_changed(before, chess.Move.from_uci(moment["last_uci"])),
        "played": None if not moment.get("played_san") else {
            "san": moment["played_san"], "uci": moment["played_uci"],
            "lost": moment["lost"], "clock": moment.get("clock_left"),
        },
        "gameId": moment.get("game_id"), "ply": moment.get("ply"),
    }


# ---------------------------------------------------------------------------
# progress
# ---------------------------------------------------------------------------

def summary(history: list[dict]) -> dict:
    """What the answers so far say, and whether they are improving.

    Two rates, never one. "Found" is critical positions answered well; "false
    alarms" is quiet ones called critical. Either can be driven to a perfect
    score by always giving the same answer, which is exactly why neither is
    shown without the other.
    """
    first: dict[str, dict] = {}
    for a in history:
        first.setdefault(a["moment_id"], a)
    # First answers only. Getting a position right the second time says the
    # position was remembered.
    fresh = list(first.values())
    critical = [a for a in fresh if a["kind"] != "quiet"]
    quiet = [a for a in fresh if a["kind"] == "quiet"]

    def rate(rows: list[dict], test) -> float | None:
        return round(100.0 * sum(1 for r in rows if test(r)) / len(rows), 1) if rows else None

    def found(rows):
        return rate(rows, lambda a: a["passed"])

    def alarms(rows):
        return rate(rows, lambda a: a["called"] == "something")

    recent, earlier = critical[-WINDOW:], critical[-2 * WINDOW:-WINDOW]
    days: dict[str, list[dict]] = {}
    for a in fresh:
        days.setdefault(time.strftime("%Y-%m-%d", time.localtime(a["at"])), []).append(a)
    seconds = [a["seconds"] for a in fresh[-WINDOW:] if a["seconds"]]
    return {
        "answered": len(history), "positions": len(fresh),
        "critical": len(critical), "quiet": len(quiet),
        "found": found(recent), "foundBefore": found(earlier) if len(earlier) >= 10 else None,
        "noticed": rate(recent, lambda a: a["called"] == "something"),
        "falseAlarms": alarms(quiet[-WINDOW:]),
        "seconds": round(statistics.median(seconds)) if seconds else None,
        "daily": [
            {"day": day,
             "found": found([a for a in rows if a["kind"] != "quiet"]),
             "critical": sum(a["kind"] != "quiet" for a in rows), "answers": len(rows)}
            for day, rows in sorted(days.items())
        ],
        # Every answer, repeats included. The rates above are about first sight;
        # this one is about whether today's set got done, and by the second week
        # half of a set is positions coming back.
        "today": sum(time.localtime(a["at"])[:3] == time.localtime()[:3] for a in history),
    }


def is_mate(cp: int) -> bool:
    return abs(cp) >= MATE_CP - 100
