"""A structured course, written the way a coach would set one.

Everything else in Orbit reacts to what you have already played. This is the
other half of coaching: a route through the material in the order that works,
rather than the order it is usually asked for.

The ordering is the main opinion in this file. Players who think well ask for
openings first, because openings are the part of chess that looks like a body of
knowledge -- finite, learnable, and satisfying to a mind that likes systems.
Below master strength it is also the part that changes results least.
Calculation discipline, tactical pattern volume and endgame technique decide far
more games, and nobody asks for them. So openings sit in the middle of this
course, after the modules that make them worth having.

Every lesson names concrete work inside the app rather than "study X", because a
lesson you cannot start in one click is a lesson you will not start. Every
lesson also carries a `check`: a lesson without a way to fail it is reading, not
training.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Lesson:
    """One sitting's work."""

    id: str
    title: str
    idea: str                       # what this is, and why it is here
    work: tuple[str, ...]           # what to actually do
    check: str                      # how you know you have it
    minutes: int = 30
    links: tuple[dict, ...] = ()    # {label, href} into the app
    # Diagrams, by reference rather than by value: "motif:fork",
    # "endgame:lucena", "structure:isolated". The server resolves them from the
    # three verified collections, so a lesson never carries a position that
    # nothing checked.
    examples: tuple[str, ...] = ()
    # Positions to solve, as "solve:<motif>". Drawn from the same verified pool
    # as the diagrams, minus the ones already shown as worked examples --
    # setting an exercise you have just been given the answer to is not one.
    exercises: tuple[str, ...] = ()


@dataclass(frozen=True)
class Module:
    id: str
    title: str
    goal: str
    why: str
    lessons: tuple[Lesson, ...] = field(default_factory=tuple)


