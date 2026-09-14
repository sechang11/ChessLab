"""Rule-based detection of tactical motifs created by a single move.

Every detector answers the same question: *what did this move just create that
wasn't there before?* Detectors diff the position before and after, so a pin
that already existed for ten moves isn't re-reported every ply.

Naming follows standard chess vocabulary, because the point of the pipeline is
to hand a player terms they can look up and study, not invented jargon.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import chess

VALUE: dict[int, int] = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20_000,
}

PIECE_NAME: dict[int, str] = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

# Targets below this aren't worth calling a "valuable" target for discoveries.
MINOR = VALUE[chess.KNIGHT]

# Winning a tenth of a pawn in an exchange is not "hanging a piece". Require at
# least a clear pawn before calling something loose, or the label appears on
# almost every capture in the game.
MIN_HANGING_GAIN = 100

_SLIDER_DIRS: dict[int, tuple[tuple[int, int], ...]] = {
    chess.BISHOP: ((1, 1), (1, -1), (-1, 1), (-1, -1)),
    chess.ROOK: ((0, 1), (0, -1), (1, 0), (-1, 0)),
    chess.QUEEN: (
        (1, 1), (1, -1), (-1, 1), (-1, -1),
        (0, 1), (0, -1), (1, 0), (-1, 0),
    ),
}


@dataclass(frozen=True)
class MotifHit:
    """One tactical pattern, located on the board and named."""

    name: str                      # stable key, e.g. "fork"
    label: str                     # display name, e.g. "Royal fork"
    squares: tuple[int, ...]       # the squares that make the pattern
    detail: str = ""               # one-line human explanation
    meta: dict = field(default_factory=dict, compare=False)

    def __str__(self) -> str:
        where = " ".join(chess.square_name(s) for s in self.squares)
        return f"{self.label} [{where}]" + (f" -- {self.detail}" if self.detail else "")


# --------------------------------------------------------------------------
# static exchange evaluation
# --------------------------------------------------------------------------

def _recapture_value(board: chess.Board, target: int) -> int:
    """Value the side to move can win by capturing on ``target``, or 0.

    Standard swap-off with the option to stand pat. Uses legal move generation,
    so pinned defenders correctly don't count as defenders.
    """
    captures = [m for m in board.legal_moves if m.to_square == target]
    if not captures:
        return 0
    victim_piece = board.piece_type_at(target)
    if victim_piece is None:
        return 0
    victim = VALUE[victim_piece]
    move = min(captures, key=lambda m: VALUE[board.piece_type_at(m.from_square)])
    board.push(move)
    try:
        return max(0, victim - _recapture_value(board, target))
    finally:
        board.pop()


def see(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation of a capture, in centipawns for the mover.

    Positive means the exchange sequence wins material.
    """
    if board.is_en_passant(move):
        victim = VALUE[chess.PAWN]
    else:
        captured = board.piece_type_at(move.to_square)
        victim = VALUE[captured] if captured else 0
    probe = board.copy(stack=False)
    probe.push(move)
    return victim - _recapture_value(probe, move.to_square)


def best_capture_see(board: chess.Board, target: int) -> int:
    """Best SEE available to the side to move for capturing on ``target``."""
    best = 0
    for move in board.legal_moves:
        if move.to_square == target:
            best = max(best, see(board, move))
    return best


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def _ray(board: chess.Board, origin: int, df: int, dr: int):
    """Yield (square, piece) along a direction until the board edge."""
    f, r = chess.square_file(origin), chess.square_rank(origin)
    while True:
        f += df
        r += dr
        if not (0 <= f < 8 and 0 <= r < 8):
            return
        sq = chess.square(f, r)
        yield sq, board.piece_at(sq)


