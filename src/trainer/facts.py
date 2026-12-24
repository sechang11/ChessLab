"""What one finished game says about one of the people who played it.

Orbit's pattern miner looks at mistakes one at a time. That is the right unit
for a drill and the wrong one for advice: "you blundered here" cannot say
whether blundering is your problem. These are the counts that can -- how often
you err, with how much time left, how often the other side hands you something
and you leave it lying there -- taken per game, so they add up across any
number of games and any number of accounts.

Everything here is computed from evaluations and clocks the game already
carries. Nothing asks an engine for anything, and nothing knows whose games
they are.

The costs are kept *disjoint*. A missed chance is also a blunder and a blunder
in time trouble is also a blunder, and advice that counts one mistake three
times will always recommend whatever it counted most often. So every costly move
belongs to exactly one of: a chance left lying, a blunder with time to think, a
blunder without it, or a smaller mistake.
"""

from __future__ import annotations

import calendar
import re
import time
from dataclasses import dataclass, asdict

import chess
import chess.pgn

from .evalscale import DECIDED_CP, cp_to_win_pct
from .mine import GameTrace

# A move that gives away this much is a blunder -- the same line the review
# draws at "??" -- and an answer to one that gives back this much has missed it.
BLUNDER = 20.0
GAVE_BACK = 10.0

# "Time to think" as a share of the starting clock rather than in seconds, so
# the same rule reads sensibly at one minute and at ninety.
CALM_SHARE = 1.0 / 3.0

# White's edge before anybody has moved, for the first ply of a game.
OPENING_CP = 20

# Flagging from a position at least this good is points thrown away by the
# clock; flagging from a lost one is only how the loss was recorded.
PLAYABLE = 35.0

_TC = re.compile(r"^(\d+)(?:\+(\d+))?$")


@dataclass
class Facts:
    """One player, one game."""

    game_id: str
    username: str
    source: str
    played_at: float | None
    speed: str
    time_control: str
    white: bool
    score: float
    rating: int | None
    opp_rating: int | None
    line: str                 # "1.a3" as White, "1.e4 g6" as Black
    setup: str                # this player's own first four moves
    ended: str                # mate | resign | time | draw | other
    moves: int = 0            # own moves made while the game was still live
    blunders: int = 0
    calm_blunders: int = 0
    chances: int = 0          # blunders by the other side that got an answer
    missed: int = 0
    missed_calm: int = 0
    cost_missed: float = 0.0  # win% given away, each move counted once
    cost_calm: float = 0.0
    cost_rushed: float = 0.0
    cost_small: float = 0.0
    cost_clock: float = 0.0   # flagged from a playable position
    opp_moves: int = 0
    opp_blunders: int = 0
    opp_chances: int = 0
    opp_missed: int = 0
    best_win: float = 0.0     # the best position this player ever stood in
    eval10: int | None = None # after ten moves each, from this player's side
    clock20: float | None = None
    opp_clock20: float | None = None

    def to_row(self) -> tuple:
        return tuple(asdict(self).values())


COLUMNS = tuple(Facts.__dataclass_fields__)


@dataclass
class Moment:
    """A position worth being asked about, before the engine has confirmed it."""

    ply: int
    kind: str                 # chance | danger | quiet
    lost: float
    clock_left: float | None
    spent: float | None


# ---------------------------------------------------------------------------
# headers
# ---------------------------------------------------------------------------

def base_and_increment(time_control: str) -> tuple[int, int] | None:
    match = _TC.match((time_control or "").strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2) or 0)


def speed_of(time_control: str) -> str:
    """Bucket a time control by how long a game of it usually lasts.

    Lichess' own formula -- the starting clock plus forty increments -- applied
    to every source, because the sites disagree about what to call ten minutes
    and a diagnosis that pools accounts needs one answer.
    """
    parsed = base_and_increment(time_control)
    if parsed is None:
        return "correspondence" if "/" in (time_control or "") else "unknown"
    seconds = parsed[0] + 40 * parsed[1]
    if seconds < 179:
        return "bullet"
    if seconds < 479:
        return "blitz"
    if seconds < 1499:
        return "rapid"
    return "classical"


def played_at(headers: chess.pgn.Headers) -> float | None:
    date = headers.get("UTCDate") or headers.get("Date") or ""
    clock = headers.get("UTCTime") or "00:00:00"
    try:
        return float(calendar.timegm(
            time.strptime(f"{date} {clock}", "%Y.%m.%d %H:%M:%S")))
    except ValueError:
        return None


def how_it_ended(headers: chess.pgn.Headers, last: chess.Board) -> str:
    """One word for the finish. The two sites describe it quite differently."""
    if headers.get("Result") == "1/2-1/2":
        return "draw"
    if last.is_checkmate():
        return "mate"
    text = (headers.get("Termination") or "").lower()
    if "time" in text:
        return "time"
    if "abandon" in text:
        return "other"
    return "resign"


def _rating(value: str | None) -> int | None:
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if 100 <= number <= 4000 else None


# ---------------------------------------------------------------------------
# moves
# ---------------------------------------------------------------------------

@dataclass
class _Ply:
    white: bool
    before: float             # mover's win% before and after
    after: float
    lost: float
    live: bool
    left: float | None        # clock when the move was started
    spent: float | None
    calm: bool


