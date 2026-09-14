"""Thin UCI wrapper around Stockfish.

Deliberately optional. The mining pipeline's primary path reads evaluations
that Lichess already embedded in its PGN dumps, so you can mine millions of
games without an engine running at all. The engine is only needed for the
filtered subset of interesting positions, where you want the refutation line
and the alternatives the player had.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.engine

from .evalscale import MATE_CP

_EXACT_NAMES = ("stockfish", "stockfish.exe")

# Distributions ship one binary per instruction set, named for it. Prefer the
# fastest build the machine might support, then fall back -- an unsupported one
# refuses to start, so the launcher tries them in order rather than guessing.
_BUILD_ORDER = (
    "avx512", "vnni512", "bmi2", "avx2", "sse41", "popcnt", "modern", "x86-64",
)

_SEARCH_DIRS = (
    # winget installs here and creates no shim on PATH
    Path.home() / "AppData/Local/Microsoft/WinGet/Packages",
    Path.home() / "AppData/Local/Microsoft/WinGet/Links",
    Path(r"C:\Program Files\Stockfish"),
    Path(r"C:\Program Files (x86)\Stockfish"),
    Path(r"C:\stockfish"),
    Path.home() / "stockfish",
    Path.home() / "Downloads",
    Path("/usr/local/bin"),
    Path("/usr/bin"),
    Path("/opt/homebrew/bin"),
)


class EngineNotFound(RuntimeError):
    """Raised when no Stockfish binary can be located."""


def _build_rank(path: Path) -> int:
    """Lower is better. Unrecognised builds sort last but are still tried."""
    name = path.name.lower()
    for index, token in enumerate(_BUILD_ORDER):
        if token in name:
            return index
    return len(_BUILD_ORDER)


def find_stockfish_candidates() -> list[str]:
    """Every plausible Stockfish binary, best build first.

    Handles the case that catches everyone out: winget and the official zips
    name the file after the instruction set (``stockfish-windows-x86-64-avx2``)
    and put nothing called ``stockfish`` anywhere on PATH.
    """
    override = os.environ.get("STOCKFISH_PATH")
    if override:
        if Path(override).is_file():
            return [override]
        raise EngineNotFound(f"STOCKFISH_PATH is set but not a file: {override}")

    found: list[Path] = []
    seen: set[str] = set()

    def offer(path: Path) -> None:
        try:
            resolved = str(path.resolve())
        except OSError:
            return
        if resolved not in seen and path.is_file():
            seen.add(resolved)
            found.append(path)

    for name in _EXACT_NAMES:
        hit = shutil.which(name)
        if hit:
            offer(Path(hit))

    for directory in _SEARCH_DIRS:
        if not directory.is_dir():
            continue
        # Two levels deep covers "Packages/<pkg>/stockfish/<binary>".
        for pattern in ("stockfish*", "*/stockfish*", "*/*/stockfish*"):
            try:
                for path in directory.glob(pattern):
                    if path.is_file() and (
                        path.suffix.lower() in (".exe", "") and "." not in path.stem[:1]
                    ):
                        offer(path)
            except OSError:
                continue

    found.sort(key=_build_rank)
    return [str(p) for p in found]


def find_stockfish() -> str:
    """The single best candidate, or an explanation of how to supply one."""
    candidates = find_stockfish_candidates()
    if not candidates:
        raise EngineNotFound(
            "No Stockfish binary found. Install it with "
            "'winget install --id Stockfish.Stockfish', or download from "
            "stockfishchess.org/download and set STOCKFISH_PATH to its full path."
        )
    return candidates[0]


@dataclass(frozen=True)
class Line:
    """One principal variation from a MultiPV search."""

    move: chess.Move
    cp: int                       # White's perspective, mate folded into MATE_CP
    pv: tuple[chess.Move, ...]
    rank: int                     # 1 is the engine's first choice
    depth: int = 0                # plies actually reached
    nodes: int = 0


class Analyst:
    """A running Stockfish process you can ask about positions.

    Use as a context manager; the engine process is closed on exit.
    """

    def __init__(self, path: str | None = None, threads: int = 2, hash_mb: int = 256):
        candidates = [path] if path else find_stockfish_candidates()
        if not candidates:
            find_stockfish()                     # raises with the useful message

        last: Exception | None = None
        for candidate in candidates:
            try:
                engine = chess.engine.SimpleEngine.popen_uci(candidate)
            except Exception as exc:             # wrong build for this CPU
                last = exc
                continue
            self.path = candidate
            self._engine = engine
            self._engine.configure({"Threads": threads, "Hash": hash_mb})
            return

        raise EngineNotFound(
            f"Found {len(candidates)} Stockfish binary/binaries but none would "
            f"start on this machine. Last error: {last}"
        )

    def __enter__(self) -> "Analyst":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._engine.quit()

    @property
    def name(self) -> str:
        return self._engine.id.get("name", "unknown")

    def analyse(
        self,
        board: chess.Board,
        depth: int | None = None,
        multipv: int = 1,
        movetime: float | None = None,
        nodes: int | None = None,
        root_moves: list[chess.Move] | None = None,
    ) -> list[Line]:
        """Return up to ``multipv`` lines, best first, scored from White's view.

        Prefer ``movetime`` anywhere a person is waiting: the time a given depth
        takes varies by orders of magnitude between a quiet endgame and a sharp
        middlegame, so a depth limit makes the UI feel randomly broken. Batch
        mining wants the opposite -- ``depth`` keeps results reproducible.
        """
        # ``root_moves`` restricts the search to those moves and ranks every one
        # of them -- how a list of candidates gets a score each from a single
        # search, instead of one search per move queued behind the last.
        available = len(root_moves) if root_moves else board.legal_moves.count()
        if available == 0:
            return []
        multipv = max(1, min(multipv, available))
        if movetime is not None:
            limit = chess.engine.Limit(time=movetime)
        elif nodes is not None:
            limit = chess.engine.Limit(nodes=nodes)
        else:
            limit = chess.engine.Limit(depth=depth if depth is not None else 18)
        # Stream the info lines rather than taking the engine's last word on
        # each one. When a search is stopped on a clock, Stockfish has usually
        # begun re-searching the top line at the next depth, so its most recent
        # report for rank 1 is a one-move stub while rank 3 still holds a full
        # variation from the last completed iteration. Taking the final info per
        # rank therefore shows the *best* line with the *worst* PV.
        seen: dict[int, list[chess.engine.InfoDict]] = {}
        with self._engine.analysis(
            board, limit, multipv=multipv, root_moves=root_moves or None
        ) as analysis:
            for info in analysis:
                if not info.get("pv") or "score" not in info:
                    continue
                seen.setdefault(int(info.get("multipv", 1)), []).append(info)

        # Every line comes from the deepest *completed* iteration: the depth at
        # which each rank reported an exact score. Taking each rank's deepest
        # report on its own -- the first version -- stitched depths together:
        # when the clock stops, Stockfish is part way through the next iteration,
        # so one rank's newest report and another's describe different searches.
        # That put e4 on two lines at once and ranked +0.28 above +0.37.
        exact: dict[int, dict[int, chess.engine.InfoDict]] = {}
        for rank, infos in seen.items():
            for info in infos:
                if info.get("upperbound") or info.get("lowerbound"):
                    continue
                exact.setdefault(int(info.get("depth", 0) or 0), {})[rank] = info
        complete = [d for d, found in exact.items() if set(seen) <= set(found)]

        chosen: dict[int, chess.engine.InfoDict] = {}
        if complete:
            chosen = exact[max(complete)]
        else:
            # Too short a search to finish even one iteration: fall back to each
            # rank's deepest report, keeping only the first line per move.
            used: set[chess.Move] = set()
            for rank in sorted(seen):
                deepest = max(seen[rank], key=lambda i: int(i.get("depth", 0) or 0))
                if deepest["pv"][0] in used:
                    continue
                used.add(deepest["pv"][0])
                chosen[rank] = deepest

        everything = [info for infos in seen.values() for info in infos]
        lines: list[Line] = []
        for rank in sorted(chosen):
            info = chosen[rank]
            head = info["pv"][0]
            # The score is the iteration's; the variation is the longest reported
            # for that same first move, because a completed iteration's own PV is
            # often cut short by a hash hit. Constraining on the head keeps the
            # printed line starting with the move that was scored.
            same_move = [x for x in everything if x.get("pv") and x["pv"][0] == head]
            richest = max(same_move, key=lambda x: len(x["pv"]))
            pv = tuple(richest["pv"]) if len(richest["pv"]) > len(info["pv"]) else tuple(info["pv"])
            cp = info["score"].white().score(mate_score=MATE_CP)
            lines.append(
                Line(
                    move=head,
                    cp=int(cp) if cp is not None else 0,
                    pv=pv,
                    rank=len(lines) + 1,
                    depth=int(info.get("depth", 0) or 0),
                    nodes=int(info.get("nodes", 0) or 0),
                )
            )
        return lines

    def best_move(self, board: chess.Board, depth: int = 18) -> chess.Move | None:
        lines = self.analyse(board, depth=depth, multipv=1)
        return lines[0].move if lines else None

    # Eight rungs, mapped to Stockfish's own skill setting plus a node ceiling.
    # Skill Level alone still finds every tactic at low settings; capping nodes
    # is what actually makes the lower rungs miss things the way a human does.
    LEVELS: dict[int, tuple[int, int]] = {
        1: (0, 1_000),
        2: (3, 4_000),
        3: (6, 12_000),
        4: (9, 40_000),
        5: (12, 120_000),
        6: (15, 400_000),
        7: (18, 1_200_000),
        8: (20, 4_000_000),
    }

    def play(self, board: chess.Board, level: int = 4) -> chess.Move | None:
        """Pick a move at one of eight strength rungs."""
        skill, nodes = self.LEVELS.get(level, self.LEVELS[4])
        self._engine.configure({"Skill Level": skill})
        try:
            result = self._engine.play(board, chess.engine.Limit(nodes=nodes))
            return result.move
        finally:
            self._engine.configure({"Skill Level": 20})
