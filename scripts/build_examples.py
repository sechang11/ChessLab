"""Pick a worked example of each motif out of the Lichess puzzle database.

The glossary can define a fork in a sentence. It cannot show you one, and a
tactic you have not seen on a board is a word rather than a piece of knowledge.

Hand-authoring the positions was the obvious route and a bad one: three of the
first eleven diagrams in the endgame library were wrong, and there the engine
could check them. Here the examples are taken from puzzles that a person already
tagged, and kept only when **our own detector fires on the same position with
the same name**. Two independent sources agreeing is a much stronger claim than
anything written from memory.

    python scripts/build_examples.py            # writes data/motif_examples.json
    python scripts/build_examples.py --per 6

Positions are ranked by how few pieces are on the board, because a fork with
nine pieces around it teaches less than the same fork with four.
"""

from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import chess                                                    # noqa: E402

from trainer.motifs import detect_all                           # noqa: E402
import validate_motifs as V                                     # noqa: E402

OUT = ROOT / "data" / "motif_examples.json"

# Our detector name -> the theme a person put on the same puzzle. Reusing the
# validator's maps so the two scripts cannot disagree about what a fork is.
PUNISH = V.PUNISH_THEME
BLUNDER = V.BLUNDER_THEME

# No Lichess theme means the same thing as this, so it is kept on the detector's
# word alone and says so in the output.
UNCONFIRMED = {"overloaded_defender"}


def piece_count(board: chess.Board) -> int:
    return chess.popcount(board.occupied)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per", type=int, default=4, help="examples to keep per motif")
    parser.add_argument("--scan", type=int, default=30_000, help="puzzles to read")
    args = parser.parse_args()

    text = V.fetch_sample(4)
    reader = __import__("csv").reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        print("No puzzle data. Run scripts/validate_motifs.py once to fetch it.")
        return 2

    found: dict[str, list[dict]] = {}
    scanned = 0

    for row in reader:
        if len(row) < 8:
            continue
        puzzle_id, fen, moves, themes = row[0], row[1], row[2].split(), set(row[7].split())
        if len(moves) < 2:
            continue
        try:
            before = chess.Board(fen)
            blunder = chess.Move.from_uci(moves[0])
            if blunder not in before.legal_moves:
                continue
            after = before.copy(stack=False)
            after.push(blunder)
            solution = chess.Move.from_uci(moves[1])
            if solution not in after.legal_moves:
                continue
        except ValueError:
            continue

        scanned += 1
        if scanned > args.scan:
            break

        # A punishing motif is shown on the move that creates it; a
        # self-inflicted one on the move that commits it.
        for board, move, table in ((after, solution, PUNISH), (before, blunder, BLUNDER)):
            names = {hit.name for hit in detect_all(board, move)}
            for name in names:
                if name not in table and name not in UNCONFIRMED:
                    continue
                theme = table.get(name)
                confirmed = theme in themes if theme else False
                if theme and not confirmed:
                    continue          # the tagger disagreed; do not use it
                bucket = found.setdefault(name, [])
                bucket.append({
                    "motif": name,
                    "fen": board.fen(),
                    "uci": move.uci(),
                    "san": board.san(move),
                    "pieces": piece_count(board),
                    "puzzleId": puzzle_id,
                    "confirmed": bool(confirmed),
                })

    out: dict[str, list[dict]] = {}
    for name, bucket in found.items():
        # Fewest pieces first: the point is the shape, not the surroundings.
        bucket.sort(key=lambda e: (e["pieces"], e["puzzleId"]))
        seen: set[str] = set()
        keep = []
        for entry in bucket:
            if entry["fen"] in seen:
                continue
            seen.add(entry["fen"])
            keep.append(entry)
            if len(keep) >= args.per:
                break
        out[name] = keep

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"scanned {scanned:,} puzzles\n")
    print(f"{'motif':22s} {'kept':>5s} {'pieces':>8s}  source")
    print("-" * 62)
    for name in sorted(out):
        entries = out[name]
        sizes = ", ".join(str(e["pieces"]) for e in entries)
        tag = "detector only" if name in UNCONFIRMED else "detector + tagger"
        print(f"{name:22s} {len(entries):5d} {sizes:>8s}  {tag}")
    missing = sorted(set(PUNISH) | set(BLUNDER) | UNCONFIRMED)
    gaps = [m for m in missing if not out.get(m)]
    if gaps:
        print("\nno example found for: " + ", ".join(gaps))
    print(f"\nwritten to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
