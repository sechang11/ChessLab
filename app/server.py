"""Orbit -- a training-first chess app.

The board, the analysis and the drills all run against python-chess on the
server, so the browser never has to know the rules. Stockfish is optional:
without it you can still play through positions, review your games and drill
patterns; with it you get evaluation, opponents and engine-graded answers.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta
import pathlib
import sys
import threading
import urllib.parse
import time
from contextlib import contextmanager

import chess
import chess.pgn
import chess.polyglot
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trainer import drills as drill_lib                          # noqa: E402
from trainer import course as course_lib                         # noqa: E402
from trainer import endgames as endgame_lib                      # noqa: E402
from trainer import glossary as glossary_lib                     # noqa: E402
from trainer import compete as compete_lib                       # noqa: E402
from trainer import ratings as rating_lib                        # noqa: E402
from trainer import book as book_lib                             # noqa: E402
from trainer.book import OpeningBook                             # noqa: E402
from trainer.engine import Analyst, EngineNotFound               # noqa: E402
from trainer.evalscale import classify, cp_to_win_pct             # noqa: E402
from trainer import mine as mine_lib                             # noqa: E402
from trainer.mine import analyse_trace, trace_game                # noqa: E402
from trainer.openings import PositionGraph                       # noqa: E402
from trainer.store import Store                                  # noqa: E402

from .games import (                                             # noqa: E402
    Sessions, legal_map, promotion_targets, state_dict,
)
from .jobs import Jobs                                           # noqa: E402
from . import masters as masters_lib
from .importer import (                                          # noqa: E402
    ImportError_, import_games, import_pgn_text, iter_pgn,
)

STATIC = pathlib.Path(__file__).resolve().parent / "static"
DB_PATH = ROOT / "data" / "trainer.duckdb"

APP_NAME = "Orbit"

app = FastAPI(title=APP_NAME, docs_url="/api/docs")
sessions = Sessions()
jobs = Jobs()


# ---------------------------------------------------------------------------
# shared resources
# ---------------------------------------------------------------------------

class EngineHolder:
    """One Stockfish process, serialised. UCI is stateful and single-threaded."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._analyst: Analyst | None = None
        self._error: str | None = None
        self._tried = False

    @contextmanager
    def use(self):
        with self._lock:
            if not self._tried:
                self._tried = True
                try:
                    self._analyst = Analyst()
                except (EngineNotFound, Exception) as exc:  # noqa: B014
                    self._error = str(exc)
            yield self._analyst

    @property
    def error(self) -> str | None:
        return self._error

    def describe(self) -> dict:
        with self.use() as analyst:
            return {
                "available": analyst is not None,
                "name": analyst.name if analyst else None,
                "error": self._error,
            }


engine = EngineHolder()
_store: Store | None = None
_graph: PositionGraph | None = None


_store_init = threading.Lock()


def get_store() -> Store:
    global _store
    with _store_init:
        if _store is None:
            _store = Store(DB_PATH)
        return _store


_book: OpeningBook | None = None


def get_book() -> OpeningBook:
    """ECO names, loaded once. Empty until fetch_reference.py has been run."""
    global _book
    if _book is None:
        _book = OpeningBook.from_store(get_store())
    return _book


def invalidate_graph() -> None:
    global _graph, _book
    _graph = None
    _book = None


def get_graph() -> PositionGraph:
    """Position graph over imported games, rebuilt lazily after each import."""
    global _graph
    if _graph is not None:
        return _graph
    graph = PositionGraph(max_ply=40)
    store = get_store()
    rows = store.query("SELECT pgn FROM imported_games")
    for (pgn,) in rows:
        for game in iter_pgn(pgn):
            graph.add_game(game)
    _graph = graph
    return graph


# ---------------------------------------------------------------------------
# request bodies
# ---------------------------------------------------------------------------

class NewGame(BaseModel):
    mode: str = "play"
    fen: str | None = None
    pgn: str | None = None
    color: str = "white"
    level: int = 4


class MoveIn(BaseModel):
    uci: str


class GotoIn(BaseModel):
    ply: int


class AnalyseIn(BaseModel):
    fen: str
    movetime: float = 1.0        # seconds; a person is waiting on this
    multipv: int = 3
    # Score exactly these moves, one line each. How every continuation in the
    # opening explorer gets a number from a single search.
    moves: list[str] | None = None


class CandidatesIn(BaseModel):
    fen: str
    ucis: list[str] = []
    movetime: float = 0.45       # per candidate, and one for the position


class AttemptIn(BaseModel):
    cardId: str
    fen: str
    uci: str
    playedUci: str


class ScheduleIn(BaseModel):
    cardId: str
    passed: bool
    hinted: bool = False
    pattern: str | None = None
    player: str | None = None


class HintIn(BaseModel):
    fen: str


class ImportIn(BaseModel):
    source: str = "lichess"
    username: str
    maxGames: int = 100


class ImportPgnIn(BaseModel):
    pgn: str
    username: str = ""


class ExplorerIn(BaseModel):
    moves: list[str] = []
    # "" or "you" for your own games; otherwise a collection key from the
    # grandmaster library, so the same view can answer "what do I play here"
    # and "what does Alekhine play here" without a second screen.
    source: str = ""


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

@app.get("/api/status")
def status() -> dict:
    store = get_store()
    stats = store.stats()
    players = [
        r[0] for r in store.query(
            """
            SELECT mover_name FROM critical_nodes
            WHERE mover_name IS NOT NULL
            GROUP BY mover_name ORDER BY count(*) DESC LIMIT 25
            """
        )
    ]
    imported = store.query_one("SELECT count(*) FROM imported_games")[0]
    # How much of the corpus is the bundled demo. A page that says "1 pattern"
    # should be able to say why.
    sample = store.query_one(
        "SELECT count(*) FROM imported_games WHERE source = 'sample'"
    )[0]
    return {
        "app": APP_NAME,
        "engine": engine.describe(),
        "corpus": {
            **stats, "importedGames": imported, "sampleGames": int(sample or 0),
            "players": players,
            # Whether the ECO list has been fetched decides whether anything in
            # the app can name a position, so it belongs in status.
            "openings": len(get_book()),
        },
    }


# ---------------------------------------------------------------------------
# games
# ---------------------------------------------------------------------------

def _engine_reply(game) -> None:
    """Let the engine answer if it's its turn and the game is still live."""
    if game.mode != "play" or game.engine_color is None:
        return
    if game.board.is_game_over() or game.board.turn != game.engine_color:
        return
    with engine.use() as analyst:
        if analyst is None:
            return
        move = analyst.play(game.board, level=game.level)
    if move is not None:
        game.push(move)


@app.post("/api/game")
def new_game(body: NewGame) -> dict:
    loaded: chess.pgn.Game | None = None
    if body.pgn and body.pgn.strip():
        loaded = next(iter_pgn(body.pgn), None)
        if loaded is None or loaded.next() is None:
            raise HTTPException(400, "No playable moves found in that PGN.")
    elif body.fen:
        try:
            chess.Board(body.fen)
        except ValueError:
            raise HTTPException(400, "Invalid FEN.")

    engine_color = None
    orientation = "white" if body.color != "black" else "black"
    if body.mode == "play":
        engine_color = chess.BLACK if body.color == "white" else chess.WHITE

    game = sessions.create(
        mode=body.mode,
        fen=loaded.headers.get("FEN") if loaded and loaded.headers.get("FEN") else body.fen,
        orientation=orientation,
        level=max(1, min(8, body.level)),
        engine_color=engine_color,
    )
    if loaded is not None:
        for node in loaded.mainline():
            if node.move not in game.board.legal_moves:
                break               # stop at the first thing that will not play
            game.push(node.move)
        game.meta["loaded"] = {
            "white": loaded.headers.get("White", "?"),
            "black": loaded.headers.get("Black", "?"),
            "result": loaded.headers.get("Result", "*"),
        }
    return state_dict(game)


@app.get("/api/game/{game_id}")
def get_game(game_id: str) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    return state_dict(game)


@app.post("/api/game/{game_id}/move")
def play_move(game_id: str, body: MoveIn) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    try:
        move = chess.Move.from_uci(body.uci)
    except ValueError:
        raise HTTPException(400, f"Malformed move {body.uci!r}.")
    # Legality is judged against the position on screen, which is not the live
    # one while the viewer is rewound. push() then truncates to that point.
    viewing = game.board if game.cursor is None else game.board_at(game.cursor)
    if move not in viewing.legal_moves:
        raise HTTPException(400, f"{body.uci} is not legal here.")

    game.push(move)
    return state_dict(game)


@app.post("/api/game/{game_id}/engine")
def engine_move(game_id: str) -> dict:
    """Let the engine play its reply. Called after the client has drawn yours."""
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    if not engine.describe()["available"]:
        raise HTTPException(503, engine.error or "No engine available.")
    _engine_reply(game)
    return state_dict(game)


