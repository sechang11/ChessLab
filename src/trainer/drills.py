"""Drill cards built from your own mistakes, scheduled by spaced repetition.

A card is the position you actually got wrong, in a game you actually played.
Grading is done against the engine rather than against the single move you
happened to miss -- there is usually more than one move that holds, and marking
a player wrong for finding a different good one teaches them nothing.

The reveal is where the value is: after you answer, the card names the pattern
and shows the earlier move that created it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import chess

from .engine import Analyst
from .evalscale import Severity, win_pct_for

# SM-2 with the usual constants. Good enough, and legible enough to tune.
MIN_EASE = 1.3
DEFAULT_EASE = 2.5
DAY = 86_400.0

# A drill answer within this many win percentage points of best is a pass.
PASS_TOLERANCE = 5.0

# How many cards nobody has seen yet may join the queue in a day. A real history
# produces cards by the thousand, and "1,919 waiting" is not a plan -- it is a
# reason to close the tab. The rest wait their turn, worst first.
NEW_PER_DAY = 15

# Grading uses a node budget rather than a depth or a clock: nodes are both
# reproducible (the same position always scores the same) and bounded in time,
# where depth is only the first and wall-clock only the second.
GRADE_NODES = 1_200_000


@dataclass
class DrillCard:
    """One position to solve, with everything needed for the reveal."""

    game_id: str
    ply: int
    fen: str
    turn: str
    played_uci: str
    played_san: str
    refutation_san: str | None
    pattern: str | None
    motif_label: str | None
    motif_detail: str | None
    setup_label: str | None
    precursor_fen: str | None
    precursor_move: str | None
    plies_before: int | None
    lost_pct: float
    refutation_uci: str | None = None
    reviews: int = 0

    def _replay(self, ucis: list[str]) -> str | None:
        """FEN after playing the given moves from this card's position."""
        board = chess.Board(self.fen)
        for uci in ucis:
            try:
                move = chess.Move.from_uci(uci)
            except ValueError:
                return None
            if move not in board.legal_moves:
                return None
            board.push(move)
        return board.fen()

    @property
    def card_id(self) -> str:
        return f"{self.game_id}:{self.ply}"

    def to_dict(self) -> dict:
        return {
            "cardId": self.card_id,
            "gameId": self.game_id,
            "ply": self.ply,
            "fen": self.fen,
            "turn": self.turn,
            "playedUci": self.played_uci,
            "playedSan": self.played_san,
            "refutationSan": self.refutation_san,
            "pattern": self.pattern,
            "motifLabel": self.motif_label,
            "motifDetail": self.motif_detail,
            "setupLabel": self.setup_label,
            "precursorFen": self.precursor_fen,
            "precursorMove": self.precursor_move,
            "pliesBefore": self.plies_before,
            "lostPct": round(self.lost_pct, 1),
            "reviews": self.reviews,
            # Precomputed so the reveal can show the punishment on the board
            # rather than only naming it -- seeing the fork land teaches more
            # than reading that one happened.
            "refutationUci": self.refutation_uci,
            "fenAfterPlayed": self._replay([self.played_uci]),
            "fenAfterRefutation": (
                self._replay([self.played_uci, self.refutation_uci])
                if self.refutation_uci else None
            ),
        }


