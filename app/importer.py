"""Get games into the corpus, from a site or from pasted text.

Only public game history is fetched, and only for a username the user types in.
Nothing is sent anywhere -- these are read-only GETs against public endpoints.

Lichess is the better source: ask for ``evals=true`` and any game that has been
computer-analysed comes back with evaluations embedded, which means mining it
costs no engine time. Games without evaluations need a local Stockfish, and are
counted and reported rather than silently dropped.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
import re
import urllib.request
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator

import chess
import chess.pgn

from trainer.pipeline import annotate_evals

USER_AGENT = "orbit-trainer/0.1 (personal training tool)"
TIMEOUT = 30

LICHESS_GAMES = "https://lichess.org/api/games/user/{user}"
LICHESS_ONE = "https://lichess.org/game/export/{game_id}"

# lichess.org/abc12345, /abc12345/black, /abc12345#12, or just the bare id.
_LICHESS_LINK = re.compile(
    r"^(?:https?://)?(?:www\.)?lichess\.org/(?:embed/)?([A-Za-z0-9]{8,12})"
    r"(?:/(?:white|black))?(?:[#?].*)?$"
)
_BARE_ID = re.compile(r"^[A-Za-z0-9]{8}$")
CHESSCOM_ARCHIVES = "https://api.chess.com/pub/player/{user}/games/archives"
CHESSCOM_PLAYER = "https://api.chess.com/pub/player/{user}"
CHESSCOM_STATS = "https://api.chess.com/pub/player/{user}/stats"
LICHESS_PLAYER = "https://lichess.org/api/user/{user}"

SOURCES = ("lichess", "chesscom")
# What an account name can look like on either site. Checked before it goes
# anywhere near a URL.
USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,29}$")

# Pasting a whole database would just time out the request.
MAX_PASTE_BYTES = 8_000_000
MAX_PASTE_GAMES = 500


class ImportError_(RuntimeError):
    """Raised when a source can't be reached or the input is unusable."""


@dataclass
class ImportResult:
    """What actually made it into the corpus, not just what was fetched."""

    source: str
    username: str
    games: int              # games read
    with_evals: int         # games that arrived with evaluations
    mined: int              # games actually analysed
    skipped: int            # games with no evals and no engine to supply them
    nodes: int              # critical positions added

    @property
    def usable(self) -> bool:
        return self.mined > 0

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "username": self.username,
            "games": self.games,
            "withEvals": self.with_evals,
            "mined": self.mined,
            "skipped": self.skipped,
            "nodes": self.nodes,
            "usable": self.usable,
        }


