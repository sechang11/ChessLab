"""Find clean diagrams of each pawn-structure feature in real master games.

Module 5 of the course teaches judgement, and prose about a hole is worth
almost nothing without a board showing one. Rather than draw the positions from
memory -- the method that produced three wrong endgame diagrams out of eleven --
they are mined from the grandmaster library and filtered to the ones that
actually read as examples.

    python scripts/build_structures.py                # writes data/structure_examples.json
    python scripts/build_structures.py --games 4000

"Clean" is doing real work here. A position with three isolated pawns teaches
what a mess looks like, not what an isolated pawn is, so `clean_example` insists
on a single instance and a middlegame amount of material. What survives is
usually a small fraction of what matches.
"""

from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import chess                                                    # noqa: E402
import chess.pgn                                                # noqa: E402

from trainer import structures as st                            # noqa: E402
from trainer.store import Store                                 # noqa: E402

OUT = ROOT / "data" / "structure_examples.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--games", type=int, default=2500, help="games to walk")
    parser.add_argument("--per", type=int, default=4, help="examples to keep per feature")
    args = parser.parse_args()

    store = Store()
    rows = store.query(
        "SELECT pgn, white, black, event, played_at FROM master_games LIMIT ?",
        [args.games],
    )
    if not rows:
        print("No master games. Fetch a collection first.")
        return 2

    found: dict[str, list[dict]] = {name: [] for name in st.FEATURES}
    walked = 0

    for pgn, white, black, event, played_at in rows:
        try:
            game = chess.pgn.read_game(io.StringIO(pgn))
        except Exception:                    # noqa: BLE001 -- one bad game
            continue
        if game is None:
            continue
        board = game.board()
        ply = 0
        for node in game.mainline():
            if node.move not in board.legal_moves:
                break
            board.push(node.move)
            ply += 1
            # Middlegame only: before this the structure is still theory,
            # after it the position is an endgame wearing a structure.
            if not 24 <= ply <= 60 or ply % 4:
                continue
            for name in st.FEATURES:
                if len(found[name]) >= args.per * 8:
                    continue
                for colour in (chess.WHITE, chess.BLACK):
                    squares = st.clean_example(board, name, colour)
                    if not squares:
                        continue
                    found[name].append({
                        "feature": name,
                        "fen": board.fen(),
                        "squares": [chess.square_name(s) for s in squares],
                        "caption": st.describe(board, name, colour, squares),
                        "pieces": chess.popcount(board.occupied),
                        "game": f"{white} - {black}",
                        "event": (event or "")[:40],
                        "year": (played_at or "")[:4],
                    })
        walked += 1

    out: dict[str, list[dict]] = {}
    for name, bucket in found.items():
        # Fewest pieces first: the feature should be the loudest thing on the
        # board, and one game must not supply every example of it.
        bucket.sort(key=lambda e: e["pieces"])
        keep, seen_games = [], set()
        for entry in bucket:
            if entry["game"] in seen_games:
                continue
            seen_games.add(entry["game"])
            keep.append(entry)
            if len(keep) >= args.per:
                break
        out[name] = keep

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    store.close()

    print(f"walked {walked:,} games\n")
    print(f"{'feature':14s} {'kept':>5s} {'pieces':>10s}  example")
    print("-" * 74)
    for name in sorted(out):
        entries = out[name]
        sizes = ",".join(str(e["pieces"]) for e in entries) or "-"
        first = entries[0]["caption"] if entries else "none found"
        print(f"{name:14s} {len(entries):5d} {sizes:>10s}  {first}")
    gaps = [n for n in st.FEATURES if not out.get(n)]
    if gaps:
        print("\nno clean example found for: " + ", ".join(gaps))
    print(f"\nwritten to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