@dataclass
class Verdict:
    """How an attempt scored, measured two ways.

    Against the engine's best move, and against the move actually played in the
    game. Both matter, and only using the first is bad teaching: in a sharp
    position one move can be worth 25% more than every other legal move, so
    grading solely on distance-from-best marks a player wrong for finding a move
    that would have saved the game. The drill's real question is "did you avoid
    what you did last time", and a move that recovers most of the damage passes
    even when the engine prefers something else.
    """

    passed: bool
    severity: str              # relative to the engine's best move
    lost_pct: float            # win% behind best
    gained_pct: float          # win% ahead of the move played in the game
    recovered_pct: float       # share of the original damage undone, 0-100
    best_san: str
    best_uci: str
    played_san: str
    your_san: str
    graded_by_engine: bool

    @property
    def headline(self) -> str:
        if self.severity in ("best", "good"):
            return "Best move" if self.severity == "best" else "Good move"
        if self.recovered_pct >= 50:
            return "Better, but not best"
        if self.gained_pct > 2:
            return "Slightly better"
        return "No better than the game"

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "severity": self.severity,
            "headline": self.headline,
            "lostPct": round(self.lost_pct, 1),
            "gainedPct": round(self.gained_pct, 1),
            "recoveredPct": round(self.recovered_pct),
            "bestSan": self.best_san,
            "bestUci": self.best_uci,
            "playedSan": self.played_san,
            "yourSan": self.your_san,
            "gradedByEngine": self.graded_by_engine,
        }


SELECT = """
SELECT n.game_id, n.ply, n.fen_before, n.move_uci, n.san, n.refutation_san,
       n.pattern, n.primary_label, n.primary_detail, n.setup_label,
       n.precursor_fen, n.precursor_move, n.plies_before, n.lost_pct,
       n.refutation_uci,
       coalesce(r.reviews, 0)      AS reviews,
       coalesce(r.due_at, 0.0)     AS due_at
FROM critical_nodes n
LEFT JOIN drill_reviews r ON r.card_id = n.game_id || ':' || CAST(n.ply AS VARCHAR)
WHERE n.pattern IS NOT NULL
  AND NOT coalesce(n.time_pressure, FALSE)
"""


def pick_card(
    store,
    player: str | None = None,
    pattern: str | None = None,
    now: float | None = None,
    ahead: bool = False,
) -> DrillCard | None:
    """Next card: anything due, else the costliest thing never seen.

    By default a card scheduled for the future is not offered, so a session
    ends when the queue is empty -- that is the point of spaced repetition, and
    without it the counters read zero while cards keep arriving. ``ahead=True``
    deliberately drills the schedule early for someone who wants more practice.
    """
    now = time.time() if now is None else now
    sql, params = SELECT, []
    if not ahead:
        sql += " AND coalesce(r.due_at, 0.0) <= ?"
        params.append(now)
    if player:
        named, names = store.is_player("n.mover_name", player)
        sql += f" AND {named}"
        params.extend(names)
    if pattern:
        sql += " AND n.pattern = ?"
        params.append(pattern)
    if not ahead and _new_left(store, player, now) <= 0:
        sql += " AND r.card_id IS NOT NULL"
    # A card that has come due outranks one nobody has seen. Sorting on due_at
    # alone did the opposite: an unseen card counts as due since 1970, so on a
    # real corpus a reviewed card would only return after every new one had been
    # answered, which is to say never.
    sql += """
      ORDER BY CASE WHEN r.card_id IS NOT NULL AND r.due_at <= ? THEN 0
                    WHEN r.card_id IS NULL THEN 1
                    ELSE 2 END,
               coalesce(r.due_at, 0.0) ASC,
               n.lost_pct DESC
      LIMIT 1
    """
    params.append(now)

    row = store.query_one(sql, params)
    if row is None:
        return None
    board = chess.Board(row[2])
    return DrillCard(
        game_id=row[0], ply=row[1], fen=row[2], turn="white" if board.turn else "black",
        played_uci=row[3], played_san=row[4], refutation_san=row[5], pattern=row[6],
        motif_label=row[7], motif_detail=row[8], setup_label=row[9],
        precursor_fen=row[10], precursor_move=row[11], plies_before=row[12],
        lost_pct=row[13], refutation_uci=row[14], reviews=row[15],
    )


