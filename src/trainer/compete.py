"""What actually happens when you go and play in a tournament.

Everything else in Orbit is mined, counted or verified against an engine. This
file is not: it is practical knowledge about entering events, and there is no
dataset to check it against. So it is written to a different standard --
nothing here is a specific number that goes stale (entry fees, prize funds, this
year's rating floors), and anything that varies by federation says so instead of
picking one and pretending it is universal.

The reason it belongs in a training app at all: the single largest jump in most
people's play comes from playing long games against strangers who are trying to
beat them, and the thing that stops people doing it is not skill. It is not
knowing what the room looks like.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    lead: str
    points: tuple[str, ...]
    note: str = ""


GUIDE: tuple[Section, ...] = (
    Section(
        id="first-event",
        title="Your first tournament",
        lead="A weekend Swiss is the standard entry point almost everywhere: "
             "four or five long games over two days, paired against people "
             "near your own score.",
        points=(
            "**Join your federation first.** Rated play needs a membership "
            "number — USCF in the United States, ECF in England, and a "
            "national body everywhere else. FIDE ratings come later and are "
            "earned through FIDE-rated events, not applied for.",
            "**Enter a section you belong in.** Events split by rating: an "
            "Open plus bands like U1800, U1600, U1400. Playing up is allowed "
            "and usually a mistake for a first event — you learn more from "
            "five competitive games than five losses.",
            "**Pre-register.** On-site entry often costs more and sometimes "
            "closes. Registration also asks for your rating and any byes.",
            "**Take a half-point bye if you need one.** Missing a round is "
            "normal and declared in advance; you get half a point and no game. "
            "Not turning up without declaring is a forfeit.",
            "**Bring: pen, water, food.** Sets and clocks are usually "
            "supplied at organised events, but smaller clubs expect players to "
            "bring them. The entry details will say.",
        ),
        note="Read the event's own announcement rather than trusting a "
             "general description — sections, time control, byes and what is "
             "provided are all decided per event.",
    ),
    Section(
        id="the-room",
        title="What the room is actually like",
        lead="Quieter than you expect, and longer. A classical game runs four "
             "hours or more, and you will play two in a day.",
        points=(
            "**You write the moves down.** In classical time controls both "
            "players keep a scoresheet. It is your own record — that game is "
            "the one worth reviewing afterwards, so keep it.",
            "**Touch-move is real.** Touch a piece you can legally move and "
            "you must move it. Say *j'adoube* (or \"I adjust\") before "
            "straightening anything.",
            "**Press the clock with the hand you moved with.** Both actions "
            "are one motion, and doing it two-handed is a habit worth not "
            "forming.",
            "**Phones off, not silent.** Under FIDE rules a phone making a "
            "sound in the playing hall loses the game. Most events apply "
            "something close to that.",
            "**Offer a draw only after you have moved**, and only once until "
            "the position changes. Repeatedly asking is a claimable offence.",
            "**Stopping the clock and finding an arbiter is normal.** "
            "Illegal move, a dispute, a claim of threefold or the fifty-move "
            "rule — none of those are settled between the two of you.",
        ),
    ),
    Section(
        id="formats",
        title="Formats, and what each one measures",
        lead="The pairing system decides what your result means, which is why "
             "a Swiss score and a round-robin score are not comparable.",
        points=(
            "**Swiss.** Everyone plays every round, paired against someone on "
            "the same score, never twice. Handles hundreds of players. Your "
            "final placing depends heavily on who you drew, which is why "
            "tiebreaks exist.",
            "**Round robin.** Everyone plays everyone. The fairest format and "
            "the one that does not scale — this is what invitationals and "
            "norm events use.",
            "**Knockout.** Lose and you are out, usually with rapid and blitz "
            "playoffs to break ties. Brutal variance; great to watch.",
            "**Arena.** Online only: a fixed window, immediate re-pairing, "
            "score by streak. Measures stamina and speed more than strength.",
            "**Tiebreaks are published in advance.** Buchholz (the sum of "
            "your opponents' scores) rewards having faced a hard field; "
            "Sonneborn-Berger weights wins over the opponents who did well. "
            "Neither is arbitrary, and both are decided before the event, not "
            "after.",
        ),
    ),
    Section(
        id="time-controls",
        title="Time controls",
        lead="FIDE sorts events by how much time each player has for the whole "
             "game, including any increment across an assumed sixty moves.",
        points=(
            "**Classical** — roughly ninety minutes or more. This is where "
            "ratings are taken most seriously and where your calculation "
            "actually gets tested.",
            "**Rapid** — between about ten and sixty minutes. Rated "
            "separately by FIDE.",
            "**Blitz** — under ten minutes. Also rated separately.",
            "**Increment vs delay.** An increment (90+30) adds time after "
            "each move and accumulates; a delay counts down only after a "
            "pause. Increment is the modern default and it changes endgame "
            "technique completely — you can no longer win on time in a drawn "
            "position.",
        ),
        note="Your classical, rapid and blitz ratings are three different "
             "numbers measuring three different skills. So are your ratings "
             "on two different websites.",
    ),
    Section(
        id="titles",
        title="Titles and norms",
        lead="Titles are permanent and awarded by FIDE. They are not the same "
             "thing as a rating, and neither implies the other on its own.",
        points=(
            "**Grandmaster** needs three norms plus a 2500 rating reached at "
            "some point. **International Master** is the same structure at "
            "2400.",
            "**A norm is a performance, not a score.** Roughly: a "
            "grandmaster-level performance rating over at least nine rounds, "
            "in an event with enough titled players and enough different "
            "federations represented. The mix requirements are why norm "
            "events are deliberately organised as such.",
            "**FM and CM** are awarded on rating alone (2300 and 2200), with "
            "no norms.",
            "**Once earned, never lost.** A grandmaster whose rating falls to "
            "2400 is still a grandmaster, which is the main reason rating and "
            "title tell you different things.",
        ),
    ),
    Section(
        id="preparing",
        title="Preparing for an event, in the two weeks before",
        lead="Not new openings. The gains at this range are in stamina, "
             "clock habits and the endings you already half-know.",
        points=(
            "**Play long games.** If your only recent practice is three-minute "
            "chess, four hours at the board will be the hardest part of the "
            "weekend.",
            "**Fix your first ten moves, do not extend them.** Knowing one "
            "reply to 1.e4 and one to 1.d4 cold beats knowing four badly. "
            "That is module 6 of the course.",
            "**Drill the endgames you will actually reach** — rook and pawn, "
            "opposition, the Lucena and Philidor positions. Half-points at a "
            "weekend Swiss come from these, not from novelties.",
            "**Rehearse the clock.** Decide in advance how much time move "
            "fifteen should have left. Losing on time in a winning position "
            "is the most common self-inflicted result at every level.",
            "**Eat and sleep like it is a physical event.** It is one.",
        ),
    ),
    Section(
        id="after",
        title="Afterwards",
        lead="The tournament is the data-collection phase. What you do with "
             "the scoresheets is where the improvement is.",
        points=(
            "**Type the games in and import them here.** Orbit was built for "
            "exactly this: your own mistakes, mined for what repeats.",
            "**Annotate before the engine.** Write what you thought at the "
            "critical moment, then check it. The gap between the two is the "
            "lesson; running the engine first destroys the evidence.",
            "**Expect the rating to move oddly.** A four-game event moves a "
            "provisional rating a long way and an established one barely at "
            "all — that is K doing its job, not the system misjudging you.",
            "**One tournament is not a verdict.** Nine games has a standard "
            "error of roughly a hundred points on a performance rating. Two "
            "bad weekends in a row is a signal; one is weather.",
        ),
    ),
)

BY_ID = {section.id: section for section in GUIDE}


def to_dict(section: Section) -> dict:
    return {
        "id": section.id,
        "title": section.title,
        "lead": section.lead,
        "points": list(section.points),
        "note": section.note,
    }


def _check_shapes() -> None:
    """Same guard as the course: a one-item tuple needs its trailing comma."""
    for section in GUIDE:
        if not isinstance(section.points, tuple):
            raise TypeError(f"{section.id}: points is not a tuple")


_check_shapes()
