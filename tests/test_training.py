"""The parts of the training that decide what somebody is told.

No engine and no network, and a throwaway database: every answer here is known
in advance, so a failure means the rule changed rather than the weather.

    python tests/test_training.py
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import pathlib
import random
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import chess                                                     # noqa: E402
import chess.pgn                                                 # noqa: E402

from app.importer import ImportError_, clean_account             # noqa: E402
from trainer import coach, drills, moments                       # noqa: E402
from trainer.changed import what_changed                         # noqa: E402
from trainer.facts import read_game, speed_of                    # noqa: E402
from trainer.mine import trace_game                              # noqa: E402
from trainer.store import Store                                  # noqa: E402

results: list[tuple[str, bool, str]] = []
DAY = 86_400.0


def check(name: str, ok, detail: str = "") -> None:
    results.append((name, bool(ok), "" if ok else detail))


def says(fen: str, san: str) -> list[str]:
    board = chess.Board(fen)
    return what_changed(board, board.parse_san(san))


# --- what changed ------------------------------------------------------------

# A real miss: 18.e5 opened the diagonal onto White's own queen, and nobody saw.
lines = says("r2q1rk1/pbp2nbp/3pppp1/1P6/4PPP1/1PN1B3/P1P1N1QP/2KR3R w - - 0 18", "e5")
check("an opened diagonal is named", lines and "opened the b7–g2 diagonal" in lines[0]
      and "queen on g2" in lines[0], str(lines))
# Another: the bishop stepped between a rook and the knight it was guarding.
lines = says("2kr1b1r/ppp3pp/8/3n4/1P1P3q/PQ2PP2/3NK2P/2R2B1R b - - 3 18", "Bd6")
check("a blocked defender is named", lines and "got in the way of the rook on d8" in lines[0], str(lines))
check("an ordinary move changes nothing", says(chess.STARTING_FEN, "e4") == [])
check("a new threat is named", any("attacks your pawn on e5" in t for t in says(
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "Qh5")))

# --- facts ---------------------------------------------------------------------

for control, want in (("60+0", "bullet"), ("180", "blitz"), ("180+2", "blitz"), ("600", "rapid"),
                      ("1800+20", "classical"), ("1/86400", "correspondence"), ("-", "unknown")):
    check(f"{control} is {want}", speed_of(control) == want, speed_of(control))

# White is level until Black hangs something at move 3. White misses that, blunders
# at move 5 with most of the clock left, is let off at once -- a second chance, and
# this one is taken -- and then flags from a fine position.
PGN = """[White "Ann"]
[Black "Bob"]
[Result "0-1"]
[UTCDate "2026.01.02"]
[UTCTime "10:00:00"]
[WhiteElo "1500"]
[BlackElo "1500"]
[TimeControl "300+0"]
[Termination "Time forfeit"]

