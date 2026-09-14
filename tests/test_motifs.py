import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import chess
from trainer.motifs import detect_all, see

CASES = [
    ("knight fork w/ check", "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7", "fork"),
    ("royal fork",           "4k3/8/q7/3N4/8/8/8/4K3 w - - 0 1",  "d5c7", "fork"),
    ("absolute pin",         "4k3/8/8/8/8/4n3/8/R5K1 w - - 0 1",  "a1e1", "absolute_pin"),
    ("skewer",               "4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1",  "a1e1", "skewer"),
    ("back rank",            "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "a1a4", "back_rank_weakness"),
    ("hangs a piece",        "4k3/8/8/1p6/8/8/8/4KB2 w - - 0 1",  "f1c4", "hanging_piece"),
    ("discovered check",     "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1", "e4c3", "discovered_check"),
]

fails = 0
for name, fen, uci, expect in CASES:
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    assert move in board.legal_moves, f"{name}: {uci} illegal in {fen}"
    hits = detect_all(board, move)
    names = {h.name for h in hits}
    ok = expect in names
    fails += 0 if ok else 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name:22s} expect={expect}")
    for h in hits:
        print(f"         {h}")

# SEE sanity: RxN defended by a pawn is a bad trade; RxN undefended is good.
b1 = chess.Board("4k3/8/2p5/3n4/8/8/8/3RK3 w - - 0 1")
b2 = chess.Board("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1")
s1 = see(b1, chess.Move.from_uci("d1d5"))
s2 = see(b2, chess.Move.from_uci("d1d5"))
print(f"\nSEE Rxd5 (knight defended by c6 pawn): {s1}  (expect negative)")
print(f"SEE Rxd5 (knight undefended):          {s2}  (expect +320)")
fails += 0 if s1 < 0 else 1
fails += 0 if s2 == 320 else 1

print(f"\n{'ALL PASS' if fails == 0 else str(fails) + ' FAILURES'}")
sys.exit(1 if fails else 0)