def _alignments(board: chess.Board, color: bool) -> dict[tuple[int, int, int], str]:
    """Every pin and skewer ``color`` currently has against the opponent.

    Keyed by (slider square, front square, back square) so the same geometry is
    comparable between two positions.
    """
    found: dict[tuple[int, int, int], str] = {}
    for sq in chess.scan_forward(board.occupied_co[color]):
        ptype = board.piece_type_at(sq)
        dirs = _SLIDER_DIRS.get(ptype)
        if not dirs:
            continue
        for df, dr in dirs:
            front = back = None
            for target, piece in _ray(board, sq, df, dr):
                if piece is None:
                    continue
                if front is None:
                    if piece.color == color:
                        break          # own piece blocks the ray
                    front = (target, piece)
                    continue
                back = (target, piece)
                break
            if front is None or back is None:
                continue
            front_sq, front_piece = front
            back_sq, back_piece = back
            if back_piece.color == color:
                continue               # nothing behind worth winning
            key = (sq, front_sq, back_sq)
            if back_piece.piece_type == chess.KING:
                found[key] = "absolute_pin"
            elif VALUE[back_piece.piece_type] > VALUE[front_piece.piece_type]:
                # The definition of a relative pin is that the shield cannot
                # step aside, so test exactly that: lift the front piece off
                # and see whether what stands behind can then be taken at a
                # profit. The cheaper proxy this replaces -- "the piece behind
                # outvalues the pinner" -- called nearly every slider alignment
                # on the board a pin, at one tagged pin in twenty.
                # ...and restrict it to the shape that is actually taught: a
                # minor piece or pawn shielding a rook or queen, the Bg5-on-Nf6
                # picture. Every slider alignment on the board passes the
                # lift-the-shield test on its own, which is true but useless --
                # it made "pin" the label on a tenth of all positions.
                if (VALUE[back_piece.piece_type] >= VALUE[chess.ROOK]
                        and VALUE[front_piece.piece_type] < VALUE[chess.ROOK]
                        and _wins_material(board, color, back_sq, without=front_sq)):
                    found[key] = "pin"
            elif VALUE[front_piece.piece_type] > VALUE[back_piece.piece_type]:
                # A skewer is only worth the name if what stands behind is
                # worth collecting. Measured against the Lichess puzzle themes,
                # reporting every front-heavier alignment fired ten times more
                # often than real skewers -- most of them a queen shielding a
                # pawn, which nobody would call a skewer.
                worth_taking = (
                    VALUE[back_piece.piece_type] >= MINOR
                    and (not board.is_attacked_by(not color, back_sq)
                         or VALUE[back_piece.piece_type] > VALUE[ptype])
                )
                forced = front_piece.piece_type == chess.KING or (
                    board.is_attacked_by(color, front_sq)
                    and VALUE[front_piece.piece_type] > VALUE[ptype]
                )
                if worth_taking and forced:
                    found[key] = "skewer"
    return found


def _wins_material(
    board: chess.Board, color: bool, target: int, without: int | None = None
) -> bool:
    """Would ``color`` come out ahead by taking on ``target``?

    Written as its own helper because the question keeps coming up from the
    wrong side of the move -- the board reports the opponent to play, so the
    turn has to be borrowed before an exchange can be evaluated at all.
    ``without`` lifts a piece off first, which is how a pin gets tested: the
    shield is removed and the square behind it is priced.
    """
    probe = board.copy(stack=False)
    if without is not None:
        probe.remove_piece_at(without)
    probe.turn = color
    probe.ep_square = None
    return best_capture_see(probe, target) > 0


def _valuable_attacks(
    board: chess.Board, color: bool, exclude: int
) -> set[tuple[int, int]]:
    """(attacker, target) pairs where ``color`` hits a worthwhile enemy piece."""
    pairs: set[tuple[int, int]] = set()
    for sq in chess.scan_forward(board.occupied_co[color]):
        if sq == exclude:
            continue
        for target in board.attacks(sq):
            piece = board.piece_at(target)
            if piece and piece.color != color and VALUE[piece.piece_type] >= MINOR:
                pairs.add((sq, target))
    return pairs


# --------------------------------------------------------------------------
# detectors
# --------------------------------------------------------------------------

