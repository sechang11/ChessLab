"""Seed the corpus with worked examples so the app opens with something in it.

Three synthetic patterns, each chess-sound and each punished differently:

* a **royal fork** -- king and queen drift onto a shared knight orbit, a pawn
  move removes the guard of the fork square, and Nf6+ collects the queen;
* a **back-rank mate** -- the rook that was holding the eighth rank steps off
  it, and the file White has been sitting on for ten moves is suddenly a road;
* a **hanging piece** -- the pawn defending a knight advances, and the rook
  that was always aimed at it simply takes.

The point of three rather than one is that Patterns ranks shapes by what they
cost. A list of a single entry does not demonstrate a ranking; it looks like a
page that failed to load, which is how the old seed was reported.

Nothing here is asserted. ``--verify`` plays each scenario past the engine and
checks that the punishment does *not* win before the blunder and does after it,
which is the only thing that makes these worked examples rather than guesses.

Run ``python scripts/seed.py --reset`` to clear these examples first and start
them again. It touches nothing else: real games, cards and results stay. Real
value comes from linking your own accounts; this only exists so that the drill
and pattern views have something to show before that.
"""


from __future__ import annotations

import argparse
import pathlib
import sys
from dataclasses import dataclass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import chess
import chess.engine
import chess.pgn

from trainer.mine import analyse_trace, game_id_for, trace_game
from trainer.store import DatabaseLocked, Store, database

DB = database()

@dataclass(frozen=True)
class Scenario:
    """One pattern: a start, some run-ups, a blunder, and the punishment.

    ``variants`` are (filler moves..., blunder) -- the run-up differs so the
    miner sees the same shape arrived at several ways, which is what makes it a
    *pattern* rather than a position.
    """

    id: str
    note: str
    start: str
    variants: tuple[tuple[str, ...], ...]
    finish: tuple[tuple[str, int], ...]
    quiet_cp: int          # roughly level, before anything has gone wrong
    blunder_cp: int        # after the blunder, from White's side


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        id="royal-fork",
        note="Both sides have equal material, and the white queen is on c2 "
             "rather than the e-file. That matters: with a queen behind the "
             "knight, Nf6+ would be a double check, the g7 pawn could not "
             "legally capture, and the fork would have been available all "
             "along -- which would make ...g6 innocent and the whole lesson "
             "wrong.",
        start="r1bqk2r/ppp2ppp/2n5/8/4N3/8/PPQP1PPP/R1B1K2R b KQkq - 0 1",
        variants=(
            ("Qd5", "a3", "a6", "h3", "g6"),
            ("Qd5", "h3", "h6", "b3", "g6"),
            ("Qd5", "b3", "b6", "a3", "g5"),
            ("Qd5", "g3", "a6", "d3", "g6"),
            ("Qd5", "d3", "h6", "g3", "g5"),
            ("Qd5", "a3", "b6", "h3", "g6"),
        ),
        finish=(("Nf6+", 700), ("Kd8", 720), ("Nxd5", 900)),
        quiet_cp=-190,
        blunder_cp=640,
    ),
    Scenario(
        id="back-rank",
        note="The rook on d8 is the only thing holding the eighth rank, and "
             "the e-file has been open the whole game. Every filler move is a "
             "queenside pawn or the king, so the f7-g7-h7 shield stays intact "
             "-- the mate is created by the rook leaving, not by a luft that "
             "was never played.",
        start="3r2k1/pp3ppp/8/8/8/8/PP3PPP/4R1K1 b - - 0 1",
        variants=(
            ("a6", "h3", "b5", "Kh2", "Rd2"),
            ("b6", "h3", "a5", "Kh2", "Rd3"),
            ("a5", "h3", "b6", "Kh2", "Rd4"),
            ("b5", "h3", "a6", "Kh2", "Rd5"),
        ),
        finish=(("Re8#", 3000),),
        quiet_cp=10,
        blunder_cp=2400,
    ),
    Scenario(
        id="hanging-knight",
        note="The knight on a5 is defended by exactly one thing, the b6 pawn, "
             "and White's rook has been aimed down the a-file from move one. "
             "Advancing that pawn is a normal-looking gain of space that "
             "removes the only defender.",
        start="6k1/5ppp/1p2p3/n7/8/8/5PPP/R5K1 b - - 0 1",
        variants=(
            ("h6", "h3", "e5", "Kh2", "b5"),
            ("e5", "h3", "h6", "Kh2", "b5"),
            ("h5", "h3", "e5", "Kh2", "b5"),
        ),
        finish=(("Rxa5", 320),),
        quiet_cp=-20,
        blunder_cp=300,
    ),
)

