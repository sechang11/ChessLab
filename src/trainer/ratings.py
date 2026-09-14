"""Rating mathematics, and a way to check it against real games.

A rating is not a score and not a ranking -- it is a *prediction*. Elo's claim
is narrow and testable: given two ratings, here is the share of the points the
higher-rated player will take. Everything else people believe about ratings
(that they measure talent, that they are earned, that a bad weekend "loses"
something) is decoration on top of that one forecast.

So this module does two things. It implements the arithmetic, which is short.
And it exposes the pieces needed to *audit* that arithmetic against the master
library, because a prediction nobody checks is only a number with a history.
The audit is why this is a module rather than a paragraph of prose: Orbit does
not get to say a 200-point favourite scores 76% without also saying what
200-point favourites actually scored in the games it holds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Elo's scale constant. 400 points is *defined* as 10:1 odds -- that is the
# design, and every other number in the system falls out of it.
SCALE = 400.0


def expected(rating: float, opponent: float) -> float:
    """The share of the point the first player is predicted to take.

    Equal ratings give 0.5. A 400-point edge gives 10/11, which is where the
    scale constant comes from rather than being a consequence of it.
    """
    return 1.0 / (1.0 + 10.0 ** ((opponent - rating) / SCALE))


def gap_for(score: float) -> float:
    """The rating difference a score implies. The inverse of `expected`.

    A whitewash implies an infinite gap, which is true and useless, so the
    extremes are clamped to roughly where FIDE's own table stops.
    """
    score = min(max(score, 0.005), 0.995)
    return -SCALE * math.log10(1.0 / score - 1.0)


def k_factor(rating: float, games_played: int, under_18: bool = False) -> int:
    """FIDE's K, which sets how fast a rating is allowed to move.

    K is not a difficulty setting -- it is a statement about confidence. A
    player with twelve games has a rating the federation does not believe yet,
    so it moves fast; a 2400 has one backed by hundreds of results, so it
    crawls. Online sites reach the same conclusion by another route: Glicko
    carries an explicit uncertainty per player instead of bucketing everyone
    into three Ks.
    """
    if games_played < 30:
        return 40
    if under_18 and rating < 2300:
        return 40
    if rating >= 2400:
        return 10
    return 20


@dataclass(frozen=True)
class Change:
    """What one game does to a rating."""
    expected: float
    scored: float
    delta: float
    after: float


def apply_result(rating: float, opponent: float, score: float, k: int = 20) -> Change:
    """One game's rating change. `score` is 1, 0.5 or 0.

    The asymmetry people find unfair is the whole point: beating someone 400
    points below you was already predicted, so it pays almost nothing, and
    losing to them costs nearly the entire K. The rating is forecasting, not
    rewarding.
    """
    exp = expected(rating, opponent)
    delta = k * (score - exp)
    return Change(expected=exp, scored=score, delta=delta, after=rating + delta)


def performance(opponents: list[float], score: float) -> float | None:
    """The rating that would have predicted this result exactly.

    Solved, not looked up. FIDE's published table maps a percentage onto one
    rating difference applied to the *average* opponent, which is an
    approximation that drifts as soon as the field is spread out -- three 2000s
    and a 2600 do not average into anything meaningful. Binary search on the
    real curve costs nothing and has no such failure mode.
    """
    if not opponents:
        return None
    games = len(opponents)
    target = score * games
    if target <= 0 or target >= games:
        # A perfect or zero score has no finite solution. Saying so is more
        # honest than the +800 a table hands back.
        return None
    low, high = 0.0, 4000.0
    for _ in range(60):
        mid = (low + high) / 2.0
        if sum(expected(mid, o) for o in opponents) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


# ---------------------------------------------------------------------------
# Glicko, in the one respect a player actually feels
# ---------------------------------------------------------------------------

Q = math.log(10.0) / SCALE


def glicko_update(rating: float, rd: float,
                  results: list[tuple[float, float, float]]) -> tuple[float, float]:
    """Glicko-1: a rating *and* how sure the system is of it.

    `results` is a list of (opponent rating, opponent RD, score).

    This is why an online rating lurches after a month away and a FIDE rating
    never does. RD -- the deviation -- grows while you do not play and shrinks
    as you do, and it multiplies the update. Elo hands one K to everybody in a
    band; Glicko derives a personal one from how stale your evidence is. Both
    big sites run a descendant of this, which is most of the answer to "why is
    my rating different on every site".
    """
    if not results:
        return rating, rd
    d2_inv = 0.0
    change = 0.0
    for opp_rating, opp_rd, score in results:
        g = 1.0 / math.sqrt(1.0 + 3.0 * Q * Q * opp_rd * opp_rd / math.pi ** 2)
        e = 1.0 / (1.0 + 10.0 ** (-g * (rating - opp_rating) / SCALE))
        d2_inv += Q * Q * g * g * e * (1.0 - e)
        change += g * (score - e)
    if d2_inv == 0.0:
        return rating, rd
    denom = 1.0 / (rd * rd) + d2_inv
    return rating + (Q / denom) * change, math.sqrt(1.0 / denom)


# ---------------------------------------------------------------------------
# The claim, laid out so it can be audited
# ---------------------------------------------------------------------------

# Bands of rating difference, for checking the prediction against real games.
# Wider at the top because there are far fewer 300-point mismatches on record.
GAP_BUCKETS: tuple[tuple[int, int], ...] = (
    (0, 25), (25, 50), (50, 75), (75, 100),
    (100, 150), (150, 200), (200, 300), (300, 500),
)


def bucket_of(gap: float) -> tuple[int, int] | None:
    """Which band a rating difference falls into, or None if beyond the last."""
    for low, high in GAP_BUCKETS:
        if low <= gap < high:
            return (low, high)
    return None


def predicted(low: int, high: int) -> float:
    """What Elo says the favourite in this band should score, at its midpoint.

    The midpoint rather than either edge, because the curve is close enough to
    straight across a band this narrow that the difference is not worth the
    weighting -- and the point of the comparison is whether reality lands near
    the prediction at all, not in its third decimal.
    """
    return expected((low + high) / 2.0, 0.0)