def detect_fork(before: chess.Board, move: chess.Move, after: chess.Board) -> list[MotifHit]:
    """One piece attacking two or more things it can profitably take."""
    sq = move.to_square
    piece = after.piece_at(sq)
    if piece is None:
        return []
    mover, victim_color = piece.color, not piece.color

    targets: list[int] = []
    for target in after.attacks(sq):
        tp = after.piece_at(target)
        if tp is None or tp.color != victim_color:
            continue
        if tp.piece_type == chess.KING:
            targets.append(target)
            continue
        defended = after.is_attacked_by(victim_color, target)
        if VALUE[tp.piece_type] > VALUE[piece.piece_type] or not defended:
            targets.append(target)

    if len(targets) < 2:
        return []

    # A fork that just hangs the forking piece for nothing isn't a fork.
    probe = after.copy(stack=False)
    probe.turn = victim_color
    if best_capture_see(probe, sq) > 0 and chess.KING not in {
        after.piece_type_at(t) for t in targets
    }:
        return []

    kinds = {after.piece_type_at(t) for t in targets}
    if chess.KING in kinds and chess.QUEEN in kinds:
        label = "Royal fork"
    elif chess.KING in kinds:
        label = f"{PIECE_NAME[piece.piece_type].capitalize()} fork with check"
    else:
        label = f"{PIECE_NAME[piece.piece_type].capitalize()} fork"

    hit_names = ", ".join(
        f"{PIECE_NAME[after.piece_type_at(t)]} on {chess.square_name(t)}" for t in targets
    )
    return [
        MotifHit(
            name="fork",
            label=label,
            squares=(sq, *targets),
            detail=f"{PIECE_NAME[piece.piece_type]} on {chess.square_name(sq)} hits {hit_names}",
            meta={"forker": piece.piece_type, "targets": sorted(targets)},
        )
    ]