MODULES: tuple[Module, ...] = (
    # ---------------------------------------------------------------- 0 ----
    Module(
        id="baseline",
        title="0 · Find out what is actually wrong",
        goal="A real diagnosis before a single hour is spent on a fix.",
        why="Every coach starts here and every self-taught player skips it. You "
            "have a theory about what is holding you back. It is worth about as "
            "much as any other untested theory, and the data to test it takes "
            "twenty minutes to gather.",
        lessons=(
            Lesson(
                id="schedule",
                title="Decide how you will run this",
                idea="A syllabus with no schedule is a reading list. Pick a "
                     "fixed slot and a horizon before starting: an hour a day "
                     "finishes this in a month, half an hour finishes it in two, "
                     "and both beat a weekend of enthusiasm followed by nothing. "
                     "Do the modules in order — each one assumes the habits from "
                     "the one before — but keep drilling daily throughout, "
                     "because module 2 is a background process, not a week.",
                work=("Choose a daily slot and write it down.",
                      "Set a review date one month out.",
                      "Decide now what you will drop to make room."),
                check="You know which day and hour this happens, and what you "
                      "gave up for it.",
                minutes=10,
            ),
            Lesson(
                id="import",
                title="Import two hundred of your games",
                idea="Two hundred is roughly where the noise cancels: below it "
                     "you are looking at a handful of bad days, above it you are "
                     "looking at yourself. Include the losses you would rather "
                     "not review — those are the entire dataset.",
                work=("Import from your account, or paste PGN.",
                      "Let the miner finish before reading anything."),
                check="Patterns shows shapes with three or more occurrences.",
                minutes=20,
                links=({"label": "Link an account", "href": "#/profile"},),
            ),
            Lesson(
                id="read-coach",
                title="Read the diagnosis without arguing with it",
                idea="The coach page ranks what is costing you most. It will "
                     "very likely disagree with your own account of your "
                     "weaknesses. Write down what you expect to see *before* you "
                     "open it — the gap between your guess and the ranking is "
                     "the useful part, and it disappears if you look first.",
                work=("Write your own top three weaknesses on paper.",
                      "Open the coach page and read all three cards.",
                      "Read 'Not enough evidence yet' — it tells you what to "
                      "play more of."),
                check="You can name your worst pattern and its pass rate, and "
                      "say which of your three guesses was wrong.",
                minutes=15,
                links=({"label": "What to work on", "href": "#/coach"},),
            ),
            Lesson(
                id="clock-check",
                title="Find out whether it is a chess problem at all",
                idea="If your mistakes under thirty seconds cost far more than "
                     "the rest, you do not have a tactics problem, you have a "
                     "time-management problem, and no amount of puzzle solving "
                     "touches it. This is the most common misdiagnosis among "
                     "players who study hard and do not improve.",
                work=("Check the clock card on the coach page.",
                      "If it fires, skip ahead and read module 9 now, then come "
                      "back."),
                check="You know your rushed-versus-unhurried cost per mistake, "
                      "as two numbers.",
                minutes=10,
                links=({"label": "What to work on", "href": "#/coach"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 1 ----
    Module(
        id="calculation",
        title="1 · Calculation discipline",
        goal="Never again play the first move you thought of.",
        why="The highest-leverage module here and the one that sounds least "
            "like chess. Strong logical thinkers usually calculate well and "
            "*select* badly: one idea arrives, it looks fine, it gets played. "
            "Everything below is a habit, not a piece of knowledge, which means "
            "it installs in weeks rather than years.",
        lessons=(
            Lesson(
                id="shortlist",
                title="Three candidates before any of them",
                idea="Name your candidate moves before evaluating any of them. "
                     "It feels slow and artificial for about a week, after which "
                     "the first move you see stops being the move you play.",
                work=("Turn on Shortlist mode in Settings.",
                      "Every drill: three candidates minimum before committing.",
                      "Twenty cards."),
                check="Your shortlist contains the best move most of the time, "
                      "even when you pick the wrong one from it. That gap "
                      "separates a vision problem from a judgement problem, and "
                      "they need different work.",
                minutes=30,
                links=({"label": "Drills", "href": "#/drills"},),
            ),
            Lesson(
                id="forcing-first",
                exercises=("solve:discovered_check",),
                title="Checks, captures, threats — in that order",
                idea="Forcing moves first, always, even the absurd ones. Not "
                     "because they are usually right but because they are cheap "
                     "to check and they are what your opponent will play if you "
                     "do not look. Most tactical oversights are moves nobody "
                     "considered, not moves miscalculated.",
                work=("On each drill, list every check and capture before "
                      "anything quiet.",
                      "Fifteen cards under this rule."),
                check="You stop being surprised by checks in your own games.",
                minutes=30,
                links=({"label": "Drills", "href": "#/drills"},),
            ),
            Lesson(
                id="blunder-check",
                title="The move you have decided on is not played yet",
                idea="One question between deciding and moving: what does this "
                     "let them do? Almost every catastrophic loss is a good move "
                     "played without that half-second. A habit installed by "
                     "repetition, not a skill.",
                work=("Play three games with the score hidden.",
                      "Before every move, name your opponent's best reply out "
                      "loud."),
                check="A full game with no move you would take back on sight.",
                minutes=45,
                links=({"label": "Play", "href": "#/play"},),
            ),
            Lesson(
                id="calc-depth",
                title="Calculate to a quiet position, not to a number of moves",
                idea="'Three moves deep' is a meaningless target. Calculate "
                     "until nothing is hanging and no check is available, then "
                     "judge. A line stopped mid-exchange is worse than no "
                     "calculation at all, because it arrives with false "
                     "confidence.",
                work=("Analysis: step through a sharp position and write your "
                      "evaluation at the end of each line before revealing it.",),
                check="Your written guesses land within half a pawn most of the "
                      "time.",
                minutes=30,
                links=({"label": "Analysis", "href": "#/analysis"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 2 ----
    Module(
        id="tactics",
        title="2 · Tactical vocabulary, at volume",
        goal="Recognise the shape before you calculate it.",
        why="Tactics are not solved at the board so much as recognised. A "
            "master sees a knight, a king and a queen on the same colour and "
            "knows to look, before any calculation. That is memory built by "
            "volume, which is why a logical thinker who understands every motif "
            "perfectly still misses them under a clock.",
        lessons=(
            Lesson(
                id="vocab",
                exercises=("solve:fork", "solve:skewer",),
                examples=("motif:fork", "motif:skewer", "motif:absolute_pin", "motif:discovered_check",),
                title="Learn the ten shapes cold",
                idea="Every motif Orbit detects has worked examples chosen for "
                     "having the fewest pieces on the board. Look at each until "
                     "the geometry is obvious rather than the label.",
                work=("Glossary: open every detected term and step all four "
                      "examples.",
                      "For each, say what the shape needs *before* the tactic "
                      "works."),
                check="You can state the precondition for each motif — a fork "
                      "needs two targets a knight's move apart; a skewer needs "
                      "the front piece forced to move.",
                minutes=40,
                links=({"label": "Glossary", "href": "#/glossary"},),
            ),
            Lesson(
                id="precursor",
                examples=("motif:trapped_piece",),
                title="Study the setup, not the tactic",
                idea="The idea the whole app is built around, and the one most "
                     "training ignores. The fork is not the mistake — the "
                     "mistake is the quiet move three or four plies earlier that "
                     "put the pieces on the wrong squares. Drilling the fork "
                     "teaches you to see forks. Drilling the setup teaches you "
                     "not to allow them.",
                work=("Patterns: open your top pattern and read its root cause.",
                      "In each drill reveal, look at 'The setup' before 'Your "
                      "turn'."),
                check="You can describe the shape you keep walking into in one "
                      "sentence, without naming the tactic that punishes it.",
                minutes=30,
                links=({"label": "Patterns", "href": "#/patterns"},),
            ),
            Lesson(
                id="volume",
                title="Volume, at a schedule",
                idea="Fifteen cards a day beats two hundred on Sunday, and it is "
                     "not close. Spaced repetition works on the day the card "
                     "comes back — that timing is the entire mechanism.",
                work=("Fifteen cards a day for two weeks.",
                      "On days when nothing is due, drill ahead rather than "
                      "skipping."),
                check="A fourteen-day streak, and the pass rate on your worst "
                      "pattern has moved.",
                minutes=20,
                links=({"label": "Drills", "href": "#/drills"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 3 ----
    Module(
        id="advanced-tactics",
        title="3 · Advanced tactics — the second layer",
        goal="See the ideas that make the basic motifs possible.",
        why="Module 2 is the alphabet: fork, pin, skewer, discovery. This is the "
            "language. Almost no real tactic is a bare motif — it is a motif "
            "that had to be *enabled*, by dragging a defender away, blocking a "
            "line, or inserting a move nobody counted. These are the ideas "
            "Orbit's detectors cannot name for you, which is exactly why they "
            "have to be learned by hand.",
        lessons=(
            Lesson(
                id="remove-defender",
                exercises=("solve:overloaded_defender",),
                examples=("motif:overloaded_defender", "motif:hanging_piece",),
                title="Every defender is a target",
                idea="Before calculating anything, ask what each of their pieces "
                     "is *doing*. A piece with a job can be removed two ways: "
                     "captured, or lured somewhere else. Deflection and "
                     "undermining are the two halves of the most common advanced "
                     "idea in chess, and most 'I didn't see that' moments are a "
                     "defender that could have been removed.",
                work=("Glossary: study the overloaded-defender examples.",
                      "In ten drills, before calculating, name what every enemy "
                      "piece is defending.",
                      "Find the one doing two jobs."),
                check="In any position you are calculating, you can name the "
                      "defender of the critical square without being asked.",
                minutes=40,
                links=({"label": "Glossary", "href": "#/glossary"},
                       {"label": "Drills", "href": "#/drills"}),
            ),
            Lesson(
                id="attraction",
                title="Attraction and interference",
                idea="Two geometric ideas rather than material ones. "
                     "**Attraction** forces a piece onto a square where it "
                     "becomes a target — usually by giving something up, which "
                     "is why it hides from a material-first search. "
                     "**Interference** puts something in the way of a defensive "
                     "line, so a piece that was defending simply stops. Both "
                     "answer the same question: not *what can I win*, but *which "
                     "square do I need them on*.",
                work=("In Study, play through an attacking game and stop at every "
                      "sacrifice.",
                      "For each, ask whether the point was material or a square.",
                      "Note the ones whose point was a square."),
                check="You consider sacrifices whose point is a square rather "
                      "than a capture.",
                minutes=40,
                links=({"label": "Study a master game", "href": "#/masters"},),
            ),
            Lesson(
                id="zwischenzug",
                title="The in-between move",
                idea="Most calculation errors are the assumption that a "
                     "recapture is forced. A **zwischenzug** is a check or "
                     "bigger threat inserted before the expected reply; a "
                     "**desperado** is a doomed piece grabbing something on its "
                     "way off the board. Both break the take-take rhythm that "
                     "makes a calculation feel finished when it is not.",
                work=("In every capture sequence you calculate this week, pause "
                      "at each recapture and ask whether a check comes first.",
                      "Review one of your games specifically for missed "
                      "in-between moves."),
                check="You no longer treat a recapture as automatic, on either "
                      "side.",
                minutes=35,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="quiet-move",
                exercises=("solve:trapped_piece",),
                title="The quiet move that finishes the combination",
                idea="The hardest tactics end in a move that threatens rather "
                     "than forces. Because forcing moves are what get "
                     "calculated, the combination whose last link is quiet is "
                     "the one everybody misses. When a forcing line *almost* "
                     "works, the missing piece is usually a quiet move, not a "
                     "louder one.",
                work=("Take three drills you failed and re-solve them looking "
                      "only for non-forcing moves.",
                      "Note how often the answer was a threat rather than a "
                      "check."),
                check="When a line nearly works, you look for the quiet move "
                      "before abandoning it.",
                minutes=35,
                links=({"label": "Drills", "href": "#/drills"},),
            ),
            Lesson(
                id="chains",
                exercises=("solve:discovered_attack",),
                examples=("motif:discovered_attack", "motif:back_rank_weakness",),
                title="A combination is a chain, not a motif",
                idea="Real tactics are two or three ideas bolted together: "
                     "deflect, then fork. Interfere, then mate. Attract the "
                     "king, then discover check. Single-motif puzzles teach the "
                     "words; chaining is where they become sentences, and it is "
                     "the step most players never consciously take.",
                work=("For every drill you solve this week, write the solution "
                      "as a sequence of named ideas rather than moves.",
                      "'Deflect the rook, then the back rank is mate.'"),
                check="You can describe any tactic you solve as two or three "
                      "named ideas in order.",
                minutes=30,
                links=({"label": "Drills", "href": "#/drills"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 4 ----
    Module(
        id="prophylaxis",
        title="4 · What does the opponent want?",
        goal="Play the position in front of you, not the one in your head.",
        why="The most-cited difference between club and master play. Amateurs "
            "play their own plan and check whether it works; masters spend at "
            "least as long on the opponent's. It is a question rather than a "
            "skill, which is why it can be installed quickly — and why it is "
            "worth more per hour than almost anything else here.",
        lessons=(
            Lesson(
                id="null-move",
                title="Give them a free move",
                idea="At any point, ask: if I passed here, what would they play? "
                     "That answer is the threat. Half the time there is nothing, "
                     "and you have bought confidence cheaply; half the time you "
                     "have found the move you were about to allow.",
                work=("Review one of your games and ask the question at ten "
                      "different points.",
                      "Write the threat down each time, before checking."),
                check="You can state the opponent's threat at any point in a "
                      "game you are reviewing.",
                minutes=30,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="restraint",
                title="Stop their plan before starting yours",
                idea="Prophylaxis proper: the move that does nothing for you and "
                     "removes their best idea. It feels like a wasted tempo and "
                     "is usually the strongest move on the board. Most attacks "
                     "that get away from you were preventable two moves before "
                     "they started.",
                work=("Find three positions in your own games where you had a "
                      "restraining move and played an active one instead.",
                      "Star each with a note."),
                check="You have three starred moments where the quiet move was "
                      "better, and can say what it prevented.",
                minutes=40,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="worst-piece",
                title="Find their worst piece and keep it that way",
                idea="Positional play at its most practical. Identify the "
                     "opponent's least useful piece, then ask what would improve "
                     "it — and prevent that. This is most of what 'positional "
                     "understanding' means in practice, and it is a question "
                     "anyone can ask.",
                work=("Masters: fetch Karpov or Petrosian if you have not already.",
                      "Study one of their games and name the opponent's worst "
                      "piece at move twenty.",
                      "Watch what they do to keep it bad."),
                check="You can name the piece and the square it wanted.",
                minutes=40,
                links=({"label": "Masters", "href": "#/masters"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 5 ----
    Module(
        id="judgement",
        title="5 · Judging a position",
        goal="Decide whether a position is good before deciding what to play.",
        why="Calculation tells you where a line ends. Judgement tells you "
            "whether you want to be there, and without it calculation has "
            "nothing to aim at. This is also the module that makes the two after "
            "it work: choosing an opening means choosing the positions it "
            "produces, and you cannot choose those without being able to judge "
            "them.",
        lessons=(
            Lesson(
                id="five-elements",
                title="The five things, in order",
                idea="Material, king safety, pawn structure, piece activity, "
                     "space — checked in that order, because the earlier ones "
                     "outrank the later ones. Most bad evaluations are a space "
                     "advantage admired while a king sits in the open. Thirty "
                     "seconds per position is enough once the order is a habit.",
                work=("Take ten positions from your own games and score each "
                      "element as better, equal or worse before looking at the "
                      "engine.",
                      "Note which element you consistently over-weight."),
                check="Your verdict agrees with the engine's sign on eight of "
                      "ten, and you know which element you flatter yourself on.",
                minutes=45,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="pawn-weaknesses",
                examples=("structure:isolated", "structure:doubled", "structure:backward", "structure:hole",),
                title="The weaknesses that outlast everything",
                idea="Pieces move; pawns mostly do not, which is why pawn "
                     "structure decides what a position will still be about in "
                     "twenty moves. Learn four shapes: the **isolated** pawn "
                     "(weak square in front of it, active pieces around it), "
                     "**doubled** pawns (a file gained, a pawn wasted), the "
                     "**backward** pawn (stuck, on an open file, permanently "
                     "defending), and the **hole** — a square no pawn can ever "
                     "attack again. A hole in front of a castled king is worth "
                     "more than most material.",
                work=("Find one game of yours with an isolated queen's pawn and "
                      "one with a hole near a king.",
                      "In each, name the square that decided the game."),
                check="You can look at a pawn structure and name the square each "
                      "side should be fighting for.",
                minutes=45,
                links=({"label": "Review", "href": "#/review"},
                       {"label": "Masters", "href": "#/masters"}),
            ),
            Lesson(
                id="good-bad-pieces",
                examples=("structure:outpost", "structure:bad-bishop",),
                title="Good pieces, bad pieces, and outposts",
                idea="A piece is worth what it does, not what the table says. A "
                     "bishop behind its own pawns and a knight on the rim are "
                     "both material you are not using. The counterpart is the "
                     "**outpost**: a square in their half that no pawn can "
                     "attack, where a knight is worth more than a rook. Most "
                     "positional plans are one sentence — improve my worst "
                     "piece, or fix their best square.",
                work=("In five of your games, name your worst piece at move "
                      "twenty and the square it wanted.",
                      "Find one outpost you had and never used."),
                check="Before choosing a plan, you can say which of your pieces "
                      "is doing least.",
                minutes=40,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="attack-justified",
                title="When an attack is actually justified",
                idea="Attacks fail because they were not owed. Three conditions, "
                     "and you want at least two: more attackers than defenders "
                     "near their king, a centre that is closed or fixed so they "
                     "cannot counter through the middle, and a space advantage "
                     "on that wing. Absent those, an attack is a set of moves "
                     "that weakens your own position on a timer.",
                work=("Study three attacking games by Tal or Kasparov and check "
                      "the three conditions at the moment the attack begins.",
                      "Then find one of your own attacks that failed and see "
                      "which condition was missing."),
                check="You can say why one of your own failed attacks was not "
                      "justified, in one sentence.",
                minutes=50,
                links=({"label": "Masters", "href": "#/masters"},
                       {"label": "Review", "href": "#/review"}),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 6 ----
    Module(
        id="openings",
        title="6 · Openings, as a repertoire",
        goal="Three systems you know deeply, not thirty you have read about.",
        why="The module you came for, placed sixth on purpose. An opening "
            "advantage you cannot convert is worth nothing, and a position you "
            "reach without knowing its plans is worse than an unfamiliar one you "
            "understand. With the five modules behind it, this one pays.",
        lessons=(
            Lesson(
                id="what-for",
                examples=("tabiya:ruy-lopez", "tabiya:italian",),
                title="What an opening is actually for",
                idea="Three things, in order: get the pieces off the back rank, "
                     "contest the centre, make the king safe. Every named "
                     "opening is a different opinion about how to trade those "
                     "against each other. Once you can say which trade a line is "
                     "making, you can play it without memorising it.",
                work=("Openings: walk 1.e4 e5 and 1.d4 d5 to move six.",
                      "At each move, say which of the three it serves."),
                check="You can explain why the Sicilian gives up symmetry and "
                      "what it buys.",
                minutes=30,
                links=({"label": "Openings", "href": "#/openings"},),
            ),
            Lesson(
                id="choose",
                title="Choose exactly three",
                idea="One system as White, one defence against 1.e4, one against "
                     "1.d4. Three. Depth beats breadth so heavily at this level "
                     "that a narrow repertoire played well is a rating category "
                     "on its own. Choose by the structures you enjoy, not by "
                     "which line the engine prefers.",
                work=("Openings: see which lines you already reach most often.",
                      "Pick three and write them down.",
                      "Fetch a grandmaster who plays them."),
                check="Three named systems, and a player in the library for each.",
                minutes=30,
                links=({"label": "Openings", "href": "#/openings"},
                       {"label": "Masters", "href": "#/masters"}),
            ),
            Lesson(
                id="plans-not-moves",
                title="Learn the plan, then the moves",
                idea="For each of your three: what is the pawn structure, which "
                     "side of the board are you playing on, which pieces are good "
                     "and which trade badly. Memorised moves evaporate at the "
                     "first deviation; a plan survives it.",
                work=("Set the explorer to your chosen grandmaster.",
                      "Walk your line to move twelve and note where their pieces "
                      "go.",
                      "Quiz me until you can play it without prompting."),
                check="You can play your first twelve moves and say what you are "
                      "trying to do, without recalling a single variation.",
                minutes=45,
                links=({"label": "Openings", "href": "#/openings"},),
            ),
            Lesson(
                id="edge-of-book",
                examples=("tabiya:sicilian",),
                title="Find where your book actually ends",
                idea="Not where you stop recognising moves — where your games "
                     "stop repeating each other. That position, not move one, is "
                     "where your next hour of opening study belongs.",
                work=("Openings: read 'Your book ends here'.",
                      "Study the two most common continuations from that "
                      "position and nothing before it."),
                check="You know the exact position where your preparation runs "
                      "out.",
                minutes=30,
                links=({"label": "Openings", "href": "#/openings"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 6 ----
    Module(
        id="defences",
        title="7 · The defences, and what each is buying",
        goal="Understand every major defence well enough to choose one.",
        why="The useful frame is not a list of lines but a small number of "
            "bargains: every defence gives something up to get something, and "
            "knowing the trade tells you both how to play it and how to meet it.",
        lessons=(
            Lesson(
                id="vs-e4",
                examples=("tabiya:sicilian", "tabiya:french", "tabiya:caro-kann", "tabiya:pirc-modern",),
                title="Against 1.e4",
                idea="**1...e5** contests the centre symmetrically and accepts "
                     "the sharpest theory — the Ruy Lopez and Italian, where "
                     "White's small edge is durable. **The Sicilian** (1...c5) "
                     "refuses symmetry, trading a wing pawn for a centre pawn "
                     "and an open c-file; it produces the most unbalanced "
                     "positions in chess. **The French** (1...e6) concedes space "
                     "to build an unbreakable chain and attacks its base, paying "
                     "with a bishop that spends the game behind its own pawns. "
                     "**The Caro-Kann** (1...c6) buys the same solidity without "
                     "burying the bishop, at the cost of a tempo. **The Pirc and "
                     "Modern** hand over the centre entirely and shoot at it "
                     "from a distance — the highest-variance choice and the "
                     "least forgiving.",
                work=("Fetch a grandmaster for each of two you are curious "
                      "about.",
                      "Explore the first eight moves of each in their games.",
                      "Pick one."),
                check="You can say what the French is buying with its bad bishop.",
                minutes=45,
                links=({"label": "Masters", "href": "#/masters"},
                       {"label": "Openings", "href": "#/openings"}),
            ),
            Lesson(
                id="vs-d4",
                examples=("tabiya:qgd", "tabiya:nimzo-indian", "tabiya:kings-indian", "tabiya:grunfeld",),
                title="Against 1.d4",
                idea="**The Queen's Gambit Declined** is the straight answer: "
                     "hold the centre, accept a slightly passive bishop, rely on "
                     "structure. **The Slav** keeps the light-squared bishop free "
                     "at some cost in flexibility. **The Nimzo-Indian** pins the "
                     "knight and plays against doubled pawns and light squares — "
                     "the most instructive defence in chess and the best fit for "
                     "someone who prefers ideas to memory. **The King's Indian** "
                     "hands over the whole centre and attacks the king with "
                     "everything; it wins and loses brilliantly, and teaches "
                     "attacking play faster than anything else. **The Grünfeld** "
                     "invites the big centre precisely in order to shoot at it, "
                     "which demands precision. **The Benoni and Benko** trade "
                     "material or structure for activity and queenside pressure.",
                work=("Compare a Nimzo-Indian and a King's Indian game by the "
                      "same player.",
                      "Note where the pieces go in each, and how different the "
                      "plans are."),
                check="You can name which side of the board you would be playing "
                      "on in each.",
                minutes=45,
                links=({"label": "Masters", "href": "#/masters"},),
            ),
            Lesson(
                id="structures",
                examples=("tabiya:slav", "tabiya:benoni",),
                title="Defences are pawn structures wearing names",
                idea="Most defences collapse into a handful of structures: the "
                     "isolated queen's pawn, hanging pawns, the Carlsbad, the "
                     "Maróczy bind, the King's Indian chain. Learn the structure "
                     "and you have learned every opening that reaches it — far "
                     "more efficient than learning the openings one at a time.",
                work=("Pick one structure your repertoire reaches.",
                      "Find six master games with it and note the plan for both "
                      "sides."),
                check="You can state the plan for both colours in that "
                      "structure, without a board.",
                minutes=60,
                links=({"label": "Masters", "href": "#/masters"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 7 ----
    Module(
        id="endgames",
        title="8 · Endgames — the cheapest points in chess",
        goal="Convert what you win and hold what you should.",
        why="The part of chess with exact answers, the part that decides the "
            "most games between strong players, and the part everyone postpones. "
            "An hour here is worth five on openings, and unlike openings it "
            "never goes out of date.",
        lessons=(
            Lesson(
                id="theory",
                examples=("endgame:lucena", "endgame:philidor",),
                title="The eleven you must know",
                idea="Not read — held. Lucena and Philidor alone are worth a "
                     "chunk of rating, because rook endings are the most common "
                     "ending in chess and most players guess in them.",
                work=("Play out every position in the endgame library.",
                      "Repeat any you fail until you convert it twice."),
                check="You hold Philidor against the engine at full strength.",
                minutes=60,
                links=({"label": "Endgames", "href": "#/endgames"},),
            ),
            Lesson(
                id="which-endings",
                examples=("endgame:wrong-bishop", "endgame:rook-pawn-draw",),
                title="Know which endings to steer into",
                idea="The practical use of endgame knowledge is choosing which "
                     "ending to enter, forty moves earlier. Knowing that a rook "
                     "pawn with the wrong bishop is drawn changes which piece "
                     "you trade in the middlegame — and that is where the points "
                     "actually come from.",
                work=("For each library position, say which middlegame decision "
                      "leads into it.",),
                check="You hesitate before trading into a bishop ending, and "
                      "check the corner colour.",
                minutes=30,
                links=({"label": "Endgames", "href": "#/endgames"},),
            ),
            Lesson(
                id="king-activity",
                examples=("endgame:king-on-sixth", "endgame:opposition",),
                title="The king is a piece",
                idea="The rule that decides more endgames than every "
                     "theoretical position combined: once the queens are off, "
                     "the king is a strong piece and belongs in the middle. "
                     "Players who spent the whole middlegame keeping it safe "
                     "keep it safe for twenty moves too long, and lose endings "
                     "a tempo at a time. Centralise before you push anything.",
                work=("Play out three endings and make a king move your first "
                      "move each time.",
                      "In three of your own drawn or lost endings, count how "
                      "many moves passed before your king crossed the fourth "
                      "rank."),
                check="Your first thought in any ending is where the king should "
                      "stand, not which pawn to push.",
                minutes=40,
                links=({"label": "Endgames", "href": "#/endgames"},
                       {"label": "Review", "href": "#/review"}),
            ),
            Lesson(
                id="extra-pawn",
                title="Convert an extra pawn",
                idea="The most common winning endgame and the most commonly "
                     "botched. The technique is dull on purpose: activate the "
                     "king first, create a passed pawn, trade pieces but not "
                     "pawns, and never hurry. Almost every squandered extra pawn "
                     "is impatience rather than ignorance.",
                work=("Play out three won pawn endings against the engine at "
                      "full strength.",
                      "Any you draw, replay until you win them."),
                check="You win a king-and-two-pawns ending without needing to "
                      "calculate every move.",
                minutes=45,
                links=({"label": "Endgames", "href": "#/endgames"},
                       {"label": "Play", "href": "#/play"}),
            ),
            Lesson(
                id="simplify",
                title="Trade the right things",
                idea="A single rule carries most endgames: when ahead in "
                     "material, trade pieces; when behind, trade pawns. Ahead in "
                     "space, keep pieces on; cramped, trade them off. Knowing "
                     "which of these applies is worth more than any individual "
                     "theoretical position.",
                work=("Review three of your endgames and mark every trade.",
                      "For each, say whether it helped you or them."),
                check="You can justify every trade in your last three endgames.",
                minutes=40,
                links=({"label": "Review", "href": "#/review"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 8 ----
    Module(
        id="playing",
        title="9 · Playing",
        goal="Turn what you know into results on a clock.",
        why="Study without long games is theory. Everything in modules 1 to 5 is "
            "a habit, and habits only install under the conditions they are "
            "meant for: a real clock, a real opponent, and something at stake. "
            "This is also where most improvement is quietly lost — not knowing "
            "less, but managing worse.",
        lessons=(
            Lesson(
                id="long-games",
                title="Play long games, and few of them",
                idea="Blitz reinforces whatever you already do, including the "
                     "habits you are trying to replace. Only a long game leaves "
                     "room to name three candidates and ask what they want. One "
                     "serious game a week, properly reviewed, beats twenty "
                     "blitz games by a distance.",
                work=("One game a week at 45 minutes or longer.",
                      "Review it the same day, before you forget what you were "
                      "thinking."),
                check="Four long games reviewed in a month.",
                minutes=60,
                links=({"label": "Play", "href": "#/play"},
                       {"label": "Review", "href": "#/review"}),
            ),
            Lesson(
                id="clock-budget",
                title="Spend the clock where it matters",
                idea="Divide your time by the moves you expect to play, then "
                     "deliberately overspend at two or three moments and "
                     "underspend everywhere else. The moments worth buying are "
                     "the ones where the structure is about to change — a "
                     "capture that fixes the pawns, or the first move of a plan.",
                work=("In your next long game, note the three moves you spent "
                      "longest on.",
                      "Afterwards, check whether they were the critical ones."),
                check="Your longest thinks land on the moves the review marks as "
                      "critical.",
                minutes=45,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="decide",
                title="Decide, then stop",
                idea="Past a certain point, more thinking makes the move worse: "
                     "you talk yourself out of a good idea and into a "
                     "complicated one. Give yourself a limit — when a move has "
                     "survived a blunder-check and you cannot find better in two "
                     "more minutes, play it.",
                work=("Set a per-move ceiling and keep it for a whole game.",
                      "Count how often you exceeded it, and what happened."),
                check="No move in a game costs you more than a tenth of your "
                      "clock.",
                minutes=45,
                links=({"label": "Play", "href": "#/play"},),
            ),
            Lesson(
                id="worse-positions",
                title="Play the position you have, not the one you deserve",
                idea="Most lost points come after the mistake, not from it. A "
                     "worse position is a different job — set problems, keep "
                     "pieces on, avoid the clean trade that simplifies into a "
                     "lost ending. The player who defends well loses fewer "
                     "half-points than the one who attacks well gains.",
                work=("Play three games from a slightly worse position against "
                      "the engine.",
                      "Aim for draws, not miracles."),
                check="You hold at least one of the three.",
                minutes=45,
                links=({"label": "Play", "href": "#/play"},),
            ),
        ),
    ),

    # ---------------------------------------------------------------- 9 ----
    Module(
        id="review",
        title="10 · Learn from your own games properly",
        goal="Turn every game into one specific thing you will do differently.",
        why="Most players review by reading the engine's numbers, which teaches "
            "almost nothing. The skill is finding the moment the game turned and "
            "naming the decision — usually several moves before the blunder that "
            "gets the annotation.",
        lessons=(
            Lesson(
                id="own-first",
                title="Guess before you look",
                idea="Review your own game and write your evaluation at each "
                     "critical moment before revealing the engine's. The gap "
                     "between your judgement and its judgement is the lesson; "
                     "the engine's move on its own is trivia.",
                work=("Review one game with the score hidden until you have "
                      "written yours.",
                      "Star the moment it turned, and write why in the note."),
                check="Your starred moments come before the blunders, not on "
                      "them.",
                minutes=45,
                links=({"label": "Review", "href": "#/review"},),
            ),
            Lesson(
                id="masters-guess",
                title="Guess your way through a master game weekly",
                idea="Study, not read. Choose a player who plays your openings "
                     "and measure yourself on win percentage given away rather "
                     "than on matching them — you will not match them, and it "
                     "does not matter.",
                work=("One master game a week, in Study mode.",
                      "Note every move where you were more than 5% worse."),
                check="Your given-away-per-move figure falls over a month.",
                minutes=45,
                links=({"label": "Masters", "href": "#/masters"},),
            ),
            Lesson(
                id="diary",
                title="Keep a mistake diary and re-read it",
                idea="A note written at the moment of understanding is worth ten "
                     "read later, but only if it is read later. Star the turning "
                     "point of every reviewed game with one sentence about the "
                     "decision — not the move — and re-read the whole list once "
                     "a month. The repeats are your real curriculum.",
                work=("Star and annotate the turning point of every game you "
                      "review.",
                      "On the first of the month, read every note in one sitting."),
                check="You can name the sentence that appears most often in your "
                      "own notes.",
                minutes=30,
                links=({"label": "Starred moments", "href": "#/home"},
                       {"label": "Review", "href": "#/review"}),
            ),
        ),
    ),
)

BY_ID = {m.id: m for m in MODULES}
LESSONS = {lesson.id: (m, lesson) for m in MODULES for lesson in m.lessons}



def _check_shapes() -> None:
    """Every sequence field is a tuple of strings, never a bare string.

    `work=("one item")` is not a tuple -- it is a string in brackets, and the
    two adjacent literals a wrapped line produces make it look like two items.
    Nothing downstream notices: `list()` of a string is its characters, and the
    lesson renders one bullet per letter. Caught here, at import, because the
    data is a literal and there is no reason to find out about it in a browser.
    """
    for module in MODULES:
        for lesson in module.lessons:
            for field in ("work", "links", "examples", "exercises"):
                value = getattr(lesson, field)
                if not isinstance(value, tuple):
                    raise TypeError(
                        f"{module.id}/{lesson.id}: {field} is "
                        f"{type(value).__name__}, not a tuple "
                        f"(a missing trailing comma?)"
                    )


_check_shapes()

def to_dict(module: Module, done: set[str]) -> dict:
    return {
        "id": module.id,
        "title": module.title,
        "goal": module.goal,
        "why": module.why,
        "minutes": sum(l.minutes for l in module.lessons),
        "done": sum(1 for l in module.lessons if l.id in done),
        "lessons": [
            {
                "id": l.id, "title": l.title, "idea": l.idea,
                "work": list(l.work), "check": l.check, "minutes": l.minutes,
                "links": [dict(x) for x in l.links],
                "examples": list(l.examples),
                "exercises": list(l.exercises),
                "done": l.id in done,
            }
            for l in module.lessons
        ],
    }
