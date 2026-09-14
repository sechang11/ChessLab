"""Persist mined mistakes and roll them up into study units.

One blunder is an anecdote. The same setup shape appearing in forty of your
games is a gap in your understanding with a name attached, and that is the
thing worth building a drill around. Everything in this module exists to get
from the first to the second.

DuckDB rather than SQLite: the workload is "group a few million rows by pattern
and aggregate", which is exactly what a columnar engine is for, and it is still
a single file with no server.
"""

from __future__ import annotations

import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from contextlib import contextmanager
from typing import Iterable

import duckdb

from .mine import CriticalNode

SCHEMA = """
CREATE TABLE IF NOT EXISTS critical_nodes (
    game_id             VARCHAR,
    ply                 INTEGER,
    move_number         INTEGER,
    fen_before          VARCHAR,
    move_uci            VARCHAR,
    san                 VARCHAR,
    mover_white         BOOLEAN,
    mover_name          VARCHAR,
    before_cp           INTEGER,
    after_cp            INTEGER,
    lost_pct            DOUBLE,
    severity            VARCHAR,
    clock_before        DOUBLE,
    time_pressure       BOOLEAN,
    refutation_uci      VARCHAR,
    refutation_san      VARCHAR,
    motifs              VARCHAR,
    primary_motif       VARCHAR,
    primary_label       VARCHAR,
    primary_detail      VARCHAR,
    precursor_ply       INTEGER,
    precursor_move      VARCHAR,
    precursor_fen       VARCHAR,
    precursor_by_victim BOOLEAN,
    precursor_method    VARCHAR,
    setup_key           VARCHAR,
    setup_label         VARCHAR,
    plies_before        INTEGER,
    pattern             VARCHAR,
    PRIMARY KEY (game_id, ply)
);

CREATE TABLE IF NOT EXISTS drill_reviews (
    card_id       VARCHAR PRIMARY KEY,
    reviews       INTEGER,
    ease          DOUBLE,
    interval_days DOUBLE,
    due_at        DOUBLE,
    last_at       DOUBLE,
    lapses        INTEGER
);

CREATE TABLE IF NOT EXISTS master_games (
    game_id   VARCHAR PRIMARY KEY,
    player    VARCHAR,      -- the collection it came from, not a colour
    white     VARCHAR,
    black     VARCHAR,
    result    VARCHAR,
    played_at VARCHAR,
    event     VARCHAR,
    eco       VARCHAR,
    pgn       VARCHAR
);

CREATE TABLE IF NOT EXISTS course_progress (
    lesson_id VARCHAR,
    player    VARCHAR,
    done_at   DOUBLE,
    note      VARCHAR,
    PRIMARY KEY (lesson_id, player)
);

CREATE TABLE IF NOT EXISTS master_membership (
    game_id VARCHAR,
    player  VARCHAR,
    PRIMARY KEY (game_id, player)
);

CREATE TABLE IF NOT EXISTS stars (
    id         BIGINT,
    kind       VARCHAR,     -- 'game' or 'move'
    game_id    VARCHAR,
    ply        INTEGER,     -- NULL for a whole game
    label      VARCHAR,     -- the SAN, or the game's own description
    note       VARCHAR,
    starred_at DOUBLE
);

CREATE SEQUENCE IF NOT EXISTS stars_id START 1;

CREATE TABLE IF NOT EXISTS drill_log (
    id       BIGINT,
    card_id  VARCHAR,
    logged_at DOUBLE,
    passed   BOOLEAN,
    hinted   BOOLEAN,
    pattern  VARCHAR,
    player   VARCHAR
);

CREATE SEQUENCE IF NOT EXISTS drill_log_id START 1;

CREATE TABLE IF NOT EXISTS imported_games (
    game_id   VARCHAR PRIMARY KEY,
    source    VARCHAR,
    username  VARCHAR,
    played_at VARCHAR,
    pgn       VARCHAR
);
"""

# Added after the first release, so existing corpora need them bolted on.
MIGRATIONS = (
    "ALTER TABLE imported_games ADD COLUMN eco VARCHAR",
    "ALTER TABLE imported_games ADD COLUMN opening VARCHAR",
)