def detect_alignments(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """Pins and skewers that this move created."""
    mover = before.turn
    was = _alignments(before, mover)
    now = _alignments(after, mover)

    hits: list[MotifHit] = []
    for key, kind in now.items():
        if was.get(key) == kind:
            continue
        slider, front, back = key
        front_name = PIECE_NAME[after.piece_type_at(front)]
        back_name = PIECE_NAME[after.piece_type_at(back)]
        if kind == "absolute_pin":
            label, detail = (
                "Absolute pin",
                f"{front_name} on {chess.square_name(front)} cannot move -- king behind it",
            )
        elif kind == "pin":
            label, detail = (
                "Relative pin",
                f"{front_name} on {chess.square_name(front)} shields the "
                f"{back_name} on {chess.square_name(back)}",
            )
        else:
            label, detail = (
                "Skewer",
                f"{front_name} on {chess.square_name(front)} must move and "
                f"exposes the {back_name} behind it",
            )
        hits.append(
            MotifHit(
                name=kind,
                label=label,
                squares=(slider, front, back),
                detail=detail,
            )
        )

    # A pin rarely wins anything on the ply it appears; it pays off a move or
    # two later, when a second attacker arrives or the piece that cannot run is
    # simply taken. Reporting only the moment the geometry showed up missed
    # most of the pin puzzles in the Lichess database, because a puzzle starts
    # where the pin gets cashed in, not where it was set up.
    for key, kind in was.items():
        if kind not in ("pin", "absolute_pin"):
            continue
        slider, front, back = key
        pinned = before.piece_at(front)
        if pinned is None or VALUE[pinned.piece_type] < MINOR:
            continue
        name = PIECE_NAME[pinned.piece_type]
        where = chess.square_name(front)
        if (now.get(key) == kind
                and front in after.attacks(move.to_square)
                and front not in before.attacks(move.from_square)
                and _wins_material(after, mover, front)):
            label = "Piling on a pin"
            detail = f"a second attacker joins the pinned {name} on {where}"
        else:
            continue
        hits.append(
            MotifHit(name=kind, label=label, squares=(slider, front, back),
                     detail=detail)
        )
    return hits


def detect_discovery(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """Attacks unmasked by the moving piece stepping out of a line."""
    mover = before.turn
    was = _valuable_attacks(before, mover, exclude=move.from_square)
    now = _valuable_attacks(after, mover, exclude=move.to_square)
    revealed = now - was
    if not revealed:
        return []

    hits: list[MotifHit] = []
    if after.is_check():
        checkers = after.checkers()
        if move.to_square not in checkers:
            giver = next(iter(checkers), None)
            if giver is not None:
                hits.append(
                    MotifHit(
                        name="discovered_check",
                        label="Discovered check",
                        squares=(move.from_square, move.to_square, giver),
                        detail=(
                            f"moving off {chess.square_name(move.from_square)} "
                            f"unmasked the {PIECE_NAME[after.piece_type_at(giver)]} "
                            f"on {chess.square_name(giver)}"
                        ),
                    )
                )
    already_checking = {h.squares[2] for h in hits if h.name == "discovered_check"}
    for attacker, target in sorted(revealed):
        if attacker == move.to_square or attacker in already_checking:
            continue
        hits.append(
            MotifHit(
                name="discovered_attack",
                label="Discovered attack",
                squares=(move.from_square, attacker, target),
                detail=(
                    f"{PIECE_NAME[after.piece_type_at(attacker)]} on "
                    f"{chess.square_name(attacker)} now hits the "
                    f"{PIECE_NAME[after.piece_type_at(target)]} on {chess.square_name(target)}"
                ),
            )
        )
    return hits


def detect_hanging(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """Pieces the mover just left en prise. ``after`` is the opponent's turn."""
    mover = before.turn
    hits: list[MotifHit] = []
    for sq in chess.scan_forward(after.occupied_co[mover]):
        piece = after.piece_at(sq)
        if piece.piece_type in (chess.KING, chess.PAWN):
            # A loose pawn is not what anyone means by a hanging piece, and
            # there is one on nearly every board -- including them made this
            # the noisiest detector by a wide margin.
            continue
        gain = best_capture_see(after, sq)
        if gain < MIN_HANGING_GAIN:
            continue
        # Hanging means unprotected. A defended piece that still loses an
        # exchange is a bad trade, which is worth flagging only when the loss
        # is a whole piece rather than a pawn or two.
        if after.is_attacked_by(mover, sq) and gain < MINOR:
            continue
        # Only report it if it wasn't already hanging before the move.
        probe = before.copy(stack=False)
        probe.turn = not mover
        if best_capture_see(probe, sq) > 0 and sq != move.to_square:
            continue
        hits.append(
            MotifHit(
                name="hanging_piece",
                label="Hanging piece",
                squares=(sq,),
                detail=(
                    f"{PIECE_NAME[piece.piece_type]} on {chess.square_name(sq)} "
                    f"can be won for {gain / 100:.1f} pawns"
                ),
                meta={"gain_cp": gain},
            )
        )
    return hits


def detect_trapped(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """An enemy piece this move leaves with no square that does not lose it.

    Framed around the move that springs the trap rather than the one that walks
    into it. A bishop on h4 is not trapped when it arrives; it is trapped when
    ...g5 takes the last flight square away, and that is the move worth
    studying. Measured against the Lichess puzzle themes the other framing
    caught 5% of trapped-piece puzzles, because at the moment of the losing
    move the piece is usually not even attacked yet.
    """
    victim = after.turn
    if after.is_check():
        # Every reply is forced by the check, so no individual piece's freedom
        # can be judged -- a check makes the whole army look immobile.
        return []

    taker = after.copy(stack=False)
    taker.turn = not victim
    taker.ep_square = None

    hits: list[MotifHit] = []
    for sq in chess.scan_forward(after.occupied_co[victim]):
        piece = after.piece_at(sq)
        if piece.piece_type in (chess.KING, chess.PAWN):
            continue
        if VALUE[piece.piece_type] < MINOR:
            continue
        if not after.is_attacked_by(not victim, sq):
            continue
        # Standing still has to actually cost material, or the piece is merely
        # attacked and adequately defended, which is most pieces most of the time.
        if best_capture_see(taker, sq) <= 0:
            continue

        safe = False
        for m in after.legal_moves:
            if m.from_square != sq:
                continue
            captured = after.piece_at(m.to_square)
            won = VALUE[captured.piece_type] if captured else 0
            trial = after.copy(stack=False)
            trial.push(m)
            # Running to a square where it gets taken is still an escape if it
            # grabbed enough on the way -- a bishop that dies for a rook is a
            # trade, not a trap.
            if won - max(best_capture_see(trial, m.to_square), 0) >= 0:
                safe = True
                break
        if safe:
            continue

        hits.append(
            MotifHit(
                name="trapped_piece",
                label="Trapped piece",
                squares=(sq,),
                detail=(
                    f"{PIECE_NAME[piece.piece_type]} on {chess.square_name(sq)} "
                    "is attacked and has no square left that saves it"
                ),
            )
        )
    return hits


def detect_back_rank(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """A boxed-in king on the back rank, with a heavy piece able to reach it.

    Only the side being played *against* is considered. Every detector here
    answers "what did this move create for the mover", so reporting the mover's
    own weak back rank would attach White's liability to a Black mistake -- and
    since this fires on a standing shape rather than an event, it would do so on
    almost every move of almost every game.
    """
    mover = before.turn
    hits: list[MotifHit] = []
    for color in (not mover,):
        king = after.king(color)
        if king is None:
            continue
        home = 0 if color == chess.WHITE else 7
        if chess.square_rank(king) != home:
            continue

        step = 1 if color == chess.WHITE else -1
        boxed = True
        for df in (-1, 0, 1):
            f = chess.square_file(king) + df
            if not 0 <= f < 8:
                continue
            front = chess.square(f, home + step)
            piece = after.piece_at(front)
            if piece is None or piece.color != color or piece.piece_type != chess.PAWN:
                boxed = False
                break
        if not boxed:
            continue

        # A shape is not a threat until something can actually get there. Ask
        # whether a rook or queen could land on that back rank right now.
        probe = after.copy(stack=False)
        probe.turn = mover
        if probe.is_check():
            continue
        reachable = any(
            chess.square_rank(m.to_square) == home
            and probe.piece_type_at(m.from_square) in (chess.ROOK, chess.QUEEN)
            for m in probe.legal_moves
        )
        if not reachable:
            continue
        hits.append(
            MotifHit(
                name="back_rank_weakness",
                label="Back-rank weakness",
                squares=(king,),
                detail=(
                    f"{'White' if color else 'Black'} king on "
                    f"{chess.square_name(king)} has no luft"
                ),
                meta={"color": color},
            )
        )
    return hits


def detect_overload(
    before: chess.Board, move: chess.Move, after: chess.Board
) -> list[MotifHit]:
    """A defender that is the only guard of two or more attacked pieces."""
    mover = before.turn
    opponent = not mover
    duties: dict[int, list[int]] = {}
    for sq in chess.scan_forward(after.occupied_co[mover]):
        piece = after.piece_at(sq)
        if piece.piece_type == chess.KING:
            continue
        if not after.is_attacked_by(opponent, sq):
            continue
        defenders = list(chess.scan_forward(after.attackers_mask(mover, sq)))
        if len(defenders) == 1:
            duties.setdefault(defenders[0], []).append(sq)

    hits: list[MotifHit] = []
    for defender, guarded in duties.items():
        if len(guarded) < 2:
            continue
        names = ", ".join(chess.square_name(s) for s in guarded)
        hits.append(
            MotifHit(
                name="overloaded_defender",
                label="Overloaded defender",
                squares=(defender, *guarded),
                detail=(
                    f"{PIECE_NAME[after.piece_type_at(defender)]} on "
                    f"{chess.square_name(defender)} is the only guard of {names}"
                ),
            )
        )
    return hits


DETECTORS = (
    detect_fork,
    detect_alignments,
    detect_discovery,
    detect_hanging,
    detect_trapped,
    detect_back_rank,
    detect_overload,
)


def detect_all(board: chess.Board, move: chess.Move) -> list[MotifHit]:
    """Every motif ``move`` creates, from the perspective of the side moving."""
    after = board.copy(stack=False)
    after.push(move)
    hits: list[MotifHit] = []
    for detector in DETECTORS:
        hits.extend(detector(board, move, after))
    return hits
