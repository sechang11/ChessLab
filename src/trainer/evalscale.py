"""Convert engine evaluations into a scale that means something to a human.

Centipawn deltas are the wrong unit for teaching. Losing 200cp at +0.1 is
catastrophic; losing 200cp at +9.0 is irrelevant. Everything downstream of this
module thresholds on *win probability*, never on raw centipawns.

The win% curve is the one Lichess fits to its own game database, so severity
bands here line up with what players are used to seeing in their game reports.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum

# Beyond this the sigmoid is saturated and differences stop being meaningful.
MATE_CP = 10_000

# A mate score is stored as this minus the distance to mate, so #1 outranks #7.
_MATE_BASE = MATE_CP


class Severity(str, Enum):
    """How badly a move damaged the mover's position."""

    BEST = "best"
    GOOD = "good"
    INACCURACY = "inaccuracy"
    MISTAKE = "mistake"
    BLUNDER = "blunder"


# Thresholds in *win percentage points lost*, not centipawns.
# Tune these against your own player pool rather than treating them as fixed.
BANDS: list[tuple[float, Severity]] = [
    (20.0, Severity.BLUNDER),
    (10.0, Severity.MISTAKE),
    (5.0, Severity.INACCURACY),
    (2.0, Severity.GOOD),
]

# Positions already this lopsided teach nothing -- a blunder at +12 is noise.
DECIDED_CP = 600

def classify(lost_pct: float) -> Severity:
    """Name a loss measured in win percentage points.

    Lifted out of ``Swing.severity`` because the same bands now have to grade a
    move that was never played -- a candidate on a shortlist -- where there is
    no swing to hang the property on. One set of thresholds, two callers.
    """
    for threshold, severity in BANDS:
        if lost_pct >= threshold:
            return severity
    return Severity.BEST


_EVAL_RE = re.compile(r"^(#)?([+-]?\d+(?:\.\d+)?)$")


def parse_pgn_eval(text: str) -> int | None:
    """Parse a PGN ``[%eval ...]`` payload into centipawns from White's view.

    Accepts pawn-unit floats (``-1.24``) and mate scores (``#3``, ``#-2``).
    Returns None for anything unparseable rather than raising, because real
    PGN dumps contain a long tail of malformed annotations.
    """
    text = text.strip()
    m = _EVAL_RE.match(text)
    if not m:
        return None
    is_mate, value = m.group(1), float(m.group(2))
    if is_mate:
        moves = max(1, int(abs(value)))
        signed = _MATE_BASE - moves
        return signed if value >= 0 else -signed
    return int(round(value * 100))


def cp_to_win_pct(cp: int) -> float:
    """Centipawns (White's perspective) to White's expected win percentage.

    This is the Lichess model: a logistic fit over their own game results.
    """
    cp = max(-MATE_CP, min(MATE_CP, cp))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0)


def win_pct_for(cp: int, white_to_move: bool) -> float:
    """Win percentage from the perspective of the side about to move."""
    white = cp_to_win_pct(cp)
    return white if white_to_move else 100.0 - white


def is_decided(cp: int) -> bool:
    """True if the position is already so one-sided that errors don't matter."""
    return abs(cp) > DECIDED_CP


@dataclass(frozen=True)
class Swing:
    """The cost of one move, measured from the mover's own perspective."""

    before_cp: int
    after_cp: int
    white_moved: bool

    @property
    def before_pct(self) -> float:
        return win_pct_for(self.before_cp, self.white_moved)

    @property
    def after_pct(self) -> float:
        # After the move the opponent is on turn, so the mover's share of the
        # position is the complement of the side-to-move view.
        return 100.0 - win_pct_for(self.after_cp, not self.white_moved)

    @property
    def lost(self) -> float:
        """Win percentage points the mover gave away. Negative means gained."""
        return self.before_pct - self.after_pct

    @property
    def severity(self) -> Severity:
        lost = self.lost
        return classify(lost)

    @property
    def teachable(self) -> bool:
        """Worth mining: a real error, in a position that was still live."""
        return self.severity in (
            Severity.INACCURACY,
            Severity.MISTAKE,
            Severity.BLUNDER,
        ) and not is_decided(self.before_cp)


def accuracy(lost_pct: float) -> float:
    """Lichess' per-move accuracy curve, for display only.

    Clamped to [0, 100]; a single move's accuracy is far noisier than the
    aggregate over a game, so don't threshold on this.
    """
    raw = 103.1668 * math.exp(-0.04354 * max(0.0, lost_pct)) - 3.1669
    return max(0.0, min(100.0, raw))