def _open(url: str, accept: str = "application/json",
          missing: str = "No such user, or their games are private."):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": accept}
    )
    try:
        return urllib.request.urlopen(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ImportError_(missing) from exc
        if exc.code == 429:
            raise ImportError_("Rate limited. Wait a minute and try again.") from exc
        raise ImportError_(f"Server returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise ImportError_(f"Could not reach the server: {exc.reason}") from exc


def clean_account(source: str, username: str) -> tuple[str, str]:
    """A usable (source, username), or a message saying what is wrong with it."""
    source = source.lower().replace("chess.com", "chesscom").strip()
    if source not in SOURCES:
        raise ImportError_("Choose Lichess or Chess.com.")
    # People paste the address of their profile page, which is a fair guess.
    name = username.strip().rstrip("/").split("/")[-1].lstrip("@")
    if not USERNAME.match(name):
        raise ImportError_(f"\u201c{username.strip()[:40]}\u201d does not look like a username.")
    return source, name


def look_up(source: str, username: str) -> dict:
    """What a site says publicly about an account: its spelling and its ratings.

    Read before linking, so a typo is caught while it is still a typo.
    """
    source, name = clean_account(source, username)
    quoted = urllib.parse.quote(name if source == "lichess" else name.lower())
    ratings: dict[str, dict] = {}
    if source == "lichess":
        with _open(LICHESS_PLAYER.format(user=quoted)) as response:
            data = json.loads(response.read().decode("utf-8"))
        if data.get("disabled"):
            raise ImportError_(f"{name} is a closed account on Lichess.")
        for key in ("bullet", "blitz", "rapid", "classical", "puzzle"):
            perf = (data.get("perfs") or {}).get(key) or {}
            if perf.get("games"):
                ratings[key] = {"rating": perf.get("rating"), "games": perf["games"]}
        return {"source": source, "username": data.get("username") or name,
                "ratings": ratings, "flagged": bool(data.get("tosViolation"))}

    with _open(CHESSCOM_PLAYER.format(user=quoted)) as response:
        data = json.loads(response.read().decode("utf-8"))
    with _open(CHESSCOM_STATS.format(user=quoted)) as response:
        stats = json.loads(response.read().decode("utf-8"))
    for key in ("bullet", "blitz", "rapid"):
        perf = stats.get(f"chess_{key}") or {}
        record = perf.get("record") or {}
        games = sum(record.get(k, 0) for k in ("win", "loss", "draw"))
        if games:
            ratings[key] = {"rating": (perf.get("last") or {}).get("rating"), "games": games}
    puzzles = ((stats.get("tactics") or {}).get("highest") or {}).get("rating")
    if puzzles:
        ratings["puzzle"] = {"rating": puzzles, "games": None}
    # The address keeps the capitals the player chose; the username field does not.
    shown = (data.get("url") or "").rstrip("/").split("/")[-1]
    return {"source": source,
            "username": shown if shown.lower() == name.lower() else name,
            "ratings": ratings, "flagged": "fair_play" in str(data.get("status", ""))}


def account_games(
    source: str, username: str, max_games: int = 200, since: float | None = None
) -> list[chess.pgn.Game]:
    """An account's rated blitz and slower games, newest first.

    Bullet is left out. It is most of what many people play and very little of
    it is about chess: mined together, the scrambles bury everything else.
    ``since`` is a timestamp, and makes "sync" mean "what I played today".
    """
    source, name = clean_account(source, username)
    max_games = max(1, min(max_games, 1000))
    if source == "lichess":
        query = {"max": max_games, "evals": "true", "clocks": "true", "opening": "true",
                 "rated": "true", "perfType": "blitz,rapid,classical"}
        if since:
            query["since"] = int(since * 1000) + 1000
        url = f"{LICHESS_GAMES.format(user=urllib.parse.quote(name))}?{urllib.parse.urlencode(query)}"
        with _open(url, accept="application/x-chess-pgn") as response:
            blob = response.read().decode("utf-8", errors="replace")
        return [g for g in iter_pgn(blob) if has_moves(g)]

    with _open(CHESSCOM_ARCHIVES.format(user=urllib.parse.quote(name.lower()))) as response:
        months = json.loads(response.read().decode("utf-8")).get("archives", [])
    out: list[chess.pgn.Game] = []
    for month in reversed(months):
        if not month.startswith("https://api.chess.com/pub/player/"):
            continue
        with _open(month) as response:
            entries = json.loads(response.read().decode("utf-8")).get("games", [])
        older = False
        for entry in sorted(entries, key=lambda e: -(e.get("end_time") or 0)):
            if since and (entry.get("end_time") or 0) <= since + 1:
                older = True
                break
            if (entry.get("rules") != "chess" or not entry.get("rated")
                    or entry.get("time_class") not in ("blitz", "rapid")):
                continue
            game = next(iter_pgn(entry.get("pgn") or ""), None)
            if game is not None and has_moves(game):
                out.append(game)
            if len(out) >= max_games:
                return out
        if older:
            break
    return out


def fetch_lichess(username: str, max_games: int = 200, rated_only: bool = True) -> str:
    """Return a PGN blob of the user's most recent games."""
    query = urllib.parse.urlencode(
        {
            "max": max(1, min(max_games, 1000)),
            "evals": "true",
            "clocks": "true",
            "opening": "true",
            "rated": "true" if rated_only else "false",
            "perfType": "ultraBullet,bullet,blitz,rapid,classical",
        }
    )
    url = f"{LICHESS_GAMES.format(user=urllib.parse.quote(username))}?{query}"
    with _open(url, accept="application/x-chess-pgn") as response:
        return response.read().decode("utf-8", errors="replace")


def fetch_chesscom(username: str, max_games: int = 200) -> str:
    """Return a PGN blob, walking monthly archives newest-first."""
    url = CHESSCOM_ARCHIVES.format(user=urllib.parse.quote(username.lower()))
    with _open(url) as response:
        archives = json.loads(response.read().decode("utf-8")).get("archives", [])
    if not archives:
        raise ImportError_("That account has no published games.")

    chunks: list[str] = []
    count = 0
    for month_url in reversed(archives):
        with _open(month_url) as response:
            payload = json.loads(response.read().decode("utf-8"))
        for game in reversed(payload.get("games", [])):
            pgn = game.get("pgn")
            if not pgn:
                continue
            chunks.append(pgn.strip())
            count += 1
            if count >= max_games:
                return "\n\n".join(chunks)
    return "\n\n".join(chunks)


def lichess_game_id(text: str) -> str | None:
    """Pull a game id out of a pasted Lichess link, if that is what this is."""
    candidate = text.strip()
    if "\n" in candidate or len(candidate) > 120:
        return None
    match = _LICHESS_LINK.match(candidate)
    if match:
        # Full ids are 8 characters; the longer form appends a colour suffix.
        return match.group(1)[:8]
    return candidate if _BARE_ID.match(candidate) else None


def fetch_lichess_game(game_id: str) -> str:
    """One game by id, with evaluations if it has been analysed."""
    url = f"{LICHESS_ONE.format(game_id=game_id)}?evals=true&clocks=true&opening=true"
    with _open(url, accept="application/x-chess-pgn",
               missing="Lichess has no game at that link.") as response:
        return response.read().decode("utf-8", errors="replace")


def fetch(source: str, username: str, max_games: int = 200) -> str:
    source = source.lower().strip()
    username = username.strip()
    if not username:
        raise ImportError_("Enter a username.")
    if source == "lichess":
        return fetch_lichess(username, max_games)
    if source in ("chesscom", "chess.com"):
        return fetch_chesscom(username, max_games)
    raise ImportError_(f"Unknown source {source!r}.")


def has_moves(game: chess.pgn.Game) -> bool:
    """python-chess hands back an empty Game for junk input rather than None."""
    return game.next() is not None


def iter_pgn(blob: str) -> Iterator[chess.pgn.Game]:
    """Yield games from an in-memory PGN blob."""
    handle = io.StringIO(blob)
    while True:
        game = chess.pgn.read_game(handle)
        if game is None:
            return
        yield game


def mine_games(
    store,
    games: Iterable[chess.pgn.Game],
    source: str,
    username: str,
    analyst=None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> ImportResult:
    """Fold games into the corpus, naming each opening. Reports what was skipped.

    ``should_stop`` is polled between games so a long import can be cancelled
    from the UI without losing the games already mined.
    """
    from trainer.book import OpeningBook
    from trainer.mine import analyse_trace, game_id_for, trace_game

    book = OpeningBook.from_store(store)
    games = list(games)
    if not games:
        raise ImportError_("No games found in that input.")

    with_evals = mined = skipped = nodes = 0
    total = len(games)

    for index, game in enumerate(games, start=1):
        if should_stop is not None and should_stop():
            total = index - 1
            break
        trace = trace_game(game)
        has_evals = any(e is not None for e in trace.evals)
        with_evals += 1 if has_evals else 0

        # Without evaluations there is nothing to mine unless we can produce
        # them ourselves. Count these instead of dropping them silently.
        if not has_evals and analyst is None:
            skipped += 1
        else:
            nodes += store.add(
                analyse_trace(trace, analyst=None if has_evals else analyst)
            )
            mined += 1
            if not has_evals:
                annotate_evals(game, trace.evals)

        # Stored after mining so engine-supplied evaluations travel with it.
        found = book.name_game(game) if not book.empty else None
        store.record_pgn(
            game_id_for(game),
            source,
            username,
            game.headers.get("UTCDate") or game.headers.get("Date", ""),
            str(game),
            eco=found.eco if found else None,
            opening=found.name if found else None,
        )

        if on_progress:
            on_progress(index, total)

    return ImportResult(
        source=source, username=username, games=total, with_evals=with_evals,
        mined=mined, skipped=skipped, nodes=nodes,
    )


def import_games(
    store,
    source: str,
    username: str,
    max_games: int = 200,
    analyst=None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> ImportResult:
    """Fetch a user's games from a site, then mine them."""
    blob = fetch(source, username, max_games)
    games = [g for g in iter_pgn(blob) if has_moves(g)]
    if not games:
        raise ImportError_(
            "Fetched nothing. The account may have no games in that range, "
            "or they may all be unrated."
        )
    return mine_games(store, games, source, username, analyst, on_progress, should_stop)


def import_pgn_text(
    store,
    blob: str,
    username: str = "",
    analyst=None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> ImportResult:
    """Mine PGN pasted or loaded straight from a file."""
    if not blob or not blob.strip():
        raise ImportError_("Paste a game, or a Lichess link.")

    # Pasting the link to a game you just played is the obvious thing to try,
    # so make it work rather than telling the user it is not PGN.
    game_id = lichess_game_id(blob)
    if game_id:
        blob = fetch_lichess_game(game_id)
    if len(blob.encode("utf-8", errors="ignore")) > MAX_PASTE_BYTES:
        raise ImportError_(
            "That is too large to paste. Save it to a file and run "
            "scripts/import_pgn.py instead."
        )

    games = []
    for game in iter_pgn(blob):
        if not has_moves(game):
            continue
        games.append(game)
        if len(games) >= MAX_PASTE_GAMES:
            break
    if not games:
        raise ImportError_(
            "No games found. PGN needs the move text, and ideally the "
            "[%eval ...] comments Lichess includes when you export an "
            "analysed game."
        )
    return mine_games(store, games, "paste", username.strip(), analyst,
                      on_progress, should_stop)
