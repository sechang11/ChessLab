import sys, pathlib, io
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import chess, chess.pgn, chess.engine
from trainer.mine import trace_game, analyse_trace
from trainer.store import Store
from trainer.openings import PositionGraph

FORK = "r2qk2r/ppp2ppp/8/8/4N3/8/PPP2PPP/R2QK2R b KQkq - 0 1"

def make(gid, start, script, white="Opponent", black="Student"):
    g = chess.pgn.Game()
    g.headers.update({"Site": f"https://example.org/{gid}", "White": white,
                      "Black": black, "SetUp": "1", "FEN": start, "Result": "1-0"})
    g.setup(chess.Board(start))
    node, b = g, chess.Board(start)
    for san, cp in script:
        mv = b.parse_san(san)
        node = node.add_variation(mv)
        node.set_eval(chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE))
        b.push(mv)
    return g

# Same underlying pattern, three different move orders -> should pool into one row.
scripts = [
    [("Qd5",0),("a3",0),("a6",0),("h3",0),("g6",800),("Nf6+",850),("Ke7",860),("Nxd5+",900)],
    [("Qd5",0),("h3",0),("h6",0),("a3",0),("g6",780),("Nf6+",840),("Ke7",850),("Nxd5+",890)],
    [("a6",0),("a3",0),("Qd5",0),("h3",0),("g6",820),("Nf6+",860),("Ke7",870),("Nxd5+",910)],
]

db = pathlib.Path("data/test.duckdb")
if db.exists(): db.unlink()

total = 0
with Store(db) as store:
    for i, s in enumerate(scripts):
        nodes = analyse_trace(trace_game(make(f"g{i}", FORK, s)))
        total += store.add(nodes)
    print(f"stored {total} critical nodes")
    print("stats:", store.stats())
    print("\ntop patterns:")
    rows = store.top_patterns(player="Student", min_occurrences=1)
    for r in rows:
        print("  ", r)
    print("\ntop setups (root causes):")
    for r in store.top_setups(player="Student"):
        print("  ", r)
    print("\ndrill set for top pattern:")
    for d in store.drill_set(rows[0].pattern, limit=3):
        print("   fen:", d[0])
        print("   played:", d[1], "| punished by:", d[3], "| cost:", round(d[5],1))

    ok_pool = len(rows) == 1 and rows[0].occurrences == 3
    print("\n[{}] three move-orders pooled into one pattern".format("PASS" if ok_pool else "FAIL"))

# --- opening graph on standard games ---
games = [
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0",
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6 0-1",
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 1/2-1/2",
    "1. Nf3 Nc6 2. e4 e5 3. Bb5 a6 1-0",   # transposes into game 1
    "1. d4 d5 2. c4 e6 1-0",
]
g = PositionGraph(max_ply=10)
for txt in games:
    g.add_game(chess.pgn.read_game(io.StringIO(txt)))
print("\n" + g.summary())
print("most popular line:", g.walk(depth=6))
print("best line for White:", g.walk(depth=6, by="best", for_white=True))
bp = g.branch_points(min_games=2, top=3)
print("top branch points:", [f"{n.games} games" for n in bp])

# The transposition must have merged: after 1.e4 e5 2.Nf3 Nc6 3.Bb5 there are 3 games.
board = chess.Board()
for san in ["e4","e5","Nf3","Nc6","Bb5"]:
    board.push_san(san)
import chess.polyglot
key = chess.polyglot.zobrist_hash(board)
merged = g.nodes[key].games
print(f"games reaching the Ruy Lopez node (incl. transposition): {merged}")
ok_trans = merged == 3
print("[{}] transposition merged into one node".format("PASS" if ok_trans else "FAIL"))

sys.exit(0 if (ok_pool and ok_trans) else 1)
