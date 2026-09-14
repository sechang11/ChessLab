"""Measure the motif detectors against the Lichess puzzle database.

Until now the detectors in ``motifs.py`` were backed by seven hand-written test
positions, which proves they fire but says nothing about how often they are
right on real material. The Lichess puzzle database has millions of positions
with human-verified theme labels, so it can answer that properly.

Only the first few megabytes of the archive are fetched: it is zstd-compressed
and decompresses incrementally, so a 4 MB range request yields roughly 78,000
puzzles -- far more than enough for a stable measurement, and it downloads in
seconds instead of pulling 304 MB.

    python scripts/validate_motifs.py                 # ~78k puzzles
    python scripts/validate_motifs.py --mb 12         # a larger sample
    python scripts/validate_motifs.py --short-only    # one-move puzzles only

Read the numbers with two caveats in mind, both stated again in the output:

* Lichess themes are not exhaustive. A puzzle that *is* a fork may not carry the
  ``fork`` tag if the tagger led with something else, so reported precision is a
  floor, not a true rate.
* Our detectors look at a single move. A puzzle tagged ``pin`` whose pin appears
  on move three of the solution is counted as a miss here, which is why
  ``--short-only`` exists.
"""

from __future__ import annotations

import argparse
import io
import pathlib
import sys
import urllib.request
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chess                                                   # noqa: E402

from trainer.mine import (                                    # noqa: E402
    MOTIF_PRIORITY, SELF_INFLICTED, _pick_primary,
)
from trainer.motifs import detect_all                          # noqa: E402

URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
CACHE = ROOT / "data" / "puzzle_sample.csv"
USER_AGENT = "orbit-trainer/0.1 (personal training tool)"

# Our detector name -> the Lichess theme that means the same thing.
#
# Split by which move the detector is supposed to read, because the mining
# pipeline runs them on different moves and comparing them on the same one
# measures nothing. A puzzle is a blunder (Moves[0]) followed by its refutation
# (Moves[1]); "the opponent hung a piece" is a property of the blunder, while
# "a fork punishes it" is a property of the refutation.
PUNISH_THEME = {
    "fork": "fork",
    "pin": "pin",
    "absolute_pin": "pin",
    "skewer": "skewer",
    "trapped_piece": "trappedPiece",
    "discovered_attack": "discoveredAttack",
    "discovered_check": "discoveredCheck",
    "back_rank_weakness": "backRankMate",
}
BLUNDER_THEME = {
    "hanging_piece": "hangingPiece",
}
# `overloading` was mapped here originally and does not exist as a Lichess
# theme -- it is simply not tagged, so the detector cannot be scored this way.
THEMES = sorted(set(PUNISH_THEME.values()) | set(BLUNDER_THEME.values()))


def fetch_sample(megabytes: int) -> str:
    """Decompress the leading chunk of the archive. Cached between runs."""
    if CACHE.exists() and CACHE.stat().st_size > 1_000_000:
        return CACHE.read_text(encoding="utf-8", errors="ignore")

    import zstandard as zstd

    end = megabytes * 1_000_000 - 1
    request = urllib.request.Request(
        URL, headers={"User-Agent": USER_AGENT, "Range": f"bytes=0-{end}"}
    )
    print(f"fetching first {megabytes} MB of the puzzle database...")
    with urllib.request.urlopen(request, timeout=120) as response:
        blob = response.read()

    out = io.BytesIO()
    try:
        with zstd.ZstdDecompressor().stream_reader(io.BytesIO(blob)) as reader:
            out.write(reader.read(400_000_000))
    except Exception:
        pass                       # the final frame is cut off, which is fine
    text = out.getvalue().decode("utf-8", errors="ignore")
    # Drop the trailing partial line rather than parsing half a puzzle.
    text = text[: text.rfind("\n") + 1]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(text, encoding="utf-8")
    print(f"cached {len(text) // 1024} KB to {CACHE.name}")
    return text


def puzzles(text: str, short_only: bool):
    """Yield (before_blunder, blunder, after_blunder, solution, themes)."""
    import csv

    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        return
    for row in reader:
        if len(row) < 8:
            continue
        fen, moves, themes = row[1], row[2].split(), set(row[7].split())
        if len(moves) < 2:
            continue
        if short_only and not ({"oneMove", "short"} & themes):
            continue
        try:
            before = chess.Board(fen)
            blunder = chess.Move.from_uci(moves[0])
            if blunder not in before.legal_moves:
                continue
            after = before.copy(stack=False)
            after.push(blunder)
            solution = chess.Move.from_uci(moves[1])
            if solution not in after.legal_moves:
                continue
        except ValueError:
            continue
        yield before, blunder, after, solution, themes



# Every detector name that maps to a theme we can check against.
_ANY_THEME = {**PUNISH_THEME, **BLUNDER_THEME}


def primary_label(before, blunder, after, solution) -> str | None:
    """The one motif Orbit would print for this mistake.

    Mirrors `mine.py`: the refutation's motifs come first and outrank the
    blunder's own liabilities, a hanging piece inside the refutation is the
    puncher's sacrifice rather than the error, and MOTIF_PRIORITY breaks the
    remaining ties -- concrete tactics above standing weaknesses.
    """
    punishing = [m for m in detect_all(after, solution) if m.name != "hanging_piece"]
    liabilities = [m for m in detect_all(before, blunder) if m.name in SELF_INFLICTED]
    best = _pick_primary(punishing) or _pick_primary(liabilities)
    return best.name if best else None


