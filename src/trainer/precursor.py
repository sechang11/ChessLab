"""Find the move that set up a tactic, not the one that fell for it.

The move that loses to a fork is usually not the interesting move. The
interesting move is three or four plies earlier, when the king and queen first
landed on a shared knight orbit, or when the last defender of a square walked
away. By then the loss was latent -- the player just hadn't been shown the bill.

Two independent methods, because they answer different questions:

  geometric  -- *why*: the enabling shape, named in ordinary chess vocabulary
                ("king and queen on a shared knight orbit"). No engine needed.
  narrowing  -- *when*: the ply at which the number of non-losing moves
                collapsed. Engine-driven, works for tactics with no clean
                geometric signature.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import chess

from .engine import Analyst
from .evalscale import win_pct_for
from .motifs import PIECE_NAME, VALUE, MotifHit

# How far back to look for the setup. Beyond ~7 full moves the causal link gets
# too weak to teach from.
DEFAULT_LOOKBACK = 14

# A move is "safe" if it costs less than this many win percentage points.
SAFE_TOLERANCE = 5.0


@dataclass(frozen=True)
class Precondition:
    """A named geometric shape that makes a specific tactic possible."""

    key: str
    label: str
    test: Callable[[chess.Board], bool]


@dataclass(frozen=True)
class Precursor:
    """The move that created the conditions for a later tactic."""

    ply: int                    # ply of the move that created the shape
    move: chess.Move
    fen: str                    # position before that move
    by_victim: bool             # True if the eventual victim played it
    setup_key: str
    setup_label: str
    motif_label: str
    plies_before: int           # how far ahead of the blunder this was
    method: str                 # "geometric" or "narrowing"

    @property
    def pattern(self) -> str:
        """The teachable unit: the shape, then the punishment."""
        return f"{self.setup_label} -> {self.motif_label}"


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def orbit_squares(
    board: chess.Board, piece_type: int, color: bool, targets: tuple[int, ...]
) -> set[int]:
    """Squares from which a ``piece_type`` would attack every one of ``targets``.

    For knights this is pure geometry. For sliders it depends on what is in the
    way, so the real board occupancy is used.
    """
    if not targets:
        return set()

    if piece_type == chess.KNIGHT:
        mask = chess.BB_ALL
        for t in targets:
            mask &= chess.BB_KNIGHT_ATTACKS[t]
        return set(chess.scan_forward(mask))

    probe = board.copy(stack=False)
    piece = chess.Piece(piece_type, color)
    out: set[int] = set()
    for sq in chess.SQUARES:
        if probe.piece_at(sq) is not None:
            continue
        probe.set_piece_at(sq, piece)
        attacks = probe.attacks(sq)
        probe.remove_piece_at(sq)
        if all(t in attacks for t in targets):
            out.add(sq)
    return out


def aligned(board: chess.Board, a: int, b: int, max_blockers: int = 1) -> bool:
    """True if two squares share a rank, file or diagonal with few pieces between."""
    if a == b or not int(chess.ray(a, b)):
        return False
    between = int(chess.between(a, b))
    return chess.popcount(between & board.occupied) <= max_blockers


def _squares_of(board: chess.Board, color: bool, piece_type: int) -> list[int]:
    return list(board.pieces(piece_type, color))


def loose_pieces(board: chess.Board, color: bool) -> list[int]:
    """Undefended non-pawn pieces. John Nunn's LPDO: loose pieces drop off."""
    out = []
    for sq in chess.scan_forward(board.occupied_co[color]):
        piece = board.piece_at(sq)
        if piece.piece_type in (chess.KING, chess.PAWN):
            continue
        if not board.is_attacked_by(color, sq):
            out.append(sq)
    return out


# --------------------------------------------------------------------------
# preconditions per motif family
# --------------------------------------------------------------------------

def precondition_for(
    motif: MotifHit, board_after: chess.Board, victim: bool
) -> Precondition | None:
    """Build the testable shape that made ``motif`` possible, if there is one."""

    if motif.name == "fork":
        forker = motif.meta.get("forker")
        targets = tuple(motif.meta.get("targets", ()))
        if forker is None or len(targets) < 2:
            return None
        types = tuple(sorted(
            board_after.piece_type_at(t) for t in targets
            if board_after.piece_type_at(t) is not None
        ))
        if len(types) < 2:
            return None
        names = " and ".join(PIECE_NAME[t] for t in types)
        forker_name = PIECE_NAME[forker]

        def test(board: chess.Board, _t=types, _f=forker, _v=victim) -> bool:
            groups = [_squares_of(board, _v, pt) for pt in _t]
            if any(not g for g in groups):
                return False
            for a in groups[0]:
                for b in groups[1]:
                    if a != b and orbit_squares(board, _f, not _v, (a, b)):
                        return True
            return False

        return Precondition(
            key=f"orbit:{forker_name}:{'+'.join(PIECE_NAME[t] for t in types)}",
            label=f"{names.capitalize()} on a shared {forker_name} orbit",
            test=test,
        )

    if motif.name in ("pin", "absolute_pin", "skewer"):
        if len(motif.squares) < 3:
            return None
        _, front, back = motif.squares[:3]
        front_type = board_after.piece_type_at(front)
        back_type = board_after.piece_type_at(back)
        if front_type is None or back_type is None:
            return None
        names = f"{PIECE_NAME[front_type]} and {PIECE_NAME[back_type]}"

        def test(board: chess.Board, _ft=front_type, _bt=back_type, _v=victim) -> bool:
            for a in _squares_of(board, _v, _ft):
                for b in _squares_of(board, _v, _bt):
                    if a != b and aligned(board, a, b):
                        return True
            return False

        return Precondition(
            key=f"line:{PIECE_NAME[front_type]}+{PIECE_NAME[back_type]}",
            label=f"{names.capitalize()} on the same line",
            test=test,
        )

    if motif.name == "hanging_piece":
        target = motif.squares[0]
        ptype = board_after.piece_type_at(target)
        if ptype is None:
            return None

        def test(board: chess.Board, _pt=ptype, _v=victim) -> bool:
            return any(
                board.piece_type_at(sq) == _pt for sq in loose_pieces(board, _v)
            )

        return Precondition(
            key=f"loose:{PIECE_NAME[ptype]}",
            label=f"Undefended {PIECE_NAME[ptype]} (loose piece)",
            test=test,
        )

    if motif.name == "back_rank_weakness":
        def test(board: chess.Board, _v=victim) -> bool:
            king = board.king(_v)
            if king is None:
                return False
            home = 0 if _v == chess.WHITE else 7
            if chess.square_rank(king) != home:
                return False
            step = 1 if _v == chess.WHITE else -1
            for df in (-1, 0, 1):
                f = chess.square_file(king) + df
                if not 0 <= f < 8:
                    continue
                piece = board.piece_at(chess.square(f, home + step))
                if piece is None or piece.color != _v or piece.piece_type != chess.PAWN:
                    return False
            return True

        return Precondition(
            key="no_luft",
            label="King boxed in with no luft",
            test=test,
        )

    return None