@app.post("/api/game/{game_id}/resign")
def resign(game_id: str) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    game.meta["resigned"] = game.orientation
    return state_dict(game)


@app.post("/api/game/{game_id}/undo")
def undo(game_id: str) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    game.pop()
    # In play mode one undo should take back a full move, not half of one.
    if game.mode == "play" and game.board.turn == game.engine_color:
        game.pop()
    return state_dict(game)


@app.post("/api/game/{game_id}/goto")
def goto(game_id: str, body: GotoIn) -> dict:
    """Move the viewer to a ply. Non-destructive -- the game is left intact."""
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    game.seek(body.ply)
    return state_dict(game)


@app.post("/api/game/{game_id}/flip")
def flip(game_id: str) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    game.orientation = "black" if game.orientation == "white" else "white"
    return state_dict(game)


@app.get("/api/game/{game_id}/pgn")
def game_pgn(game_id: str) -> dict:
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    return {"pgn": game.pgn()}


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

@app.post("/api/analyse")
def analyse(body: AnalyseIn) -> dict:
    try:
        board = chess.Board(body.fen)
    except ValueError:
        raise HTTPException(400, "Invalid FEN.")
    if board.is_game_over():
        # A finished position still has a score, and the move list needs one
        # for the move that finished it: mate is the whole scale, a draw is 0.
        from trainer.evalscale import MATE_CP
        cp = 0
        if board.is_checkmate():
            cp = -MATE_CP if board.turn == chess.WHITE else MATE_CP
        return {
            "lines": [], "gameOver": True, "cp": cp,
            "whiteWinPct": round(cp_to_win_pct(cp), 1),
            "turn": "white" if board.turn else "black",
        }

    root: list[chess.Move] | None = None
    if body.moves:
        root = []
        for uci in body.moves[:24]:
            try:
                move = chess.Move.from_uci(uci)
            except ValueError:
                raise HTTPException(400, f"Malformed move {uci!r}.")
            if move in board.legal_moves and move not in root:
                root.append(move)
        if not root:
            return {"lines": [], "gameOver": False, "depth": 0, "nodes": 0,
                    "turn": "white" if board.turn else "black"}

    with engine.use() as analyst:
        if analyst is None:
            raise HTTPException(
                503, engine.error or "No engine available. Install Stockfish."
            )
        lines = analyst.analyse(
            board,
            movetime=max(0.1, min(10.0, body.movetime)),
            multipv=len(root) if root else max(1, min(6, body.multipv)),
            root_moves=root,
        )

    from trainer.evalscale import win_pct_for

    out = []
    for line in lines:
        probe = board.copy(stack=False)
        sans = []
        for move in line.pv[:12]:
            if move not in probe.legal_moves:
                break
            sans.append(probe.san(move))
            probe.push(move)
        out.append({
            "rank": line.rank,
            "uci": line.move.uci(),
            "san": sans[0] if sans else line.move.uci(),
            "cp": line.cp,
            "winPct": round(win_pct_for(line.cp, board.turn), 1),
            "pv": sans,
        })
    return {
        "lines": out,
        "gameOver": False,
        "turn": "white" if board.turn else "black",
        "depth": max((ln.depth for ln in lines), default=0),
        "nodes": max((ln.nodes for ln in lines), default=0),
    }


@app.get("/api/evalscale")
def eval_scale() -> dict:
    """The thresholds that name a move a blunder, a mistake or an inaccuracy.

    Served rather than copied into the browser, so the marks a live analysis
    board draws and the ones a whole-game review stores come from one set of
    numbers. Two copies of a threshold is how two screens start disagreeing
    about the same move.
    """
    from trainer.evalscale import BANDS, DECIDED_CP
    return {
        "bands": [{"lost": threshold, "severity": severity.value}
                  for threshold, severity in BANDS],
        "decidedCp": DECIDED_CP,
    }


# ---------------------------------------------------------------------------
# patterns and drills
# ---------------------------------------------------------------------------

@app.get("/api/patterns")
def patterns(player: str | None = None, limit: int = 25) -> dict:
    store = get_store()
    rows = store.top_patterns(player=player, limit=limit, min_occurrences=1)
    setups = store.top_setups(player=player, limit=12)
    return {
        "patterns": [
            {
                "pattern": r.pattern,
                "setupLabel": r.setup_label,
                "motif": r.motif,
                "occurrences": r.occurrences,
                "games": r.games,
                "avgCost": round(r.avg_cost, 1),
                "totalCost": round(r.total_cost, 1),
                "avgWarningPlies": (
                    round(r.avg_warning_plies, 1) if r.avg_warning_plies else None
                ),
                "blunders": r.blunders,
                "mistakes": r.mistakes,
                "inaccuracies": r.inaccuracies,
            }
            for r in rows
        ],
        "setups": [
            {
                "label": s[0],
                "occurrences": s[1],
                "distinctPunishments": s[2],
                "avgCost": round(s[3], 1),
                "avgWarningPlies": round(s[4], 1) if s[4] else None,
            }
            for s in setups
        ],
    }


@app.get("/api/drill/next")
def drill_next(
    player: str | None = None, pattern: str | None = None, ahead: bool = False
) -> dict:
    store = get_store()
    card = drill_lib.pick_card(store, player=player, pattern=pattern, ahead=ahead)
    stats = drill_lib.queue_stats(store, player=player)
    if card is None:
        return {"card": None, "queue": stats}
    return {"card": card.to_dict(), "queue": stats}


@app.get("/api/drill/stats")
def drill_stats(player: str | None = None) -> dict:
    store = get_store()
    return drill_lib.queue_stats(store, player=player)


@app.post("/api/drill/attempt")
def drill_attempt(body: AttemptIn) -> dict:
    with engine.use() as analyst:
        try:
            verdict = drill_lib.grade(
                fen=body.fen,
                attempt_uci=body.uci,
                played_uci=body.playedUci,
                analyst=analyst,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    return verdict.to_dict()


@app.post("/api/drill/hint")
def drill_hint(body: HintIn) -> dict:
    try:
        chess.Board(body.fen)
    except ValueError:
        raise HTTPException(400, "Invalid FEN.")
    with engine.use() as analyst:
        return drill_lib.hint(body.fen, analyst)


@app.post("/api/candidates")
def score_candidates(body: CandidatesIn) -> dict:
    """Price each move on a shortlist, and name the best one that is missing.

    Every number is win percentage from the *mover's* side, because that is the
    only frame in which "this costs you 9%" means anything to the person who has
    to choose. Centipawns would need a mental flip every time it is Black.
    """
    try:
        board = chess.Board(body.fen)
    except ValueError:
        raise HTTPException(400, "Invalid FEN.")
    if board.is_game_over():
        raise HTTPException(400, "The game is already over here.")

    moves: list[chess.Move] = []
    seen: set[str] = set()
    for uci in body.ucis[:6]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            raise HTTPException(400, f"Malformed move {uci!r}.")
        if move not in board.legal_moves:
            raise HTTPException(400, f"{board.san(move) if move in board.pseudo_legal_moves else uci} is not legal here.")
        if move.uci() in seen:
            continue
        seen.add(move.uci())
        moves.append(move)

    mover = board.turn
    movetime = max(0.1, min(2.0, body.movetime))

    with engine.use() as analyst:
        if analyst is None:
            raise HTTPException(
                503, engine.error or "No engine available. Install Stockfish."
            )

        def mover_win(cp: int) -> float:
            """cp is White-relative; flip it to the side that has to choose."""
            white = cp_to_win_pct(cp)
            return white if mover else 100.0 - white

        top = analyst.analyse(board, movetime=max(movetime, 0.6), multipv=1)
        if not top:
            raise HTTPException(503, "The engine returned nothing.")
        best_move = top[0].move
        best_win = mover_win(top[0].cp)

        scored = []
        for move in moves:
            probe = board.copy(stack=False)
            san = board.san(move)
            probe.push(move)
            if probe.is_checkmate():
                win = 100.0
            elif probe.is_game_over():
                win = 50.0                     # stalemate and the draws
            else:
                lines = analyst.analyse(probe, movetime=movetime, multipv=1)
                win = mover_win(lines[0].cp) if lines else best_win
            scored.append({
                "uci": move.uci(),
                "san": san,
                "winPct": round(win, 1),
                "lostPct": round(max(0.0, best_win - win), 1),
                "isBest": move == best_move,
            })

    for entry in scored:
        entry["severity"] = classify(entry["lostPct"]).value
    scored.sort(key=lambda e: e["lostPct"])

    found_best = any(e["isBest"] for e in scored)
    return {
        "best": {
            "uci": best_move.uci(),
            "san": board.san(best_move),
            "winPct": round(best_win, 1),
        },
        "candidates": scored,
        # The thing worth knowing: was the right move on the list at all?
        "foundBest": found_best,
        "missedBy": None if found_best or not scored else scored[0]["lostPct"],
    }


@app.post("/api/drill/schedule")
def drill_schedule(body: ScheduleIn) -> dict:
    store = get_store()
    return drill_lib.schedule(
        store, body.cardId, body.passed, hinted=body.hinted,
        pattern=body.pattern, player=body.player,
    )


# ---------------------------------------------------------------------------
# import and explorer
# ---------------------------------------------------------------------------

@app.post("/api/import")
def do_import(body: ImportIn) -> dict:
    """Start a background import. Poll /api/jobs/{id} for progress."""
    return _start_import(
        kind="import",
        label=f"{body.username} on {body.source}",
        total=max(1, min(500, body.maxGames)),
        run=lambda store, analyst, progress, stop: import_games(
            store,
            source=body.source,
            username=body.username,
            max_games=max(1, min(500, body.maxGames)),
            analyst=analyst,
            on_progress=progress,
            should_stop=stop,
        ),
    )


@app.post("/api/import/pgn")
def do_import_pgn(body: ImportPgnIn) -> dict:
    """Start a background import of pasted PGN."""
    return _start_import(
        kind="import",
        label="pasted PGN",
        total=0,
        run=lambda store, analyst, progress, stop: import_pgn_text(
            store,
            body.pgn,
            body.username,
            analyst=analyst,
            on_progress=progress,
            should_stop=stop,
        ),
    )


def _start_import(kind: str, label: str, total: int, run) -> dict:
    """Shared plumbing: one worker thread, its own engine, progress reporting."""
    if jobs.active(kind):
        raise HTTPException(409, "An import is already running. Wait for it to finish.")
    store = get_store()

    def work(job) -> dict:
        job.message = f"Fetching {label}…"
        # A dedicated engine process, so a long import does not block the
        # analysis board or a drill the user is in the middle of.
        analyst = None
        try:
            try:
                analyst = Analyst(threads=2)
            except Exception:                       # noqa: BLE001
                analyst = None                      # mine only what has evals

            def progress(done: int, count: int) -> None:
                job.done, job.total = done, count
                job.message = f"Mining game {done} of {count}"

            result = run(store, analyst, progress, job.cancelled)
        finally:
            if analyst is not None:
                analyst.close()

        invalidate_graph()
        return {**result.to_dict(), "corpus": store.stats(),
                "engineUsed": analyst is not None}

    job = jobs.start(kind, work, total=total)
    return job.to_dict()


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "No such job. It may have finished long ago.")
    return job.to_dict()


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str) -> dict:
    if not jobs.cancel(job_id):
        raise HTTPException(400, "That job is not running.")
    return {"ok": True}


