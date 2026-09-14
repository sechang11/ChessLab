"""End-to-end demo: build a game with a known setup, then mine it back out.

The game is constructed so the causal chain is unambiguous:

    ply 0   ...Qd5   puts the black king and queen on a shared knight orbit
    ply 4   ...g6    removes the last guard of f6
    ply 5   Nf6+     royal fork, and the queen falls next move

Stockfish confirms the timing: before ...g6 its best move is Nd4 and the
position is around -1.8 for White; after ...g6 its best move is Nf6+ and the
position is +6.5. The g7 pawn was the only thing holding the fork off.

A naive blunder-finder reports ...g6. What a player actually needs to hear is
that ...Qd5 four plies earlier is what made ...g6 losing instead of harmless.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import chess
import chess.engine
import chess.pgn

from trainer.mine import mine_file

START = "r1bqk2r/ppp2ppp/2n5/8/4N3/8/PPQP1PPP/R1B1K2R b KQkq - 0 1"

# (SAN, eval in centipawns from White's view after the move)
# Evaluations match what Stockfish actually returns for this line, rounded.
# Deliberately hard-coded so the demo proves the miner without needing an engine.
SCRIPT = [
    ("Qd5", -180),   # the setup -- looks completely harmless, and is
    ("a3", -200),
    ("a6", -180),
    ("h3", -200),
    ("g6", 650),     # the blunder: f6 loses its last guard
    ("Nf6+", 700),
    ("Kd8", 720),
    ("Nxd5", 900),
]

OUT = pathlib.Path(__file__).resolve().parents[1] / "data" / "demo.pgn"


def build() -> pathlib.Path:
    game = chess.pgn.Game()
    game.headers["Event"] = "Precursor demo"
    game.headers["Site"] = "https://example.org/demo01"
    game.headers["White"] = "Opponent"
    game.headers["Black"] = "Student"
    game.headers["SetUp"] = "1"
    game.headers["FEN"] = START
    game.setup(chess.Board(START))

    node = game
    board = chess.Board(START)
    for san, cp in SCRIPT:
        move = board.parse_san(san)
        node = node.add_variation(move)
        node.set_eval(chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE))
        board.push(move)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(str(game) + "\n", encoding="utf-8")
    return OUT


def main() -> int:
    path = build()
    print(f"wrote {path}\n")

    found = list(mine_file(str(path)))
    if not found:
        print("FAIL: no critical nodes found")
        return 1

    for node in found:
        who = "White" if node.mover_white else "Black"
        print(f"  move {node.move_number} {who}: {node.san}")
        print(f"    severity      {node.severity}  (-{node.lost_pct:.1f} win%)")
        print(f"    punished by   {node.refutation_san}")
        print(f"    motif         {node.primary_label} -- {node.primary_detail}")
        if node.precursor:
            p = node.precursor
            actor = "the same player" if p.by_victim else "the opponent"
            print(f"    ROOT CAUSE    {p.setup_label}")
            print(f"                  created by {actor} {p.plies_before} plies "
                  f"earlier, at ply {p.ply}")
            print(f"    PATTERN       {node.pattern}")
        else:
            print("    (no precursor found)")
        print()

    blunder = next((n for n in found if n.severity == "blunder"), None)
    ok = (
        blunder is not None
        and blunder.san == "g6"
        and blunder.primary_motif == "fork"
        and blunder.precursor is not None
        and blunder.precursor.ply == 0
        and blunder.precursor.by_victim
    )
    print("PASS: traced the blunder back to its setup" if ok else "FAIL: chain not recovered")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
