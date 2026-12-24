"""Build the critical-moment positions for players with no games here yet.

Somebody who has just opened Orbit has nothing to train on, and "link an
account first" is a poor first impression of a trainer. This makes a set that
works for anyone: positions with something in them from the Lichess puzzle
collection, which is public domain, and positions with nothing in them from
master games.

Each is put through the same check a player's own positions get -- the engine
has to agree that the choice matters, or that it does not -- so a starter
position means exactly what a personal one means.

    python scripts/build_starter.py             # writes data/starter_moments.json
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import pathlib
import random
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chess                                                     # noqa: E402
import chess.pgn                                                 # noqa: E402

from trainer.changed import is_loud                             # noqa: E402
from trainer.moments import CRITICAL_STAKES, QUIET_STAKES, _lines, stakes_of  # noqa: E402
from trainer.pipeline import Engines, default_workers            # noqa: E402
from trainer.store import Store                                  # noqa: E402

PUZZLES = ROOT / "data" / "puzzle_sample.csv"
OUT = ROOT / "data" / "starter_moments.json"
BANDS = range(800, 2400, 200)
SPEEDS = ("rapid", "blitz", "bullet", "simul", "blindfold")


def record(before: chess.Board, move: chess.Move, options, **extra) -> dict:
    after = before.copy(stack=False)
    after.push(move)
    return {
        "fen": after.fen(), "before_fen": before.fen(),
        "last_uci": move.uci(), "last_san": before.san(move),
        "stakes": round(stakes_of(options), 1), "options": options, **extra,
    }


def from_puzzle(row: dict, analyst) -> dict | None:
    """A puzzle starts one move early, with the blunder that makes it one --
    which is just how a game would hand it over."""
    before = chess.Board(row["FEN"])
    first, answer = (chess.Move.from_uci(u) for u in row["Moves"].split()[:2])
    after = before.copy(stack=False)
    after.push(first)
    if after.legal_moves.count() < 6 or after.is_check():
        return None
    options = _lines(after, analyst)
    if len(options) < 4 or stakes_of(options) < CRITICAL_STAKES or options[0]["uci"] != answer.uci():
        return None
    themes = set(row["Themes"].split())
    return record(before, first, options, id=f"starter:{row['PuzzleId']}",
                  kind="danger" if "defensiveMove" in themes else "chance",
                  rating=int(row["Rating"]))


def from_master(pgn: str, game_id: str, rng: random.Random, analyst) -> dict | None:
    game = chess.pgn.read_game(io.StringIO(pgn))
    moves = list(game.mainline_moves()) if game else []
    if len(moves) < 40:
        return None
    ply = rng.randrange(16, min(len(moves) - 6, 56))
    before = game.board()
    for move in moves[:ply]:
        before.push(move)
    move = moves[ply]
    after = before.copy(stack=False)
    after.push(move)
    if before.is_capture(move) or is_loud(before, move) or chess.popcount(after.occupied) < 14:
        return None
    options = _lines(after, analyst)
    if len(options) < 4 or stakes_of(options) > QUIET_STAKES or not 35 <= options[0]["win"] <= 65:
        return None
    return record(before, move, options, id=f"starter:{game_id}-{ply}", kind="quiet", rating=None)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-band", type=int, default=32)
    parser.add_argument("--quiet", type=int, default=170)
    args = parser.parse_args()
    rng = random.Random(20261224)

    with PUZZLES.open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.DictReader(handle)
                if int(r["Popularity"]) >= 85 and int(r["RatingDeviation"]) <= 90
                and int(r["NbPlays"]) >= 300 and "mateIn1" not in r["Themes"]]
    bands = {b: [r for r in rows if b <= int(r["Rating"]) < b + 200] for b in BANDS}
    for band, pool in bands.items():
        # Alternate the two kinds, so that "something" is not always a win to
        # take. Left to chance only one in twelve would be a move that holds.
        rng.shuffle(pool)
        hold = [r for r in pool if "defensiveMove" in r["Themes"]]
        win = [r for r in pool if "defensiveMove" not in r["Themes"]]
        bands[band] = [r for pair in zip(win, win[len(win) // 2:], hold) for r in pair]
    store = Store()
    masters = store.query(
        "SELECT game_id, pgn, event FROM master_games USING SAMPLE 4000 ROWS (reservoir, 7)")
    store.close()
    masters = [(g, p) for g, p, e in masters if not any(w in (e or "").lower() for w in SPEEDS)]

    engines = Engines(default_workers())

    def work(job):
        analyst = engines.borrow()
        try:
            return job(analyst)
        except Exception:                          # noqa: BLE001 -- one bad row
            return None
        finally:
            engines.give_back(analyst)

    kept: list[dict] = []
    with ThreadPoolExecutor(default_workers()) as pool:
        for band, rows in bands.items():
            tries = [lambda a, r=r: from_puzzle(r, a) for r in rows[:args.per_band * 3]]
            good = [m for m in pool.map(work, tries) if m][:args.per_band]
            kept += good
            print(f"{band}-{band + 199}: {len(good)} of {len(tries)} tried, "
                  f"{sum(m['kind'] == 'danger' for m in good)} to defend", flush=True)
        tries = [lambda a, g=g, p=p, s=i: from_master(p, g, random.Random(s), a)
                 for i, (g, p) in enumerate(masters[:args.quiet * 4])]
        quiet = [m for m in pool.map(work, tries) if m][:args.quiet]
        kept += quiet
        print(f"quiet: {len(quiet)} of {len(tries)} tried")
    engines.close()
    OUT.write_text(json.dumps({
        "source": "Lichess puzzle database (CC0) and master games, checked with Stockfish",
        "moments": kept}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(kept)} positions, {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
