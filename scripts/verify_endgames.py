"""Check every position in the endgame library against the engine.

A teaching library is the one place a wrong claim does real damage: the learner
has no way to tell, and will trust "this is drawn" over their own calculation.
So no position ships without the engine agreeing with the result written beside
it.

    python scripts/verify_endgames.py
    python scripts/verify_endgames.py --seconds 6      # slower, more certain

Endgames are exactly where a shallow search misleads, so the default search is
long by the standards of the rest of the app. Anything the engine disagrees with
is printed with what it actually thinks, so the entry can be corrected rather
than quietly dropped.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chess                                                    # noqa: E402

from trainer.endgames import ENDGAMES                            # noqa: E402
from trainer.engine import Analyst, EngineNotFound               # noqa: E402

# Win probability is the app's currency everywhere else, but for a theoretical
# endgame the question is categorical -- won or held -- so centipawns are the
# clearer test. A queen up reads as thousands; a genuine draw reads near zero.
DRAW_CP = 60
WIN_CP = 300


def play_out(analyst, board: chess.Board, movetime: float, max_plies: int):
    """Let the engine play both sides and see what actually happens.

    An endgame score is not proof. Without tablebases Stockfish keeps most of
    its material bonus in positions it cannot win -- the wrong-bishop draw reads
    as +0.9 while its own principal variation shuffles the king back and forth
    forever. Playing it out replaces an opinion with a result.
    """
    probe = board.copy()
    for _ in range(max_plies):
        if probe.is_game_over(claim_draw=True):
            break
        lines = analyst.analyse(probe, movetime=movetime, multipv=1)
        if not lines or not lines[0].pv:
            break
        move = lines[0].pv[0]
        if move not in probe.legal_moves:
            break
        probe.push(move)
    outcome = probe.outcome(claim_draw=True)
    if outcome is None:
        return "unresolved", probe.fullmove_number
    if outcome.winner is None:
        return "draw", probe.fullmove_number
    return ("white" if outcome.winner == chess.WHITE else "black"), probe.fullmove_number


def verdict(cp: int) -> str:
    if cp > WIN_CP:
        return "win"
    if cp < -WIN_CP:
        return "loss"
    if abs(cp) <= DRAW_CP:
        return "draw"
    return "unclear"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=float, default=3.0,
                        help="engine time per position")
    parser.add_argument("--play-seconds", type=float, default=0.12,
                        help="engine time per move when playing a position out")
    parser.add_argument("--plies", type=int, default=160,
                        help="how far to play a position before giving up on it")
    args = parser.parse_args()

    try:
        analyst = Analyst()
    except EngineNotFound as exc:
        print(f"No engine: {exc}")
        return 2

    print(f"{'id':22s} {'says':6s} {'engine':8s} {'cp':>8s}  {'':4s}")
    print("-" * 60)
    failures = 0
    try:
        for endgame in ENDGAMES:
            try:
                board = chess.Board(endgame.fen)
            except ValueError as exc:
                print(f"{endgame.id:22s} {'':6s} {'BAD FEN':8s} {'':>8s}  {exc}")
                failures += 1
                continue

            problems = []
            if not board.is_valid():
                problems.append("illegal position")
            side = "white" if board.turn == chess.WHITE else "black"
            if side != endgame.you:
                problems.append(f"{endgame.you} to play, FEN says {side}")

            lines = analyst.analyse(board, movetime=args.seconds, multipv=1)
            if not lines:
                problems.append("engine returned nothing")
                cp_you = 0
            else:
                # Engine scores are White-relative; flip to the side being taught.
                cp_you = lines[0].cp if endgame.you == "white" else -lines[0].cp

            got = verdict(cp_you)
            # The score settles a decisive win and nothing else. For everything
            # softer, play it to a finish and use the result.
            played = ""
            if got != endgame.goal or got == "unclear":
                result, moves = play_out(
                    analyst, board, args.play_seconds, args.plies
                )
                played = f"played out: {result} in {moves} moves"
                if result == "draw":
                    got = "draw"
                elif result == endgame.you:
                    got = "win"
                elif result == "unresolved":
                    got = "unresolved"
                else:
                    got = "loss"
            if got != endgame.goal:
                problems.append(f"engine says {got}")

            mark = "ok" if not problems else "FAIL"
            if problems:
                failures += 1
            print(f"{endgame.id:22s} {endgame.goal:6s} {got:8s} {cp_you:8d}  {mark}"
                  + (("  -- " + "; ".join(problems)) if problems else "")
                  + (f"   [{played}]" if played else ""))
            if lines and problems:
                probe = board.copy(stack=False)
                sans = []
                for move in lines[0].pv[:6]:
                    if move not in probe.legal_moves:
                        break
                    sans.append(probe.san(move))
                    probe.push(move)
                print(f"{'':22s} engine line: {' '.join(sans)}")
    finally:
        analyst.close()

    print("-" * 60)
    print(f"{len(ENDGAMES) - failures} of {len(ENDGAMES)} verified")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