@app.post("/api/reference/openings")
def fetch_reference_openings() -> dict:
    """Fetch the ECO list into the running server's own database connection.

    DuckDB allows a single writer, so a command-line script cannot touch the
    corpus while Orbit is running. Rather than making people stop the server,
    the script asks the server to do it.
    """
    if jobs.active("reference"):
        raise HTTPException(409, "A reference fetch is already running.")
    store = get_store()

    def work(job) -> dict:
        job.total = len(book_lib.OPENING_FILES)
        job.message = "Downloading opening names..."

        def progress(done: int, total: int, filename: str) -> None:
            job.done, job.total = done, total
            job.message = f"Reading {filename}"

        count = book_lib.fetch_openings(store, on_progress=progress)
        job.message = "Naming games already in the corpus..."
        named = book_lib.backfill_names(store)
        invalidate_graph()
        return {"openings": count, "named": named}

    return jobs.start("reference", work, total=len(book_lib.OPENING_FILES)).to_dict()


@app.get("/api/progress")
def progress(player: str | None = None, days: int = 30) -> dict:
    """Lifetime totals, a daily trend, and the patterns you keep failing."""
    store = get_store()
    totals = store.drill_totals(player)
    daily = [
        {"day": str(r[0]), "attempts": r[1], "passed": r[2], "hinted": r[3]}
        for r in store.progress(player, days=max(7, min(120, days)))
    ]

    # A streak is consecutive days ending today or yesterday; missing today is
    # not yet a broken streak, because the day is not over.
    streak = 0
    if daily:
        seen = {row["day"] for row in daily}
        cursor = date.today()
        if cursor.isoformat() not in seen:
            cursor -= timedelta(days=1)
        while cursor.isoformat() in seen:
            streak += 1
            cursor -= timedelta(days=1)

    return {
        "totals": totals,
        "streak": streak,
        "daily": daily,
        "hardest": [
            {"pattern": r[0], "seen": r[1], "solved": r[2], "rate": int(r[3])}
            for r in store.hardest_patterns(player)
        ],
    }


@app.get("/api/glossary")
def glossary(player: str | None = None) -> dict:
    """The tactical vocabulary, with how often each has happened to you."""
    return {
        "categories": glossary_lib.CATEGORIES,
        "terms": glossary_lib.build(get_store(), player),
    }



# Both the typewriter and the typographic apostrophe appear in opening names.
APOSTROPHES = ("'", "\u2019")
# A SQL literal holding one apostrophe, which needs doubling inside quotes.
SQL_APOSTROPHE = "''''"


_EXAMPLES_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "motif_examples.json"
_examples_cache: dict | None = None