# --------------------------------------------------------------------------
# geometric search
# --------------------------------------------------------------------------

def find_geometric_precursor(
    states: list[chess.Board],
    moves: list[chess.Move],
    blunder_ply: int,
    motif: MotifHit,
    board_after: chess.Board,
    victim: bool,
    lookback: int = DEFAULT_LOOKBACK,
) -> Precursor | None:
    """Walk back to the ply where the enabling shape first appeared.

    ``states[i]`` is the position before ``moves[i]``. Returns the move that
    created the shape, which is the one actually worth showing the player.
    """
    cond = precondition_for(motif, board_after, victim)
    if cond is None:
        return None

    floor = max(0, blunder_ply - lookback)
    earliest = None
    for ply in range(blunder_ply, floor - 1, -1):
        if cond.test(states[ply]):
            earliest = ply
        else:
            break

    # The shape has to have been created inside the window to be attributable.
    if earliest is None or earliest == 0 or earliest > blunder_ply:
        return None
    if earliest == floor and floor > 0:
        return None                      # shape predates the window; can't attribute

    creator = earliest - 1
    return Precursor(
        ply=creator,
        move=moves[creator],
        fen=states[creator].fen(),
        by_victim=(states[creator].turn == victim),
        setup_key=cond.key,
        setup_label=cond.label,
        motif_label=motif.label,
        plies_before=blunder_ply - creator,
        method="geometric",
    )


# --------------------------------------------------------------------------
# engine-driven narrowing search
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Criticality:
    """How forgiving a position is for the side to move."""

    best_pct: float
    safe_moves: int
    considered: int
    gap: float                  # win% between best and second-best

    @property
    def only_move(self) -> bool:
        return self.considered > 1 and self.safe_moves <= 1


def criticality(
    analyst: Analyst,
    board: chess.Board,
    depth: int = 14,
    multipv: int = 6,
    tolerance: float = SAFE_TOLERANCE,
) -> Criticality | None:
    """Count how many of the top moves keep the position roughly intact.

    A position where one move holds and everything else loses is worth far more
    as a drill than one where half the legal moves are fine.
    """
    lines = analyst.analyse(board, depth=depth, multipv=multipv)
    if not lines:
        return None
    pcts = [win_pct_for(ln.cp, board.turn) for ln in lines]
    best = pcts[0]
    safe = sum(1 for p in pcts if best - p <= tolerance)
    gap = best - pcts[1] if len(pcts) > 1 else 0.0
    return Criticality(best_pct=best, safe_moves=safe, considered=len(pcts), gap=gap)


def find_narrowing_precursor(
    analyst: Analyst,
    states: list[chess.Board],
    moves: list[chess.Move],
    blunder_ply: int,
    victim: bool,
    lookback: int = 8,
    depth: int = 14,
) -> Precursor | None:
    """Find where the victim's supply of safe moves collapsed.

    Only the victim's own plies are examined -- the opponent narrowing your
    options is chess, not a mistake you made.
    """
    floor = max(1, blunder_ply - lookback)
    plies = [p for p in range(floor, blunder_ply + 1) if states[p].turn == victim]
    if len(plies) < 2:
        return None

    counts: list[tuple[int, int]] = []
    for ply in plies:
        crit = criticality(analyst, states[ply], depth=depth)
        if crit is None:
            continue
        counts.append((ply, crit.safe_moves))
    if len(counts) < 2:
        return None

    # Biggest drop in safe-move count between consecutive turns of the victim.
    worst_drop, worst_at = 0, None
    for (_, before), (ply, after) in zip(counts, counts[1:]):
        drop = before - after
        if drop > worst_drop:
            worst_drop, worst_at = drop, ply
    if worst_at is None or worst_drop < 2:
        return None

    creator = worst_at - 1
    if creator < 0:
        return None
    return Precursor(
        ply=creator,
        move=moves[creator],
        fen=states[creator].fen(),
        by_victim=(states[creator].turn == victim),
        setup_key="narrowing",
        setup_label=f"Safe options collapsed ({worst_drop} fewer)",
        motif_label="later loss",
        plies_before=blunder_ply - creator,
        method="narrowing",
    )
