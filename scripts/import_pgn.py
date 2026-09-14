"""Mine a local PGN file into the corpus.

For anything too big to paste into the app -- a full Lichess export, or a
month of the public database. Games without embedded evaluations need a local
Stockfish; without one they are counted and skipped rather than mined blind.

    python scripts/import_pgn.py my-games.pgn --username YourName
"""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from app.importer import ImportError_, mine_games          # noqa: E402
from trainer.engine import Analyst, EngineNotFound         # noqa: E402
from trainer.mine import iter_games                        # noqa: E402
from trainer.store import DatabaseLocked, Store                            # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="PGN file to mine")
    parser.add_argument("--username", default="", help="your name in these games")
    parser.add_argument("--limit", type=int, default=None, help="stop after N games")
    parser.add_argument("--no-engine", action="store_true",
                        help="skip games without embedded evals instead of analysing")
    args = parser.parse_args()

    path = pathlib.Path(args.path)
    if not path.is_file():
        print(f"No such file: {path}")
        return 1

    analyst = None
    if not args.no_engine:
        try:
            analyst = Analyst()
            print(f"engine: {analyst.name}")
        except EngineNotFound as exc:
            print(f"no engine ({exc}) -- only games with embedded evals will be mined")

    try:
        with Store(ROOT / "data" / "trainer.duckdb") as store:
            result = mine_games(
                store,
                iter_games(str(path), limit=args.limit),
                source="file",
                username=args.username,
                analyst=analyst,
                on_progress=lambda i, n: print(f"\r  {i}/{n}", end="", flush=True),
            )
            print()
            print(f"read {result.games} games, mined {result.mined}, "
                  f"skipped {result.skipped}, {result.nodes} mistakes found")
            if result.skipped:
                print("  skipped games had no evaluations and no engine to supply them")
            print("corpus:", store.stats())
    except ImportError_ as exc:
        print(f"failed: {exc}")
        return 1
    finally:
        if analyst:
            analyst.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DatabaseLocked as exc:
        print(f"\n{exc}")
        raise SystemExit(1)