def _new_left(store, player: str | None, now: float) -> int:
    """How many unseen cards may still be started today."""
    midnight = time.mktime((*time.localtime(now)[:3], 0, 0, 0, 0, 0, -1))
    where, params = "logged_at >= ?", [midnight]
    if player:
        where += " AND lower(player) = lower(?)"
        params.append(player)
    # Started today means its first ever answer was today.
    row = store.query_one(
        f"""
        SELECT count(*) FROM (
          SELECT card_id, min(logged_at) AS first FROM drill_log GROUP BY card_id
        ) f WHERE f.first >= ? AND f.card_id IN (
          SELECT card_id FROM drill_log WHERE {where})
        """, [midnight, *params])
    return max(0, NEW_PER_DAY - int(row[0] or 0))


def grade(
    fen: str,
    attempt_uci: str,
    played_uci: str,
    analyst: Analyst | None = None,
    nodes: int = GRADE_NODES,
) -> Verdict:
    """Score an attempt. Uses the engine when there is one, falls back when not."""
    board = chess.Board(fen)
    try:
        move = chess.Move.from_uci(attempt_uci)
    except ValueError:
        move = None
    if move is None or move not in board.legal_moves:
        raise ValueError(f"illegal move {attempt_uci!r} in {fen}")

    your_san = board.san(move)

    played_san = your_san
    try:
        played_move = chess.Move.from_uci(played_uci)
        if played_move in board.legal_moves:
            played_san = board.san(played_move)
    except ValueError:
        played_move = None

    if analyst is None:
        # No engine: the only thing we know for certain is which move lost.
        repeated = attempt_uci == played_uci
        return Verdict(
            passed=not repeated,
            severity="blunder" if repeated else "good",
            lost_pct=0.0, gained_pct=0.0, recovered_pct=0.0,
            best_san="", best_uci="",
            played_san=played_san, your_san=your_san,
            graded_by_engine=False,
        )

    lines = analyst.analyse(board, nodes=nodes, multipv=min(6, board.legal_moves.count()))
    if not lines:
        raise RuntimeError("engine returned no lines")

    best = lines[0]
    best_pct = win_pct_for(best.cp, board.turn)
    scored = {ln.move.uci(): win_pct_for(ln.cp, board.turn) for ln in lines}

    def score_of(uci: str, mv: chess.Move) -> float:
        if uci in scored:
            return scored[uci]
        probe = board.copy(stack=False)
        probe.push(mv)
        after = analyst.analyse(probe, nodes=nodes, multipv=1)
        # Opponent is on turn now, so flip back to the solver's perspective.
        return 100.0 - win_pct_for(after[0].cp, probe.turn) if after else 0.0

    your_pct = score_of(attempt_uci, move)
    played_pct = (
        your_pct if attempt_uci == played_uci
        else score_of(played_uci, played_move) if played_move else your_pct
    )

    lost = max(0.0, best_pct - your_pct)
    gained = your_pct - played_pct
    damage = max(0.0, best_pct - played_pct)
    recovered = 100.0 * gained / damage if damage > 0.5 else (100.0 if lost < PASS_TOLERANCE else 0.0)
    recovered = max(0.0, min(100.0, recovered))

    if lost >= 20:
        severity = Severity.BLUNDER.value
    elif lost >= 10:
        severity = Severity.MISTAKE.value
    elif lost >= PASS_TOLERANCE:
        severity = Severity.INACCURACY.value
    elif lost >= 2:
        severity = Severity.GOOD.value
    else:
        severity = Severity.BEST.value

    # Two ways to pass: play a top move, or undo most of the damage you did.
    passed = lost < PASS_TOLERANCE or (recovered >= 50.0 and gained > 2.0)

    return Verdict(
        passed=passed,
        severity=severity,
        lost_pct=lost,
        gained_pct=gained,
        recovered_pct=recovered,
        best_san=board.san(best.move),
        best_uci=best.move.uci(),
        played_san=played_san,
        your_san=your_san,
        graded_by_engine=True,
    )


PIECE_WORD = {
    chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
    chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king",
}