def score_primary(text: str, short_only: bool, limit: int) -> int:
    """One row per label, reporting how often the app's own call is confirmed."""
    said = defaultdict(int)        # times the app printed this label
    right = defaultdict(int)       # ...and the puzzle carried the matching theme
    checkable = defaultdict(int)   # ...and the label maps to a theme at all
    scored = unlabelled = 0

    for before, blunder, after, solution, themes in puzzles(text, short_only):
        scored += 1
        name = primary_label(before, blunder, after, solution)
        if name is None:
            unlabelled += 1
        else:
            said[name] += 1
            theme = _ANY_THEME.get(name)
            if theme is not None:
                checkable[name] += 1
                if theme in themes:
                    right[name] += 1
        if scored >= limit:
            break
        if scored % 5000 == 0:
            print(f"  {scored:,} scored...", end="\r", flush=True)

    print(f"\nScored {scored:,} puzzles"
          f"{' (one-move and short only)' if short_only else ''}, "
          f"showing the single label the app would print\n")
    print(f"{'label':22s} {'printed':>9s} {'share':>7s} {'confirmed':>10s}")
    print("-" * 52)
    total_right = total_checkable = 0
    for name in MOTIF_PRIORITY:
        if not said[name]:
            continue
        share = said[name] / scored if scored else 0.0
        if checkable[name]:
            total_right += right[name]
            total_checkable += checkable[name]
            rate = f"{right[name] / checkable[name]:.1%}"
        else:
            rate = "n/a"          # no Lichess theme means the same thing
        print(f"{name:22s} {said[name]:9,} {share:6.1%} {rate:>10s}")
    print("-" * 52)
    if total_checkable:
        print(f"{'checkable labels':22s} {total_checkable:9,} "
              f"{'':6s} {total_right / total_checkable:9.1%}")
    print(f"{unlabelled:,} puzzles produced no motif at all "
          f"({unlabelled / scored:.1%}); in the app those fall through to the "
          f"material-loss and king-exposure fallbacks.")
    print("\n'n/a' means Lichess has no theme for that label, so it cannot be")
    print("checked either way -- not that it is wrong.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mb", type=int, default=4, help="megabytes of archive to fetch")
    parser.add_argument("--limit", type=int, default=40_000, help="puzzles to score")
    parser.add_argument("--short-only", action="store_true",
                        help="only one-move and short puzzles, where a single-move detector is a fair test")
    parser.add_argument("--primary", action="store_true",
                        help="score the single label the app would show, not each detector alone")
    args = parser.parse_args()

    text = fetch_sample(args.mb)

    if args.primary:
        return score_primary(text, args.short_only, args.limit)

    hits = defaultdict(int)        # detected and labelled
    detected = defaultdict(int)    # detected, labelled or not
    labelled = defaultdict(int)    # labelled, detected or not
    scored = 0

    for before, blunder, after, solution, themes in puzzles(text, args.short_only):
        found = {PUNISH_THEME[m.name] for m in detect_all(after, solution)
                 if m.name in PUNISH_THEME}
        found |= {BLUNDER_THEME[m.name] for m in detect_all(before, blunder)
                  if m.name in BLUNDER_THEME}
        for theme in THEMES:
            was_labelled = theme in themes
            was_found = theme in found
            if was_labelled:
                labelled[theme] += 1
            if was_found:
                detected[theme] += 1
            if was_labelled and was_found:
                hits[theme] += 1
        scored += 1
        if scored >= args.limit:
            break
        if scored % 5000 == 0:
            print(f"  {scored:,} scored...", end="\r", flush=True)

    print(f"\nScored {scored:,} puzzles"
          f"{' (one-move and short only)' if args.short_only else ''}\n")
    print(f"{'motif':16s} {'labelled':>9s} {'detected':>9s} {'recall':>8s} {'precision':>10s} {'F1':>6s}")
    print("-" * 64)

    macro = []
    for theme in THEMES:
        lab, det, hit = labelled[theme], detected[theme], hits[theme]
        recall = hit / lab if lab else 0.0
        precision = hit / det if det else 0.0
        f1 = 2 * recall * precision / (recall + precision) if (recall + precision) else 0.0
        if lab:
            macro.append(f1)
        print(f"{theme:16s} {lab:9,} {det:9,} {recall:7.1%} {precision:9.1%} {f1:6.2f}")

    if macro:
        print("-" * 64)
        print(f"{'macro F1':16s} {'':9s} {'':9s} {'':8s} {'':10s} {sum(macro) / len(macro):6.2f}")

    print("\nTwo caveats, both real:")
    print("  * Lichess themes are not exhaustive, so precision here is a floor.")
    print("    A position we call a fork may simply not carry the fork tag.")
    print("  * Our detectors read one move; a theme that appears later in a")
    print("    multi-move solution counts as a miss. Use --short-only for a")
    print("    fairer comparison.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
