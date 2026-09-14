"""Turn PGN games into a corpus of named, teachable mistakes.

The cost structure matters here. Lichess ships evaluations inside a subset of
its PGN dumps, so the expensive filtering pass -- finding the handful of moves
per game where the evaluation actually moved -- costs no engine time at all.
Only the surviving positions are worth an engine, and by then there are a few
hundred per thousand games instead of eighty thousand.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Iterator

import chess
import chess.pgn

from .engine import Analyst
from .evalscale import DECIDED_CP, MATE_CP, Severity, Swing, is_decided
from .motifs import MotifHit, detect_all, see
from .precursor import Precursor, find_geometric_precursor

# Moves played with less than this on the clock are reflex, not judgement.
# They still get recorded, but flagged, so drills can exclude them.
TIME_PRESSURE_SECONDS = 15.0

# Budget for the screening pass that supplies evaluations when the PGN has
# none. This only has to be accurate enough to spot a swing worth looking at,
# not to play well: at this many nodes Stockfish still evaluates far better
# than any human, and it is roughly twenty times faster than a full search.
SCREEN_NODES = 60_000

# Budget for re-checking the few positions where the screen's answer is in
# genuine doubt -- see _borderline_plies for why that is a very short list.
VERIFY_NODES = 500_000
BAND_EDGES = (5.0, 10.0, 20.0)
BORDERLINE_PCT = 3.5

# Once a game is this lopsided for this many plies running, nothing further in
# it is teachable, so stop paying to evaluate it.
DECIDED_CP_HARD = 900
DECIDED_RUN = 6

# Which motif to blame when a refutation creates several at once.
# Concrete, event-shaped tactics first; standing weaknesses last, because they
# are true on many moves and would otherwise mask the move that actually lost.
MOTIF_PRIORITY = (
    "fork",
    "absolute_pin",
    "discovered_check",
    "skewer",
    "discovered_attack",
    "trapped_piece",
    # A relative pin is a standing feature of a position rather than an event,
    # so it belongs with the weaknesses and not above the discoveries. It sat
    # fourth, and measured against the Lichess themes that was plainly wrong:
    # when the app printed "pin" the puzzle agreed 4.8% of the time, while
    # discovered check -- which "pin" was outranking -- agreed 94%.
    "pin",
    "hanging_piece",
    "overloaded_defender",
    "back_rank_weakness",
    "material_loss",
    "king_exposure",
    "lost_the_thread",
)
_PRIORITY_INDEX = {name: i for i, name in enumerate(MOTIF_PRIORITY)}

# Of the motifs a player's own move can create, only these explain why it was a
# mistake. A fork or a discovery in your own move is something you achieved, and
# citing it as the reason your move lost reads as nonsense.
# Real enough to detect, too ordinary to headline. A relative pin is a static
# geometric relation -- a knight standing in front of a queen -- and it is
# present in a large share of sharp middlegames, which is why it fired as the
# headline on 5% of all puzzle positions. Checking what those puzzles are
# actually about settled it: Lichess calls them kingsideAttack (20%),
# hangingPiece (8%) and sacrifice (6%) far more often than pin (5%). The shape
# is still reported alongside the others; it just stops being the explanation.
NEVER_PRIMARY = frozenset({"pin"})

SELF_INFLICTED = frozenset(
    {"hanging_piece", "overloaded_defender", "back_rank_weakness"}
)

_SITE_ID = re.compile(r"([A-Za-z0-9]{8,})/?$")


@dataclass
class CriticalNode:
    """One move that cost real win probability, with everything known about it."""

    game_id: str
    ply: int
    move_number: int
    fen_before: str
    move_uci: str
    san: str
    mover_white: bool
    mover_name: str
    before_cp: int
    after_cp: int
    lost_pct: float
    severity: str
    clock_before: float | None
    time_pressure: bool
    refutation_uci: str | None
    refutation_san: str | None
    motifs: list[str] = field(default_factory=list)
    motif_labels: list[str] = field(default_factory=list)
    primary_motif: str | None = None
    primary_label: str | None = None
    primary_detail: str | None = None
    precursor: Precursor | None = None

    @property
    def pattern(self) -> str | None:
        """The teachable unit: setup shape, then the punishment it invites."""
        if self.precursor is not None:
            return self.precursor.pattern
        return self.primary_label


@dataclass
class GameTrace:
    """A game unrolled into parallel arrays, ready for backward walks."""

    game_id: str
    states: list[chess.Board]
    moves: list[chess.Move]
    sans: list[str]
    evals: list[int | None]        # after the move at that ply, White's view
    clocks: list[float | None]
    white: str
    black: str

    def __len__(self) -> int:
        return len(self.moves)


def game_id_for(game: chess.pgn.Game) -> str:
    site = game.headers.get("Site", "")
    match = _SITE_ID.search(site)
    if match:
        return match.group(1)
    # Sparse headers collide easily, so fold the moves in -- two games with the
    # same players on the same day are still different games.
    key = "|".join(
        game.headers.get(h, "") for h in ("Event", "Date", "White", "Black", "UTCTime")
    )
    moves = " ".join(node.move.uci() for node in game.mainline() if node.move)
    return hashlib.sha1(f"{key}|{moves}".encode()).hexdigest()[:12]


def trace_game(game: chess.pgn.Game) -> GameTrace:
    """Unroll a game, capturing embedded evaluations and clock times."""
    states: list[chess.Board] = []
    moves: list[chess.Move] = []
    sans: list[str] = []
    evals: list[int | None] = []
    clocks: list[float | None] = []

    board = game.board()
    for node in game.mainline():
        states.append(board.copy(stack=False))
        moves.append(node.move)
        sans.append(board.san(node.move))

        score = node.eval()
        evals.append(score.white().score(mate_score=MATE_CP) if score else None)
        clocks.append(node.clock())

        board.push(node.move)

    states.append(board.copy(stack=False))          # terminal position
    return GameTrace(
        game_id=game_id_for(game),
        states=states,
        moves=moves,
        sans=sans,
        evals=evals,
        clocks=clocks,
        white=game.headers.get("White", "?"),
        black=game.headers.get("Black", "?"),
    )


def _pick_primary(hits: list[MotifHit]) -> MotifHit | None:
    usable = [h for h in hits if h.name not in NEVER_PRIMARY]
    if not usable:
        return None
    return min(usable, key=lambda h: _PRIORITY_INDEX.get(h.name, len(MOTIF_PRIORITY)))


def _fallback_motif(
    board: chess.Board,
    move: chess.Move,
    trace: "GameTrace",
    ply: int,
    after_reply: chess.Board | None,
) -> MotifHit:
    """An honest label for a mistake that fits no named tactic.

    Most real mistakes are not forks. If a move with no recognised motif were
    dropped, the corpus would keep only the photogenic errors and quietly
    discard the positional ones -- which for most players are the majority. So
    every critical position gets a label, even when the label is only "this got
    worse and there is no tactic to name".
    """
    reply_ply = ply + 1
    if reply_ply < len(trace.moves):
        reply_board = trace.states[reply_ply]
        reply = trace.moves[reply_ply]
        reply_san = trace.sans[reply_ply]

        if reply_board.is_capture(reply):
            gain = see(reply_board, reply)
            if gain > 0:
                return MotifHit(
                    name="material_loss",
                    label="Material loss",
                    squares=(reply.to_square,),
                    detail=f"{reply_san} wins {gain / 100:.1f} pawns outright",
                )
        if after_reply is not None and after_reply.is_check():
            return MotifHit(
                name="king_exposure",
                label="Exposed king",
                squares=(reply.to_square,),
                detail=f"{reply_san} came with check and the king had nowhere good",
            )
        return MotifHit(
            name="lost_the_thread",
            label="No tactic, just worse",
            squares=(move.to_square,),
            detail=f"after {reply_san} the position was far worse, with no single tactic to point at",
        )

    return MotifHit(
        name="lost_the_thread",
        label="No tactic, just worse",
        squares=(move.to_square,),
        detail="the game ended here, so there is no refutation to show",
    )


def _borderline_plies(trace: GameTrace) -> list[int]:
    """Plies where a more accurate evaluation could change the verdict.

    Measured against a screening pass and a search eight times deeper, the two
    agree on everything except moves sitting right on a band edge -- a 45% swing
    is a blunder at any budget, and only a swing near 5, 10 or 20 is in real
    doubt. So the expensive second pass runs on those and nothing else, which in
    a typical game is one or two positions rather than fifteen.
    """
    out = []
    for ply in range(len(trace.moves)):
        after_cp = trace.evals[ply]
        before_cp = trace.evals[ply - 1] if ply > 0 else 0
        if after_cp is None or before_cp is None:
            continue
        swing = Swing(before_cp, after_cp,
                      white_moved=trace.states[ply].turn == chess.WHITE)
        lost = swing.lost
        near_band = any(abs(lost - edge) <= BORDERLINE_PCT for edge in BAND_EDGES)
        near_decided = abs(abs(before_cp) - DECIDED_CP) <= 150
        if near_band or (swing.teachable and near_decided):
            out.append(ply)
    return out


def _refine_evals(
    trace: GameTrace, analyst: Analyst, plies: list[int], nodes: int
) -> None:
    """Re-evaluate the positions around candidate mistakes, properly this time.

    The screening pass is cheap enough to run over a whole game, and in quiet
    positions its numbers are fine. In sharp ones they bounce by hundreds of
    centipawns from ply to ply, and every bounce looks exactly like a blunder.
    Verifying only the handful of candidates costs little and removes most of
    the false positives, which matters more than usual here -- a drill built on
    a phantom mistake teaches something that is not true.
    """
    wanted = sorted({p for ply in plies for p in (ply - 1, ply) if p >= 0})
    for ply in wanted:
        board = trace.states[ply + 1]
        if board.is_game_over():
            continue
        lines = analyst.analyse(board, nodes=nodes, multipv=1)
        if lines:
            trace.evals[ply] = lines[0].cp


def analyse_trace(
    trace: GameTrace,
    analyst: Analyst | None = None,
    screen_nodes: int = SCREEN_NODES,
    verify_nodes: int = VERIFY_NODES,
    lookback: int = 14,
    include_time_pressure: bool = True,
) -> list[CriticalNode]:
    """Extract every teachable mistake from one traced game."""
    if not trace.evals or all(e is None for e in trace.evals):
        if analyst is None:
            return []
        # Screen the whole game cheaply, then pay for accuracy only where it
        # changes the answer. Evaluations that came with the PGN are already
        # deep, so they skip both passes.
        trace = _fill_evals(trace, analyst, nodes=screen_nodes)
        borderline = _borderline_plies(trace)
        if borderline:
            _refine_evals(trace, analyst, borderline, nodes=verify_nodes)

    out: list[CriticalNode] = []
    for ply, move in enumerate(trace.moves):
        after_cp = trace.evals[ply]
        before_cp = trace.evals[ply - 1] if ply > 0 else 0
        if after_cp is None or before_cp is None:
            continue

        board = trace.states[ply]
        swing = Swing(before_cp, after_cp, white_moved=board.turn == chess.WHITE)
        if not swing.teachable:
            continue

        clock = trace.clocks[ply - 2] if ply >= 2 else None
        pressured = clock is not None and clock < TIME_PRESSURE_SECONDS
        if pressured and not include_time_pressure:
            continue

        victim = board.turn

        # What the blunder itself created (usually: it hung something).
        own_hits = detect_all(board, move)
        # What the opponent's reply created -- the actual punishment.
        reply_hits: list[MotifHit] = []
        reply_move = trace.moves[ply + 1] if ply + 1 < len(trace.moves) else None
        board_after_reply = None
        if reply_move is not None:
            reply_board = trace.states[ply + 1]
            reply_hits = detect_all(reply_board, reply_move)
            board_after_reply = reply_board.copy(stack=False)
            board_after_reply.push(reply_move)

        # A "hanging piece" inside the refutation belongs to the player doing
        # the punishing, so it is a sacrifice, not the error being explained.
        # The Fried Liver's Nxf7 is the classic case: correct, winning, and en
        # prise. Only the blunderer's own hanging pieces are evidence.
        punishing = [h for h in reply_hits if h.name != "hanging_piece"]
        liabilities = [h for h in own_hits if h.name in SELF_INFLICTED]
        primary = _pick_primary(punishing) or _pick_primary(liabilities)
        combined = punishing + liabilities
        if primary is None:
            primary = _fallback_motif(board, move, trace, ply, board_after_reply)

        precursor = None
        if primary is not None and board_after_reply is not None:
            precursor = find_geometric_precursor(
                states=trace.states,
                moves=trace.moves,
                blunder_ply=ply,
                motif=primary,
                board_after=board_after_reply,
                victim=victim,
                lookback=lookback,
            )
        if precursor is None and primary is not None:
            precursor = find_geometric_precursor(
                states=trace.states,
                moves=trace.moves,
                blunder_ply=ply,
                motif=primary,
                board_after=trace.states[ply + 1],
                victim=victim,
                lookback=lookback,
            )

        out.append(
            CriticalNode(
                game_id=trace.game_id,
                ply=ply,
                move_number=ply // 2 + 1,
                fen_before=board.fen(),
                move_uci=move.uci(),
                san=trace.sans[ply],
                mover_white=board.turn == chess.WHITE,
                mover_name=trace.white if board.turn == chess.WHITE else trace.black,
                before_cp=before_cp,
                after_cp=after_cp,
                lost_pct=round(swing.lost, 2),
                severity=swing.severity.value,
                clock_before=clock,
                time_pressure=pressured,
                refutation_uci=reply_move.uci() if reply_move else None,
                refutation_san=trace.sans[ply + 1] if reply_move else None,
                motifs=[h.name for h in combined],
                motif_labels=[h.label for h in combined],
                primary_motif=primary.name if primary else None,
                primary_label=primary.label if primary else None,
                primary_detail=primary.detail if primary else None,
                precursor=precursor,
            )
        )
    return out


def _fill_evals(
    trace: GameTrace, analyst: Analyst, nodes: int = SCREEN_NODES
) -> GameTrace:
    """Evaluate every position with the engine. Prefer PGN evals where they exist."""
    evals: list[int | None] = []
    decided_run = 0
    for ply in range(len(trace.moves)):
        board = trace.states[ply + 1]
        if board.is_game_over():
            evals.append(evals[-1] if evals else 0)
            continue
        # A game that has been resignably lost for several moves has nothing
        # left to teach, so stop spending engine time on the rest of it.
        if decided_run >= DECIDED_RUN:
            evals.append(evals[-1])
            continue
        lines = analyst.analyse(board, nodes=nodes, multipv=1)
        cp = lines[0].cp if lines else None
        evals.append(cp)
        decided_run = decided_run + 1 if cp is not None and abs(cp) > DECIDED_CP_HARD else 0
    trace.evals = evals
    return trace


def iter_games(path: str, limit: int | None = None) -> Iterator[chess.pgn.Game]:
    """Stream games from a PGN file without loading it all into memory."""
    count = 0
    with open(path, encoding="utf-8", errors="replace") as handle:
        while True:
            game = chess.pgn.read_game(handle)
            if game is None:
                return
            yield game
            count += 1
            if limit is not None and count >= limit:
                return


def mine_file(
    path: str,
    analyst: Analyst | None = None,
    limit: int | None = None,
    player: str | None = None,
    **kwargs,
) -> Iterator[CriticalNode]:
    """Mine a PGN file, optionally restricted to one player's own mistakes."""
    wanted = player.lower() if player else None
    for game in iter_games(path, limit=limit):
        trace = trace_game(game)
        for node in analyse_trace(trace, analyst=analyst, **kwargs):
            if wanted and node.mover_name.lower() != wanted:
                continue
            yield node
