"""Find the standard position of each major defence, by counting.

Modules 6 and 7 of the course describe the defences in words and show nothing.
A *tabiya* -- the position everybody reaches before anyone starts thinking --
is the diagram those lessons want, and it is not a matter of opinion: it is
whichever position the most games actually pass through.

So it is counted rather than chosen. Each opening is matched by its ECO range,
every game in the library that carries one is walked to a target ply, and the
position that occurred most often wins. The count ships with the diagram, which
is the whole claim: "reached in 214 of 1,900 games" is checkable in a way that
"the main line runs" is not.

    python scripts/build_tabiya.py                # writes data/tabiya.json
    python scripts/build_tabiya.py --games 60000
"""

from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chess                                                    # noqa: E402
import chess.pgn                                                # noqa: E402

from trainer.store import Store                                 # noqa: E402

OUT = ROOT / "data" / "tabiya.json"

# ECO ranges, and how deep to go before the position stops being shared. Sharp
# openings diverge sooner, so the Sicilian is counted shallower than the
# King's Indian.
OPENINGS = [
    ("ruy-lopez",     "Ruy Lopez",          "C", (60, 99), 10),
    ("italian",       "Italian Game",       "C", (50, 54), 10),
    ("sicilian",      "Sicilian Defence",   "B", (20, 99), 8),
    ("french",        "French Defence",     "C", (0, 19), 10),
    ("caro-kann",     "Caro-Kann Defence",  "B", (10, 19), 10),
    ("pirc-modern",   "Pirc and Modern",    "B", (6, 9), 10),
    ("qgd",           "Queen's Gambit Declined", "D", (30, 69), 10),
    ("slav",          "Slav Defence",       "D", (10, 19), 10),
    ("nimzo-indian",  "Nimzo-Indian Defence", "E", (20, 59), 10),
    ("kings-indian",  "King's Indian Defence", "E", (60, 99), 12),
    ("grunfeld",      "Grünfeld Defence",   "D", (70, 99), 12),
    ("benoni",        "Benoni and Benko",   "A", (57, 79), 12),
]


def bucket_of(eco: str) -> list[str]:
    """Which openings this ECO code belongs to. Ranges overlap; that is fine."""
    if not eco or len(eco) < 3 or not eco[1:3].isdigit():
        return []
    letter, number = eco[0].upper(), int(eco[1:3])
    return [
        key for key, _, want_letter, (low, high), _ in OPENINGS
        if letter == want_letter and low <= number <= high
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--games", type=int, default=40_000, help="games to walk")
    args = parser.parse_args()

    store = Store()
    rows = store.query(
        "SELECT pgn, eco FROM master_games WHERE eco IS NOT NULL AND eco <> '' LIMIT ?",
        [args.games],
    )
    if not rows:
        print("No master games with ECO codes. Fetch a collection first.")
        return 2

    depth = {key: d for key, _, _, _, d in OPENINGS}
    counts: dict[str, Counter] = {key: Counter() for key in depth}
    lines: dict[str, dict[str, list[str]]] = {key: {} for key in depth}
    seen: dict[str, int] = {key: 0 for key in depth}

    for pgn, eco in rows:
        buckets = bucket_of(eco)
        if not buckets:
            continue
        try:
            game = chess.pgn.read_game(io.StringIO(pgn))
        except Exception:                    # noqa: BLE001 -- one bad game
            continue
        if game is None:
            continue
        board = game.board()
        sans: list[str] = []
        for key in buckets:
            seen[key] += 1
        for node in game.mainline():
            if node.move not in board.legal_moves:
                break
            sans.append(board.san(node.move))
            board.push(node.move)
            ply = len(sans)
            for key in buckets:
                if ply == depth[key]:
                    fen = board.fen()
                    counts[key][fen] += 1
                    lines[key].setdefault(fen, list(sans))

    out = {}
    for key, name, _, _, ply in OPENINGS:
        if not counts[key]:
            continue
        fen, hits = counts[key].most_common(1)[0]
        moves = lines[key][fen]
        pretty = " ".join(
            (f"{i // 2 + 1}." if i % 2 == 0 else "") + san
            for i, san in enumerate(moves)
        )
        out[key] = {
            "key": key, "name": name, "fen": fen, "line": pretty,
            "plies": ply, "games": hits, "pool": seen[key],
        }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    store.close()

    print(f"{'opening':22s} {'games':>7s} {'of pool':>8s}  line")
    print("-" * 78)
    for key, _, _, _, _ in OPENINGS:
        entry = out.get(key)
        if not entry:
            print(f"{key:22s} {'-':>7s} {'-':>8s}  no games with that ECO")
            continue
        print(f"{entry['name']:22s} {entry['games']:7d} {entry['pool']:8d}  {entry['line']}")
    print(f"\nwritten to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
