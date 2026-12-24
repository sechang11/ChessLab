"""The vocabulary of chess tactics, and which of it Orbit can detect.

Two things are deliberately kept apart here. Some of these terms Orbit finds in
your games automatically -- those carry a ``motif`` key that joins to the mined
corpus, so the glossary can tell you how often each has actually happened to
you. The rest are standard vocabulary that no detector in ``motifs.py`` looks
for, and they say so rather than quietly implying coverage that is not there.

Definitions are written to be read by someone who has met the position but not
the word, which is the usual way round: you have been forked plenty of times
before you learn it is called a fork.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Term:
    """One piece of chess vocabulary."""

    term: str
    category: str
    definition: str
    motif: str | None = None      # joins to critical_nodes.primary_motif
    aka: str = ""
    note: str = ""                # how it tends to show up, or how to avoid it

    @property
    def detected(self) -> bool:
        return self.motif is not None

    def to_dict(self, count: int = 0) -> dict:
        return {
            "term": self.term,
            "aka": self.aka,
            "category": self.category,
            "definition": self.definition,
            "note": self.note,
            "motif": self.motif,
            "detected": self.detected,
            "count": count,
        }


TACTICS: list[Term] = [
    Term("Fork", "Tactics",
         "One piece attacking two or more enemy pieces at once. The opponent "
         "can only save one.",
         motif="fork", aka="double attack",
         note="Knights fork most often, because their attack pattern cannot be "
              "blocked and rarely overlaps with what the victim can defend."),
    Term("Royal fork", "Tactics",
         "A fork that hits the king and queen together. The king must move, and "
         "the queen is taken next.",
         motif="fork", aka="family fork when a rook is included too",
         note="Almost always a knight. The shape it needs is a king and queen "
              "both a knight's move from one square."),
    Term("Pin", "Tactics",
         "A piece that cannot move without exposing something more valuable "
         "behind it on the same line.",
         motif="pin",
         note="Relative when the thing behind is merely valuable; the pinned "
              "piece may still legally move. Orbit names a relative pin only "
              "in the shape that is actually taught -- a minor piece or pawn "
              "shielding a rook or queen -- and never uses it as the headline "
              "reason a move lost. Against the Lichess puzzle themes it proved "
              "to be a feature of sharp positions rather than the mechanism: "
              "the puzzles where it was the best explanation were tagged "
              "kingside attack four times more often than pin."),
    Term("Absolute pin", "Tactics",
         "A pin against the king. The pinned piece cannot legally move at all.",
         motif="absolute_pin",
         note="A pinned defender is not a defender. This is the most common "
              "reason a square you thought was covered turns out not to be."),
    Term("Skewer", "Tactics",
         "A pin in reverse: the more valuable piece is in front, and moving it "
         "exposes what stands behind.",
         motif="skewer", aka="thrust, x-ray attack",
         note="Two things have to be true, and Orbit checks both: the front "
              "piece must actually be forced to move -- in check, or attacked "
              "and worth more than the attacker -- and what stands behind must "
              "be worth collecting. Alignment alone is not a skewer."),
    Term("Discovered attack", "Tactics",
         "Moving one piece out of the way to unmask an attack from a piece "
         "behind it. The moving piece can do something else entirely.",
         motif="discovered_attack",
         note="Dangerous because two threats appear from one move, and only one "
              "of them is where you were looking."),
    Term("Discovered check", "Tactics",
         "A discovered attack where the unmasked piece gives check. The moving "
         "piece is then free to take almost anything.",
         motif="discovered_check"),
    Term("Double check", "Tactics",
         "Both the moving piece and the unmasked piece give check at once. The "
         "king must move -- neither checker can be captured or blocked.",
         note="Not detected separately. Worth knowing because the usual "
              "defences to a check simply do not apply."),
    Term("Hanging piece", "Tactics",
         "A piece that is attacked and not defended, or defended too cheaply.",
         motif="hanging_piece", aka="en prise",
         note="The most common way games are decided below master level."),
    Term("Loose piece", "Tactics",
         "An undefended piece, whether or not it is currently attacked. Loose "
         "pieces are what forks and discoveries feed on.",
         note="John Nunn's rule of thumb: loose pieces drop off. Not detected "
              "on its own, but it is the precondition Orbit looks for when it "
              "traces a hanging piece back to its setup."),
    Term("Trapped piece", "Tactics",
         "A piece with no safe square to move to. It can be won at leisure.",
         motif="trapped_piece",
         note="Bishops that go pawn-hunting on the edge are the classic case. "
              "Orbit reports the trap on the move that springs it rather than "
              "the move that walked into it -- a bishop on h4 is not trapped "
              "when it arrives, it is trapped when ...g5 takes the last "
              "square away."),
    Term("Overloaded defender", "Tactics",
         "One piece doing two defensive jobs. Take one away and the other job "
         "fails.",
         motif="overloaded_defender", aka="overworked piece"),
    Term("Back-rank weakness", "Tactics",
         "A castled king boxed in by its own pawns, so a rook or queen reaching "
         "the back rank is mate.",
         motif="back_rank_weakness",
         note="Fixed by making luft -- a pawn move that gives the king an "
              "escape square. Costs one tempo; saves whole games."),
    Term("Deflection", "Tactics",
         "Forcing a defending piece away from the square it is guarding.",
         aka="removing the defender",
         note="Not detected as such; Orbit usually reports what the deflection "
              "won rather than the deflection itself."),
    Term("Decoy", "Tactics",
         "Luring a piece onto a square where it can be hit, usually by "
         "sacrificing something on that square.",
         aka="attraction"),
    Term("Interference", "Tactics",
         "Putting a piece in the way of a defender's line, cutting it off from "
         "what it was protecting.",
         aka="obstruction, Novotny"),
    Term("Clearance", "Tactics",
         "Moving a piece -- often with a sacrifice -- purely to vacate a square "
         "or line for another piece to use."),
    Term("Zwischenzug", "Tactics",
         "An in-between move: instead of making the recapture everyone expects, "
         "you insert a more forcing move first.",
         aka="intermezzo",
         note="A recapture is not obligatory. Assuming it is loses a lot of "
              "material over a career."),
    Term("Desperado", "Tactics",
         "A piece that is doomed anyway, sold for whatever it can take on the "
         "way out."),
    Term("X-ray", "Tactics",
         "A piece acting through another piece along a line -- defending or "
         "attacking a square it does not currently see."),
    Term("Windmill", "Tactics",
         "A repeating sequence of discovered checks that harvests material "
         "between checks.",
         note="Rare, spectacular, and worth recognising once."),
    Term("Greek gift", "Tactics",
         "The Bxh7+ sacrifice against a castled king, followed by Ng5+ and Qh5.",
         aka="classical bishop sacrifice"),
    Term("Smothered mate", "Tactics",
         "Mate by a knight when the king is hemmed in entirely by its own "
         "pieces.",
         aka="Philidor's legacy"),
]

STRATEGY: list[Term] = [
    Term("Zugzwang", "Endgame and strategy",
         "Being obliged to move when every move worsens your position. Passing "
         "would be better, and passing is not allowed."),
    Term("Opposition", "Endgame and strategy",
         "Kings facing each other with one square between. Whoever does not "
         "have to move controls the squares in front."),
    Term("Triangulation", "Endgame and strategy",
         "Spending a tempo with the king so the same position arrives with the "
         "opponent to move instead."),
    Term("Fortress", "Endgame and strategy",
         "A setup the stronger side cannot break, so material advantage stops "
         "mattering."),
    Term("Passed pawn", "Endgame and strategy",
         "A pawn with no enemy pawn ahead of it on its file or either "
         "neighbouring file."),
    Term("Outpost", "Endgame and strategy",
         "A square in enemy territory that cannot be attacked by a pawn, and so "
         "can host a knight permanently."),
    Term("Weak square", "Endgame and strategy",
         "A square that can no longer be defended by a pawn.",
         aka="hole"),
    Term("Battery", "Endgame and strategy",
         "Two pieces lined up on the same file, rank or diagonal, so their "
         "power compounds."),
    Term("Luft", "Endgame and strategy",
         "Literally air: an escape square made for the king by moving a pawn in "
         "front of it. The cure for a weak back rank."),
    Term("Prophylaxis", "Endgame and strategy",
         "Making a move whose point is to stop what the opponent wants to do, "
         "before they do it."),
    Term("Perpetual check", "Endgame and strategy",
         "An endless series of checks the opponent cannot escape, drawing a "
         "position you would otherwise lose."),
    Term("Tempo", "Endgame and strategy",
         "A single move considered as a unit of time. Gaining a tempo means "
         "achieving something while forcing a reply."),
    Term("Initiative", "Endgame and strategy",
         "Being the one making threats. The opponent spends their moves "
         "answering instead of improving."),
]

# Labels Orbit falls back to when nothing named applies, listed so the glossary
# accounts for every label the app can actually show you.
ORBIT_LABELS: list[Term] = [
    Term("Material loss", "Orbit's own labels",
         "No named tactic applies, but the reply simply wins material outright.",
         motif="material_loss"),
    Term("Exposed king", "Orbit's own labels",
         "The punishing move came with check and the king had nowhere good to "
         "go.",
         motif="king_exposure"),
    Term("No tactic, just worse", "Orbit's own labels",
         "The evaluation fell with nothing concrete to point at. Usually a "
         "positional error: a bad plan, a concession, a piece that went to the "
         "wrong square.",
         motif="lost_the_thread",
         note="For most players these outnumber the tactical mistakes. They are "
              "kept rather than dropped, because a corpus of only photogenic "
              "errors would misrepresent where the rating actually goes."),
]

ALL_TERMS: list[Term] = TACTICS + STRATEGY + ORBIT_LABELS

CATEGORIES = ["Tactics", "Endgame and strategy", "Orbit's own labels"]


def counts_by_motif(store, player: str | None = None) -> dict[str, int]:
    """How many times each detected motif has actually happened to a player."""
    where, params = ["primary_motif IS NOT NULL"], []
    if player:
        named, names = store.is_player("mover_name", player)
        where.append(named)
        params.extend(names)
    rows = store.query(
        f"SELECT primary_motif, count(*) FROM critical_nodes "
        f"WHERE {' AND '.join(where)} GROUP BY primary_motif",
        params,
    )
    return {motif: int(n) for motif, n in rows}


def build(store=None, player: str | None = None) -> list[dict]:
    """The glossary, with your own counts folded in where they exist."""
    counts = counts_by_motif(store, player) if store is not None else {}
    return [t.to_dict(counts.get(t.motif or "", 0)) for t in ALL_TERMS]