def build(scenario: Scenario, index: int, variant: tuple[str, ...]) -> chess.pgn.Game:
    """One game: quiet run-up, the blunder, then the punishment.

    The evaluations are attached rather than searched so that a machine with no
    engine still gets a corpus with something in it. ``--verify`` is what keeps
    them honest.
    """
    filler, blunder = variant[:-1], variant[-1]
    script = [(san, scenario.quiet_cp + (i % 2) * -10) for i, san in enumerate(filler)]
    script.append((blunder, scenario.blunder_cp + index * 12))
    script.extend(scenario.finish)

    game = chess.pgn.Game()
    game.headers.update({
        "Event": "Orbit worked example",
        "Site": f"https://example.org/orbit-seed-{scenario.id}-{index}",
        "White": "Sparring partner",
        "Black": "You",
        "Result": "1-0",
        "SetUp": "1",
        "FEN": scenario.start,
    })
    game.setup(chess.Board(scenario.start))

    node, board = game, chess.Board(scenario.start)
    for san, cp in script:
        move = board.parse_san(san)          # raises if the line is unsound
        node = node.add_variation(move)
        node.set_eval(chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE))
        board.push(move)
    return game


def verify(scenario: Scenario, analyst) -> list[str]:
    """Check the blunder is one, with the engine, before shipping it as a lesson.

    Three questions, and all of them have to come out right or the example
    teaches something false:

    * is the position roughly level *before* the blunder -- because if White is
      already winning, the move being blamed is innocent;
    * is the scripted punishment what the engine would actually play;
    * does it win.

    The first version of this got two things wrong at once, and it is worth
    keeping the note. It asked for the punishment from the pre-blunder position,
    where it is the *other* side to move -- and python-chess ignores the ``#``
    suffix, so "Re8#" quietly parsed as Black's rook going to e8 and was scored
    as though White had blundered. Then it could not score the punishment at all,
    because a mating move leaves a position with no legal moves and therefore no
    engine lines. Both failures showed up as the same confident nonsense.
    """
    problems = []
    punishment = scenario.finish[0][0]
    for index, variant in enumerate(scenario.variants):
        board = chess.Board(scenario.start)
        for san in variant[:-1]:
            board.push(board.parse_san(san))

        label = f"{scenario.id}[{index}] {punishment}"
        before = _score(board, analyst)
        if before is not None and before > 250:
            problems.append(f"{label}: White is already winning before the "
                            f"blunder ({before:+d}cp) -- the move blamed is "
                            f"innocent")

        board.push(board.parse_san(variant[-1]))
        try:
            move = board.parse_san(punishment)
        except ValueError as exc:
            problems.append(f"{label}: will not parse after the blunder ({exc})")
            continue
        best = analyst.best_move(board)
        if best is not None and best != move:
            problems.append(f"{label}: engine prefers {board.san(best)}")
        probe = board.copy(stack=False)
        probe.push(move)
        after = _score(probe, analyst)
        if after is None or after < 250:
            problems.append(f"{label}: only reaches "
                            f"{'no score' if after is None else f'{after:+d}cp'}")
    return problems


def _score(board: chess.Board, analyst) -> int | None:
    """White's evaluation of a position, in centipawns.

    Terminal positions are answered directly. An engine asked about a
    checkmate returns nothing at all -- no legal moves means no lines -- and
    reading that silence as "could not evaluate" is how a mating punishment
    ends up reported as a failure.
    """
    if board.is_checkmate():
        return -30000 if board.turn == chess.WHITE else 30000
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    lines = analyst.analyse(board, depth=16, multipv=1)
    return lines[0].cp if lines else None


# A small spread of real openings so the explorer has something to branch on.
# These are stored for the opening graph whether or not an engine is present;
# mining them for mistakes is the part that needs one.
SAMPLE_GAMES: list[tuple[str, str, str]] = [
    ("You", "1-0",
     "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Na5 Bc2 c5 d4 Qc7"),
    ("You", "0-1",
     "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Nxe4 d4 b5 Bb3 d5 dxe5 Be6 c3 Bc5"),
    ("opp", "0-1",
     "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8+ Kxd8"),
    ("You", "1-0",
     "e4 e5 Nf3 Nc6 Bb5 Bc5 c3 Nge7 O-O O-O d4 exd4 cxd4 Bb6"),
    ("opp", "1-0",
     "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O Re1 a6 Bb3 Ba7"),
    ("You", "1-0",
     "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7 Kxf7 Qf3+ Ke6 Nc3 Ncb4"),
    ("opp", "0-1",
     "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Be3 Qf6 c3 Nge7 Bc4 Ne5 Be2 Qg6"),
    ("You", "0-1",
     "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7"),
    ("You", "1-0",
     "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O Qd2 Nc6"),
    ("opp", "1/2-1/2",
     "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 g6 Nc3 Bg7 Be3 Nf6 Bc4 O-O Bb3 d6"),
    ("You", "1-0",
     "e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3+ bxc3 Ne7 Qg4 Qc7 Qxg7 Rg8"),
    ("opp", "0-1",
     "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7 h5 Bh7"),
    ("You", "1-0",
     "d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5 Nf3 c5 O-O Nc6 a3 Bxc3"),
    ("You", "0-1",
     "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4 b6 cxd5 Nxd5"),
]


