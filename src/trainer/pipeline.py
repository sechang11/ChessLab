"""Take a stack of games from raw PGN to everything Orbit trains on.

The original importer analysed one game at a time, carefully, and took a couple
of minutes over each. That is fine for the game you just played and hopeless for
the first thing a new player does, which is hand over two hundred. This spreads
the work over several engine processes and spends its nodes where they change an
answer: a light pass over every position, a proper look at every move that pass
flagged, and a multi-line search on the few positions that become training.

Nearly all of the time is the engine's: about nine seconds in ten, most of it
the second look. So the budgets below are what decide how long a new player
waits. They can be modest because nothing is trained on until ``moments.confirm``
has searched it again, several times deeper and five lines wide.

A move the light pass thought was fine is not looked at again. That can miss a
mistake; it cannot invent one, and a drill built on a mistake that never
happened is the worse failure.
"""

from __future__ import annotations

import io
import os
import queue
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass, field
from multiprocessing.util import Finalize
from typing import Callable, Iterable, Iterator

import chess
import chess.engine
import chess.pgn

from .evalscale import MATE_CP, cp_to_win_pct
from .facts import OPENING_CP, Facts, read_game
from .mine import CriticalNode, GameTrace, _fill_evals, _refine_evals, analyse_trace, trace_game
from .moments import confirm

SCREEN_NODES = 20_000
CHECK_NODES = 80_000
FLAG = 8.0                    # win% lost, on the light pass, that earns a second look


@dataclass
class Read:
    """One game, fully worked out. Nothing in it needs the engine again."""

    game_id: str
    username: str
    source: str
    pgn: str                  # with evaluations written in
    date: str
    nodes: list[CriticalNode] = field(default_factory=list)
    facts: Facts | None = None
    moments: list[dict] = field(default_factory=list)


def default_workers() -> int:
    """Leave the machine usable. Someone is waiting, but not only for this."""
    return max(1, min(12, (os.cpu_count() or 2) // 2 - 1))


def annotate_evals(game: chess.pgn.Game, evals: list[int | None]) -> None:
    """Write engine evaluations back into the game as ``[%eval ...]`` comments.

    Once we have paid to evaluate a game, the numbers belong in the stored PGN.
    That makes the record self-describing: the review screen and the opening
    explorer both rebuild from it with no second engine pass, and re-importing
    the same game later costs nothing.
    """
    for index, node in enumerate(game.mainline()):
        if index >= len(evals):
            break
        cp = evals[index]
        if cp is None:
            continue
        if abs(cp) >= MATE_CP - 1000:
            moves = max(1, MATE_CP - abs(cp))
            score = chess.engine.Mate(moves if cp > 0 else -moves)
        else:
            score = chess.engine.Cp(int(cp))
        node.set_eval(chess.engine.PovScore(score, chess.WHITE))


def _flagged(trace: GameTrace) -> list[int]:
    out = []
    for i in range(len(trace.moves)):
        before = trace.evals[i - 1] if i else OPENING_CP
        after = trace.evals[i]
        if before is None or after is None:
            continue
        swing = cp_to_win_pct(before) - cp_to_win_pct(after)
        if trace.states[i].turn == chess.BLACK:
            swing = -swing
        if swing >= FLAG:
            out.append(i)
    return out


def read(game: chess.pgn.Game, username: str, source: str, analyst) -> Read | None:
    """Everything one game has to say. None if there is nothing to go on."""
    trace = trace_game(game)
    if len(trace.moves) < 2:
        return None
    if all(e is None for e in trace.evals):
        if analyst is None:
            return None
        trace = _fill_evals(trace, analyst, nodes=SCREEN_NODES)
        flagged = _flagged(trace)
        if flagged:
            _refine_evals(trace, analyst, flagged, nodes=CHECK_NODES)
        annotate_evals(game, trace.evals)

    out = Read(
        game_id=trace.game_id, username=username, source=source, pgn=str(game),
        date=game.headers.get("UTCDate") or game.headers.get("Date", ""),
        nodes=analyse_trace(trace))
    found = read_game(trace, game.headers, username, source)
    if found is not None:
        out.facts, candidates = found
        if analyst is not None:
            for candidate in candidates:
                row = confirm(trace, candidate, username, out.facts.played_at, analyst)
                if row is not None:
                    out.moments.append(row)
    return out


# ---------------------------------------------------------------------------
# many at once
# ---------------------------------------------------------------------------

_analyst = None               # one engine per worker process


def _start_worker() -> None:
    """Runs once in each worker.

    At ordinary priority, on purpose. Stepping these back looked considerate and
    made them several times slower: Windows sends low-priority work to a hybrid
    processor's small cores, all of them to the same few. The limit on how many
    there are is what keeps the machine usable.
    """
    global _analyst
    from .engine import Analyst
    try:
        _analyst = Analyst()
    except Exception:                              # noqa: BLE001 -- no engine here
        _analyst = None
        return
    # The engine keeps a thread alive to listen to it, and a process does not
    # exit while one of those is running. Without this every game gets read and
    # the import then waits for ever on workers that have nothing left to do.
    # This hook is the one that runs before the interpreter waits for threads.
    Finalize(None, _analyst.close, exitpriority=10)


def _work(item: tuple[str, str, str]) -> Read | None:
    pgn, username, source = item
    game = chess.pgn.read_game(io.StringIO(pgn))
    return None if game is None else read(game, username, source, _analyst)


def read_all(
    games: Iterable[tuple[chess.pgn.Game, str, str]],
    workers: int | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> Iterator[Read | None]:
    """Yield results as they finish, in roughly the order given.

    ``games`` is (game, username, source). Yields None for a game that could
    not be read, so that a caller counting progress still sees it go by.
    """
    items = [(str(game), username, source) for game, username, source in games]
    if not items:
        return
    count = max(1, min(workers or default_workers(), len(items)))
    with ProcessPoolExecutor(count, initializer=_start_worker) as pool:
        ahead = iter(items)
        running = set()
        stopped = False
        while True:
            # Only a little is queued at a time, so that stopping means now.
            while not stopped and len(running) < count + 2:
                item = next(ahead, None)
                if item is None:
                    break
                running.add(pool.submit(_work, item))
            if not running:
                return
            done, running = wait(running, timeout=0.5, return_when=FIRST_COMPLETED)
            stopped = stopped or bool(should_stop is not None and should_stop())
            for future in done:
                try:
                    yield future.result()
                except Exception:                  # noqa: BLE001 -- one bad game
                    yield None


class Engines:
    """A few engine processes to share between threads.

    For work that is nearly all engine, where the cost of a process per task
    would be the larger part of it.
    """

    def __init__(self, count: int) -> None:
        from .engine import Analyst

        self._free: queue.SimpleQueue = queue.SimpleQueue()
        self.all = [Analyst() for _ in range(count)]
        for analyst in self.all:
            self._free.put(analyst)

    def borrow(self):
        return self._free.get()

    def give_back(self, analyst) -> None:
        self._free.put(analyst)

    def close(self) -> None:
        for analyst in self.all:
            try:
                analyst.close()
            except Exception:                      # noqa: BLE001 -- shutting down
                pass
