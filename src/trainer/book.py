"""Name positions and games from the ECO opening list.

Loaded once into memory: 3,810 entries is nothing, and a per-ply database
round-trip while naming a forty-move game is not worth paying for.

Lookups are keyed on the position rather than the move sequence, so a line
reached by transposition is still named -- 1.Nf3 Nc6 2.e4 e5 3.Bb5 is the Ruy
Lopez even though nobody played 1.e4 first.
"""

from __future__ import annotations

import io
import urllib.request
from dataclasses import dataclass

import chess
import chess.pgn

OPENINGS_BASE = "https://raw.githubusercontent.com/lichess-org/chess-openings/master/"
OPENING_FILES = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")
USER_AGENT = "orbit-trainer/0.1 (personal training tool)"

OPENINGS_SCHEMA = """
CREATE TABLE IF NOT EXISTS openings (
    epd  VARCHAR PRIMARY KEY,
    eco  VARCHAR,
    name VARCHAR,
    ply  INTEGER,
    pgn  VARCHAR
);
"""


@dataclass(frozen=True)
class Opening:
    eco: str
    name: str
    ply: int

    @property
    def family(self) -> str:
        """The opening without its variation, e.g. "Ruy Lopez"."""
        return self.name.split(":", 1)[0].strip()

    def __str__(self) -> str:
        return f"{self.eco} {self.name}"


class OpeningBook:
    """Position -> opening name, for as long as the process lives."""

    def __init__(self, rows: list[tuple] | None = None):
        self._by_epd: dict[str, Opening] = {}
        # How many named lines run through each SAN prefix -- see `load`.
        self._weight: dict[tuple[str, ...], int] = {}
        if rows:
            self.load(rows)

    @classmethod
    def from_store(cls, store) -> "OpeningBook":
        try:
            rows = store.query("SELECT epd, eco, name, ply, pgn FROM openings")
        except Exception:                       # noqa: BLE001 -- table not fetched yet
            rows = []
        return cls(rows)

    def load(self, rows) -> None:
        for row in rows:
            epd, eco, name, ply = row[0], row[1], row[2], row[3]
            self._by_epd[epd] = Opening(eco=eco, name=name, ply=int(ply))
            pgn = row[4] if len(row) > 4 else None
            if not pgn:
                continue
            sans = tuple(t for t in pgn.split() if not t.endswith("."))
            # Count the named lines passing through every prefix of this line.
            # It is the only measure of an opening's weight available without
            # a games database, and it ranks the way a player would.
            for cut in range(1, len(sans) + 1):
                prefix = sans[:cut]
                self._weight[prefix] = self._weight.get(prefix, 0) + 1

    def __len__(self) -> int:
        return len(self._by_epd)

    @property
    def empty(self) -> bool:
        return not self._by_epd

    def at(self, board: chess.Board) -> Opening | None:
        return self._by_epd.get(board.epd())

    def continuations(
        self, board: chess.Board, path: tuple[str, ...] = ()
    ) -> list[tuple[chess.Move, "Opening", int]]:
        """Named positions exactly one legal move from here, weightiest first.

        Asked of the position rather than the move order, so a transposition
        into a named line is found by the same lookup as the direct route --
        the reason the book is keyed on EPD in the first place. ``path`` is
        the line in SAN that reached this position; it is what makes the
        descendant count available, and when a transposition means the path
        is not the book's own, the count is simply zero and the fallback
        ordering takes over.
        """
        found: list[tuple[chess.Move, Opening, int]] = []
        for move in board.legal_moves:
            san = board.san(move)
            board.push(move)
            opening = self._by_epd.get(board.epd())
            board.pop()
            if opening is None:
                continue
            found.append((move, opening, self._weight.get(tuple(path) + (san,), 0)))
        # A00 is ECO's own bucket for irregular openings, so it breaks ties in
        # the right direction when nothing has any descendants at all.
        found.sort(key=lambda t: (
            -t[2], t[1].eco.upper() == "A00", t[1].ply, len(t[1].name), t[1].name,
        ))
        return found

    def name_line(self, moves, start: chess.Board | None = None) -> Opening | None:
        """The deepest named position a line passes through.

        Deepest, not first: every game passes through "King's Pawn Game" on
        move one, and that is not what anyone means by the opening.
        """
        board = start.copy(stack=False) if start else chess.Board()
        best: Opening | None = None
        for move in moves:
            if move not in board.legal_moves:
                break
            board.push(move)
            found = self._by_epd.get(board.epd())
            if found is not None and (best is None or found.ply >= best.ply):
                best = found
            # Openings stop somewhere; past 30 plies nothing is named anyway.
            if board.ply() > 30:
                break
        return best

    def name_game(self, game) -> Opening | None:
        """Name a python-chess Game, honouring any custom starting position."""
        board = game.board()
        return self.name_line((node.move for node in game.mainline()), start=board)


# --------------------------------------------------------------------------
# fetching
# --------------------------------------------------------------------------

def _read_games(blob: str):
    handle = io.StringIO(blob)
    while True:
        game = chess.pgn.read_game(handle)
        if game is None:
            return
        yield game


def fetch_openings(store, on_progress=None) -> int:
    """Download the ECO list and key every line by the position it reaches.

    Keying on the position rather than the move sequence is what lets a
    transposition still be named -- the same reason the opening explorer hashes
    positions instead of building a move-order trie.
    """
    store.execute(OPENINGS_SCHEMA)
    rows: list[tuple] = []
    seen: set[str] = set()

    for index, filename in enumerate(OPENING_FILES, start=1):
        request = urllib.request.Request(
            OPENINGS_BASE + filename, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8")
        for line in text.splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            eco, label, pgn = parts[0], parts[1], parts[2]
            board = chess.Board()
            ply = 0
            try:
                for token in pgn.split():
                    if token.endswith("."):
                        continue
                    board.push_san(token)
                    ply += 1
            except ValueError:
                continue                      # a line we cannot replay is no use
            epd = board.epd()
            if epd in seen:
                continue                      # shortest name for a position wins
            seen.add(epd)
            rows.append((epd, eco, label, ply, pgn))
        if on_progress:
            on_progress(index, len(OPENING_FILES), filename)

    store.execute("DELETE FROM openings")
    with store._lock:                          # noqa: SLF001 -- bulk load
        store.con.executemany(
            "INSERT OR REPLACE INTO openings VALUES (?, ?, ?, ?, ?)", rows
        )
    return len(rows)


def backfill_names(store) -> int:
    """Name games imported before the opening list existed."""
    book = OpeningBook.from_store(store)
    if book.empty:
        return 0
    named = 0
    for game_id, pgn in store.query(
        "SELECT game_id, pgn FROM imported_games WHERE opening IS NULL"
    ):
        game = next(_read_games(pgn), None)
        if game is None:
            continue
        found = book.name_game(game)
        if found is None:
            continue
        store.execute(
            "UPDATE imported_games SET eco = ?, opening = ? WHERE game_id = ?",
            [found.eco, found.name, game_id],
        )
        named += 1
    return named
