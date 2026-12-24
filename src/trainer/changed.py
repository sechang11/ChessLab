"""What the other side's last move changed, in words.

The question a stronger player asks before looking for a move is not "is there a
tactic?" but "what is different now?". A pawn step opens a diagonal, a piece
leaves and something it was holding is loose, a quiet move is suddenly aimed at
your queen. All of that is on the board and none of it needs calculating, which
is what makes it trainable -- and why this is worked out from attacks and
defenders alone, with no engine to say whether it matters.

It only ever reports what is true of the position. Whether to act on it is the
part being practised.
"""

from __future__ import annotations

import chess

from .motifs import see

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
         chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
LIMIT = 4
# Below a pawn, a "winning" capture is a bishop for a knight.
A_PAWN = 90
# Anything weighing this much is a capture to consider or a threat to answer.
LOUD = 100


def _name(board: chess.Board, square: int) -> str:
    return f"{chess.piece_name(board.piece_type_at(square))} on {chess.square_name(square)}"


def _line(a: int, b: int) -> str:
    """"e-file", "4th rank" or "b7-g2 diagonal", or "" if they share none."""
    if chess.square_file(a) == chess.square_file(b):
        return f"{chess.FILE_NAMES[chess.square_file(a)]}-file"
    if chess.square_rank(a) == chess.square_rank(b):
        rank = chess.square_rank(a) + 1
        return f"{rank}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(rank, 'th') } rank"
    if abs(chess.square_file(a) - chess.square_file(b)) == \
            abs(chess.square_rank(a) - chess.square_rank(b)):
        return f"{chess.square_name(a)}–{chess.square_name(b)} diagonal"
    return ""


def _worth_taking(board: chess.Board, attacker: int, target: int) -> bool:
    """Would this capture win something, once the exchange has played out?"""
    move = chess.Move(attacker, target)
    if board.piece_type_at(attacker) == chess.PAWN and \
            chess.square_rank(target) in (0, 7):
        move.promotion = chess.QUEEN
    return move in board.legal_moves and see(board, move) >= A_PAWN


def what_changed(before: chess.Board, move: chess.Move) -> list[str]:
    """Up to four plain sentences, most valuable first. Written to the side on move.

    ``before`` is the position the last move was played in; ``move`` is that
    move. An empty list means nothing was opened, loosened or attacked -- which
    is an answer too, and the right one more often than not.
    """
    return [text for _, text in _changes(before, move)[:LIMIT]]


def is_loud(before: chess.Board, move: chess.Move) -> bool:
    """Does the last move leave something to take, or something to save?

    An engine may be indifferent between four ways of moving an attacked queen,
    but no player would call that position quiet, and they would be right.
    """
    return any(weight >= LOUD for weight, _ in _changes(before, move))


def _changes(before: chess.Board, move: chess.Move) -> list[tuple[float, str]]:
    after = before.copy(stack=False)
    after.push(move)
    you, them = after.turn, not after.turn
    found: list[tuple[float, str]] = []
    told: set[int] = set()

    def say(weight: float, square: int, text: str) -> None:
        if square not in told:
            told.add(square)
            found.append((weight, text))

    # What you can now take. A capture that wins material and was not there a
    # move ago is the whole lesson of most missed chances.
    for target in chess.scan_forward(after.occupied_co[them]):
        kind = after.piece_type_at(target)
        if kind == chess.KING:
            continue
        for attacker in after.attackers(you, target):
            if not _worth_taking(after, attacker, target):
                continue
            fresh = not (before.attacks_mask(attacker) & chess.BB_SQUARES[target]) \
                or target == move.to_square
            line = _line(attacker, target) \
                if after.piece_type_at(attacker) in (chess.BISHOP, chess.ROOK, chess.QUEEN) else ""
            opened = fresh and line and target != move.to_square \
                and move.from_square in chess.SquareSet(chess.between(attacker, target))
            # Who was holding it, and what became of each of them.
            gone = [] if target == move.to_square else [
                d for d in before.attackers(them, target)
                if d not in after.attackers(them, target)
            ]
            blocked = next((d for d in gone if d != move.from_square
                            and move.to_square in chess.SquareSet(chess.between(d, target))), None)
            alone = not after.attackers(them, target)
            if opened:
                text = (f"It opened the {line}, so your {_name(after, attacker)} "
                        f"hits the {_name(after, target)}")
            elif target == move.to_square:
                text = f"The {_name(after, target)} moved where your {_name(after, attacker)} can take it"
            elif blocked is not None:
                text = (f"It got in the way of the {_name(after, blocked)}, which was guarding the "
                        f"{_name(after, target)}, and your {_name(after, attacker)} is aimed at it")
            elif gone:
                text = (f"It stopped defending the {_name(after, target)}, "
                        + (f"and your {_name(after, attacker)} is aimed at it" if alone
                           else f"which your {_name(after, attacker)} attacks"))
            else:
                text = f"The {_name(after, target)} can be taken by your {_name(after, attacker)}"
                if not fresh:
                    text += ", and could be a move ago too"
            say(200 + VALUE[kind] + (5 if fresh else 0), target, text)
            break

    # What they now threaten.
    pretend = after.copy(stack=False)
    pretend.push(chess.Move.null())
    for target in chess.scan_forward(after.occupied_co[you]):
        kind = after.piece_type_at(target)
        if kind == chess.KING:
            continue
        for attacker in after.attackers(them, target):
            if after.is_check() or not _worth_taking(pretend, attacker, target):
                continue
            fresh = attacker == move.to_square or \
                not (before.attacks_mask(attacker) & chess.BB_SQUARES[target])
            if not fresh:
                continue
            text = (f"It attacks your {_name(after, target)}"
                    if attacker == move.to_square else
                    f"It uncovered an attack on your {_name(after, target)} from the {_name(after, attacker)}")
            say(100 + VALUE[kind], target, text)
            break

    if after.is_check():
        found.append((150, "It gives check"))

    # Something of theirs left with nobody watching it: not winnable yet, and
    # exactly what the next move should be looking at.
    for target in chess.scan_forward(after.occupied_co[them]):
        kind = after.piece_type_at(target)
        if kind in (chess.KING, chess.PAWN) or target == move.to_square:
            continue
        if before.attackers(them, target) and not after.attackers(them, target):
            say(20 + VALUE[kind], target, f"It left the {_name(after, target)} undefended")

    found.sort(key=lambda item: -item[0])
    return found
