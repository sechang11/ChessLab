"""A library of grandmaster games, indexed by player.

Orbit's own explorer only knows the games you imported. That is the point of it,
and it means there is nothing to compare yourself against -- no way to ask "what
does a strong player actually do here", and no way to study one player's
repertoire.

The source is the PGN Mentor collection mirrored in `rozim/ChessData`: about a
thousand files, one per player or historical event, a megabyte or two each.
Whole files are fetched on demand and kept locally, so the library grows to
whatever you have actually looked at rather than a 10 GB download up front.

Lichess's own opening explorer would be the obvious alternative and is a better
dataset. It is not used here because it needs a live service on every position
lookup; this works from the database you already have, offline, once fetched.
"""

from __future__ import annotations

import hashlib
import io
import json
import pathlib
import re
import time
import urllib.error
import urllib.request

import chess.pgn

USER_AGENT = "orbit-trainer/0.1 (personal training tool)"
TIMEOUT = 90

# The contents API caps a directory listing at 1,000 entries with no way to
# page past it, and this directory has more than that -- the first version of
# this silently stopped at "Sutovsky" and the library had no Tal, no Topalov,
# nothing from T to Z. The trees API returns the whole thing.
TREE_ROOT = "https://api.github.com/repos/rozim/ChessData/git/trees/master"
TREE_URL = "https://api.github.com/repos/rozim/ChessData/git/trees/{sha}"
LIBRARY_DIR = "PgnMentor"
FILE_URL = "https://raw.githubusercontent.com/rozim/ChessData/master/PgnMentor/{file}"

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
INDEX_CACHE = DATA / "masters_index.json"
INDEX_TTL = 7 * 86_400

# A file whose name carries a year is a tournament, not a person.
_EVENT = re.compile(r"\d")


class MastersError(RuntimeError):
    """Anything that stops a fetch, phrased for a person."""