def _plies(trace: GameTrace, time_control: str) -> list[_Ply | None]:
    """Every move with its cost to the player who made it, or None if unscored."""
    parsed = base_and_increment(time_control)
    base, increment = parsed if parsed else (None, 0)
    clock = {True: float(base) if base else None, False: float(base) if base else None}
    out: list[_Ply | None] = []
    for i in range(len(trace.moves)):
        white = trace.states[i].turn == chess.WHITE
        left, now = clock[white], trace.clocks[i]
        spent = None
        if now is not None:
            if left is not None:
                spent = max(0.0, left + increment - now)
            clock[white] = now
        before_cp = trace.evals[i - 1] if i else OPENING_CP
        after_cp = trace.evals[i]
        if before_cp is None or after_cp is None:
            out.append(None)
            continue
        before, after = cp_to_win_pct(before_cp), cp_to_win_pct(after_cp)
        if not white:
            before, after = 100.0 - before, 100.0 - after
        out.append(_Ply(
            white=white, before=before, after=after,
            lost=max(0.0, before - after),
            live=abs(before_cp) <= DECIDED_CP,
            left=left, spent=spent,
            # No clock on record means no evidence of a scramble.
            calm=left is None or base is None or left >= base * CALM_SHARE,
        ))
    return out


def read_game(
    trace: GameTrace, headers: chess.pgn.Headers, username: str, source: str
) -> tuple[Facts, list[Moment]] | None:
    """Facts for one player, and the positions worth asking them about again.

    Returns None when the player is not in the game, or when it carries no
    evaluations to read.
    """
    me = username.lower()
    if trace.white.lower() == me:
        mine = True
    elif trace.black.lower() == me:
        mine = False
    else:
        return None
    if len(trace.moves) < 2 or all(e is None for e in trace.evals):
        return None

    time_control = headers.get("TimeControl", "")
    result = {"1-0": 1.0, "0-1": 0.0}.get(headers.get("Result", ""), 0.5)
    sans = trace.sans
    own = sans[0 if mine else 1::2][:4]
    last = trace.states[-1]

    facts = Facts(
        game_id=trace.game_id, username=me, source=source,
        played_at=played_at(headers), speed=speed_of(time_control),
        time_control=time_control, white=mine,
        score=result if mine else 1.0 - result,
        rating=_rating(headers.get("WhiteElo" if mine else "BlackElo")),
        opp_rating=_rating(headers.get("BlackElo" if mine else "WhiteElo")),
        line=f"1.{sans[0]}" if mine else f"1.{sans[0]} {sans[1]}",
        setup=" ".join(own),
        ended=how_it_ended(headers, last),
    )

    plies = _plies(trace, time_control)
    moments: list[Moment] = []
    for i, ply in enumerate(plies):
        if ply is None:
            continue
        gift = i > 0 and plies[i - 1] is not None and plies[i - 1].live \
            and plies[i - 1].lost >= BLUNDER
        # A decided position teaches nothing, with one exception: the position
        # a gift has just produced. A queen left hanging makes the game look
        # decided, and whether it gets taken is the question.
        if not ply.live and not gift:
            continue
        missed = gift and ply.lost >= GAVE_BACK
        big = ply.live and ply.lost >= BLUNDER
        if ply.white != mine:
            facts.opp_moves += ply.live
            facts.opp_blunders += big
            facts.opp_chances += gift
            facts.opp_missed += missed
            continue

        facts.moves += ply.live
        facts.blunders += big
        facts.calm_blunders += big and ply.calm
        facts.chances += gift
        facts.missed += missed
        facts.missed_calm += missed and ply.calm
        if missed:
            facts.cost_missed += ply.lost
            moments.append(Moment(i, "chance", ply.lost, ply.left, ply.spent))
        elif big:
            if ply.calm:
                facts.cost_calm += ply.lost
            else:
                facts.cost_rushed += ply.lost
            moments.append(Moment(i, "danger", ply.lost, ply.left, ply.spent))
        elif ply.live and ply.lost >= GAVE_BACK:
            facts.cost_small += ply.lost

    # "Did you stand to win" asks about every position, decided ones included.
    stood = [p.before for p in plies if p is not None and p.white == mine]
    facts.best_win = round(max(stood, default=0.0), 1)

    final = next((e for e in reversed(trace.evals) if e is not None), None)
    if final is not None and facts.ended == "time" and facts.score == 0.0:
        win = cp_to_win_pct(final) if mine else 100.0 - cp_to_win_pct(final)
        if win >= PLAYABLE:
            facts.cost_clock = win

    if len(trace.evals) >= 20 and trace.evals[19] is not None:
        facts.eval10 = trace.evals[19] if mine else -trace.evals[19]
    own_twentieth, their_twentieth = (38, 39) if mine else (39, 38)
    if len(trace.clocks) > max(own_twentieth, their_twentieth):
        facts.clock20 = trace.clocks[own_twentieth]
        facts.opp_clock20 = trace.clocks[their_twentieth]

    quiet = _quiet_moment(trace, plies, mine)
    if quiet is not None:
        moments.append(quiet)
    return facts, moments


def _quiet_moment(
    trace: GameTrace, plies: list[_Ply | None], mine: bool
) -> Moment | None:
    """One position from this game where nothing in particular was going on.

    A trainer built only from mistakes gives itself away: if every position
    hides something, "is there something here?" always has the same answer. The
    ordinary positions have to come from the same games, or the difference in
    feel would be the tell.
    """
    found = []
    for i in range(12, len(plies)):
        ply, theirs = plies[i], plies[i - 1]
        if ply is None or theirs is None or ply.white != mine:
            continue
        board = trace.states[i]
        if (ply.lost < 3 and theirs.lost < 3 and 35 <= ply.before <= 65
                and not board.is_check()
                and not trace.states[i - 1].is_capture(trace.moves[i - 1])
                and chess.popcount(board.occupied) >= 14):
            found.append(i)
    if not found:
        return None
    # Spread across the middlegame, and the same choice every time it is built.
    pick = found[sum(map(ord, trace.game_id)) % len(found)]
    return Moment(pick, "quiet", plies[pick].lost, plies[pick].left, plies[pick].spent)