1. e4 { [%eval 0.2] [%clk 0:04:58] } e5 { [%eval 0.2] [%clk 0:04:58] }
2. Nf3 { [%eval 0.2] [%clk 0:04:50] } Nc6 { [%eval 0.2] [%clk 0:04:50] }
3. Bb5 { [%eval 0.2] [%clk 0:04:40] } Nf6 { [%eval 5.0] [%clk 0:04:40] }
4. O-O { [%eval 0.0] [%clk 0:04:30] } Be7 { [%eval 0.0] [%clk 0:04:30] }
5. Re1 { [%eval -6.0] [%clk 0:04:20] } a6 { [%eval 0.3] [%clk 0:04:20] }
6. Ba4 { [%eval 0.3] [%clk 0:00:01] } b5 { [%eval 0.3] [%clk 0:03:00] } 0-1
"""
game = chess.pgn.read_game(io.StringIO(PGN))
facts, found = read_game(trace_game(game), game.headers, "ANN", "lichess")
check("the player is found whatever the capitals", facts.white and facts.username == "ann")
check("two chances, one missed", (facts.chances, facts.missed) == (2, 1), f"{facts.chances}, {facts.missed}")
check("one blunder of her own, with time", facts.calm_blunders >= 1 and facts.cost_calm > 0)
check("the miss is not also counted as a blunder with time",
      abs(facts.cost_missed + facts.cost_calm - sum(m.lost for m in found if m.kind != "quiet")) < .1)
check("both become positions to train on",
      sorted(m.kind for m in found if m.kind != "quiet") == ["chance", "danger"], str(found))
check("flagging from a playable position costs the clock", facts.ended == "time" and facts.cost_clock > 40)
theirs, _ = read_game(trace_game(game), game.headers, "bob", "lichess")
check("the other side reads as the mirror image",
      theirs.score == 1.0 and theirs.opp_missed == facts.missed and theirs.opp_blunders == facts.blunders)
check("a stranger is not in the game", read_game(trace_game(game), game.headers, "cat", "lichess") is None)

# --- people ----------------------------------------------------------------------

folder = tempfile.mkdtemp()
store = Store(pathlib.Path(folder) / "t.duckdb")
store.execute("INSERT INTO profiles VALUES ('p_1', 'Ann', 60, 0), ('p_2', 'New', 60, 0)")
for source, name, counted in (("lichess", "ann", True), ("chesscom", "annie", True), ("lichess", "joint", False)):
    store.execute("INSERT INTO profile_accounts VALUES ('p_1', ?, ?, ?, '{}', FALSE, ?, 0, NULL)",
                  [source, name, name, counted])
check("a profile is the accounts that count", store.names("p_1") == ["ann", "annie"], str(store.names("p_1")))
check("and all of them when listing games", store.names("p_1", everything=True) == ["ann", "annie", "joint"])
check("anything else is a name", store.names("Zed") == ["zed"])
check("a profile with no accounts is nobody, not everybody", store.names("p_2") == [""])
store.save_facts([facts])
check("facts come back for the profile", len(store.facts("p_1")) == 1 and not store.facts("p_2"))
store.execute("UPDATE profile_accounts SET counted = FALSE WHERE username = 'ann'")
check("an uncounted account stays out of the numbers", store.facts("p_1") == [])
store.execute("UPDATE profile_accounts SET counted = TRUE WHERE username = 'ann'")


# A game left out is out of everything that trains, and still in the library.
def trained_on() -> tuple:
    return (len(store.facts("p_1")), drills.queue_stats(store, "p_1")["unseen"],
            len(store.top_patterns("p_1", min_occurrences=1)), len(store.moments("p_1")))


store.execute("INSERT INTO critical_nodes (game_id, ply, fen_before, move_uci, san, mover_name, pattern, lost_pct) "
              "VALUES (?, 10, ?, 'e2e4', 'e4', 'Ann', 'Skewer', 20)", [facts.game_id, chess.STARTING_FEN])
store.save_moments([{**dict.fromkeys(Store.MOMENT_COLUMNS), "id": f"{facts.game_id}:10", "game_id": facts.game_id,
                     "username": "ann", "kind": "quiet", "options": "[]"}])
check("one game gives one of each", trained_on() == (1, 1, 1, 1), str(trained_on()))
check("leaving out more than there are is all of them", store.leave_out("p_1", "lichess", "Ann", 50) == 1)
check("a game left out trains nothing", trained_on() == (0, 0, 0, 0), str(trained_on()))
named, names = store.is_player("mover_name", "p_1", everything=True)
check("but it is still listed", store.query_one(
    f"SELECT count(*) FROM critical_nodes WHERE {named}", names)[0] == 1)
store.save_facts([dataclasses.replace(facts, game_id="next", played_at=(facts.played_at or 0) + 60)])
check("the next one played counts", [f["game_id"] for f in store.facts("p_1")] == ["next"])
store.leave_out("p_1", "lichess", "ann", 0)
check("and it can be undone", trained_on() == (2, 1, 1, 1), str(trained_on()))
store.execute("DELETE FROM critical_nodes")
store.execute("DELETE FROM moments")
store.execute("DELETE FROM game_facts WHERE game_id = 'next'")

for given, want in (("https://lichess.org/@/Some_One", "Some_One"), ("@ann", "ann"), (" ann ", "ann")):
    check(f"{given!r} is read as {want}", clean_account("lichess", given)[1] == want)
for bad in ("", "a b", "ann?x=1", "<script>"):
    try:
        clean_account("lichess", bad)
        check(f"{bad!r} is refused", False)
    except ImportError_:
        check(f"{bad!r} is refused", True)

# --- the coach -----------------------------------------------------------------------


def games(n: int, **over) -> list[dict]:
    row = {**{k: 0 for k in facts.__dataclass_fields__}, "speed": "blitz", "score": .5, "rating": 1500,
           "opp_rating": 1500, "white": True, "line": "1.e4", "setup": "", "ended": "resign", "moves": 30,
           "opp_moves": 30, "best_win": 60.0, "eval10": 0, "clock20": None, "opp_clock20": None,
           "username": "ann", **over}
    return [{**row, "game_id": f"g{i}{sorted(over.items())}", "played_at": 1000.0 + i} for i in range(n)]


quiet_history = moments.summary([])
now = time.time()
advice = coach.advise(games(5), now, quiet_history, [], [], 0, [])
check("five games get no diagnosis", not advice["enough"] and advice["focus"] == [])
# One rushed mistake in seventeen must not become a clock problem.
calm = games(100, blunders=1, calm_blunders=1, cost_calm=30.0) + games(6, blunders=1, cost_rushed=40.0)
advice = coach.advise(calm, now, quiet_history, [], [], 0, [])
check("a few rushed mistakes are not a clock problem", [f["id"] for f in advice["focus"]] == ["notice"],
      str([f["id"] for f in advice["focus"]]))
# The opening somebody always plays is where all their mistakes are. It is only
# to blame if it scores below what the ratings predict.
steady = games(100, blunders=1, calm_blunders=1, cost_calm=30.0, line="1.a3")
check("an opening is not blamed for being popular",
      not any(f["id"] == "opening" for f in coach.advise(steady, now, quiet_history, [], [], 0, [])["focus"]))
bad = [{**g, "score": 1.0 if i % 4 == 0 else 0.0} for i, g in enumerate(games(60, white=False, line="1.e4 c5"))]
picked = [f for f in coach.advise(steady + bad, now, quiet_history, [], [], 0, [])["focus"] if f["id"] == "opening"]
check("one that scores well below its rating is", picked and "…c5 against 1.e4" in picked[0]["title"], str(picked))
for given, want in (((False, "1.e4 g6", "g6 Bg7 d6"), "…g6, …Bg7 and …d6 against 1.e4"),
                    ((False, "1.d4 Nf6", ""), "…Nf6 against 1.d4"), ((True, "1.a3", ""), "1.a3"),
                    ((True, "1.d4", "d4 Nc3 e4"), "1.d4, Nc3 and e4")):
    check(f"an opening is named as {want}", coach.system_name(*given) == want, coach.system_name(*given))
check("bullet is left out when there is anything else",
      coach.advise(games(30, speed="bullet") + games(25), now, quiet_history, [], [], 0, [])["basis"]["games"] == 25)

for minutes in coach.MINUTES:
    plan = coach.session(minutes, games(30), quiet_history, [], 9)
    check(f"a {minutes}-minute session fits", plan["total"] <= minutes + 5, str(plan["total"]))
    check(f"and starts with noticing at {minutes}", plan["steps"][0]["id"] == "moments")
slow = games(1, speed="rapid"); slow[0]["played_at"] = now - DAY
check("yesterday's slow game gets reviewed",
      "review" in [s["id"] for s in coach.session(60, slow, quiet_history, [], 5, now)["steps"]])
def day(slow_ago: float | None, *practice) -> str:
    played = games(1, speed="rapid")
    played[0]["played_at"] = now - (slow_ago or 0) * DAY
    log = [{"kind": kind, "ref": "x", "passed": True, "score": 5.0, "detail": "{}", "at": now - ago * DAY}
           for kind, ago in practice]
    return coach.session(60, played if slow_ago is not None else [], quiet_history, log, 5, now)["kind"]


check("nobody's first day is spent reading", day(None) == "play")
check("the day after a slow game is for study", day(1.0) == "study")
check("and the one after that is for playing", day(3.0, ("study", 1.0)) == "play")
check("a week without a slow game calls for one", day(8.0) == "play")
check("an ending in the morning does not change the day",
      day(None, ("endgame", 0.0)) == "play" and day(1.0, ("endgame", 0.0)) == "study")
stages = advice["path"]
check("only one stage is current", sum(s["now"] for s in stages) == 1 and stages[0]["now"])

# --- critical moments --------------------------------------------------------------------


def moment(i: int, kind: str) -> dict:
    options = [{"uci": u, "san": s, "win": w, "cp": 0, "line": [s]} for u, s, w in (
        ("e2e4", "e4", 80.0), ("d2d4", "d4", 78.0), ("g1f3", "Nf3", 60.0), ("b1c3", "Nc3", 40.0))]
    return {"id": f"g{i}:20", "game_id": f"g{i}", "ply": 20, "username": "ann", "kind": kind,
            "fen": chess.STARTING_FEN, "before_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1",
            "last_uci": "g8f6", "last_san": "Nf6", "played_uci": "a2a3", "played_san": "a3", "lost": 30.0,
            "stakes": 40.0 if kind != "quiet" else 1.0, "options": json.dumps(options),
            "clock_left": 60.0, "played_at": 1000.0 + i}


for i in range(60):
    row = facts.__class__(**{**facts.__dict__, "game_id": f"g{i}"})
    store.save_facts([row])
store.save_moments([moment(i, "chance" if i % 3 else "quiet") for i in range(60)])
sizes, quiets = set(), set()
for seed in range(12):
    chosen = moments.next_set(store, "p_1", rng=random.Random(seed))
    sizes.add(len(chosen))
    quiets.add(sum(m["kind"] == "quiet" for m in chosen))
    check_unique = len({m["game_id"] for m in chosen}) == len(chosen)
check("a set is twelve positions from twelve games", sizes == {12} and check_unique, str(sizes))
check("the number of quiet ones cannot be counted on", len(quiets) > 1 and min(quiets) >= 3, str(quiets))

one = moment(1, "chance")
good = moments.mark(one, "e2e4", "something", None)
near = moments.mark(one, "d2d4", "something", None)
miss = moments.mark(one, "b1c3", "nothing", None)
check("the best move passes", good["passed"] and good["callRight"] and good["headline"] == "Found it")
check("a second way to win passes too", near["passed"], str(near["lost"]))
check("the wrong move fails and says so", not miss["passed"] and not miss["callRight"] and miss["headline"] == "Missed it")
alarm = moments.mark(moment(3, "quiet"), "e2e4", "something", None)
check("a false alarm is a wrong call and a right move", alarm["passed"] and not alarm["callRight"])
try:
    moments.mark(one, "e2e5", "something", None)
    check("an illegal move is refused", False)
except ValueError:
    check("an illegal move is refused", True)

store.log_moment("p_1", "g1:20", "chance", "nothing", False, "b1c3", 40.0, False, 5.0, now)
store.log_moment("p_1", "g2:20", "chance", "something", True, "e2e4", 0.0, True, 5.0, now)
due = moments._due(store.moment_history("p_1"))
check("a miss comes back in two days, a find later", now + DAY < due["g1:20"] < due["g2:20"])
soon = moments.next_set(store, "p_1", size=20, now=now + DAY, rng=random.Random(1))
check("neither is asked again tomorrow", not {"g1:20", "g2:20"} & {m["id"] for m in soon})
later = moments.next_set(store, "p_1", size=20, now=now + 3 * DAY, rng=random.Random(1))
check("the miss is asked again after that", "g1:20" in {m["id"] for m in later})
store.log_moment("p_1", "g1:20", "chance", "something", True, "e2e4", 0.0, True, 5.0, now + 3 * DAY)
check("a second try does not improve the score", moments.summary(store.moment_history("p_1"))["found"] == 50.0)
# Two days on, much of a set is positions coming back. It is still a set.
again = [{"moment_id": f"m{i}", "at": now - ago, "kind": "chance", "called": "something",
          "passed": True, "seconds": 9.0} for ago in (2 * DAY, 0.0) for i in range(12)]
check("a set made of repeats still counts as today's", moments.summary(again)["today"] == 12,
      str(moments.summary(again)["today"]))
check("somebody else's training is their own", store.moment_history("p_2") == [])

# --- the card queue -----------------------------------------------------------------------------

for i in range(40):
    store.execute("INSERT INTO critical_nodes (game_id, ply, fen_before, move_uci, san, mover_name, pattern, lost_pct) "
                  "VALUES (?, 10, ?, 'e2e4', 'e4', 'Ann', 'Knight fork', ?)", [f"c{i}", chess.STARTING_FEN, 20.0 + i])
stats = drills.queue_stats(store, "p_1", now)
check("a big backlog is offered a little at a time",
      (stats["new"], stats["unseen"]) == (drills.NEW_PER_DAY, 40), str(stats))
store.execute("INSERT INTO drill_reviews VALUES ('c0:10', 1, 2.5, 1, ?, ?, 0)", [now - 60, now - DAY])
check("a card that has come due goes before unseen ones", drills.pick_card(store, "p_1", now=now).game_id == "c0")
for i in range(1, drills.NEW_PER_DAY + 1):
    store.log_attempt(f"c{i}:10", True, False, "Knight fork", "p_1", now)
stats = drills.queue_stats(store, "p_1", now)
check("after the day's new cards, no more", stats["new"] == 0 and stats["due"] == 1, str(stats))

# --- the quick start, followed twice ---------------------------------------------------------------

store.record_pgn("real1", "lichess", "ann", "2026.01.01", "1. e4 e5 1-0")
store.close()
sys.path.insert(0, str(ROOT / "scripts"))
import seed                                                       # noqa: E402

seed.DB, sys.argv = pathlib.Path(folder) / "t.duckdb", ["seed.py", "--reset", "--no-samples"]
with contextlib.redirect_stdout(io.StringIO()):
    seed.main()
    seed.main()
with Store(seed.DB) as store:
    kept = [store.query_one(q)[0] for q in (
        "SELECT count(*) FROM imported_games WHERE source = 'lichess'",
        "SELECT count(*) FROM critical_nodes WHERE pattern = 'Knight fork' AND mover_name = 'Ann'",
        "SELECT count(*) FROM drill_reviews WHERE card_id = 'c0:10'",
        "SELECT count(*) FROM moment_log WHERE player = 'p_1'")]
check("starting the examples again leaves real games and results alone", kept == [1, 40, 1, 3], str(kept))

width = max(len(n) for n, _, _ in results)
for name, ok, detail in results:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name:{width}s}" + (f"   {detail}" if detail else ""))
failed = sum(not ok for _, ok, _ in results)
print(f"\n{'ALL PASS' if not failed else f'{failed} FAILED'} ({len(results)} checks)")
sys.exit(1 if failed else 0)
