"""In-memory game sessions and the state shape the browser consumes.

python-chess is the single source of truth for legality. The client never
generates moves -- it receives a map of legal destinations with every position
update, so the board can't drift out of sync with the rules.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

import chess
import chess.pgn

MAX_SESSIONS = 200

TERMINATION = {
    "checkmate": "Checkmate",
    "stalemate": "Stalemate",
    "insufficient_material": "Insufficient material",
    "seventyfive_moves": "Draw by 75-move rule",
    "fivefold_repetition": "Draw by fivefold repetition",
    "fifty_moves": "Draw by 50-move rule",
    "threefold_repetition": "Draw by repetition",
}


@dataclass
class Game:
    """One board a browser tab is looking at."""

    id: str
    board: chess.Board
    mode: str = "play"                 # play | analysis | drill
    orientation: str = "white"
    level: int = 4                     # 1-8, engine strength in play mode
    engine_color: bool | None = None   # which side the engine takes
    sans: list[str] = field(default_factory=list)
    ucis: list[str] = field(default_factory=list)
    start_fen: str = chess.STARTING_FEN
    touched: float = field(default_factory=time.time)
    meta: dict = field(default_factory=dict)
    # Where the viewer is looking. Navigating the move list must not throw away
    # the rest of the game, so this is separate from the move stack; playing a
    # move while rewound is what truncates, exactly as an analysis board does.
    cursor: int | None = None

    @property
    def at(self) -> int:
        """Ply the viewer is on. Equals the move count when following the game."""
        return len(self.ucis) if self.cursor is None else self.cursor

    def board_at(self, ply: int) -> chess.Board:
        board = chess.Board(self.start_fen)
        for uci in self.ucis[:ply]:
            board.push(chess.Move.from_uci(uci))
        return board

    def seek(self, ply: int) -> None:
        ply = max(0, min(ply, len(self.ucis)))
        self.cursor = None if ply == len(self.ucis) else ply
        self.touched = time.time()

    def truncate_to_cursor(self) -> None:
        """Drop everything after the cursor, so a new move continues from here."""
        if self.cursor is not None:
            del self.sans[self.cursor:]
            del self.ucis[self.cursor:]
            while len(self.board.move_stack) > self.cursor:
                self.board.pop()
            self.cursor = None

    def push(self, move: chess.Move) -> None:
        self.truncate_to_cursor()
        self.sans.append(self.board.san(move))
        self.ucis.append(move.uci())
        self.board.push(move)
        self.touched = time.time()

    def pop(self) -> None:
        self.truncate_to_cursor()
        if self.board.move_stack:
            self.board.pop()
            self.sans.pop()
            self.ucis.pop()
            self.touched = time.time()

    def pgn(self) -> str:
        game = chess.pgn.Game()
        game.headers["Event"] = "Orbit training"
        if self.start_fen != chess.STARTING_FEN:
            game.headers["SetUp"] = "1"
            game.headers["FEN"] = self.start_fen
            game.setup(chess.Board(self.start_fen))
        node = game
        for uci in self.ucis:
            node = node.add_variation(chess.Move.from_uci(uci))
        return str(game)


class Sessions:
    """A bounded pool of live games, oldest evicted first."""

    def __init__(self, limit: int = MAX_SESSIONS):
        self._games: dict[str, Game] = {}
        self._limit = limit

    def create(
        self,
        mode: str = "play",
        fen: str | None = None,
        orientation: str = "white",
        level: int = 4,
        engine_color: bool | None = None,
        meta: dict | None = None,
    ) -> Game:
        self._evict()
        board = chess.Board(fen) if fen else chess.Board()
        game = Game(
            id=secrets.token_urlsafe(9),
            board=board,
            mode=mode,
            orientation=orientation,
            level=level,
            engine_color=engine_color,
            start_fen=board.fen(),
            meta=meta or {},
        )
        self._games[game.id] = game
        return game

    def get(self, game_id: str) -> Game | None:
        game = self._games.get(game_id)
        if game:
            game.touched = time.time()
        return game

    def _evict(self) -> None:
        while len(self._games) >= self._limit:
            oldest = min(self._games.values(), key=lambda g: g.touched)
            self._games.pop(oldest.id, None)


def _ply_facts(game) -> list[dict]:
    """Per ply: who moved, its move number, and the position it produced.

    One forward pass. The colour comes from the board rather than the index,
    because an analysis board set by FEN can begin with Black to move.
    """
    out: list[dict] = []
    probe = chess.Board(game.start_fen)
    for uci in game.ucis:
        white = probe.turn == chess.WHITE
        number = probe.fullmove_number
        try:
            probe.push(chess.Move.from_uci(uci))
        except ValueError:                 # a corrupt session is not worth a 500
            break
        out.append({"white": white, "moveNumber": number, "fen": probe.fen()})
    return out


def legal_map(board: chess.Board) -> dict[str, list[str]]:
    """{origin: [destination, ...]} for every legal move, promotions collapsed."""
    out: dict[str, list[str]] = {}
    for move in board.legal_moves:
        origin = chess.square_name(move.from_square)
        target = chess.square_name(move.to_square)
        bucket = out.setdefault(origin, [])
        if target not in bucket:
            bucket.append(target)
    return out


def outcome_of(board: chess.Board) -> dict | None:
    """A finished-game description, or None if play continues."""
    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        return None
    reason = outcome.termination.name.lower()
    winner = (
        "white" if outcome.winner is chess.WHITE
        else "black" if outcome.winner is chess.BLACK
        else None
    )
    return {
        "result": outcome.result(),
        "reason": TERMINATION.get(reason, reason.replace("_", " ").capitalize()),
        "winner": winner,
    }


def promotion_targets(board: chess.Board) -> list[str]:
    """Origins whose moves would promote, so the client knows to ask."""
    out = []
    for move in board.legal_moves:
        if move.promotion:
            name = chess.square_name(move.from_square)
            if name not in out:
                out.append(name)
    return out


def state_dict(game: Game) -> dict:
    """Everything the board component needs to render one position."""
    live = game.cursor is None
    board = game.board if live else game.board_at(game.cursor)
    check_square = None
    if board.is_check():
        king = board.king(board.turn)
        check_square = chess.square_name(king) if king is not None else None

    last = None
    at = game.at
    if at > 0:
        move = chess.Move.from_uci(game.ucis[at - 1])
        last = [chess.square_name(move.from_square), chess.square_name(move.to_square)]

    return {
        "id": game.id,
        "mode": game.mode,
        "fen": board.fen(),
        # Where the move list starts. Scoring the first move needs the position
        # before it, and a board set up from a FEN does not begin at the start.
        "startFen": game.start_fen,
        "turn": "white" if board.turn == chess.WHITE else "black",
        "legal": legal_map(board),
        "promotesFrom": promotion_targets(board),
        "lastMove": last,
        "check": check_square,
        "orientation": game.orientation,
        "level": game.level,
        "engineColor": (
            None if game.engine_color is None
            else ("white" if game.engine_color == chess.WHITE else "black")
        ),
        # Each entry carries the position it produced, so the client can score a
        # move it is not currently looking at. One forward pass, not one replay
        # per ply.
        "history": [
            {"san": san, "uci": uci, **facts}
            for san, uci, facts in zip(game.sans, game.ucis, _ply_facts(game))
        ],
        "moveNumber": board.fullmove_number,
        "at": at,
        "live": live,
        # Set when it is the engine's turn. The client renders your move first,
        # shows that the engine is thinking, and only then asks for its reply --
        # otherwise the board just freezes for a second with no explanation.
        "engineToMove": (
            live
            and game.mode == "play"
            and game.engine_color is not None
            and board.turn == game.engine_color
            and board.outcome(claim_draw=True) is None
        ),
        "resigned": game.meta.get("resigned"),
        "outcome": outcome_of(board) if live else None,
        "meta": game.meta,
    }
