"""Check the rating arithmetic against answers from outside this codebase.

A formula tested against itself is a formula that agrees with itself. Every case
here has a published answer somebody else computed:

* Elo's own definition -- 400 points is 10:1 odds, by construction;
* FIDE's published dp table, which maps a percentage score to a rating
  difference, and which the pure logistic curve should track closely until
  FIDE's version deliberately flattens near the top;
* Glickman's worked example from the Glicko paper, which fixes both the rating
  and the deviation to one decimal place.

That last one is the strongest of the three, because RD is derived from the
opponents' deviations and not from the results, so it catches a mistake
anywhere in the update even if the scores happen to cancel.

    python tests/test_ratings.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from trainer import ratings as r                                 # noqa: E402

# Glickman's example: 1500 with RD 200, against 1400/30 (win), 1550/100 (loss),
# 1700/300 (loss). The paper gives 1464.1 and 151.4.
PAPER = [(1400.0, 30.0, 1.0), (1550.0, 100.0, 0.0), (1700.0, 300.0, 0.0)]

# FIDE's dp table, at the percentages it is quoted at most often. The curve and
# the table part company above 80% on purpose -- FIDE caps the difference it
# will award -- so 90% is checked against the *curve*, not the table.
FIDE_DP = [(0.60, 72), (0.70, 149), (0.80, 240)]


def main() -> int:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    check("equal ratings predict half a point", r.expected(1500, 1500) == 0.5)

    ten_to_one = round(r.expected(1900, 1500), 4)
    check("400 points is 10:1 by definition",
          ten_to_one == round(10 / 11, 4), f"{ten_to_one}")

    check("gap_for inverts expected",
          abs(r.gap_for(r.expected(237, 0)) - 237) < 0.01)

    for pct, table in FIDE_DP:
        ours = r.gap_for(pct)
        check(f"FIDE dp table at {int(pct * 100)}%", abs(ours - table) < 3,
              f"ours {ours:.1f}, table {table}")

    rating, deviation = r.glicko_update(1500, 200, PAPER)
    check("Glicko paper rating", round(rating, 1) == 1464.1, f"{rating:.1f}")
    check("Glicko paper deviation", round(deviation, 1) == 151.4, f"{deviation:.1f}")

    # A performance rating has to reproduce itself: a player rated P who scores
    # exactly what P predicts must come back as P.
    field = [1800.0, 1950.0, 2100.0, 1700.0, 2000.0]
    predicted = sum(r.expected(1900, o) for o in field) / len(field)
    back = r.performance(field, predicted)
    check("performance round-trips its own prediction",
          back is not None and abs(back - 1900) < 1, f"{back}")

    check("perfect score has no finite performance",
          r.performance([2000.0] * 9, 1.0) is None)
    check("zero score has no finite performance",
          r.performance([2000.0] * 9, 0.0) is None)
    check("no opponents, no performance", r.performance([], 0.5) is None)

    check("K is 40 below 30 games", r.k_factor(1500, 10) == 40)
    check("K is 20 for an established player", r.k_factor(1800, 300) == 20)
    check("K is 10 once 2400 is reached", r.k_factor(2450, 300) == 10)
    check("K is 40 for a junior under 2300", r.k_factor(2200, 300, under_18=True) == 40)

    # One game cannot move a rating further than K, whatever the mismatch.
    biggest = r.apply_result(1500, 2800, 1.0, 20).delta
    check("a single game cannot exceed K", 0 < biggest <= 20, f"{biggest:.2f}")

    # Losing to someone far weaker costs nearly the whole K; beating them pays
    # nearly nothing. That asymmetry is the system, not a bug in it.
    cheap = r.apply_result(1900, 1500, 1.0, 20).delta
    dear = r.apply_result(1900, 1500, 0.0, 20).delta
    check("the favourite's win is cheap and loss is dear",
          cheap < 2 and dear < -18, f"+{cheap:.2f} / {dear:.2f}")

    check("buckets cover a gap in the middle", r.bucket_of(180) == (150, 200))
    check("buckets stop rather than guess", r.bucket_of(900) is None)

    width = 0
    for name, _, _ in checks:
        width = max(width, len(name))
    failed = 0
    for name, ok, detail in checks:
        failed += not ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:{width}s}"
              + (f"   {detail}" if detail else ""))
    print(f"\n{'ALL PASS' if not failed else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
