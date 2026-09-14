"""Pawn-structure features, computed from a position alone.

Module 5 of the course teaches judgement -- isolated pawns, holes, outposts, bad
bishops -- and prose about a hole is worth very little without a board showing
one. These detectors exist so those diagrams can be *mined* from real master
games rather than drawn from memory, which is the same discipline the motif
examples and the endgame library are held to, and for the same reason: three of
eleven hand-written endgame diagrams were wrong.

Everything here is decided by pawns and piece placement, with no engine
involved. A structural feature is not an evaluation -- an isolated pawn is a
fact about the position, not a claim that someone is worse -- so there is
nothing for a search to confirm. That makes these cheap enough to run over
hundreds of thousands of games.
"""

from __future__ import annotations

import chess

# A structural feature only teaches anything in the middlegame. Before this
# many pieces have left, everything is still opening theory; after it, an
# isolated pawn is an endgame subject rather than a structural one.
MIN_PIECES = 18
MAX_PIECES = 28


def _pawn_files(board: chess.Board, colour: bool) -> dict[int, list[int]]:
    """file index -> the ranks that colour has a pawn on."""
    out: dict[int, list[int]] = {}
    for square in board.pieces(chess.PAWN, colour):
        out.setdefault(chess.square_file(square), []).append(chess.square_rank(square))
    return out


def isolated_pawns(board: chess.Board, colour: bool) -> list[int]:
    """Pawns with no friendly pawn on either adjacent file.

    The classic weakness: nothing can ever defend it except pieces, and the
    square in front of it is permanently available to the other side.
    """
    files = _pawn_files(board, colour)
    found = []
    for square in board.pieces(chess.PAWN, colour):
        file = chess.square_file(square)
        if not any(f in files for f in (file - 1, file + 1)):
            found.append(square)
    return found


def doubled_pawns(board: chess.Board, colour: bool) -> list[int]:
    """Every pawn sharing a file with another of its own."""
    files = _pawn_files(board, colour)
    return [
        square for square in board.pieces(chess.PAWN, colour)
        if len(files.get(chess.square_file(square), [])) > 1
    ]


def backward_pawns(board: chess.Board, colour: bool) -> list[int]:
    """Pawns left behind their neighbours, with the square ahead controlled.

    Backward is not simply "furthest back": it needs the pawn unable to advance
    without being taken, which is what makes it a lasting target rather than a
    tempo away from fine.
    """
    files = _pawn_files(board, colour)
    forward = 1 if colour == chess.WHITE else -1
    found = []
    for square in board.pieces(chess.PAWN, colour):
        file, rank = chess.square_file(square), chess.square_rank(square)
        # No friendly pawn alongside that is level with it or further back --
        # so none can ever come up to defend it.
        supported = False
        for neighbour in (file - 1, file + 1):
            for other in files.get(neighbour, []):
                if (other <= rank) if colour == chess.WHITE else (other >= rank):
                    supported = True
        if supported:
            continue
        ahead = chess.square(file, rank + forward)
        if not (0 <= rank + forward <= 7):
            continue
        # And the square it wants is held by a pawn, not merely attacked.
        holders = board.attackers(not colour, ahead)
        if any(board.piece_type_at(s) == chess.PAWN for s in holders):
            found.append(square)
    return found


def _pawn_can_ever_attack(board: chess.Board, colour: bool, square: int) -> bool:
    """Could a pawn of `colour` ever come to attack this square?

    Not "does one attack it now": a pawn two ranks behind on an adjacent file
    can advance and cover it, which is precisely why it is not a hole.
    """
    files = _pawn_files(board, colour)
    file, rank = chess.square_file(square), chess.square_rank(square)
    for neighbour in (file - 1, file + 1):
        for pawn_rank in files.get(neighbour, []):
            if colour == chess.WHITE and pawn_rank < rank:
                return True
            if colour == chess.BLACK and pawn_rank > rank:
                return True
    return False


def holes(board: chess.Board, colour: bool) -> list[int]:
    """Empty squares in `colour`'s own half its pawns can never attack again.

    A hole is defined by what is *missing*: once the pawns on both adjacent
    files have gone past, nothing can ever challenge a piece standing there.

    The ranks are side-relative. A square White's pawns cannot cover is only a
    hole in White's position if it is somewhere Black can actually use -- the
    first version searched the same ranks for both colours and cheerfully
    reported d3 and d4 as holes in *Black's* camp.
    """
    ranks = range(1, 4) if colour == chess.WHITE else range(4, 7)
    return [
        square
        for file in range(8)
        for rank in ranks
        for square in [chess.square(file, rank)]
        if board.piece_at(square) is None
        and not _pawn_can_ever_attack(board, colour, square)
    ]


