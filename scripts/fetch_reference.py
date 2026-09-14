"""Download the open reference data Orbit can use.

Three very different things live behind the idea of "a chess database", and
they differ in size by five orders of magnitude:

  openings   0.4 MB   3,810 named lines with ECO codes. Always worth having.
  puzzles    304 MB   ~5M rated, themed, verified positions. Public domain.
  games       18 MB to 32 GB per month, depending on the month.

Only the openings are fetched by default. The rest are opt-in with the size
printed first, because a recent month of Lichess games is thirty-two gigabytes
and nobody should download that by accident.

    python scripts/fetch_reference.py                  # openings only
    python scripts/fetch_reference.py --puzzles
    python scripts/fetch_reference.py --games 2013-01
    python scripts/fetch_reference.py --list-months

Works whether or not Orbit is running. DuckDB allows one writer at a time, so
if the server is up this asks it to do the database work instead of failing on
a locked file.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trainer import book as book_lib                     # noqa: E402
from trainer.store import Store                          # noqa: E402

DATA = ROOT / "data"
DB = DATA / "trainer.duckdb"

PUZZLES_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
GAMES_URL = ("https://database.lichess.org/standard/"
             "lichess_db_standard_rated_{month}.pgn.zst")

USER_AGENT = "orbit-trainer/0.1 (personal training tool)"
ORBIT = "http://127.0.0.1:8000"


# ---------------------------------------------------------------------------
# talking to a running Orbit
# ---------------------------------------------------------------------------

def orbit_running(base: str = ORBIT) -> bool:
    try:
        with urllib.request.urlopen(f"{base}/api/status", timeout=2):
            return True
    except Exception:                                     # noqa: BLE001
        return False


def _api(path: str, method: str = "GET", base: str = ORBIT) -> dict:
    request = urllib.request.Request(
        base + path, method=method,
        data=b"{}" if method == "POST" else None,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def fetch_openings_via_server(base: str = ORBIT) -> tuple[int, int]:
    """Ask the running server to do it, and follow its progress."""
    job = _api("/api/reference/openings", method="POST", base=base)
    last = ""
    while True:
        state = _api(f"/api/jobs/{job['id']}", base=base)
        if state["state"] != "running":
            break
        if state["message"] != last:
            last = state["message"]
            print(f"  {last}")
        time.sleep(0.5)
    if state["state"] == "failed":
        raise RuntimeError(state.get("error") or "the fetch failed")
    result = state.get("result") or {}
    return result.get("openings", 0), result.get("named", 0)


# ---------------------------------------------------------------------------
# plain downloads
# ---------------------------------------------------------------------------

def remote_size(url: str) -> int | None:
    request = urllib.request.Request(
        url, method="HEAD", headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(response.headers.get("Content-Length", 0)) or None
    except urllib.error.URLError:
        return None


def human(n: int | None) -> str:
    if not n:
        return "unknown size"
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"


def download(url: str, dest: pathlib.Path) -> pathlib.Path:
    """Stream to disk with a progress line, so a long download is legible."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    total = remote_size(url)
    print(f"  {dest.name}  ({human(total)})")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    done = 0
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as out:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r    {human(done)} / {human(total)}  "
                      f"{100.0 * done / total:5.1f}%", end="", flush=True)
            else:
                print(f"\r    {human(done)}", end="", flush=True)
    print()
    return dest


def confirm(prompt: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    try:
        return input(prompt).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--puzzles", action="store_true",
                        help="also download the ~304 MB themed puzzle database")
    parser.add_argument("--games", metavar="YYYY-MM",
                        help="also download one month of games (sizes vary hugely)")
    parser.add_argument("--no-openings", action="store_true",
                        help="skip the opening names")
    parser.add_argument("--list-months", action="store_true",
                        help="print the size of a few months and exit")
    parser.add_argument("--yes", action="store_true",
                        help="do not ask before a large download")
    args = parser.parse_args()

    if args.list_months:
        print("Lichess monthly game archives (compressed):\n")
        for month in ("2013-01", "2014-07", "2016-01", "2018-01", "2020-01",
                      "2022-01", "2024-01"):
            print(f"  {month}   {human(remote_size(GAMES_URL.format(month=month)))}")
        print("\nzstd-compressed PGN; expands to roughly 5x on disk.")
        return 0

    if not args.no_openings:
        print("Opening names (lichess-org/chess-openings):")
        try:
            if orbit_running():
                print("  Orbit is running, so it will do the database work")
                count, named = fetch_openings_via_server()
            else:
                def progress(done, total, filename):
                    print(f"  {filename}  ({done}/{total})")
                with Store(DB) as store:
                    count = book_lib.fetch_openings(store, on_progress=progress)
                    named = book_lib.backfill_names(store)
        except Exception as exc:                          # noqa: BLE001
            print(f"  failed: {exc}")
            return 1
        print(f"  stored {count:,} named positions")
        if named:
            print(f"  named {named} games already in the corpus")
        print()

    if args.puzzles:
        url, dest = PUZZLES_URL, DATA / "lichess_db_puzzle.csv.zst"
        print(f"Puzzle database: {human(remote_size(url))}")
        if confirm("  download? [y/N] ", args.yes):
            download(url, dest)
            print(f"  saved to {dest}")
            print(f"  expand with:  zstd -d {dest.name}")
        else:
            print("  skipped")

    if args.games:
        url = GAMES_URL.format(month=args.games)
        dest = DATA / f"lichess_{args.games}.pgn.zst"
        size = remote_size(url)
        if size is None:
            print(f"No archive for {args.games}. Try --list-months.")
            return 1
        print(f"Games for {args.games}: {human(size)} compressed, "
              f"about {human(size * 5)} expanded")
        if confirm("  download? [y/N] ", args.yes):
            download(url, dest)
            print(f"  saved to {dest}")
            print("  expand, then mine with:  python scripts/import_pgn.py "
                  f"data/lichess_{args.games}.pgn --limit 2000")
        else:
            print("  skipped")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