@dataclass(frozen=True)
class PatternRow:
    """One recurring pattern across a player's games."""

    pattern: str
    setup_label: str | None
    motif: str | None
    occurrences: int
    avg_cost: float
    total_cost: float
    games: int
    avg_warning_plies: float | None
    blunders: int = 0
    mistakes: int = 0
    inaccuracies: int = 0

    def __str__(self) -> str:
        warn = (
            f", visible {self.avg_warning_plies:.0f} plies early"
            if self.avg_warning_plies
            else ""
        )
        return (
            f"{self.pattern}  --  {self.occurrences}x across {self.games} games, "
            f"costing {self.avg_cost:.0f} win% each{warn}"
        )


class DatabaseLocked(RuntimeError):
    """The corpus is open elsewhere. Carries advice, not a stack trace."""


def _orbit_is_running(port: int = 8000) -> bool:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/status", timeout=1
        ):
            return True
    except Exception:                                     # noqa: BLE001
        return False


class Store:
    """A DuckDB file holding mined mistakes."""

    def __init__(self, path: str | Path = "data/trainer.duckdb"):
        # Background imports write while the UI reads, so the lock lives here
        # rather than at every call site. Re-entrant because the roll-ups call
        # each other.
        self._lock = threading.RLock()
        # A pool of read connections, built before any writing starts -- see
        # `_reader`. `_readers` is guarded by its own short-lived lock so that
        # borrowing one never waits on the write lock.
        self._readers: list = []
        self._readers_lock = threading.Lock()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.con = duckdb.connect(str(self.path))
        except duckdb.IOException as exc:
            # DuckDB allows one writer at a time, and the running app holds it.
            # Check whether that is actually what is happening rather than
            # guessing, because the advice differs.
            raise DatabaseLocked(
                f"{self.path.name} is open in another process.\n"
                + (
                    "Orbit is running on 127.0.0.1:8000. Stop it with Ctrl+C in\n"
                    "that window, then run this again."
                    if _orbit_is_running()
                    else "Close whatever else has it open, then run this again."
                )
            ) from exc
        self.con.execute(SCHEMA)
        for statement in MIGRATIONS:
            try:
                self.con.execute(statement)
            except duckdb.Error:
                pass                      # already present
        # After the schema exists and before anything can be writing.
        self._open_readers()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            self.con.close()

    # -- raw access, serialised ---------------------------------------------

    def _open_readers(self, count: int = 6) -> None:
        """Build the read pool once, at startup, before anything is writing."""
        try:
            self._readers = [self.con.cursor() for _ in range(count)]
        except Exception:                  # noqa: BLE001 -- fall back to shared
            self._readers = []

    @contextmanager
    def _reader(self):
        """Borrow a read connection, for reads only.

        Every read used to queue behind every write on one connection and one
        mutex, so a background library fetch made the whole app wait: with a
        master collection loading, /api/progress measured 12.9 seconds and
        /api/games 4.9. DuckDB gives each cursor its own transaction over the
        same file, so a reader takes a consistent snapshot instead of a place
        in the queue. Writers still share the one locked connection, because
        DuckDB allows a single writer and that is what the lock is for.

        Built up front rather than on demand: creating a cursor needs the write
        lock, so making one lazily just moved the wait rather than removing it
        -- every endpoint came back at a flat two seconds instead of twelve.
        """
        con = None
        with self._readers_lock:
            if self._readers:
                con = self._readers.pop()
        if con is None:
            # Pool exhausted, or never built. The shared connection still works,
            # it just has to queue.
            with self._lock:
                yield self.con
            return
        try:
            yield con
        finally:
            with self._readers_lock:
                self._readers.append(con)

    def query(self, sql: str, params: list | None = None) -> list[tuple]:
        with self._reader() as con:
            return con.execute(sql, params or []).fetchall()

    def query_one(self, sql: str, params: list | None = None) -> tuple | None:
        with self._reader() as con:
            return con.execute(sql, params or []).fetchone()

    def execute(self, sql: str, params: list | None = None) -> None:
        with self._lock:
            self.con.execute(sql, params or [])

    def record_pgn(
        self, game_id: str, source: str, username: str, played_at: str, pgn: str,
        eco: str | None = None, opening: str | None = None,
    ) -> None:
        """Keep the raw game so the opening explorer can be rebuilt offline."""
        self.execute(
            "INSERT OR REPLACE INTO imported_games "
            "(game_id, source, username, played_at, pgn, eco, opening) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [game_id, source, username, played_at, pgn, eco, opening],
        )

    def openings_by_damage(
        self, player: str | None = None, limit: int = 15
    ) -> list[tuple]:
        """Which openings your mistakes actually happen in."""
        # The player filter belongs in the JOIN, not the WHERE: putting it in
        # the WHERE turns the LEFT JOIN into an inner one and silently drops
        # every opening you play well, which is exactly the useful comparison.
        join, params = ["n.game_id = g.game_id"], []
        if player:
            join.append("lower(n.mover_name) = lower(?)")
            params.append(player)
        return self.query(
            f"""
            SELECT g.opening, any_value(g.eco),
                   count(DISTINCT g.game_id)                            AS games,
                   count(n.ply)                                         AS mistakes,
                   coalesce(sum(n.lost_pct), 0)                         AS damage,
                   count(n.ply) FILTER (WHERE n.severity = 'blunder')   AS blunders
            FROM imported_games g
            LEFT JOIN critical_nodes n ON {" AND ".join(join)}
            WHERE g.opening IS NOT NULL
            GROUP BY g.opening
            ORDER BY damage DESC, games DESC
            LIMIT ?
            """,
            [*params, limit],
        )

    # -- writing -----------------------------------------------------------

    def add(self, nodes: Iterable[CriticalNode]) -> int:
        rows = [self._row(n) for n in nodes]
        if not rows:
            return 0
        with self._lock:
            self.con.executemany(
                "INSERT OR REPLACE INTO critical_nodes VALUES "
                "(" + ",".join(["?"] * 29) + ")",
                rows,
            )
        return len(rows)

    @staticmethod
    def _row(n: CriticalNode) -> tuple:
        p = n.precursor
        return (
            n.game_id, n.ply, n.move_number, n.fen_before, n.move_uci, n.san,
            n.mover_white, n.mover_name, n.before_cp, n.after_cp, n.lost_pct,
            n.severity, n.clock_before, n.time_pressure, n.refutation_uci,
            n.refutation_san, ",".join(n.motifs), n.primary_motif, n.primary_label,
            n.primary_detail,
            p.ply if p else None,
            p.move.uci() if p else None,
            p.fen if p else None,
            p.by_victim if p else None,
            p.method if p else None,
            p.setup_key if p else None,
            p.setup_label if p else None,
            p.plies_before if p else None,
            n.pattern,
        )

    # -- reading -----------------------------------------------------------

    def _where(self, player: str | None, exclude_time_pressure: bool) -> tuple[str, list]:
        clauses, params = ["pattern IS NOT NULL"], []
        if player:
            clauses.append("lower(mover_name) = lower(?)")
            params.append(player)
        if exclude_time_pressure:
            clauses.append("NOT coalesce(time_pressure, FALSE)")
        return " AND ".join(clauses), params

    def top_patterns(
        self,
        player: str | None = None,
        limit: int = 20,
        min_occurrences: int = 2,
        exclude_time_pressure: bool = True,
    ) -> list[PatternRow]:
        """The recurring shapes that actually cost this player games."""
        where, params = self._where(player, exclude_time_pressure)
        rows = self.query(
            f"""
            SELECT pattern,
                   any_value(setup_label),
                   any_value(primary_motif),
                   count(*)                        AS occurrences,
                   avg(lost_pct)                   AS avg_cost,
                   sum(lost_pct)                   AS total_cost,
                   count(DISTINCT game_id)         AS games,
                   avg(plies_before)               AS avg_warning,
                   count(*) FILTER (WHERE severity = 'blunder')    AS blunders,
                   count(*) FILTER (WHERE severity = 'mistake')    AS mistakes,
                   count(*) FILTER (WHERE severity = 'inaccuracy') AS inaccuracies
            FROM critical_nodes
            WHERE {where}
            GROUP BY pattern
            HAVING count(*) >= ?
            ORDER BY total_cost DESC
            LIMIT ?
            """,
            [*params, min_occurrences, limit],
        )
        return [PatternRow(*r) for r in rows]

    def top_setups(
        self, player: str | None = None, limit: int = 15,
        exclude_time_pressure: bool = True,
    ) -> list[tuple]:
        """Root causes, pooled across whatever tactic eventually punished them."""
        where, params = self._where(player, exclude_time_pressure)
        return self.query(
            f"""
            SELECT setup_label,
                   count(*)                AS occurrences,
                   count(DISTINCT primary_motif) AS distinct_punishments,
                   avg(lost_pct)           AS avg_cost,
                   avg(plies_before)       AS avg_warning
            FROM critical_nodes
            WHERE {where} AND setup_label IS NOT NULL
            GROUP BY setup_label
            ORDER BY occurrences DESC
            LIMIT ?
            """,
            [*params, limit],
        )

    def drill_set(self, pattern: str, limit: int = 50) -> list[tuple]:
        """Positions to drill for one pattern, hardest-hitting first.

        Returns the *precursor* position where available -- drilling the move
        that created the problem teaches more than drilling the move that
        finally paid for it.
        """
        return self.query(
            """
            SELECT coalesce(precursor_fen, fen_before) AS fen,
                   coalesce(precursor_move, move_uci)  AS played,
                   san, refutation_san, primary_label, lost_pct, game_id
            FROM critical_nodes
            WHERE pattern = ?
            ORDER BY lost_pct DESC
            LIMIT ?
            """,
            [pattern, limit],
        )

    # -- progress ------------------------------------------------------------

    def log_attempt(
        self, card_id: str, passed: bool, hinted: bool,
        pattern: str | None, player: str | None, at: float,
    ) -> None:
        """One row per answered card. The reviews table holds current state;
        this holds the history, which is what a trend needs."""
        self.execute(
            "INSERT INTO drill_log VALUES "
            "(nextval('drill_log_id'), ?, ?, ?, ?, ?, ?)",
            [card_id, at, passed, hinted, pattern, player],
        )

    def progress(self, player: str | None = None, days: int = 30,
                 now: float | None = None) -> list[tuple]:
        """Attempts and passes per day, oldest first."""
        import time as _time
        now = _time.time() if now is None else now
        since = now - days * 86_400
        where, params = ["logged_at >= ?"], [since]
        if player:
            where.append("lower(player) = lower(?)")
            params.append(player)
        return self.query(
            f"""
            SELECT CAST(to_timestamp(logged_at) AS DATE) AS day,
                   count(*)                                   AS attempts,
                   count(*) FILTER (WHERE passed)             AS passed,
                   count(*) FILTER (WHERE hinted)             AS hinted
            FROM drill_log
            WHERE {" AND ".join(where)}
            GROUP BY day
            ORDER BY day
            """,
            params,
        )

    def drill_totals(self, player: str | None = None) -> dict:
        """Lifetime counts, plus how many distinct days have been drilled."""
        where, params = ["1 = 1"], []
        if player:
            where.append("lower(player) = lower(?)")
            params.append(player)
        row = self.query_one(
            f"""
            SELECT count(*),
                   count(*) FILTER (WHERE passed),
                   count(*) FILTER (WHERE hinted),
                   count(DISTINCT CAST(to_timestamp(logged_at) AS DATE)),
                   max(logged_at)
            FROM drill_log WHERE {" AND ".join(where)}
            """,
            params,
        )
        attempts = row[0] or 0
        return {
            "attempts": attempts,
            "passed": row[1] or 0,
            "hinted": row[2] or 0,
            "days": row[3] or 0,
            "lastAt": row[4],
            "accuracy": round(100.0 * (row[1] or 0) / attempts, 1) if attempts else None,
        }

    def hardest_patterns(self, player: str | None = None, limit: int = 5) -> list[tuple]:
        """Patterns you keep failing, by pass rate rather than by damage."""
        where, params = ["pattern IS NOT NULL"], []
        if player:
            where.append("lower(player) = lower(?)")
            params.append(player)
        return self.query(
            f"""
            SELECT pattern, count(*) AS seen,
                   count(*) FILTER (WHERE passed) AS solved,
                   round(100.0 * count(*) FILTER (WHERE passed) / count(*), 0) AS rate
            FROM drill_log
            WHERE {" AND ".join(where)}
            GROUP BY pattern
            HAVING count(*) >= 2
            ORDER BY rate ASC, seen DESC
            LIMIT ?
            """,
            [*params, limit],
        )

    def time_pressure_split(self, player: str | None = None) -> dict:
        """How much worse the mistakes are when the clock is low.

        The clock is recorded on every mined node and has only ever been used to
        *exclude* time-pressure blunders from the pattern list. It also answers a
        question worth asking directly: if your errors are three times as
        expensive under thirty seconds, that is a clock problem and no amount of
        tactics drilling will touch it.
        """
        where, params = ["1 = 1"], []
        if player:
            where.append("lower(mover_name) = lower(?)")
            params.append(player)
        row = self.query_one(
            f"""
            SELECT
              count(*) FILTER (WHERE time_pressure)                    AS rushed,
              count(*) FILTER (WHERE NOT time_pressure)                AS calm,
              avg(lost_pct) FILTER (WHERE time_pressure)               AS rushed_cost,
              avg(lost_pct) FILTER (WHERE NOT time_pressure)           AS calm_cost,
              count(*) FILTER (WHERE time_pressure AND severity = 'blunder')     AS rushed_blunders,
              count(*) FILTER (WHERE NOT time_pressure AND severity = 'blunder') AS calm_blunders
            FROM critical_nodes
            WHERE {" AND ".join(where)}
            """,
            params,
        )
        if row is None:
            return {}
        rushed, calm, rushed_cost, calm_cost, rb, cb = row
        return {
            "rushed": int(rushed or 0),
            "calm": int(calm or 0),
            "rushedCost": round(float(rushed_cost or 0.0), 1),
            "calmCost": round(float(calm_cost or 0.0), 1),
            "rushedBlunders": int(rb or 0),
            "calmBlunders": int(cb or 0),
        }

    # -- course --------------------------------------------------------------

    def course_done(self, player: str | None = None) -> dict[str, str]:
        """lesson_id -> note, for lessons marked finished.

        `player` is part of the primary key, which DuckDB therefore makes NOT
        NULL, so the shared course rows are stored under the empty string
        rather than NULL. Course progress belongs to whoever is sitting here,
        not to whichever set of games they happen to be analysing.
        """
        rows = self.query(
            "SELECT lesson_id, coalesce(note, '') FROM course_progress "
            "WHERE player = ?",
            [player or ""],
        )
        return {r[0]: r[1] for r in rows}

    def mark_lesson(
        self, lesson_id: str, player: str | None, done: bool,
        note: str | None, at: float,
    ) -> None:
        key = player or ""
        if not done:
            self.execute(
                "DELETE FROM course_progress WHERE lesson_id = ? AND player = ?",
                [lesson_id, key],
            )
            return
        self.execute(
            "INSERT OR REPLACE INTO course_progress VALUES (?, ?, ?, ?)",
            [lesson_id, key, at, note],
        )

    # -- stars ---------------------------------------------------------------

    def star(
        self, kind: str, game_id: str, ply: int | None,
        label: str | None, note: str | None, at: float,
    ) -> None:
        """Add a star, or update the note on one that already exists."""
        if self.is_starred(game_id, ply):
            self.execute(
                "UPDATE stars SET note = ?, label = coalesce(?, label) "
                "WHERE game_id = ? AND ply IS NOT DISTINCT FROM ?",
                [note, label, game_id, ply],
            )
            return
        self.execute(
            "INSERT INTO stars VALUES (nextval('stars_id'), ?, ?, ?, ?, ?, ?)",
            [kind, game_id, ply, label, note, at],
        )

    def unstar(self, game_id: str, ply: int | None) -> None:
        # IS NOT DISTINCT FROM, because a game star has a NULL ply and `= NULL`
        # matches nothing -- the classic way to write a delete that never fires.
        self.execute(
            "DELETE FROM stars WHERE game_id = ? AND ply IS NOT DISTINCT FROM ?",
            [game_id, ply],
        )

    def is_starred(self, game_id: str, ply: int | None) -> bool:
        row = self.query_one(
            "SELECT 1 FROM stars WHERE game_id = ? AND ply IS NOT DISTINCT FROM ?",
            [game_id, ply],
        )
        return row is not None

    def starred_plies(self, game_id: str) -> dict[int, str]:
        """ply -> note, for every starred move in one game."""
        rows = self.query(
            "SELECT ply, coalesce(note, '') FROM stars "
            "WHERE game_id = ? AND ply IS NOT NULL",
            [game_id],
        )
        return {int(r[0]): r[1] for r in rows}

    def stars(self, limit: int = 100) -> list[tuple]:
        """Everything starred, newest first, with the game it belongs to."""
        return self.query(
            """
            SELECT s.kind, s.game_id, s.ply, s.label, s.note, s.starred_at,
                   g.opening, g.played_at, g.pgn
            FROM stars s
            LEFT JOIN imported_games g ON g.game_id = s.game_id
            ORDER BY s.starred_at DESC
            LIMIT ?
            """,
            [limit],
        )

    # -- master library ------------------------------------------------------

    def save_master_games(self, rows: list[dict]) -> int:
        """Bulk-load one collection. Re-fetching replaces rather than doubles.

        The game row is keyed by its own content, so a game in two collections
        is stored once; which collections it belongs to lives in
        `master_membership`. Keeping ownership on the game row instead meant the
        second collection to be fetched silently took the game from the first.
        """
        if not rows:
            return 0
        games = [
            (r["game_id"], r["player"], r["white"], r["black"], r["result"],
             r["played_at"], r["event"], r["eco"], r["pgn"])
            for r in rows
        ]
        links = [(r["game_id"], r["player"]) for r in rows]
        # In slices, because one executemany over several thousand games holds
        # the lock for seconds and every reader waits behind it -- including
        # /api/status, which the app used to boot on.
        chunk = 400
        for start in range(0, len(games), chunk):
            with self._lock:                   # noqa: SLF001 -- bulk load
                self.con.executemany(
                    "INSERT OR REPLACE INTO master_games VALUES (?,?,?,?,?,?,?,?,?)",
                    games[start:start + chunk],
                )
                self.con.executemany(
                    "INSERT OR REPLACE INTO master_membership VALUES (?, ?)",
                    links[start:start + chunk],
                )
        return len(games)

    def backfill_master_membership(self) -> int:
        """Give collections stored before membership existed their rows.

        Only recovers what survived: a game a later collection took is simply
        gone from the earlier one until that collection is fetched again.
        """
        before = self.query_one("SELECT count(*) FROM master_membership")[0]
        self.execute(
            "INSERT OR REPLACE INTO master_membership "
            "SELECT game_id, player FROM master_games WHERE player IS NOT NULL"
        )
        after = self.query_one("SELECT count(*) FROM master_membership")[0]
        return int(after or 0) - int(before or 0)

    def master_collections(self) -> list[tuple]:
        return self.query(
            "SELECT player, count(*) FROM master_membership "
            "GROUP BY player ORDER BY player"
        )

    def master_games(
        self, player: str | None = None, search: str | None = None, limit: int = 200
    ) -> list[tuple]:
        where, params = ["1 = 1"], []
        joins = ""
        if player:
            joins = "JOIN master_membership m ON m.game_id = g.game_id"
            where.append("m.player = ?")
            params.append(player)
        if search:
            where.append(
                "(lower(g.white) LIKE ? OR lower(g.black) LIKE ? "
                "OR lower(g.event) LIKE ? OR lower(g.eco) LIKE ?)"
            )
            params.extend([f"%{search.lower()}%"] * 4)
        return self.query(
            f"""
            SELECT g.game_id, g.player, g.white, g.black, g.result,
                   g.played_at, g.event, g.eco
            FROM master_games g {joins}
            WHERE {" AND ".join(where)}
            ORDER BY g.played_at DESC
            LIMIT ?
            """,
            [*params, limit],
        )

    def master_game(self, game_id: str) -> tuple | None:
        return self.query_one(
            "SELECT game_id, player, white, black, result, played_at, event, eco, pgn "
            "FROM master_games WHERE game_id = ?",
            [game_id],
        )

    def master_pgns(self, player: str) -> list[str]:
        return [r[0] for r in self.query(
            "SELECT g.pgn FROM master_games g "
            "JOIN master_membership m ON m.game_id = g.game_id "
            "WHERE m.player = ?",
            [player],
        )]

    def forget_master(self, player: str) -> int:
        """Drop a collection, and any game no other collection still holds."""
        before = self.query_one(
            "SELECT count(*) FROM master_membership WHERE player = ?", [player]
        )[0]
        self.execute("DELETE FROM master_membership WHERE player = ?", [player])
        self.execute(
            "DELETE FROM master_games WHERE game_id NOT IN "
            "(SELECT game_id FROM master_membership)"
        )
        return int(before or 0)

    def stats(self) -> dict:
        row = self.query_one(
            """
            SELECT count(*), count(DISTINCT game_id), count(DISTINCT pattern),
                   sum(CASE WHEN precursor_ply IS NOT NULL THEN 1 ELSE 0 END)
            FROM critical_nodes
            """
        )
        # SUM over no rows is NULL, and an empty corpus is the first thing a
        # new user sees, so normalise rather than rendering "null".
        return {
            "nodes": row[0] or 0,
            "games": row[1] or 0,
            "patterns": row[2] or 0,
            "with_precursor": row[3] or 0,
        }