def hint(fen: str, analyst: Analyst | None, nodes: int = 400_000) -> dict:
    """Name the piece that should move, without giving away the square.

    Deliberately partial. A hint that shows the move is just the answer, and a
    card you were shown the answer to has not been recalled -- so this narrows
    the search without collapsing it, and the caller records that help was used.
    """
    board = chess.Board(fen)
    if analyst is None:
        return {"available": False, "reason": "No engine, so no hint is possible."}
    lines = analyst.analyse(board, nodes=nodes, multipv=1)
    if not lines:
        return {"available": False, "reason": "The engine returned nothing here."}
    move = lines[0].move
    piece = board.piece_type_at(move.from_square)
    return {
        "available": True,
        "piece": PIECE_WORD.get(piece, "piece"),
        "isCapture": board.is_capture(move),
        "givesCheck": board.gives_check(move),
    }


def schedule(
    store, card_id: str, passed: bool, now: float | None = None,
    hinted: bool = False, pattern: str | None = None,
    player: str | None = None,
) -> dict:
    """Advance one card's SM-2 state and return when it comes back.

    A card solved with help is not the same as one recalled cold, so a hinted
    pass advances at half the interval rather than the full one.
    """
    now = time.time() if now is None else now
    row = store.query_one(
        "SELECT reviews, ease, interval_days FROM drill_reviews WHERE card_id = ?",
        [card_id],
    )
    reviews, ease, interval = row if row else (0, DEFAULT_EASE, 0.0)

    if passed:
        reviews += 1
        if reviews == 1:
            interval = 1.0
        elif reviews == 2:
            interval = 6.0
        else:
            interval = max(1.0, interval * ease)
        ease = min(3.0, ease + 0.1)
    else:
        # Lapses reset the interval but keep some of the ease you earned.
        reviews = 0
        interval = 0.5
        ease = max(MIN_EASE, ease - 0.2)

    if passed and hinted:
        interval = max(0.5, interval * 0.5)
    due_at = now + interval * DAY
    store.execute(
        """
        INSERT OR REPLACE INTO drill_reviews
            (card_id, reviews, ease, interval_days, due_at, last_at, lapses)
        VALUES (?, ?, ?, ?, ?, ?,
                coalesce((SELECT lapses FROM drill_reviews WHERE card_id = ?), 0)
                + CASE WHEN ? THEN 0 ELSE 1 END)
        """,
        [card_id, reviews, ease, interval, due_at, now, card_id, passed],
    )
    store.log_attempt(card_id, passed, hinted, pattern, player, now)
    return {"reviews": reviews, "ease": round(ease, 2),
            "intervalDays": round(interval, 1), "dueAt": due_at}


def queue_stats(store, player: str | None = None, now: float | None = None) -> dict:
    """How many cards are due, new, and scheduled."""
    now = time.time() if now is None else now
    where = "n.pattern IS NOT NULL AND NOT coalesce(n.time_pressure, FALSE)"
    params: list = []
    if player:
        named, names = store.is_player("n.mover_name", player)
        where += f" AND {named}"
        params.extend(names)
    row = store.query_one(
        f"""
        SELECT count(*),
               sum(CASE WHEN r.card_id IS NULL THEN 1 ELSE 0 END),
               sum(CASE WHEN r.card_id IS NOT NULL AND r.due_at <= ? THEN 1 ELSE 0 END)
        FROM critical_nodes n
        LEFT JOIN drill_reviews r
               ON r.card_id = n.game_id || ':' || CAST(n.ply AS VARCHAR)
        WHERE {where}
        """,
        [now, *params],
    )
    total, unseen, due = row[0] or 0, row[1] or 0, row[2] or 0
    # "New" is what today will offer; the rest are behind it, not lost.
    new = min(unseen, _new_left(store, player, now))
    return {"total": total, "new": new, "due": due, "learning": total - unseen,
            "unseen": unseen, "newPerDay": NEW_PER_DAY}