def _get(url: str, accept: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": accept}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise MastersError("That collection is not in the library.") from exc
        if exc.code in (403, 429):
            raise MastersError(
                "GitHub is rate-limiting us. Wait a few minutes and try again."
            ) from exc
        raise MastersError(f"The library returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise MastersError(f"Could not reach the library: {exc.reason}") from exc


def _pretty(stem: str) -> str:
    """`Van der Wiel` out of `VanderWiel`, and `Adams` out of `Adams`.

    The filenames are squashed surnames, so this is a presentation guess and
    nothing depends on it being right.
    """
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)
    return spaced.replace("_", " ").strip()


def index(force: bool = False) -> list[dict]:
    """Every collection in the library. Cached for a week; it barely changes."""
    if not force and INDEX_CACHE.exists():
        age = time.time() - INDEX_CACHE.stat().st_mtime
        if age < INDEX_TTL:
            try:
                return json.loads(INDEX_CACHE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass

    root = json.loads(_get(TREE_ROOT, "application/vnd.github+json").decode("utf-8"))
    sha = next(
        (e["sha"] for e in root.get("tree", [])
         if e.get("path") == LIBRARY_DIR and e.get("type") == "tree"),
        None,
    )
    if sha is None:
        raise MastersError("The library directory has moved.")
    listing = json.loads(
        _get(TREE_URL.format(sha=sha), "application/vnd.github+json").decode("utf-8")
    )
    if listing.get("truncated"):
        raise MastersError("The library listing came back incomplete.")

    out = []
    for entry in listing.get("tree", []):
        name = entry.get("path", "")
        if entry.get("type") != "blob" or not name.endswith(".pgn"):
            continue
        stem = name[:-4]
        out.append({
            "key": stem,
            "name": _pretty(stem),
            "file": name,
            "kb": int(entry.get("size", 0)) // 1024,
            "kind": "event" if _EVENT.search(stem) else "player",
        })
    out.sort(key=lambda e: e["name"].lower())
    DATA.mkdir(parents=True, exist_ok=True)
    INDEX_CACHE.write_text(json.dumps(out), encoding="utf-8")
    return out


# Curated groups. Keys are collection names in the library, each one verified
# against the index rather than recalled -- a roster with a typo in it fetches
# fifteen players and silently skips the sixteenth.
ROSTERS: tuple[dict, ...] = (
    {
        "id": "champions",
        "name": "World champions",
        "blurb": "The classical lineage, Steinitz to Ding.",
        "keys": (
            "Steinitz", "Lasker", "Capablanca", "Alekhine", "Euwe", "Botvinnik",
            "Smyslov", "Tal", "Petrosian", "Spassky", "Fischer", "Karpov",
            "Kasparov", "Kramnik", "Anand", "Carlsen", "Ding",
        ),
    },
    {
        "id": "elite",
        "name": "The modern elite",
        "blurb": "The strongest players of the 2000s onward. The very newest "
                 "generation is not in this archive.",
        "keys": (
            "Carlsen", "Caruana", "Ding", "Nepomniachtchi", "Firouzja", "So",
            "Aronian", "Giri", "Mamedyarov", "Grischuk", "Nakamura", "Rapport",
            "Duda", "VachierLagrave", "Radjabov", "DominguezPerez", "Karjakin",
            "Anand", "Harikrishna", "Vitiugov", "Navara", "Le", "Jakovenko",
            "Andreikin", "Svidler", "Wojtaszek", "Adams", "Leko", "Topalov",
            "Ivanchuk", "Gelfand", "Shirov", "Short", "Bacrot", "Almasi",
            "Bologan", "Eljanov", "Inarkiev", "Korobov", "Malakhov", "Motylev",
            "Najer", "Movsesian", "Sasikiran", "Ni", "Bu", "Li", "Akopian",
            "Kasimdzhanov", "Tomashevsky", "Yu", "Wei",
        ),
    },
    {
        "id": "classics",
        "name": "The old masters",
        "blurb": "Philidor to Korchnoi -- the players the openings are named after.",
        "keys": (
            "Philidor", "DeLaBourdonnais", "McDonnell", "Staunton", "Anderssen",
            "Morphy", "Zukertort", "Blackburne", "Bird", "Chigorin", "Tarrasch",
            "Janowski", "Pillsbury", "Schlechter", "Maroczy", "Rubinstein",
            "Marshall", "Nimzowitsch", "Reti", "Breyer", "Tartakower",
            "Spielmann", "Bogoljubow", "SultanKhan", "Flohr", "Fine", "Keres",
            "Najdorf", "Reshevsky", "Bronstein", "Geller", "Stein",
            "Polugaevsky", "Larsen", "Korchnoi", "Portisch",
        ),
    },
    {
        "id": "women",
        "name": "Women's champions",
        "blurb": "Gaprindashvili and Chiburdanidze through to Hou Yifan.",
        "keys": (
            "Gaprindashvili", "Chiburdanidze", "PolgarJ", "PolgarS", "PolgarZ",
            "Hou", "Koneru", "Kosteniuk", "Muzychuk", "Stefanova", "Ushenina",
            "Krush", "Lahno", "Paehtz",
        ),
    },
    {
        "id": "attackers",
        "name": "Attacking players",
        "blurb": "For when you want to see what happens if you just go for it.",
        "keys": (
            "Anderssen", "Spielmann", "Alekhine", "Tal", "Bronstein", "Larsen",
            "Fischer", "Kasparov", "Shirov", "Morozevich", "Topalov",
            "Nakamura", "Jobava", "Rapport",
        ),
    },
)


def rosters() -> list[dict]:
    """The rosters, sized against the live index and stripped of anything
    the library no longer carries."""
    sizes = {e["key"]: e["kb"] for e in index()}
    out = []
    for roster in ROSTERS:
        keys = [k for k in roster["keys"] if k in sizes]
        out.append({
            "id": roster["id"],
            "name": roster["name"],
            "blurb": roster["blurb"],
            "keys": keys,
            "missing": [k for k in roster["keys"] if k not in sizes],
            "kb": sum(sizes[k] for k in keys),
        })
    return out

def game_id(pgn_text: str) -> str:
    return "gm" + hashlib.sha1(pgn_text.encode("utf-8")).hexdigest()[:12]


def fetch(key: str, limit: int = 4000, on_progress=None) -> list[dict]:
    """Download one collection and parse it into rows ready for the store.

    Parsed here rather than in the endpoint so the whole job -- download, parse,
    normalise -- happens on the worker thread and can report progress.
    """
    entry = next((e for e in index() if e["key"] == key), None)
    if entry is None:
        raise MastersError(f"No collection called {key!r}.")

    if on_progress:
        on_progress(0, limit, f"Downloading {entry['name']}…")
    text = _get(FILE_URL.format(file=entry["file"]), "text/plain").decode(
        "utf-8", errors="replace"
    )

    handle = io.StringIO(text)
    rows: list[dict] = []
    while len(rows) < limit:
        try:
            game = chess.pgn.read_game(handle)
        except Exception:                    # noqa: BLE001 -- one bad game, not a bad file
            continue
        if game is None:
            break
        # A game with no moves is a header block someone left behind.
        if game.end().ply() < 2:
            continue
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
        pgn_text = game.accept(exporter)
        rows.append({
            "game_id": game_id(pgn_text),
            "player": key,
            "white": game.headers.get("White", "?"),
            "black": game.headers.get("Black", "?"),
            "result": game.headers.get("Result", "*"),
            "played_at": game.headers.get("Date", ""),
            "event": game.headers.get("Event", ""),
            "eco": game.headers.get("ECO", ""),
            "pgn": pgn_text,
        })
        if on_progress and len(rows) % 200 == 0:
            on_progress(len(rows), limit, f"Reading {entry['name']}…")
    if not rows:
        raise MastersError("That collection had no readable games in it.")
    return rows