def build_sample(index: int, side: str, result: str, moves: str) -> chess.pgn.Game:
    game = chess.pgn.Game()
    game.headers.update({
        "Event": "Orbit sample",
        "Site": f"https://example.org/orbit-sample-{index}",
        "White": "You" if side == "You" else "Sparring partner",
        "Black": "Sparring partner" if side == "You" else "You",
        "Result": result,
        "UTCDate": f"2026.0{(index % 8) + 1}.1{index % 9}",
    })
    node, board = game, chess.Board()
    for san in moves.split():
        move = board.parse_san(san)      # raises if the line is unsound
        node = node.add_variation(move)
        board.push(move)
    return game


def run_verify() -> int:
    """Play every scenario past the engine. Writes nothing, returns non-zero on
    the first thing that does not hold up."""
    from trainer.engine import Analyst, EngineNotFound
    try:
        analyst = Analyst()
    except EngineNotFound as exc:
        print(f"no engine: {exc}")
        return 2
    print(f"verifying {len(SCENARIOS)} scenarios with {analyst.name}\n")
    problems = []
    for scenario in SCENARIOS:
        found = verify(scenario, analyst)
        mark = "FAIL" if found else "ok"
        print(f"  [{mark:>4}] {scenario.id:16s} "
              f"{len(scenario.variants)} variants, punished by "
              f"{scenario.finish[0][0]}")
        for line in found:
            print(f"         {line}")
        problems.extend(found)
    analyst.close()
    print(f"\n{len(problems)} problems")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="clear the old examples first; your own games stay")
    parser.add_argument("--no-samples", action="store_true",
                        help="skip the sample opening games")
    parser.add_argument("--verify", action="store_true",
                        help="check every scenario against the engine, write nothing")
    args = parser.parse_args()

    if args.verify:
        return run_verify()

    DB.parent.mkdir(parents=True, exist_ok=True)
    with Store(DB) as store:
        if args.reset:
            # Only what this script put here. It used to empty the tables, and
            # it was step three of the quick start: anybody following that a
            # second time would have lost every game and every card's schedule.
            examples = "SELECT game_id FROM imported_games WHERE source IN ('seed', 'sample')"
            store.execute("DELETE FROM drill_reviews WHERE card_id IN (SELECT "
                          f"game_id || ':' || CAST(ply AS VARCHAR) FROM critical_nodes WHERE game_id IN ({examples}))")
            store.execute(f"DELETE FROM critical_nodes WHERE game_id IN ({examples})")
            store.execute("DELETE FROM imported_games WHERE source IN ('seed', 'sample')")
            print("old examples cleared")

        added = 0
        for scenario in SCENARIOS:
            for index, variant in enumerate(scenario.variants):
                game = build(scenario, index, variant)
                added += store.add(analyse_trace(trace_game(game)))
                # Must be the id the miner derives, or the stored PGN and the
                # mistakes found in it will not join back together.
                store.record_pgn(game_id_for(game), "seed", "You",
                                 "2026.01.01", str(game))

        print(f"seeded {added} critical nodes across "
              f"{len(SCENARIOS)} patterns")

        if not args.no_samples:
            analyst = None
            try:
                from trainer.engine import Analyst, EngineNotFound
                try:
                    analyst = Analyst()
                    print(f"mining sample games with {analyst.name}")
                except EngineNotFound:
                    print("no engine -- sample games stored for the explorer only")
            finally:
                pass

            mined = 0
            for index, (side, result, moves) in enumerate(SAMPLE_GAMES):
                game = build_sample(index, side, result, moves)
                if analyst is not None:
                    trace = trace_game(game)
                    mined += store.add(analyse_trace(trace, analyst=analyst))
                store.record_pgn(
                    game_id_for(game), "sample",
                    game.headers["White"] if side == "You" else game.headers["Black"],
                    game.headers["UTCDate"], str(game),
                )
            if analyst is not None:
                analyst.close()
            print(f"added {len(SAMPLE_GAMES)} sample games, {mined} more mistakes")

        print("corpus:", store.stats())
        for row in store.top_patterns(player="You", min_occurrences=1):
            print("  ", row)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DatabaseLocked as exc:
        print(f"\n{exc}")
        raise SystemExit(1)
