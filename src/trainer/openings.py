"""Build a position graph from games: popular lines, best lines, novelties.

Nodes are keyed on the *position*, not the move sequence, so transpositions
merge into one node. That is the whole point -- if two openings arrive at the
same structure, a player needs to learn it once, and the statistics should be
pooled rather than split across two branches of a move-order trie.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import chess
import chess.pgn
import chess.polyglot

# Openings stop being openings somewhere around here.
DEFAULT_MAX_PLY = 30

_RESULT = re.compile(r'\[Result "([^"]*)"\]')
_COMMENT = re.compile(r"\{[^}]*\}")

RESULT_SCORE = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5)}


@dataclass
class NodeStats:
    """Aggregate record of one position across every game that reached it."""

    key: int
    games: int = 0
    white_score: float = 0.0        # sum of White's result, 1 / 0.5 / 0
    first_ply: int = 10_000
    # One route that reaches this position. A node can be arrived at many ways;
    # keeping the shortest lets the explorer navigate to it without searching.
    path: tuple[str, ...] = ()

    @property
    def epd(self) -> str:
        """The position itself, replayed from the route rather than stored.

        Writing it down for every node was a third of the cost of building the
        graph, and a graph of ten thousand positions gets asked for one or two.
        """
        board = chess.Board()
        for uci in self.path:
            board.push(chess.Move.from_uci(uci))
        return board.epd()

    @property
    def white_pct(self) -> float:
        return 100.0 * self.white_score / self.games if self.games else 0.0

    def score_for(self, white: bool) -> float:
        return self.white_pct if white else 100.0 - self.white_pct


@dataclass
class EdgeStats:
    """One move played from one position."""

    parent: int
    child: int
    uci: str
    san: str
    games: int = 0
    white_score: float = 0.0

    @property
    def white_pct(self) -> float:
        return 100.0 * self.white_score / self.games if self.games else 0.0

    def score_for(self, white: bool) -> float:
        return self.white_pct if white else 100.0 - self.white_pct


@dataclass
class Line:
    """A sequence of moves walked out of the graph."""

    sans: list[str] = field(default_factory=list)
    games: int = 0
    score: float = 0.0
    epd: str = ""

    def __str__(self) -> str:
        moves = []
        for i, san in enumerate(self.sans):
            if i % 2 == 0:
                moves.append(f"{i // 2 + 1}.{san}")
            else:
                moves.append(san)
        return " ".join(moves)


class PositionGraph:
    """Positions and the moves between them, aggregated over many games."""

    def __init__(self, max_ply: int = DEFAULT_MAX_PLY):
        self.max_ply = max_ply
        self.nodes: dict[int, NodeStats] = {}
        self.edges: dict[tuple[int, str], EdgeStats] = {}
        self._children: dict[int, list[EdgeStats]] = defaultdict(list)
        self.root: int | None = None

    # -- construction ------------------------------------------------------

    def _touch(self, key: int, ply: int, path: tuple[str, ...] = ()) -> NodeStats:
        node = self.nodes.get(key)
        if node is None:
            node = NodeStats(key=key, path=path)
            self.nodes[key] = node
        elif len(path) < len(node.path) or not node.path:
            node.path = path
        node.first_ply = min(node.first_ply, ply)
        return node

    def add_game(self, game: chess.pgn.Game) -> bool:
        """Fold one game into the graph. Returns False if the result is unusable."""
        # Opening statistics only mean anything from the standard start; a game
        # set up from a custom FEN would seed a tree nothing else can reach.
        if game.board().epd() != chess.Board().epd():
            return False
        return self.add_moves((m.move for m in game.mainline()),
                              game.headers.get("Result", "*"))

    def add_pgn(self, pgn: str) -> bool:
        """The same, straight from the text of one game.

        Only the first moves matter here, and reading them alone skips parsing
        the clocks, the evaluations and the forty moves after them. On a history
        of a thousand games that is most of the wait.
        """
        tags, _, body = pgn.partition("\n\n")
        if "[SetUp " in tags or "[FEN " in tags:
            return False
        result = _RESULT.search(tags)
        board, moves = chess.Board(), []
        for token in _COMMENT.sub(" ", body).split():
            san = token.rsplit(".", 1)[-1]
            if not san or san in RESULT_SCORE or san == "*" or san[0] == "$":
                continue
            try:
                move = board.push_san(san)
            except ValueError:
                break                     # a variation or a typo: stop, keep the rest
            moves.append(move)
            if len(moves) >= self.max_ply:
                break
        return bool(moves) and self.add_moves(moves, result.group(1) if result else "*")

    def add_moves(self, moves, result: str) -> bool:
        scores = RESULT_SCORE.get(result)
        if scores is None:
            return False
        white_score, _ = scores

        board = chess.Board()
        # One hash per position, carried forward. It used to be worked out three
        # times: as the end of one move, the start of the next, and the edge
        # between them.
        key = chess.polyglot.zobrist_hash(board)
        if self.root is None:
            self.root = key
        node = self._touch(key, 0)
        node.games += 1
        node.white_score += white_score

        walked: tuple[str, ...] = ()
        for ply, move in enumerate(moves):
            if ply >= self.max_ply:
                break
            uci = move.uci()
            edge = self.edges.get((key, uci))
            san = board.san(move) if edge is None else edge.san
            board.push(move)
            walked = walked + (uci,)
            parent, key = key, chess.polyglot.zobrist_hash(board)
            child = self._touch(key, ply + 1, walked)
            child.games += 1
            child.white_score += white_score
            if edge is None:
                edge = EdgeStats(parent=parent, child=key, uci=uci, san=san)
                self.edges[(parent, uci)] = edge
                self._children[parent].append(edge)
            edge.games += 1
            edge.white_score += white_score
        return True

    def ingest(self, games) -> int:
        added = 0
        for game in games:
            if self.add_game(game):
                added += 1
        return added

    # -- queries -----------------------------------------------------------

    def children(self, key: int) -> list[EdgeStats]:
        return sorted(self._children.get(key, []), key=lambda e: -e.games)

    def walk(
        self,
        depth: int = 12,
        min_games: int = 1,
        by: str = "popular",
        for_white: bool = True,
    ) -> Line:
        """Walk one line from the start, choosing by popularity or by score.

        ``by="best"`` picks the highest-scoring move for whichever side is on
        turn, which is what you want when building a repertoire rather than
        describing what people actually play.
        """
        if self.root is None:
            return Line()

        board = chess.Board()
        key = self.root
        line = Line()
        for _ in range(depth):
            options = [e for e in self.children(key) if e.games >= min_games]
            if not options:
                break
            if by == "best":
                pick = max(options, key=lambda e: (e.score_for(board.turn), e.games))
            else:
                pick = max(options, key=lambda e: e.games)
            line.sans.append(pick.san)
            board.push(chess.Move.from_uci(pick.uci))
            key = pick.child

        terminal = self.nodes.get(key)
        if terminal:
            line.games = terminal.games
            line.score = terminal.score_for(for_white)
            line.epd = terminal.epd
        return line

    def line_to(self, node: NodeStats) -> list[str]:
        """SAN for the stored route to a node, for display."""
        board = chess.Board()
        out = []
        for uci in node.path:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                break
            out.append(board.san(move))
            board.push(move)
        return out

    def branch_points(self, min_games: int = 20, top: int = 20) -> list[NodeStats]:
        """Positions where play genuinely diverges -- the nodes worth studying.

        A position with 5,000 games and one reply is theory you can memorise.
        A position with 5,000 games and six viable replies is a decision, and
        decisions are where a repertoire is actually built or lost.
        """
        scored: list[tuple[float, NodeStats]] = []
        for key, node in self.nodes.items():
            if node.games < min_games:
                continue
            kids = [e for e in self.children(key) if e.games >= min_games // 4]
            if len(kids) < 2:
                continue
            total = sum(e.games for e in kids)
            # Effective branching: how evenly the games split across replies.
            spread = sum((e.games / total) ** 2 for e in kids)
            scored.append((node.games / spread, node))
        scored.sort(key=lambda pair: -pair[0])
        return [node for _, node in scored[:top]]

    def summary(self) -> str:
        return (
            f"{len(self.nodes):,} positions, {len(self.edges):,} moves, "
            f"root reached {self.nodes[self.root].games:,} times"
            if self.root
            else "empty graph"
        )
