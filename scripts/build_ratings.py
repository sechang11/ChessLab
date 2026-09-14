"""Mine ratings out of the master library, and audit Elo against it.

Two products, from one pass over the PGN headers.

**Standings.** Every library game carries `WhiteElo` and `BlackElo`, so who the
strong players are is a countable question rather than a matter of reputation.
Peak, most recent, games, score.

**The audit.** Elo makes exactly one claim -- a 200-point favourite takes 76% of
the points -- and the library is 224,000 games of people testing it. Bucket
every game by the rating gap, and compare what the formula predicted against
what the favourites actually scored. Orbit should not print the theory without
printing the check beside it, which is the same rule the motif detectors and the
endgame library are held to.

    python scripts/build_ratings.py                  # writes data/ratings.json
    python scripts/build_ratings.py --from-year 1971
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import collections
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trainer import ratings as rating_lib                        # noqa: E402
from trainer.store import Store                                  # noqa: E402

OUT = ROOT / "data" / "ratings.json"

# Headers only. Parsing the moves would take an hour and answer nothing here.
HEADER = re.compile(r'\[(\w+)\s+"([^"]*)"\]')

SCORE = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}


def name_key(name: str) -> str:
    """Surname and first initial, which is how chess databases identify people.

    The library carries the same player under several spellings -- "Kasparov,
    Gary" and "Kasparov,G" are 1,562 games and 554 games of one man, and left
    alone they take two rows in the standings and split his record in half.
    Surname plus initial is the convention PGN archives are keyed on, so it is
    the join that matches how the data was written rather than one imposed on
    it. It will merge two players who genuinely share both; that is rarer than
    the splitting it fixes, and visible in the game count when it happens.
    """
    # Eighteen games in the library name two people in one tag --
    # "Nakamura,Hikaru:Hodgson,Jeremy" -- consultation and simul boards. The
    # first is the player whose games these are filed under.
    text = " ".join(name.split(":")[0].replace(".", " ").split())
    if "," in text:
        surname, _, given = text.partition(",")
    else:
        parts = text.rsplit(" ", 1)
        # No comma: a single-token name, or one written "Ding Liren" where the
        # surname leads. Neither can be split reliably, so key on the whole.
        return text.lower()
    given = given.strip()
    return f"{surname.strip().lower()}|{given[:1].lower()}"


def display_name(spellings: collections.Counter) -> str:
    """The spelling the library uses most often.

    Not the longest: the longest is reliably a two-player consultation tag, and
    picking by length put "Kasparov, Garry:Crumiller, J" at the top of the
    standings. The modal spelling is what the archive actually calls the
    player, which is the only claim being made here.
    """
    return spellings.most_common(1)[0][0] if spellings else ""

# FIDE adopted Elo in 1970. Ratings attached to games before that were worked
# out afterwards from the results themselves, so auditing the formula against
# them would be grading the formula on its own homework.
FIRST_RATED_YEAR = 1971


def headers(pgn: str) -> dict[str, str]:
    """The tag pairs, stopping at the first blank line.

    Reading the whole string would also pick up anything header-shaped inside a
    comment, and costs more on a 224,000-game pass than it sounds like.
    """
    out: dict[str, str] = {}
    for line in pgn.splitlines():
        line = line.strip()
        if not line:
            break
        found = HEADER.match(line)
        if found:
            out[found.group(1)] = found.group(2)
    return out


def as_int(value: str | None) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    # A rating outside this range is a typo or a placeholder, not a player.
    return number if 1000 <= number <= 3000 else None


def year_of(date: str | None) -> int | None:
    if not date or len(date) < 4 or not date[:4].isdigit():
        return None
    return int(date[:4])


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from-year", type=int, default=FIRST_RATED_YEAR,
                        help="earliest year to trust ratings from")
    parser.add_argument("--min-games", type=int, default=25,
                        help="games a player needs before they are listed")
    args = parser.parse_args()

    store = Store()
    rows = store.query("SELECT white, black, result, played_at, pgn FROM master_games")
    if not rows:
        print("No master games. Fetch a collection first.")
        return 2

    # Per player: games, points, peak, latest (by date), and the span.
    tally: dict[str, dict] = defaultdict(
        lambda: {"spellings": collections.Counter(), "games": 0, "points": 0.0, "peak": 0,
                 "peak_year": None, "last": 0, "last_year": None,
                 "first_year": None, "rated": 0})
    # Per gap bucket: how many games, and what the favourite scored.
    audit = {band: {"games": 0, "points": 0.0} for band in rating_lib.GAP_BUCKETS}
    both_rated = 0
    total = 0

    for white, black, result, played_at, pgn in rows:
        total += 1
        tags = headers(pgn or "")
        white_elo = as_int(tags.get("WhiteElo"))
        black_elo = as_int(tags.get("BlackElo"))
        year = year_of(played_at or tags.get("Date"))
        score = SCORE.get((result or "").strip())

        for name, elo in ((white, white_elo), (black, black_elo)):
            if not name:
                continue
            row = tally[name_key(name)]
            if ":" not in name:
                row["spellings"][name] += 1
            row["games"] += 1
            if score is not None:
                row["points"] += score if name == white else 1.0 - score
            if elo is None:
                continue
            row["rated"] += 1
            if elo > row["peak"]:
                row["peak"], row["peak_year"] = elo, year
            # "Latest" means latest by date, not last encountered -- the rows
            # come back in insertion order, which is collection order.
            if year is not None:
                if row["last_year"] is None or year >= row["last_year"]:
                    row["last"], row["last_year"] = elo, year
                if row["first_year"] is None or year < row["first_year"]:
                    row["first_year"] = year

        if (white_elo is None or black_elo is None or score is None
                or year is None or year < args.from_year):
            continue
        both_rated += 1
        gap = abs(white_elo - black_elo)
        band = rating_lib.bucket_of(gap)
        if band is None:
            continue
        # From the favourite's side. A dead-level pairing has no favourite, so
        # White is used and the result is a colour-advantage reading instead --
        # which is why the 0-25 band lands above 50% rather than on it.
        favourite_score = score if white_elo >= black_elo else 1.0 - score
        audit[band]["games"] += 1
        audit[band]["points"] += favourite_score

    standings = []
    for row in tally.values():
        if row["games"] < args.min_games or not row["peak"]:
            continue
        standings.append({
            "name": display_name(row["spellings"]),
            "games": row["games"],
            "score": round(100.0 * row["points"] / row["games"], 1),
            "peak": row["peak"],
            "peakYear": row["peak_year"],
            "last": row["last"] or row["peak"],
            "lastYear": row["last_year"],
            "firstYear": row["first_year"],
            "rated": row["rated"],
        })
    standings.sort(key=lambda entry: (-entry["peak"], -entry["games"]))

    curve = []
    for band in rating_lib.GAP_BUCKETS:
        cell = audit[band]
        if cell["games"] < 50:
            continue
        curve.append({
            "low": band[0], "high": band[1],
            "games": cell["games"],
            "actual": round(100.0 * cell["points"] / cell["games"], 1),
            "predicted": round(100.0 * rating_lib.predicted(*band), 1),
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "standings": standings[:200],
        "curve": curve,
        "totals": {"games": total, "audited": both_rated,
                   "players": len(standings), "fromYear": args.from_year},
    }, indent=1), encoding="utf-8")
    store.close()

    print(f"{total:,} games, {both_rated:,} with both ratings and a date "
          f"from {args.from_year}\n")
    print(f"{'player':28s} {'peak':>5s} {'year':>5s} {'games':>7s} {'score':>6s}")
    print("-" * 56)
    for entry in standings[:15]:
        print(f"{entry['name'][:28]:28s} {entry['peak']:5d} "
              f"{entry['peakYear'] or 0:5d} {entry['games']:7d} {entry['score']:5.1f}%")

    print(f"\n{'rating gap':>12s} {'games':>8s} {'Elo says':>9s} {'actual':>8s} {'off by':>7s}")
    print("-" * 50)
    for cell in curve:
        band = f"{cell['low']}-{cell['high']}"
        off = cell["actual"] - cell["predicted"]
        print(f"{band:>12s} {cell['games']:8,d} {cell['predicted']:8.1f}% "
              f"{cell['actual']:7.1f}% {off:+6.1f}")
    print(f"\nwritten to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