def _book_examples() -> dict:
    """Worked positions per motif, built by scripts/build_examples.py."""
    global _examples_cache
    if _examples_cache is None:
        try:
            _examples_cache = json.loads(_EXAMPLES_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _examples_cache = {}
    return _examples_cache


@app.get("/api/glossary/examples")
def glossary_examples(motif: str, player: str | None = None, limit: int = 4) -> dict:
    """Positions showing one motif -- textbook first, then your own games.

    Both kinds are described identically: the position, and the single move
    that creates the thing being named. The client only has to put a board on
    screen and play one move.
    """
    def landed(fen: str, uci: str) -> str | None:
        """The position the move produces, so the client can show it without
        needing a chess engine of its own."""
        try:
            board = chess.Board(fen)
            move = chess.Move.from_uci(uci)
        except ValueError:
            return None
        if move not in board.legal_moves:
            return None
        board.push(move)
        return board.fen()

    book = [
        {
            "fen": e["fen"], "uci": e["uci"], "san": e["san"],
            "fenAfter": landed(e["fen"], e["uci"]),
            "source": "puzzle", "puzzleId": e.get("puzzleId"),
            "confirmed": e.get("confirmed", False),
        }
        for e in _book_examples().get(motif, [])[:limit]
    ]

    # A motif the mover inflicts on themselves is shown on their own move; one
    # the refutation creates is shown on the refutation.
    own_goal = motif in mine_lib.SELF_INFLICTED
    where, params = ["primary_motif = ?"], [motif]
    if player:
        where.append("lower(mover_name) = lower(?)")
        params.append(player)
    rows = get_store().query(
        f"""
        SELECT fen_before, move_uci, san, refutation_uci, refutation_san,
               game_id, ply, move_number
        FROM critical_nodes
        WHERE {" AND ".join(where)}
        ORDER BY lost_pct DESC
        LIMIT ?
        """,
        [*params, max(1, min(8, limit))],
    )

    yours = []
    for fen_before, move_uci, san, ref_uci, ref_san, game_id, ply, number in rows:
        try:
            board = chess.Board(fen_before)
        except ValueError:
            continue
        if own_goal:
            fen, uci, label = fen_before, move_uci, san
        else:
            if not ref_uci:
                continue
            move = chess.Move.from_uci(move_uci)
            if move not in board.legal_moves:
                continue
            board.push(move)                 # the position the refutation meets
            fen, uci, label = board.fen(), ref_uci, ref_san
        yours.append({
            "fen": fen, "uci": uci, "san": label, "source": "yours",
            "fenAfter": landed(fen, uci),
            "gameId": game_id, "ply": ply, "moveNumber": number,
        })

    return {"motif": motif, "book": book, "yours": yours}


@app.get("/api/openings/search")
def search_openings(q: str = "", limit: int = 30) -> dict:
    """Free-text search over the ECO reference list.

    Forgiving about how the names are actually written, because nobody types
    them the way the book spells them: apostrophes are dropped, so "kings
    indian" finds the King's Indian; British spelling is folded to American,
    so "defence" finds a Defense; and the words may arrive in any order, so
    "indian kings" works too.

    Ranked rather than merely filtered: an exact ECO code first, then names
    that *start* with what was typed, then names that merely contain the
    words. Typing "sicilian" should reach the Sicilian Defense before the
    Anti-Sicilians, and "b20" should land on B20 exactly.
    """
    raw = q.strip().lower()
    if len(raw) < 2:
        return {"openings": []}
    term = raw.replace(APOSTROPHES[0], "").replace(APOSTROPHES[1], "")
    term = term.replace("defence", "defense")
    words = [w for w in term.split() if w]
    if not words:
        return {"openings": []}

    # The stored name is normalised the same way, in SQL, so the comparison is
    # like-for-like rather than "close enough".
    name_expr = (
        "replace(replace(lower(name), "
        + SQL_APOSTROPHE
        + ", ''), 'defence', 'defense')"
    )
    where = " AND ".join([name_expr + " LIKE ?"] * len(words))
    params: list = [f"%{w}%" for w in words]
    # The book keeps one row per position, so a single name spans several
    # rows at different depths. Keep the shallowest, which is the line that
    # defines the opening rather than a continuation of it.
    sql = f"""
        SELECT eco, name, ply, pgn, epd FROM (
            SELECT eco, name, ply, pgn, epd,
                   row_number() OVER (PARTITION BY name ORDER BY ply) AS seq
            FROM openings
            WHERE ({where}) OR lower(eco) = ?
        )
        WHERE seq = 1
        ORDER BY
            CASE WHEN lower(eco) = ?     THEN 0
                 WHEN {name_expr} LIKE ? THEN 1
                 ELSE 2 END,
            -- Shortest name first, so a family beats its own sub-variations:
            -- searching "kings indian" must not return eight King's Indian
            -- Attack sidelines and never mention the Defense.
            length(name), ply, name
        LIMIT ?
    """
    params += [raw, raw, f"{term}%", limit]
    try:
        rows = get_store().query(sql, params)
    except Exception:
        # The table only exists once the reference list has been fetched.
        return {"openings": []}
    return {
        "openings": [
            {"eco": r[0], "name": r[1], "ply": r[2], "pgn": r[3], "epd": r[4]}
            for r in rows
        ]
    }


@app.get("/api/openings/damage")
def openings_damage(player: str | None = None, limit: int = 20) -> dict:
    """Which openings your mistakes actually happen in."""
    rows = get_store().openings_by_damage(player=player, limit=limit)
    return {
        "hasNames": not get_book().empty,
        "openings": [
            {
                "opening": r[0], "eco": r[1], "games": r[2],
                "mistakes": r[3], "damage": round(r[4], 1), "blunders": r[5],
                "perGame": round(r[4] / r[2], 1) if r[2] else 0.0,
            }
            for r in rows
        ],
    }


@app.get("/api/explorer/summary")
def explorer_summary() -> dict:
    """Lines you actually play, and the positions where your play diverges."""
    graph = get_graph()
    if not graph.nodes or graph.root is None:
        return {"empty": True, "popular": None, "best": None, "branches": []}

    total = graph.nodes[graph.root].games
    # With a small corpus a fixed threshold finds nothing, so scale it -- but
    # never below two games, or every one-off transposition looks like a choice.
    floor = max(2, total // 12)

    def line(walked) -> dict:
        return {"moves": walked.sans, "games": walked.games,
                "score": round(walked.score, 1), "text": str(walked),
                "plies": len(walked.sans)}

    branches = []
    for node in graph.branch_points(min_games=floor, top=10):
        kids = [e for e in graph.children(node.key) if e.games >= max(1, floor // 4)]
        branches.append({
            "line": graph.line_to(node),
            "path": list(node.path),
            "games": node.games,
            "scoreWhite": round(node.white_pct, 1),
            "replies": [
                {"san": e.san, "uci": e.uci, "games": e.games,
                 "share": round(100.0 * e.games / node.games, 1) if node.games else 0.0}
                for e in kids[:5]
            ],
        })

    return {
        "empty": False,
        "games": total,
        "popular": line(graph.walk(depth=16, by="popular")),
        # Where the same position stops recurring is where preparation actually
        # runs out. "Best scoring line" was tempting but means nothing: with each
        # side picking its own best move, the final score belongs to neither.
        "book": line(graph.walk(depth=16, min_games=2, by="popular")),
        "branches": branches,
    }


@app.post("/api/explorer")
def explorer(body: ExplorerIn) -> dict:
    """Children of the position reached by the given moves, in your own games."""
    source = (body.source or "").strip()
    graph = get_graph() if source in ("", "you") else master_graph(source)
    board = chess.Board()
    # Kept alongside the UCIs because the book indexes its lines in SAN.
    sans: list[str] = []
    history: list[dict] = []
    for uci in body.moves:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            raise HTTPException(400, f"Malformed move {uci!r}.")
        if move not in board.legal_moves:
            raise HTTPException(400, f"{uci} is not legal here.")
        # Per ply, with the position each move produced, so the line can be
        # drawn as a move list and every move in it scored.
        history.append({
            "san": board.san(move), "uci": move.uci(),
            "white": board.turn == chess.WHITE,
            "moveNumber": board.fullmove_number,
        })
        sans.append(history[-1]["san"])
        board.push(move)
        history[-1]["fen"] = board.fen()

    key = chess.polyglot.zobrist_hash(board)
    node = graph.nodes.get(key)
    children = graph.children(key) if node else []
    total = sum(e.games for e in children) or 1
    book = get_book()
    named = book.name_line(
        [chess.Move.from_uci(u) for u in body.moves]
    ) if body.moves else None
    # Theory from here, whether or not you have ever played it. This is what
    # keeps the explorer walkable past the edge of your own games.
    theory = [
        {"san": board.san(move), "uci": move.uci(),
         "eco": opening.eco, "name": opening.name, "lines": lines}
        for move, opening, lines in book.continuations(board, tuple(sans))
    ]
    return {
        "fen": board.fen(),
        "turn": "white" if board.turn else "black",
        "startFen": chess.STARTING_FEN,
        "history": history,
        # Enough for the board to take a move itself. Exploring past the games
        # and past the book is the point of an engine beside the explorer.
        "legal": legal_map(board),
        "promotesFrom": promotion_targets(board),
        "lastMove": ([history[-1]["uci"][:2], history[-1]["uci"][2:4]]
                     if history else None),
        "check": (chess.square_name(board.king(board.turn))
                  if board.is_check() and board.king(board.turn) is not None
                  else None),
        "opening": str(named) if named else None,
        "openingFamily": named.family if named else None,
        "book": theory,
        "games": node.games if node else 0,
        "source": source or "you",
        "empty": not graph.nodes,
        "moves": [
            {
                "san": e.san,
                "uci": e.uci,
                "games": e.games,
                "share": round(100.0 * e.games / total, 1),
                "scoreForMover": round(e.score_for(board.turn), 1),
            }
            for e in children[:14]
        ],
    }


# ---------------------------------------------------------------------------
# game review
# ---------------------------------------------------------------------------

def _mark_from_node(node) -> dict:
    return {
        "severity": node.severity,
        "lostPct": round(node.lost_pct, 1),
        "motif": node.primary_label,
        "detail": node.primary_detail,
        "pattern": node.pattern,
        "precursorPly": node.precursor.ply if node.precursor else None,
        "setupLabel": node.precursor.setup_label if node.precursor else None,
    }


def _plies_payload(trace, marks: dict[int, dict]) -> list[dict]:
    """Every ply with its evaluation and whatever was found at it.

    Shared by the stored-game review and the live analysis board, so a game you
    have imported and a game you just pasted are described identically.
    """
    # A precursor is worth marking on the timeline too -- it is the move worth
    # studying, and it never looks wrong on its own.
    setups = {
        int(m["precursorPly"]): m
        for m in marks.values() if m.get("precursorPly") is not None
    }
    out = []
    for ply, move in enumerate(trace.moves):
        cp = trace.evals[ply]
        mark = marks.get(ply)
        # From the position, not the index: a game that starts with Black to
        # move has a Black move at ply 0.
        before = trace.states[ply]
        out.append({
            "ply": ply,
            "moveNumber": before.fullmove_number,
            "white": before.turn == chess.WHITE,
            "san": trace.sans[ply],
            "uci": move.uci(),
            "fenBefore": trace.states[ply].fen(),
            "fenAfter": trace.states[ply + 1].fen(),
            "cp": cp,
            "winPct": round(cp_to_win_pct(cp), 1) if cp is not None else None,
            "clock": trace.clocks[ply],
            "severity": mark["severity"] if mark else None,
            "lostPct": mark["lostPct"] if mark else None,
            "motif": mark["motif"] if mark else None,
            "detail": mark["detail"] if mark else None,
            "pattern": mark["pattern"] if mark else None,
            "isSetup": ply in setups,
            "setupFor": setups[ply]["pattern"] if ply in setups else None,
        })
    return out


def _accuracy(plies: list[dict]) -> dict:
    """Accuracy per player, from the win probability each move gave away.

    The curve is Lichess's: a move that costs nothing scores 100, and the score
    falls off exponentially with the win percentage surrendered. Their published
    figure additionally weights each move by the volatility of the position
    around it, so a slip in a sharp position counts for more than one in a dead
    drawn ending; this is the plain mean of the per-move scores instead, which
    tracks it closely and is a great deal easier to explain. Expect a point or
    two of difference against the same game on Lichess.
    """
    import math

    scores: dict[bool, list[float]] = {True: [], False: []}
    previous: float | None = None
    for ply in plies:
        win_white = ply["winPct"]
        if win_white is None:
            previous = None
            continue
        if previous is not None:
            mover = ply["white"]
            # From the mover's own side: how much of their winning chances went.
            before = previous if mover else 100.0 - previous
            after = win_white if mover else 100.0 - win_white
            lost = max(0.0, before - after)
            score = 103.1668 * math.exp(-0.04354 * lost) - 3.1669
            scores[mover].append(max(0.0, min(100.0, score)))
        previous = win_white

    out: dict = {}
    for mover, label in ((True, "white"), (False, "black")):
        got = scores[mover]
        out[label] = round(sum(got) / len(got), 1) if got else None
        out[label + "Moves"] = len(got)
    return out


def _counts(marks: dict[int, dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for mark in marks.values():
        out[mark["severity"]] = out.get(mark["severity"], 0) + 1
    return out


@app.post("/api/game/{game_id}/review")
def analyse_whole_game(game_id: str) -> dict:
    """Run the miner over a live analysis board and return the same shape as
    a stored game review -- so a pasted game gets a graph and annotations
    without having to be imported first."""
    game = sessions.get(game_id)
    if game is None:
        raise HTTPException(410, "That game is no longer open.")
    if not game.ucis:
        raise HTTPException(400, "There are no moves to analyse yet.")
    if jobs.active("review"):
        raise HTTPException(409, "An analysis is already running.")

    pgn_text = game.pgn()
    total = len(game.ucis)

    def work(job) -> dict:
        job.total = total
        job.message = f"Analysing {total} plies\u2026"
        analyst = None
        try:
            try:
                analyst = Analyst(threads=2)
            except Exception:                       # noqa: BLE001
                raise RuntimeError(
                    "No engine available, so a game cannot be analysed."
                )
            loaded = next(iter_pgn(pgn_text), None)
            if loaded is None:
                raise RuntimeError("That board could not be read back as a game.")
            trace = trace_game(loaded)
            nodes = analyse_trace(trace, analyst=analyst)
        finally:
            if analyst is not None:
                analyst.close()

        marks = {n.ply: _mark_from_node(n) for n in nodes}
        job.done = total
        payload = _plies_payload(trace, marks)
        return {
            "plies": payload,
            "counts": _counts(marks),
            "accuracy": _accuracy(payload),
            "hasEvals": any(e is not None for e in trace.evals),
        }

    return jobs.start("review", work, total=total).to_dict()


@app.get("/api/games")
def list_games(player: str | None = None, limit: int = 60) -> dict:
    """Imported games, newest first, with how many mistakes each contains."""
    store = get_store()
    rows = store.query(
        """
        SELECT g.game_id, g.source, g.username, g.played_at, g.pgn, g.eco, g.opening,
               count(n.ply) FILTER (WHERE n.severity IN ('mistake', 'blunder'))
        FROM imported_games g
        LEFT JOIN critical_nodes n ON n.game_id = g.game_id
        GROUP BY g.game_id, g.source, g.username, g.played_at, g.pgn, g.eco, g.opening
        ORDER BY g.played_at DESC
        LIMIT ?
        """,
        [max(1, min(200, limit))],
    )

    out = []
    for game_id, source, username, played_at, pgn, eco, opening, errors in rows:
        game = next(iter_pgn(pgn), None)
        if game is None:
            continue
        white = game.headers.get("White", "?")
        black = game.headers.get("Black", "?")
        if player and player.lower() not in (white.lower(), black.lower()):
            continue
        out.append({
            "gameId": game_id,
            "source": source,
            "eco": eco,
            # Our own ECO lookup, falling back to whatever the source claimed.
            "opening": opening or game.headers.get("Opening", ""),
            "playedAt": played_at,
            "white": white,
            "black": black,
            "result": game.headers.get("Result", "*"),
            "mistakes": int(errors or 0),
        })
    return {"games": out}


@app.get("/api/games/{game_id}")
def review_game(game_id: str) -> dict:
    """One stored game unrolled: every ply with its evaluation and mistakes."""
    store = get_store()
    row = store.query_one(
        "SELECT pgn, username, eco, opening FROM imported_games WHERE game_id = ?",
        [game_id],
    )
    if row is None:
        raise HTTPException(404, "That game is not in the corpus.")

    game = next(iter_pgn(row[0]), None)
    if game is None:
        raise HTTPException(404, "That game could not be read back.")
    trace = trace_game(game)

    marks = {
        int(r[0]): {
            "severity": r[1], "lostPct": round(r[2], 1),
            "motif": r[3], "detail": r[4], "pattern": r[5],
            "precursorPly": r[6], "setupLabel": r[7],
        }
        for r in store.query(
            """
            SELECT ply, severity, lost_pct, primary_label, primary_detail,
                   pattern, precursor_ply, setup_label
            FROM critical_nodes WHERE game_id = ?
            """,
            [game_id],
        )
    }
    plies = _plies_payload(trace, marks)

    return {
        "gameId": game_id,
        "white": trace.white,
        "black": trace.black,
        "result": game.headers.get("Result", "*"),
        "playedAt": game.headers.get("UTCDate") or game.headers.get("Date", ""),
        "opening": row[3] or game.headers.get("Opening", ""),
        "eco": row[2] or "",
        "startFen": trace.states[0].fen(),
        "plies": plies,
        "counts": _counts(marks),
        "accuracy": _accuracy(plies),
        "hasEvals": any(p["cp"] is not None for p in plies),
    }


# ---------------------------------------------------------------------------
# course
# ---------------------------------------------------------------------------

class LessonIn(BaseModel):
    lessonId: str
    done: bool = True
    note: str | None = None


_STRUCTURES_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "structure_examples.json"
_structures_cache: dict | None = None


def _structure_examples() -> dict:
    global _structures_cache
    if _structures_cache is None:
        try:
            _structures_cache = json.loads(_STRUCTURES_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _structures_cache = {}
    return _structures_cache


def _resolve_example(ref: str) -> dict | None:
    """Turn "motif:fork" into a position, from whichever collection owns it.

    Every source was verified for its own reasons before the course existed:
    motifs by a tagger and a detector agreeing, endgames by being played to a
    finish, structures by a detector plus a filter for whether the diagram
    actually reads as an example. A reference that resolves to nothing is
    dropped rather than faked.
    """
    kind, _, key = ref.partition(":")
    if kind == "motif":
        entries = _book_examples().get(key) or []
        if not entries:
            return None
        best = entries[0]
        board = chess.Board(best["fen"])
        move = chess.Move.from_uci(best["uci"])
        after = board.copy(stack=False)
        after.push(move)
        return {
            "ref": ref, "kind": "motif", "fen": after.fen(),
            "highlight": [best["uci"][:2], best["uci"][2:4]],
            "caption": f"{best['san']} — {key.replace('_', ' ')}",
            "source": "Lichess puzzle, confirmed by our own detector",
        }
    if kind == "endgame":
        found = endgame_lib.BY_ID.get(key)
        if found is None:
            return None
        return {
            "ref": ref, "kind": "endgame", "fen": found.fen, "highlight": [],
            "caption": f"{found.name} — {found.you} to play, {found.goal}",
            "source": "Verified by playing it out against the engine",
            "href": "#/endgames?id=" + key,
        }
    if kind == "tabiya":
        entry = _tabiya().get(key)
        if entry is None:
            return None
        return {
            "ref": ref, "kind": "tabiya", "fen": entry["fen"], "highlight": [],
            "caption": f"{entry['name']} — {entry['line']}",
            "source": f"The position {entry['games']} of {entry['pool']} library "
                      f"games in this opening pass through",
            "href": "#/openings",
        }
    if kind == "structure":
        entries = _structure_examples().get(key) or []
        if not entries:
            return None
        best = entries[0]
        return {
            "ref": ref, "kind": "structure", "fen": best["fen"],
            "highlight": best.get("squares", []),
            "caption": best["caption"],
            "source": f"{best.get('game', '')} {best.get('year', '')}".strip(),
        }
    return None


_TABIYA_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "tabiya.json"
_tabiya_cache: dict | None = None

# How many of a motif's positions are spent as worked examples. Everything
# after this is held back, because setting an exercise you have just been given
# the answer to is not setting an exercise.
SHOWN_EXAMPLES = 4


def _tabiya() -> dict:
    global _tabiya_cache
    if _tabiya_cache is None:
        try:
            _tabiya_cache = json.loads(_TABIYA_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _tabiya_cache = {}
    return _tabiya_cache


def _resolve_exercises(ref: str, limit: int = 4) -> list[dict]:
    """Positions to solve, from the part of the pool not already shown."""
    _, _, key = ref.partition(":")
    pool = (_book_examples().get(key) or [])[SHOWN_EXAMPLES:]
    out = []
    for entry in pool[:limit]:
        try:
            board = chess.Board(entry["fen"])
            move = chess.Move.from_uci(entry["uci"])
        except ValueError:
            continue
        if move not in board.legal_moves:
            continue
        out.append({
            "fen": entry["fen"], "uci": entry["uci"], "san": entry["san"],
            "turn": "white" if board.turn else "black", "motif": key,
        })
    return out


@app.get("/api/course")
def get_course() -> dict:
    """The whole syllabus, with how far through it you are.

    Not filtered by the analysed-as player: the course belongs to whoever is
    sitting here, not to whichever set of games they are currently looking at.
    Reading it per-player while writing it globally is exactly the mismatch
    that made the first version forget every tick.
    """
    done = get_store().course_done(None)
    modules = [course_lib.to_dict(m, set(done)) for m in course_lib.MODULES]
    for module in modules:
        for lesson in module["lessons"]:
            found = [_resolve_example(ref) for ref in lesson.get("examples", [])]
            lesson["diagrams"] = [d for d in found if d]
            lesson["puzzles"] = [
                {"ref": ref, "positions": _resolve_exercises(ref)}
                for ref in lesson.get("exercises", [])
            ]
    total = sum(len(m["lessons"]) for m in modules)
    return {
        "modules": modules,
        "notes": done,
        "total": total,
        "done": sum(m["done"] for m in modules),
        "minutes": sum(m["minutes"] for m in modules),
    }


@app.post("/api/course/lesson")
def set_lesson(body: LessonIn) -> dict:
    if body.lessonId not in course_lib.LESSONS:
        raise HTTPException(404, "No such lesson.")
    get_store().mark_lesson(
        body.lessonId, None, body.done, body.note, time.time()
    )
    return {"lessonId": body.lessonId, "done": body.done}


# ---------------------------------------------------------------------------
# coach
# ---------------------------------------------------------------------------

# What each recommendation needs before it is allowed to speak. Stated as data
# rather than buried in branches, because the honesty of this page rests on it.
COACH_EVIDENCE = {
    "pattern-weakest": "four or more answered cards on one pattern",
    "pattern-costliest": "a shape that has cost you something in two games",
    "opening": "three games in one opening",
    "clock": "five mistakes made under thirty seconds",
    "endgames": "one endgame played out",
}


def _focus(**kwargs) -> dict:
    kwargs.setdefault("evidence", [])
    kwargs.setdefault("actions", [])
    return kwargs


@app.get("/api/coach")
def coach(player: str | None = None) -> dict:
    """Three things to work on, ranked, each with the numbers behind it."""
    store = get_store()
    stats = store.stats()
    imported = store.query_one("SELECT count(*) FROM imported_games")[0] or 0
    sample = store.query_one(
        "SELECT count(*) FROM imported_games WHERE source = 'sample'"
    )[0] or 0

    focus: list[dict] = []
    unavailable: list[dict] = []

    def cannot(key: str) -> None:
        unavailable.append({"id": key, "need": COACH_EVIDENCE[key]})

    # -- the corpus itself ---------------------------------------------------
    own = int(imported) - int(sample)
    if own < 20:
        focus.append(_focus(
            id="import", weight=1000 + (20 - own) * 100,
            title="Import your own games",
            why="Everything else here is built from your games, and there are "
                f"{own} of them. Two hundred is where the patterns start being "
                "about you rather than about chance.",
            evidence=[f"{own} of your own games, {int(sample)} bundled samples"],
            actions=[{"label": "Import games", "href": "#/import"}],
        ))

    # -- what you keep failing ----------------------------------------------
    hardest = [r for r in store.hardest_patterns(player=player, limit=8) if (r[1] or 0) >= 4]
    if hardest:
        pattern, seen, solved, rate = hardest[0]
        focus.append(_focus(
            id="pattern-weakest", weight=600 + (100 - float(rate or 0)) * (seen or 0),
            title=f"Drill: {pattern}",
            why="This is the shape you answer worst, and a low pass rate on a "
                "pattern you have seen repeatedly is the clearest signal in the "
                "app that something is genuinely not understood.",
            evidence=[f"{int(rate or 0)}% solved, {solved} of {seen} attempts"],
            actions=[
                {"label": "Drill this pattern",
                 "href": "#/drills?pattern=" + urllib.parse.quote(pattern)},
                {"label": "See where it happens", "href": "#/patterns"},
            ],
        ))
    else:
        cannot("pattern-weakest")

    # -- what costs the most, whether or not you have drilled it -------------
    costly = store.top_patterns(player=player, limit=3, min_occurrences=2)
    if costly:
        top = costly[0]
        already = any(f["id"] == "pattern-weakest" and top.pattern in f["title"]
                      for f in focus)
        if not already:
            warning = float(top.avg_warning_plies or 0)
            actions = [{"label": "Drill this pattern",
                        "href": "#/drills?pattern=" + urllib.parse.quote(top.pattern)}]
            why = ("The most expensive recurring shape in your games, measured "
                   "by total win probability lost rather than by how often it "
                   "happens.")
            if warning >= 1.5:
                why += (f" It announces itself about {warning:.0f} plies early -- "
                        "study the move that sets it up, not the tactic that "
                        "finishes it.")
            focus.append(_focus(
                id="pattern-costliest", weight=300 + float(top.total_cost or 0),
                title=f"Understand: {top.setup_label or top.pattern}",
                why=why,
                evidence=[
                    f"{top.occurrences} occurrences across {top.games} games",
                    f"{float(top.total_cost or 0):.0f} win% lost in total",
                ],
                actions=actions,
            ))
    else:
        cannot("pattern-costliest")

    # -- the opening it keeps happening in -----------------------------------
    openings = [o for o in store.openings_by_damage(player=player, limit=6)
                if (o[2] or 0) >= 3]
    if openings:
        name, eco, games, mistakes, damage, blunders = openings[0][:6]
        per = float(damage or 0) / max(1, int(games or 1))
        focus.append(_focus(
            id="opening", weight=200 + per * 5,
            title=f"Opening: {name}",
            why="The opening your mistakes happen in most. Walking the line "
                "until the position where your games diverge is usually faster "
                "than drilling the tactics it produces.",
            evidence=[f"{int(games)} games, {int(mistakes or 0)} mistakes, "
                      f"{per:.0f} win% lost per game"],
            actions=[
                {"label": "Explore the line", "href": "#/openings"},
                {"label": "Quiz the theory", "href": "#/openings"},
            ],
        ))
    else:
        cannot("opening")

    # -- the clock -----------------------------------------------------------
    clock = store.time_pressure_split(player=player)
    if clock.get("rushed", 0) >= 5 and clock.get("calm", 0) >= 5:
        ratio = clock["rushedCost"] / clock["calmCost"] if clock["calmCost"] else 0
        if ratio >= 1.3:
            focus.append(_focus(
                id="clock", weight=250 + (ratio - 1) * 200,
                title="Your mistakes are a clock problem",
                why="Errors made with under thirty seconds cost markedly more "
                    "than the rest. That is a time-management gap, and tactics "
                    "training does not close it -- playing slower does.",
                evidence=[
                    f"{clock['rushedCost']} win% lost per rushed mistake, "
                    f"{clock['calmCost']} otherwise",
                    f"{clock['rushed']} rushed mistakes, {clock['calm']} unhurried",
                ],
                actions=[{"label": "See the games", "href": "#/review"}],
            ))
    else:
        cannot("clock")

    # -- endgames ------------------------------------------------------------
    tried = store.query_one(
        "SELECT count(*) FROM drill_log WHERE pattern LIKE 'Endgame:%'"
        + (" AND lower(player) = lower(?)" if player else ""),
        [player] if player else [],
    )[0] or 0
    if not tried:
        focus.append(_focus(
            id="endgames", weight=180,
            title="Play one endgame out",
            why="Eleven positions with known results, none of them attempted. "
                "These are the cheapest half-points in chess and the only part "
                "of the game where memorising the answer is the correct "
                "strategy.",
            evidence=["0 of 11 theoretical endgames played"],
            actions=[{"label": "Open the endgames", "href": "#/endgames"}],
        ))

    # -- what is actually due right now --------------------------------------
    queue = drill_lib.queue_stats(store, player=player)
    waiting = int(queue.get("due", 0)) + int(queue.get("new", 0))
    if waiting:
        focus.append(_focus(
            id="due", weight=400 + waiting * 4,
            title=f"Answer the {waiting} cards waiting",
            why="Scheduling only works if the cards get answered on the day "
                "they come back. This is the least interesting item here and "
                "the one that does the most.",
            evidence=[f"{queue.get('due', 0)} due, {queue.get('new', 0)} never seen"],
            actions=[{"label": "Start drilling", "href": "#/drills"}],
        ))

    focus.sort(key=lambda f: -f["weight"])
    return {
        "player": player,
        "queue": queue,
        "corpus": {
            "games": int(imported), "sample": int(sample), "own": own,
            "mistakes": stats.get("nodes", 0), "patterns": stats.get("patterns", 0),
        },
        # Three. A coach that hands you nine things has handed you none.
        "focus": focus[:3],
        "later": focus[3:],
        "unavailable": unavailable,
    }


# ---------------------------------------------------------------------------
# endgames
# ---------------------------------------------------------------------------

@app.get("/api/endgames")
def list_endgames() -> dict:
    """The theoretical library, grouped. Small and fixed, so no paging."""
    return {
        "groups": [
            {"name": name, "items": [endgame_lib.to_dict(e) for e in items]}
            for name, items in endgame_lib.by_group().items()
        ],
        "count": len(endgame_lib.ENDGAMES),
    }


@app.get("/api/endgames/{endgame_id}")
def get_endgame(endgame_id: str) -> dict:
    found = endgame_lib.BY_ID.get(endgame_id)
    if found is None:
        raise HTTPException(404, "No such endgame.")
    return endgame_lib.to_dict(found)


# ---------------------------------------------------------------------------
# ratings, standings and competition
# ---------------------------------------------------------------------------

_RATINGS_PATH = ROOT / "data" / "ratings.json"
_ratings_cache: dict | None = None


def _ratings() -> dict:
    global _ratings_cache
    if _ratings_cache is None:
        try:
            _ratings_cache = json.loads(_RATINGS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _ratings_cache = {"standings": [], "curve": [], "totals": {}}
    return _ratings_cache


class CalcIn(BaseModel):
    rating: float = 1500
    opponent: float = 1500
    k: int = 20
    opponents: list[float] | None = None
    score: float | None = None


@app.get("/api/ratings")
def ratings_overview(sort: str = "peak", limit: int = 100) -> dict:
    """Standings mined from the library, and Elo audited against the same games.

    The standings are the library's record of a player, not a live ranking --
    a peak of 2882 in 2014 is a fact about the games Orbit holds. Saying
    "current world number one" would be a claim about a FIDE list nobody here
    has fetched.
    """
    data = _ratings()
    rows = list(data.get("standings", []))
    if sort == "recent":
        rows.sort(key=lambda r: (-(r.get("lastYear") or 0), -(r.get("last") or 0)))
    elif sort == "score":
        rows.sort(key=lambda r: -(r.get("score") or 0))
    elif sort == "games":
        rows.sort(key=lambda r: -(r.get("games") or 0))
    else:
        rows.sort(key=lambda r: (-(r.get("peak") or 0), -(r.get("games") or 0)))
    rows = rows[:limit]
    # Only offer a "see the games" link where a collection actually exists.
    # A link that lands on an empty Masters page is worse than no link.
    collections = _collection_names()
    for row in rows:
        surname = (row.get("name") or "").split(",")[0].strip()
        row["collection"] = surname if surname.lower() in collections else None
    return {
        "standings": rows,
        "curve": data.get("curve", []),
        "totals": data.get("totals", {}),
        "sort": sort,
    }


def _collection_names() -> set[str]:
    """Lower-cased names of the master collections currently loaded."""
    try:
        store = get_store()
        return {
            (name or "").lower()
            for (name,) in store.query("SELECT DISTINCT player FROM master_games")
        }
    except Exception:                                     # noqa: BLE001
        return set()


@app.post("/api/ratings/calc")
def ratings_calc(body: CalcIn) -> dict:
    """Every number the rating page shows, computed in one place.

    The formula is three lines and the browser could run it -- but then it
    would exist twice, and the copy nobody tests is the one that drifts. On
    localhost the round trip is cheaper than the mistake.
    """
    exp = rating_lib.expected(body.rating, body.opponent)
    outcomes = []
    for label, score in (("Win", 1.0), ("Draw", 0.5), ("Loss", 0.0)):
        change = rating_lib.apply_result(body.rating, body.opponent, score, body.k)
        outcomes.append({
            "label": label,
            "delta": round(change.delta, 1),
            "after": round(change.after, 1),
        })
    out = {
        "expected": round(100 * exp, 1),
        "gap": round(body.rating - body.opponent, 1),
        "outcomes": outcomes,
        "k": body.k,
        # What the library actually saw at this gap, when it saw enough of it.
        "observed": _observed_for(abs(body.rating - body.opponent)),
    }
    if body.opponents and body.score is not None:
        perf = rating_lib.performance(body.opponents, body.score)
        out["performance"] = None if perf is None else round(perf)
        out["field"] = round(sum(body.opponents) / len(body.opponents))
    return out


def _observed_for(gap: float) -> dict | None:
    """The audited row covering this rating gap, if there is one."""
    band = rating_lib.bucket_of(gap)
    if band is None:
        return None
    for row in _ratings().get("curve", []):
        if row["low"] == band[0] and row["high"] == band[1]:
            return row
    return None


@app.get("/api/compete/guide")
def compete_guide() -> dict:
    """How to enter and play in tournaments. Prose, and labelled as such."""
    return {"sections": [compete_lib.to_dict(s) for s in compete_lib.GUIDE]}


# ---------------------------------------------------------------------------
# grandmaster library
# ---------------------------------------------------------------------------

# One position graph per collection, built on first use. Rebuilt when a
# collection is fetched again or forgotten.
_master_graphs: dict[str, PositionGraph] = {}


def master_graph(player: str) -> PositionGraph:
    graph = _master_graphs.get(player)
    if graph is not None:
        return graph
    graph = PositionGraph(max_ply=40)
    for pgn in get_store().master_pgns(player):
        for game in iter_pgn(pgn):
            graph.add_game(game)
    _master_graphs[player] = graph
    return graph


class MasterFetchIn(BaseModel):
    # One collection, or a whole roster in one job.
    key: str = ""
    keys: list[str] = []
    limit: int = 3000


@app.get("/api/masters/library")
def masters_library(q: str = "", kind: str = "", limit: int = 60) -> dict:
    """What the library has, and how much of it you have already pulled down."""
    try:
        entries = masters_lib.index()
    except masters_lib.MastersError as exc:
        raise HTTPException(503, str(exc)) from exc
    store = get_store()
    # Collections stored before membership existed have no rows in it.
    store.backfill_master_membership()
    have = {row[0]: int(row[1]) for row in store.master_collections()}

    term = q.strip().lower()
    out = []
    for entry in entries:
        if kind and entry["kind"] != kind:
            continue
        if term and term not in entry["name"].lower() and term not in entry["key"].lower():
            continue
        out.append({**entry, "loaded": have.get(entry["key"], 0)})
    # Whatever you already have first: it is the part that works offline.
    out.sort(key=lambda e: (-e["loaded"], e["name"].lower()))
    return {"collections": out[:limit], "total": len(out), "loadedCount": len(have)}


@app.get("/api/masters/rosters")
def masters_rosters() -> dict:
    """Curated groups, with how much of each you already have."""
    try:
        groups = masters_lib.rosters()
    except masters_lib.MastersError as exc:
        raise HTTPException(503, str(exc)) from exc
    have = {row[0]: int(row[1]) for row in get_store().master_collections()}
    for group in groups:
        group["loaded"] = sum(1 for k in group["keys"] if k in have)
        group["games"] = sum(have.get(k, 0) for k in group["keys"])
    return {"rosters": groups}


@app.post("/api/masters/fetch")
def masters_fetch(body: MasterFetchIn) -> dict:
    """Download and store one collection or a whole roster, on a worker thread."""
    if jobs.active("masters"):
        raise HTTPException(409, "A collection is already being fetched.")
    store = get_store()
    keys = [k for k in ([body.key] if body.key else []) + list(body.keys) if k]
    if not keys:
        raise HTTPException(400, "Nothing to fetch.")
    # A roster of fifty is a lot of games; cap each one so a batch stays a
    # download rather than an afternoon.
    limit = max(1, min(8000, body.limit))

    def work(job) -> dict:
        job.total = len(keys)
        done: list[dict] = []
        for position, key in enumerate(keys):
            if job.cancelled():
                break
            job.done = position
            job.message = f"{key} ({position + 1} of {len(keys)})"
            try:
                rows = masters_lib.fetch(key, limit=limit)
            except masters_lib.MastersError as exc:
                # One unavailable collection must not lose the other forty-nine.
                done.append({"player": key, "games": 0, "error": str(exc)})
                continue
            saved = store.save_master_games(rows)
            _master_graphs.pop(key, None)
            done.append({"player": key, "games": saved})
        job.done = len(done)
        return {
            "collections": done,
            "games": sum(d["games"] for d in done),
            "failed": [d["player"] for d in done if d.get("error")],
        }

    return jobs.start("masters", work, total=len(keys)).to_dict()


@app.get("/api/masters/games")
def masters_games(player: str = "", q: str = "", limit: int = 150) -> dict:
    rows = get_store().master_games(
        player=player or None, search=q or None, limit=max(1, min(400, limit))
    )
    return {
        "games": [
            {
                "gameId": r[0], "player": r[1], "white": r[2], "black": r[3],
                "result": r[4], "playedAt": r[5], "event": r[6], "eco": r[7],
            }
            for r in rows
        ]
    }


@app.get("/api/masters/game/{game_id}")
def masters_game(game_id: str) -> dict:
    row = get_store().master_game(game_id)
    if row is None:
        raise HTTPException(404, "No such game in the library.")
    return {
        "gameId": row[0], "player": row[1], "white": row[2], "black": row[3],
        "result": row[4], "playedAt": row[5], "event": row[6], "eco": row[7],
        "pgn": row[8],
    }


def _is_named(header: str, key: str) -> bool:
    """Does this PGN name look like the collection it came from?

    Filenames are squashed surnames ("VachierLagrave"); headers are "Vachier
    Lagrave, Maxime". Compare on letters alone, which is crude and right often
    enough -- and when it is wrong the study simply opens on the other side,
    which the reader can flip.
    """
    flat = "".join(c for c in header.lower() if c.isalpha())
    want = "".join(c for c in key.lower() if c.isalpha())
    return bool(want) and want in flat


@app.get("/api/masters/game/{game_id}/study")
def study_master_game(game_id: str, player: str = "") -> dict:
    """One game as a sequence of positions, for guessing your way through."""
    row = get_store().master_game(game_id)
    if row is None:
        raise HTTPException(404, "No such game in the library.")
    game = next(iter_pgn(row[8]), None)
    if game is None:
        raise HTTPException(422, "That game could not be read.")

    white = game.headers.get("White", "?")
    black = game.headers.get("Black", "?")
    key = player or row[1] or ""
    # Study the side the collection is about; a game between two library
    # players opens on whichever collection you came from.
    you = "black" if (_is_named(black, key) and not _is_named(white, key)) else "white"

    board = game.board()
    plies = []
    for node in game.mainline():
        move = node.move
        if move not in board.legal_moves:
            break
        plies.append({
            "ply": len(plies),
            "san": board.san(move),
            "uci": move.uci(),
            "white": board.turn == chess.WHITE,
            "moveNumber": board.fullmove_number,
            "fenBefore": board.fen(),
        })
        board.push(move)

    if not plies:
        raise HTTPException(422, "That game has no moves in it.")
    return {
        "gameId": game_id,
        "white": white,
        "black": black,
        "result": game.headers.get("Result", "*"),
        "event": game.headers.get("Event", ""),
        "playedAt": game.headers.get("Date", ""),
        "eco": game.headers.get("ECO", ""),
        "you": you,
        "startFen": game.board().fen(),
        "plies": plies,
    }


@app.delete("/api/masters/{player}")
def masters_forget(player: str) -> dict:
    removed = get_store().forget_master(player)
    _master_graphs.pop(player, None)
    return {"player": player, "removed": removed}


# ---------------------------------------------------------------------------
# stars
# ---------------------------------------------------------------------------

class StarIn(BaseModel):
    gameId: str
    ply: int | None = None
    label: str | None = None
    note: str | None = None


@app.get("/api/stars")
def list_stars(limit: int = 100) -> dict:
    out = []
    for kind, game_id, ply, label, note, at, opening, played_at, pgn in get_store().stars(limit=limit):
        # Player names live in the PGN headers, not in a column -- the same
        # place /api/games reads them from.
        game = next(iter_pgn(pgn), None) if pgn else None
        out.append({
            "kind": kind,
            "gameId": game_id,
            "ply": None if ply is None else int(ply),
            "label": label,
            "note": note,
            "starredAt": at,
            "opening": opening or (game.headers.get("Opening", "") if game else ""),
            "playedAt": played_at,
            "white": game.headers.get("White", "?") if game else "?",
            "black": game.headers.get("Black", "?") if game else "?",
        })
    return {"stars": out}


@app.get("/api/stars/{game_id}")
def stars_for_game(game_id: str) -> dict:
    store = get_store()
    return {
        "game": store.is_starred(game_id, None),
        "plies": {str(k): v for k, v in store.starred_plies(game_id).items()},
    }


@app.post("/api/stars/toggle")
def toggle_star(body: StarIn) -> dict:
    """One endpoint for on and off, because the button is one button."""
    store = get_store()
    if store.is_starred(body.gameId, body.ply):
        store.unstar(body.gameId, body.ply)
        return {"starred": False}
    store.star(
        kind="move" if body.ply is not None else "game",
        game_id=body.gameId, ply=body.ply,
        label=body.label, note=body.note, at=time.time(),
    )
    return {"starred": True}


@app.post("/api/stars/note")
def star_note(body: StarIn) -> dict:
    """Attach or replace the note on a star, creating it if needed."""
    store = get_store()
    store.star(
        kind="move" if body.ply is not None else "game",
        game_id=body.gameId, ply=body.ply,
        label=body.label, note=body.note, at=time.time(),
    )
    return {"starred": True, "note": body.note}


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------

EXPORT_COLUMNS = [
    "game_id", "ply", "move_number", "mover", "fen_before", "move_uci", "san",
    "refutation_san", "severity", "lost_pct", "primary_label", "pattern",
    "setup_label", "plies_before", "precursor_fen", "precursor_move",
]


def _export_rows(player: str | None) -> list[tuple]:
    store = get_store()
    where, params = "pattern IS NOT NULL", []
    if player:
        where += " AND lower(mover_name) = lower(?)"
        params.append(player)
    return store.query(
        f"""
        SELECT game_id, ply, move_number,
               CASE WHEN mover_white THEN 'white' ELSE 'black' END,
               fen_before, move_uci, san, refutation_san, severity, lost_pct,
               primary_label, pattern, setup_label, plies_before,
               precursor_fen, precursor_move
        FROM critical_nodes
        WHERE {where}
        ORDER BY lost_pct DESC
        """,
        params,
    )


@app.get("/api/export/drills.csv")
def export_csv(player: str | None = None) -> Response:
    """Every mined mistake as a spreadsheet, so it can be worked on elsewhere."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(EXPORT_COLUMNS)
    writer.writerows(_export_rows(player))
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="orbit-drills.csv"'},
    )


@app.get("/api/export/drills.pgn")
def export_pgn(player: str | None = None) -> Response:
    """The same mistakes as PGN, one position per game.

    Not a puzzle file: what is stored is the move that lost and the move that
    punished it, not a proven best line, so the export says exactly that rather
    than dressing it up as a solution.
    """
    chunks: list[str] = []
    for row in _export_rows(player):
        (game_id, ply, move_number, mover, fen, uci, san, refutation, severity,
         lost, motif, pattern, setup, before, prec_fen, prec_move) = row

        game = chess.pgn.Game()
        # PGN readers are happiest with plain ASCII in the tag pairs.
        game.headers["Event"] = "Orbit - a mistake to study"
        game.headers["Site"] = f"orbit/{game_id}#{ply}"
        game.headers["White"] = mover.capitalize() + " to move"
        game.headers["Black"] = pattern or motif or "?"
        game.headers["Result"] = "*"
        game.headers["SetUp"] = "1"
        game.headers["FEN"] = fen
        game.headers["Annotator"] = "Orbit"
        board = chess.Board(fen)
        game.setup(board)

        note = [f"{severity}, costing {round(lost, 1)} win%."]
        if setup:
            note.append(f"Set up {before} plies earlier: {setup}.")
        if motif:
            note.append(f"Punished by: {motif}.")
        game.comment = " ".join(note)

        node = game
        for step in (uci, None):
            if step is None:
                break
            try:
                move = chess.Move.from_uci(step)
            except ValueError:
                break
            if move not in board.legal_moves:
                break
            node = node.add_variation(move)
            node.comment = f"the move played{'' if not refutation else f'; {refutation} refutes it'}"
            board.push(move)
        chunks.append(str(game))

    body = "\n\n".join(chunks) if chunks else "% nothing mined yet\n"
    return Response(
        body,
        media_type="application/x-chess-pgn",
        headers={"Content-Disposition": 'attachment; filename="orbit-drills.pgn"'},
    )


# ---------------------------------------------------------------------------
# static
# ---------------------------------------------------------------------------

@app.middleware("http")
async def no_store_static(request, call_next):
    """Serve assets uncached.

    You will be editing these files while the app is open, and a browser
    holding a stale app.js against a fresh app.css produces a broken layout
    that looks like a real bug.
    """
    response = await call_next(request)
    if request.url.path.startswith("/static/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.exception_handler(HTTPException)
def http_error(request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
