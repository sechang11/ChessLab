"""Theoretical endgames: the positions you are supposed to know by heart.

Everything else in Orbit is derived from *your* games. This is the opposite: a
fixed syllabus of positions whose results are known exactly, which is the one
part of chess where memorising the answer is the correct strategy. A player who
cannot hold Philidor loses half-points forever, and no amount of mining their
own games will teach it, because the position has to arise before it can be
mined.

Each entry carries the idea in words rather than a move list. A move list is
memorisable and useless in the position one square over; the idea is what
transfers. The engine is the oracle for whether you actually pulled it off.

Every FEN here is checked by `scripts/verify_endgames.py` against Stockfish,
which both scores the position and plays it out to a finish -- an endgame
evaluation is not trustworthy on its own, because without tablebases the engine
keeps a material bonus for positions it cannot make progress in. Three of the
first eleven entries were wrong when written and the verifier caught all three:
one diagram was checkmate on the board, one had the bishop on the wrong colour,
and one claimed a draw for a pawn the queen actually beats.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Endgame:
    """One position worth knowing, and why."""

    id: str
    name: str
    group: str
    fen: str
    you: str                 # "white" or "black" -- the side you are given
    goal: str                # "win" or "draw"
    idea: str                # the technique, in words
    watch: str = ""          # the mistake this position exists to punish
    also: str = ""           # what it generalises to


GROUPS = (
    "Basic mates",
    "Pawn endings",
    "Rook endings",
    "Minor pieces",
    "Queen endings",
)

ENDGAMES: tuple[Endgame, ...] = (
    # ---- basic mates -------------------------------------------------------
    Endgame(
        id="mate-queen",
        name="King and queen",
        group="Basic mates",
        fen="8/8/8/4k3/8/8/8/3QK3 w - - 0 1",
        you="white", goal="win",
        idea="Keep the queen a knight's move from the enemy king. That shrinks "
             "the box every time without ever giving stalemate, and it needs no "
             "calculation. Walk your own king up only once the box is small, "
             "then mate on an edge.",
        watch="Chasing with checks. Every check the king can answer by stepping "
              "toward the middle undoes a move of work, and a queen alone can "
              "never mate.",
        also="The same shrinking-box idea is the whole of king and rook.",
    ),
    Endgame(
        id="mate-rook",
        name="King and rook",
        group="Basic mates",
        fen="8/8/8/4k3/8/8/8/R3K3 w - - 0 1",
        you="white", goal="win",
        idea="Cut the king off with the rook, bring your own king up to take "
             "the opposition, then push the rook one rank forward. The box "
             "shrinks a rank at a time and the enemy king has no say in it.",
        watch="Moving the rook when the king should move. The rook only "
              "advances when your king already holds the opposition.",
        also="If the kings are not yet facing, waiting with a rook move along "
             "its rank hands the move back -- that is triangulation in miniature.",
    ),

    # ---- pawn endings ------------------------------------------------------
    Endgame(
        id="king-on-sixth",
        name="King on the sixth",
        group="Pawn endings",
        fen="4k3/8/4K3/4P3/8/8/8/8 w - - 0 1",
        you="white", goal="win",
        idea="With your king in front of the pawn and already on the sixth "
             "rank, it wins no matter whose move it is. Step sideways to take "
             "the opposition, force the defending king aside, and only then "
             "push.",
        watch="Pushing the pawn first. The pawn should be the last thing to "
              "move, not the first -- once it is beside your king it stops "
              "helping.",
        also="Rook pawns are the exception, and the next position is why.",
    ),
    Endgame(
        id="rook-pawn-draw",
        name="The rook pawn that cannot win",
        group="Pawn endings",
        fen="7k/8/7K/7P/8/8/8/8 w - - 0 1",
        you="white", goal="draw",
        idea="Nothing wins this. The defending king sits on h8 and h7, and the "
             "attacking king can never come round the pawn to drive it out -- "
             "there is no board on the other side. Knowing it is drawn is the "
             "skill, because the whole endgame before it should have been "
             "played differently.",
        watch="Trading into it a pawn up and believing you are winning.",
        also="With any other pawn the same king placement wins easily.",
    ),
    Endgame(
        id="opposition",
        name="Distant opposition",
        group="Pawn endings",
        fen="8/8/8/3k4/8/3K4/3P4/8 w - - 0 1",
        you="white", goal="draw",
        idea="Black has the opposition -- the kings face each other with one "
             "square between and it is White to move -- and that is enough to "
             "hold. The side *without* the move in a king-and-pawn standoff is "
             "the side doing well, which is why counting squares matters more "
             "than pushing.",
        watch="Assuming an extra pawn is an extra half-point. Here it is not.",
        also="Reverse the move and White wins the same position.",
    ),

    # ---- rook endings ------------------------------------------------------
    Endgame(
        id="lucena",
        name="The Lucena position",
        group="Rook endings",
        fen="1K6/1P1k4/8/8/8/8/7r/2R5 w - - 0 1",
        you="white", goal="win",
        idea="Your own king is in the way of your pawn and the enemy rook "
             "checks forever. Build a bridge: put the rook on the fourth rank, "
             "walk the king out toward the checks, and when the last check "
             "comes, block it with the rook. That interposition is the whole "
             "point of putting it on the fourth.",
        watch="Stepping out before the rook is on the fourth. Then the checks "
              "never run out and there is nothing to block with.",
        also="This is the position every rook ending a pawn up is trying to "
             "reach. Knowing it tells you which endings are worth entering.",
    ),
    Endgame(
        id="philidor",
        name="The Philidor position",
        group="Rook endings",
        fen="8/4k3/r7/3KP3/8/8/8/7R b - - 0 1",
        you="black", goal="draw",
        idea="Hold the rook on your third rank -- the sixth from White's side. "
             "While it sits there the enemy king cannot cross to the sixth, and "
             "without the king in front the pawn goes nowhere. The moment the "
             "pawn advances to shift your rook, drop to the back rank and check "
             "from behind: the pawn no longer shields its king.",
        watch="Leaving the third rank early to start checking. From close range "
              "the checks run out and the king walks up behind the pawn.",
        also="Half the drawn rook endings in practice are this one, unrecognised.",
    ),
    Endgame(
        id="breakthrough",
        name="The breakthrough",
        group="Pawn endings",
        fen="8/ppp5/8/PPP5/8/8/8/K6k w - - 0 1",
        you="white", goal="win",
        idea="Three pawns against three, nothing passed, and the kings are "
             "nowhere. It wins anyway: b6 first, and whichever way Black takes, "
             "the far pawn goes through. Pawns break by sacrificing the middle "
             "one to clear the outside.",
        watch="Waiting. There is no waiting move here that keeps the break, and "
              "an equal-looking pawn mass is exactly where breaks live.",
        also="Recognising a break on the board is worth more than any single "
             "endgame result, because it decides which endings you steer into.",
    ),

    # ---- minor pieces ------------------------------------------------------
    Endgame(
        id="wrong-bishop",
        name="The wrong bishop",
        group="Minor pieces",
        fen="7k/8/5K1P/5B2/8/8/8/8 w - - 0 1",
        you="white", goal="draw",
        idea="The pawn promotes on h8, a dark square, and the bishop is light. "
             "It can never control the promotion square, so the defending king "
             "simply sits in the corner and is either stalemated or not moved "
             "at all. A bishop and a pawn is not a win when they disagree about "
             "the colour of the queening square.",
        watch="Trading into this from a winning position. Check the corner "
              "colour before every exchange in a bishop ending.",
        also="Reverse the bishop's colour and it wins in a few moves.",
    ),
    Endgame(
        id="knight-rook-pawn",
        name="Knight against a rook pawn",
        group="Minor pieces",
        fen="8/8/8/8/8/6k1/7p/6NK w - - 0 1",
        you="white", goal="draw",
        idea="A knight can stop a rook pawn, but only just. The saving idea is "
             "that the knight covers the promotion square from short range and "
             "the defending king stays close enough to recapture. Losing patience "
             "and grabbing at the pawn is what loses it.",
        watch="Moving the knight to the edge, where it has two squares and "
              "cannot lose a move.",
        also="Knights are worst at the edge and worst of all in the corner.",
    ),

    # ---- queen endings -----------------------------------------------------
    Endgame(
        id="queen-vs-pawn",
        name="Queen against a pawn on the seventh",
        group="Queen endings",
        fen="7K/8/8/8/8/3Q4/2p5/1k6 w - - 0 1",
        you="white", goal="draw",
        idea="Against a centre or knight pawn the queen wins by stepping in "
             "with checks, forcing the king in front of its own pawn, and using "
             "that free move to walk her own king closer. Against a bishop or "
             "rook pawn it fails: the defending king is driven to a corner where "
             "stalemate saves it. This is a c-pawn: the king tucks into a1, "
             "and taking on c2 is stalemate.",
        watch="Assuming a queen beats a pawn. Which file it is on decides the "
              "result before you start.",
        also="Knowing which pawns draw tells you which ones to keep when a "
             "queen ending is coming.",
    ),
)

BY_ID = {e.id: e for e in ENDGAMES}


def by_group() -> dict[str, list[Endgame]]:
    out: dict[str, list[Endgame]] = {g: [] for g in GROUPS}
    for endgame in ENDGAMES:
        out.setdefault(endgame.group, []).append(endgame)
    return {g: items for g, items in out.items() if items}


def to_dict(endgame: Endgame) -> dict:
    return {
        "id": endgame.id,
        "name": endgame.name,
        "group": endgame.group,
        "fen": endgame.fen,
        "you": endgame.you,
        "goal": endgame.goal,
        "idea": endgame.idea,
        "watch": endgame.watch,
        "also": endgame.also,
    }