def outposts(board: chess.Board, colour: bool) -> list[int]:
    """Knights standing on a hole in the opponent's camp, defended by a pawn.

    The positive counterpart to a hole, and the reason holes matter: a knight
    that cannot be chased is worth more than the table says.
    """
    found = []
    for square in board.pieces(chess.KNIGHT, colour):
        rank = chess.square_rank(square)
        # In their half, and never challengeable by a pawn. `holes` cannot be
        # reused here: it only reports *empty* squares, and the whole point of
        # an outpost is that the knight is already standing on one.
        in_their_half = rank >= 4 if colour == chess.WHITE else rank <= 3
        if not in_their_half:
            continue
        if _pawn_can_ever_attack(board, not colour, square):
            continue
        supporters = board.attackers(colour, square)
        if any(board.piece_type_at(s) == chess.PAWN for s in supporters):
            found.append(square)
    return found


def bad_bishops(board: chess.Board, colour: bool) -> list[int]:
    """Bishops with most of their own pawns on their own colour.

    The bishop is not bad because it is a bishop; it is bad because its own
    pawns stand on the squares it needs. Four or more is where it starts to
    bite.
    """
    found = []
    for square in board.pieces(chess.BISHOP, colour):
        light = chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[square]
        blockers = 0
        for pawn in board.pieces(chess.PAWN, colour):
            pawn_light = chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[pawn]
            if bool(pawn_light) == bool(light):
                blockers += 1
        if blockers >= 4:
            found.append(square)
    return found


FEATURES = {
    "isolated": isolated_pawns,
    "doubled": doubled_pawns,
    "backward": backward_pawns,
    "hole": holes,
    "outpost": outposts,
    "bad-bishop": bad_bishops,
}


def describe(board: chess.Board, name: str, colour: bool, squares: list[int]) -> str:
    """One line naming what is on the board, for the diagram caption."""
    side = "White" if colour == chess.WHITE else "Black"
    where = ", ".join(chess.square_name(s) for s in sorted(squares)[:3])
    return {
        "isolated": f"{side}'s isolated pawn on {where}",
        "doubled": f"{side}'s doubled pawns on {where}",
        "backward": f"{side}'s backward pawn on {where}",
        "hole": f"A hole in {side}'s camp on {where}",
        "outpost": f"{side}'s knight on an outpost at {where}",
        "bad-bishop": f"{side}'s bishop hemmed in by its own pawns, on {where}",
    }[name]


def _teachable(name: str, colour: bool, squares: list[int]) -> bool:
    """Is this a good *picture* of the feature, as opposed to an instance of it?

    Kept apart from the detectors on purpose. `holes` correctly reports d2 as a
    square White's pawns can never cover; nobody has ever lost a game to it,
    and a diagram captioned "a hole on d2" teaches the reader the wrong thing
    about what a hole is for. The detector answers *is this one*; this answers
    *is this worth showing*, and conflating them produces technically correct
    material that nobody learns from.
    """
    ranks = [chess.square_rank(s) for s in squares]
    files = [chess.square_file(s) for s in squares]
    if name == "hole":
        # The squares an enemy piece would actually want: ranks 3-4 for White,
        # 5-6 for Black. Deeper than that and it is unreachable; shallower and
        # it is the back rank.
        want = range(2, 4) if colour == chess.WHITE else range(4, 6)
        # And on a file an enemy piece can use. A hole on a6 is a fact; a hole
        # on d5 is a plan.
        return all(r in want for r in ranks) and all(2 <= f <= 5 for f in files)
    if name == "outpost":
        # A knight on the fifth or sixth. On the seventh it is usually a raider
        # that is about to be trapped, which is a different lesson.
        want = range(4, 6) if colour == chess.WHITE else range(2, 4)
        # Never the rim. A knight on h3 is the stock example of a *bad* knight,
        # and captioning one "an outpost" teaches the reverse of the lesson.
        return all(r in want for r in ranks) and all(2 <= f <= 5 for f in files)
    if name == "isolated":
        # The isolated queen's pawn and its neighbours. An isolated a-pawn is
        # a real isolated pawn and a terrible illustration of one.
        return all(2 <= f <= 5 for f in files)
    if name == "backward":
        # In its own half, where a backward pawn is a target rather than a
        # curiosity.
        return (all((r <= 3) if colour == chess.WHITE else (r >= 4) for r in ranks)
                and all(1 <= f <= 6 for f in files))
    return True


def clean_example(board: chess.Board, name: str, colour: bool) -> list[int] | None:
    """Squares for this feature, but only when the diagram would be clear.

    One instance, not five: a position with three isolated pawns teaches what
    a mess looks like rather than what an isolated pawn is.
    """
    pieces = chess.popcount(board.occupied)
    if not MIN_PIECES <= pieces <= MAX_PIECES:
        return None
    squares = FEATURES[name](board, colour)
    if not squares:
        return None
    if name in ("isolated", "backward", "outpost", "bad-bishop") and len(squares) > 1:
        return None
    if name == "hole" and not 1 <= len(squares) <= 2:
        return None
    if name == "doubled" and len(squares) != 2:
        return None
    if not _teachable(name, colour, squares):
        return None
    return squares
