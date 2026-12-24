"""Reading games in worker processes has to finish, and has to be stoppable.

The first version did every game correctly and then never returned: each worker
was waiting for its own engine to exit, and the engine was waiting to be told.
Nothing in the results looked wrong, because there were no results -- the page
said "Reading game 325 of 325" for as long as anybody cared to watch.

So this runs the real thing in a process of its own, with a time limit. It
needs Stockfish and says so if there is none.

    python tests/test_reading.py
"""

from __future__ import annotations

import io
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chess.pgn                                                 # noqa: E402

from trainer.engine import EngineNotFound, find_stockfish        # noqa: E402

LIMIT = 90                    # seconds; a healthy run takes about ten
GAMES = 12

# Black leaves a knight hanging on move 5 and White takes it on move 6.
PGN = """[Event "test"]
[White "Ann"]
[Black "Bob"]
[Result "1-0"]
[UTCDate "2026.01.{n:02d}"]
[TimeControl "300+0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. d3 Bc5 5. O-O Ng4 6. Ng5 Qxg5 7. Bxg5 h6
8. Bd2 d6 9. h3 Nf6 10. Nc3 O-O 1-0
"""


def main(stop_after: int | None) -> None:
    from trainer.pipeline import read_all

    games = [(chess.pgn.read_game(io.StringIO(PGN.format(n=n))), "ann", "lichess")
             for n in range(1, GAMES + 1)]
    seen = 0
    for result in read_all(games, workers=2,
                           should_stop=lambda: stop_after is not None and seen >= stop_after):
        seen += 1
        assert result is not None and result.facts.chances >= 1, "the gift was not seen"
        assert "[%eval" in result.pgn, "the evaluations were not kept"
    print(f"read {seen}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(int(sys.argv[1]) if sys.argv[1] != "all" else None)
        raise SystemExit(0)

    try:
        find_stockfish()
    except EngineNotFound:
        print("SKIPPED: no Stockfish here, and this is about running one")
        raise SystemExit(0)

    runs = [(name, subprocess.Popen([sys.executable, __file__, arg], text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            for name, arg in (("every game is read, and then it ends", "all"),
                              ("stopping early stops", "2"))]
    failed = 0
    for name, run in runs:
        try:
            out, err = run.communicate(timeout=LIMIT)
            count = int(out.split()[-1]) if run.returncode == 0 else -1
            # Games already under way are finished rather than thrown away, so
            # a stop reads a few more than were asked for. Not all of them.
            ok = count == GAMES if name.startswith("every") else 2 <= count < GAMES
            detail = out.strip() or err.strip()[-300:]
        except subprocess.TimeoutExpired:
            run.kill()
            ok, detail = False, f"still going after {LIMIT} seconds"
        failed += not ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}   {detail}")
    print("\nALL PASS" if not failed else f"\n{failed} FAILED")
    raise SystemExit(1 if failed else 0)
