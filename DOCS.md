# Orbit — how to use it

A training-first chess app. Not a place to play games — a place to find out
which mistakes you keep making, and drill them until you stop.

---

## Quick start

```powershell
python -m pip install -r requirements.txt
```

```powershell
winget install --id Stockfish.Stockfish
```

```powershell
python run.py
```

Then open <http://127.0.0.1:8000>.

The dot at the bottom of the sidebar turns green when Orbit finds the engine.
If it stays red, see [Troubleshooting](#troubleshooting).

### What each step is for

| Step | Why |
| --- | --- |
| `pip install` | python-chess, DuckDB, FastAPI, uvicorn |
| Stockfish | Analysis, opponents, mining games without evaluations, engine-graded drills |
| `run.py` | Starts the server |

To look around before linking an account, `python scripts/seed.py` adds worked
examples and sample games. Run it while Orbit is stopped.

You do **not** need to train a network. Stockfish ships with its NNUE weights
and is stronger than anything you would produce; the app needs an oracle and one
already exists.

---

## The first thing to do

Link the accounts you play on. Home asks for them the first time you open Orbit:
type a Lichess or Chess.com username, or both, and press **Link and read my
games**. The games are public, so there is no password to give.

It reads your latest 200 rated blitz and slower games, newest first, and you can
stop whenever you like. After that, **Coach** has a plan for today.

No account? **Try it without an account** trains on a starter set of positions.

### The one thing that catches everyone out

A game can only be mined if it has **evaluations**, from one of two places:

- **Embedded in the PGN.** Lichess includes them only for games you have run
  computer analysis on. Chess.com exports never have them.
- **From your local Stockfish**, worked out at import time.

With neither, games are stored for the opening explorer but no mistakes come out
of them, and the page says so rather than pretending it worked.

With Stockfish installed this is a non-issue: anything can be read.

---

## Search — the fastest way to anything

Press <kbd>/</kbd> or <kbd>Ctrl</kbd>+<kbd>K</kbd> anywhere. One box searches:

- **every view**, so you never need the nav rail;
- **your patterns**, jumping straight into drills filtered to one of them;
- **your games**, opening them in Review;
- **glossary terms**;
- **every named opening and defence in the book** — around 3,500 of them.

Pick an opening and Orbit replays its line into Analysis, so you arrive with the
moves already in the list and the engine running, not at a bare diagram.

The search is deliberately forgiving, because nobody types opening names the way
the book spells them. `kings indian` finds the King's Indian. `french defence`
finds the French Defense. `indian kings` works too. `b20` lands on B20 exactly.
Families rank above their own sub-variations, so *Sicilian Defense* comes before
*Sicilian Defense: Kopec System*.

<kbd>↑</kbd> <kbd>↓</kbd> move, <kbd>Enter</kbd> opens, <kbd>Esc</kbd> closes.

---

## The views

### Course

Eleven modules, 42 lessons, roughly twenty-six hours. Each lesson gives you the
idea, the work, and a check for whether you actually have it — then links
straight into the part of the app that does it.

The order is deliberate and will not be the one you expect. Openings are module
6, after calculation discipline, tactical volume, advanced tactics, prophylaxis
and positional judgement, because below master level they change results least —
and because choosing an opening means choosing the positions it produces, which
you cannot do without module 5. Module 3 covers the second layer of tactics
(deflection, interference, in-between moves, the quiet finish); module 7 covers
the defences as a set of bargains; module 9 is about playing rather than
studying, which is where most improvement is quietly lost.

Fourteen lessons carry **diagrams and exercises** — 34 boards and 24 positions
to solve. An exercise gives you a board that accepts a move and tells you
whether it was the one; *Show me* draws the answer. The openings and defences
modules show the **tabiya** of each line — the position the most library games
actually pass through, with the count beside it.

Nothing on any of those boards was drawn from memory: the tactical ones are
puzzle positions a human tagger and Orbit's detector both named the same way,
the endgames were confirmed by playing them out, the pawn-structure ones were
mined from master games by `scripts/build_structures.py`, and the tabiya were
counted by `scripts/build_tabiya.py`.

Tick a lesson when you have done the work, not when you have read it. Progress
is kept per machine, not per analysed player.

### Coach — start here

What to do today, what is costing you the most, and whether any of it is
working. All of it comes from your own recent games. The diagnosis needs twenty
rated games, blitz or slower, and reads the latest 300.

**Today's session** fills 30, 60 or 90 minutes and ticks itself off as you go.
Playing days and study days take turns:

| | An hour on a playing day | An hour on a study day |
| --- | --- | --- |
| 1 | A set of critical moments | A set of critical moments |
| 2 | One slow game, 10+5 or longer, on your usual site | Guess through a master game |
| 3 | Review it before the engine does | Play an ending out |
| 4 | | Ten cards from your own mistakes |

Which kind of day it is depends on what you did last, not on the calendar, so
every other day works as well as every day. A week without a slow game always
makes the next day a playing day.

**What to fix** is at most three things, most expensive first. The cost is in
points per 100 games, and every mistake is counted once, so something small in
every game can be compared with a disaster once a month. Your opponents' numbers
sit beside yours: they play at your level, so they show what is normal.

An opening is only blamed when it scores below what the two ratings predicted,
over at least 30 games, by more than luck explains. Being the one you always
play is not evidence against it. **How each opening scores**, near the bottom,
lists them all.

**Is it working?** shows the same measurements before you started here and since,
next to your opponents'. The middle column appears after five games and means
something after about twenty.

**The path** is four stages, each with a target you can see:

1. **See it in training.** Find 70% of critical positions, with false alarms on
   no more than 35% of the quiet ones.
2. **See it in your games.** Take a third of the chances you now miss, and make a
   third fewer big blunders than when you started.
3. **Bring won games home.** Win 90% of winning positions, and play all eleven
   endings to the result they should give.
4. **Understand your positions.** No opening scoring below your level, and less
   than 5 win% given away per move in Study.

### Critical moments

A puzzle tells you there is something to find. A game does not, and that is where
most chances are missed. Here your opponent has just moved, and the first
question is whether it matters.

1. **Something's here** or **Nothing special** — <kbd>1</kbd> or <kbd>2</kbd>.
2. Play your move on the board.
3. See what their move changed, your winning chances after each good move, and
   what you played in the game.

A set is twelve positions from your own games: chances an opponent gave you,
moments where a natural move loses, and four to six where nothing was happening.
Noticing everything is as useless as noticing nothing, so **found** and **false
alarms** are always shown together.

"Something" has a definition: the best move is at least 12 win% better than the
fourth best. In a quiet position the top four are within 4. Anything between the
two is left out, because it has no clear answer.

A position you miss comes back after two days. One you find comes back after
nine, then thirty, then not at all. Only your first answer to a position counts
toward the percentages; getting it right the second time means you remembered it.

### Drills

The position you got wrong, in a game you actually played. Find something better
than what you played.

- Answers are graded **two ways**: how far from the engine's best move, and how
  much of your own damage you undid. Either can pass — in a sharp position one
  move can be worth 25% more than every other legal move, and marking you wrong
  for finding a move that would have saved the game teaches nothing.
- **Shortlist mode** (Settings, off by default) changes the exercise. The board
  stops answering: clicking a move adds it to a shortlist and puts the position
  back, so you can weigh three ideas from one picture. Committing prices them
  all, takes your answer to be the best move you actually considered, and tells
  you whether the right move was on the list at all — which separates *never saw
  it* from *saw it and talked yourself out of it*. "Show answer" is hidden here
  on purpose.
- **Hints** come in two steps. The first names the threat; the second names the
  piece to move but never the square. A hinted card comes back at half the
  interval.
- The **reveal** is a board switcher: the setup move, your turn, what you
  played, and the refutation landing. Watching the knight arrive beats reading
  "royal fork".
- **At most fifteen new cards a day.** A few hundred games leave hundreds of
  mistakes waiting, and a queue that long is one nobody starts. Cards that are
  due come first; **For later** counts what is still behind them.
- Cards are scheduled by SM-2. When nothing is due you are told so — that is
  the schedule working. **Drill ahead anyway** is there if you want more.
- Each card says **which move of the game** it is, **how many times you have
  seen it**, and links to the game it came from. None of that gives the move
  away — it is what you would read off a scoresheet — and it turns an anonymous
  diagram back into a position from one of your own games.
- **This session** shows one dot per card answered: green solved, amber solved
  with a hint, red missed, and a ring on the one you are looking at.

### Patterns

Recurring shapes ranked by **total** damage, not frequency. One catastrophic
pattern matters more than ten small ones.

- The severity chips show the mix — six blunders reads differently from six
  inaccuracies.
- **Drill** on any row filters drills to that pattern alone.
- **Root causes** pools setups across whatever tactic eventually punished them.
- **Export CSV / PGN** takes the whole corpus somewhere else.

### Review

**Star** a game from its header, or the move you are looking at from the panel
beside the board, and add a note saying why. Starred moves show a ★ in the move
list, starred games show one in the game list and can be filtered to with the
chip above it, and everything starred is listed on Home. A starred move links
back to that move, not to the end of the game.

Every game you have imported, worst first by number of real mistakes. The
**Opening** column is usually the only thing that tells two of your games apart,
and the filter above the table matches player, opening name, ECO code, date and
result at once.

**Your judgement first.** The first time you open an analysed game, the engine's
opinion is hidden: no scores, no marks, no graph. Step through it, stop where you
think it turned and say who stood better there, then press **Show the engine's
verdict**. You see how many of those judgements it agrees with and how many of
the turning points you had stopped at. A link to one particular move skips this,
because you are looking something up.

After that you walk the whole game with the evaluation graph beside it.

- Mistakes are marked in the move list (`?!` `?` `??`) and as dots on the graph.
- Quiet **setup moves** are circled — those are the ones worth studying, and
  they never look wrong on their own.
- Arrow keys step through. Click anywhere on the graph to jump there.
- **Open in Analysis** hands the game to the analysis board.
- **Best moves** shows what the engine would play in the position on screen. A
  game imported without evaluations is scored as you watch, and its graph
  appears once every move has a number.

### Analysis

A board with the engine running.

- Eval bar, score, and the engine's best moves — one to five lines, with move
  numbers and arrows for the top three. Hover a line to see its move; click it
  to play it. **Deeper** searches the position for four seconds.
- **Load a game (PGN)** takes a pasted game.
- **Analyse whole game** runs the miner over whatever is on the board and gives
  you the same graph and annotations as Review — for a game you never imported.
- Right-drag to draw arrows.
- Navigating the move list never destroys the game. Playing a move from an
  earlier point is what branches.

### Play

Eight strength rungs, each described in words. The low ones cap the engine's
node count so it genuinely misses things rather than playing random moves.

Player cards show whose turn it is, what has been captured, and when the engine
is thinking. **Analyse it** sends a finished game straight to Analysis.

The engine toolbar is here too, with both switches off — during a game the score
is the answer. Turn on **Evaluation** for a running score and the bar, or **Best
moves** to play with the engine's suggestions drawn on the board.

### Openings

A board you can play on, beside your own repertoire. The repertoire is built from
your imported games and keyed on the position, so transpositions merge instead of
splitting the count.

- **Play any move** on the board, in the book or not, and the line extends.
  <kbd>←</kbd> <kbd>→</kbd> <kbd>Home</kbd> <kbd>End</kbd> walk it, and **Open in
  Analysis** takes it to the full analysis board.
- The **Line** panel is the move list, with the engine's score beside every move
  and `?!` `?` `??` where a move gave something away.
- The position you are on is **named** (`C60 Ruy Lopez`).
- **Continuations** — what you actually play from here, how you scored with it,
  and the engine's score after it. The best of them is outlined; hover any other
  to see how much win % it gives away against the engine's own choice.
- When the engine's first choice is on neither list it is shown on its own,
  above them. The move nobody in your games tried is exactly the one worth
  seeing.
- **Your book ends here** — where the same position stops recurring across your
  games. That is where your preparation genuinely runs out.
- **Decision points** — positions your games actually split at. A line you
  always answer the same way is memorised; these are the ones still costing you
  thought.
- **Source** — the chips above the board choose whose games you are reading:
  your own, or any grandmaster collection you have fetched in **Masters**. The
  board, the continuations and the scores all follow. This is how you ask what
  Alekhine actually played here rather than what theory says.
- **Where your mistakes happen** — mistakes and blunders grouped by opening.
  Your own games only.
- **Book** — named theory one move from here, whether or not you have ever
  played it. This is what keeps the explorer walkable past the edge of your own
  games, which is exactly where you most want to know the line. Hover a row to
  see the move on the board; click it to walk there. Each row carries the
  engine's score after that move, from the same search as the continuations.

  The **Lines** column counts how many of the book's ~3,500 named lines run
  through that move. It is why 1.e4 (2023) sits above 1.d4 (1287) above 1.c4
  (202), rather than the Grob sitting on top. Treat it as a measure of how much
  theory lies down each path, not of how often the move is played — there are no
  game counts behind it.
- **Quiz me** hides all of that and hands you the board. Play a book move from
  the position you are on; a hit names the line and walks you into it, a miss
  puts the piece back. Only a first-try hit scores — finding it after three
  guesses is not the same as knowing it, and counting it the same would say so.
  **Show me** plays the weightiest line and counts as a miss. The engine is
  switched off for the duration; its arrow would answer the question.

  This works from any position, so it is also how you drill one line in
  particular: walk to the position you care about, then start the quiz there.

### Masters

A library of grandmaster games: **1,215 collections, 245 players and 970 historic
tournaments**, from the PGN Mentor archive.

**Collections** at the top are curated rosters — fetch a whole group at once:

| Roster | Players | Download |
| --- | ---: | ---: |
| World champions — Steinitz to Ding | 17 | 22.5 MB |
| The modern elite | 52 | 99.9 MB |
| The old masters — Philidor to Korchnoi | 36 | 23.0 MB |
| Women's champions | 14 | 18.4 MB |
| Attacking players | 14 | 22.7 MB |

A roster fetch shows which collection it is on, can be stopped at any point
keeping whatever already landed, and skips past anything unavailable rather than
failing the whole batch. The old masters — 36 players, 35,792 games — takes about
six minutes. All 38,000 of those games occupy 24 MB.

- Or search for one player, press **Fetch**, and their games are downloaded,
  parsed and kept. Carlsen is 4,314 games in about half a minute.
- Browse or filter what you have by opponent, event, ECO or year. Click a game
  to open it on the board with the engine running.
- **Forget** removes a collection again.

Once a collection is here it works with no network, including as a source for
the opening explorer — which is the reason to have it.

**What the archive does not have.** It stops where it stops: Carlsen's games run
to August 2022, and the newest generation (Gukesh, Erigaisi, Keymer, Esipenko,
Artemiev, Vidit) is not in it. The rosters were checked against the real index,
so what they list is what you get.

### Endgames

Eleven positions whose result is already known, in five groups: basic mates,
pawn endings, rook endings, minor pieces, queen endings. Each one gives you the
idea in words, and names the mistake it exists to punish.

- **Play it out** starts a game from the position against the engine at full
  strength. You are judged on the result the position is supposed to give:
  convert the win, or hold the draw. Knowing the technique and executing it are
  different skills, which is why this is a game rather than a puzzle.
- The **win** / **draw** badge is the result with best play from both sides, not
  a difficulty rating.

Every position is checked against Stockfish by `python scripts/verify_endgames.py`,
which scores it *and* plays it to a finish — an endgame evaluation alone is not
trustworthy, because without tablebases the engine keeps a material bonus in
positions it cannot win. Three of the first eleven entries were wrong when
written and the verifier caught all three.

Results are saved, and the Coach path counts how many of the eleven you have
played right.

The engine toolbar sits beside the idea with both switches off, because the
result is the test. Turn on **Best moves** to see the technique before you try
it, or **Evaluation** to watch the score while you play it out.

### Compete

Ratings, standings and how to enter an event. Three tabs.

**How rating works.** A rating is a forecast, not a score: given two ratings,
Elo predicts the share of the points the favourite takes, and everything else
people believe about ratings sits on top of that one claim. Set your rating,
your opponent's and a K factor, and the page gives you the prediction first and
the points second. Below it, a **performance rating** calculator — the rating
that would have predicted your tournament result exactly — solved on the real
curve rather than looked up in FIDE's table, which applies a single number to
the average opponent and drifts as soon as the field is spread out.

**Elo, checked against the library.** Every library game with both ratings and a
date from 1971, bucketed by the gap between the two players, against what the
formula said would happen. It is close everywhere and close in one direction:
favourites underperform, by 0.2 points at a 25-point gap and 4.6 at 300–500.
Part of that is real; part is that these are elite games and elite players draw
more, which pulls every band toward 50%. The page says both.

**Standings.** Peak rating, most recent rating, games and score for every player
with at least 25 games in the library — counted from the games themselves, not
fetched from a published list. This is the library's record of a player, not
today's world ranking. Sort by peak, most recent, score or games held.

**Tournaments.** How to enter your first event, what the room is actually like,
the formats and what each one measures, time controls, titles and norms, how to
prepare, and what to do with the scoresheets afterwards. This is the one page in
Orbit with no dataset behind it and it opens by saying so: nothing here is a
number that goes stale, and anything that varies by federation says so.

Run `python scripts/build_ratings.py` to build the standings and the audit from
whatever master collections you have loaded.

### Study

The teaching half of the master library. **Study** on any game in a collection
plays it one move at a time: the opponent moves by itself, and at each of the
studied player's moves you are asked what they played.

- Match it and you are told so.
- Play something else and both moves are priced by the engine, so you find out
  whether you were worse or merely different. *"Just as good"* is a common and
  correct answer — not what they played is not the same as wrong.
- Either way the game continues down its own line, so the position stays the one
  that actually arose.

The score kept is **win percentage given away per move**, not how often you
matched. Matching a world champion is not the target. **Show me** plays the move
without counting it, and after five choices **Stop here** ends early and keeps
the score.

### Glossary

39 terms, split honestly:

- **Detected** (14) — Orbit finds these in your games and shows your own count.
  One caveat worth knowing: *relative pin* is detected and listed alongside other
  motifs, but is never used as the headline explanation for a mistake. Measured
  against the Lichess puzzle themes it turned out to be a background feature of
  sharp positions rather than the reason anything was lost.
- **Reference** (25) — standard vocabulary that nothing here looks for. You will
  meet the words anyway.

Filter by *Happened to you* to see only what has actually bitten you.

**Click any detected term** and a board opens under it showing the motif:

- **Worked example** — a puzzle position where a human tagger and Orbit's own
  detector independently gave it the same name. Four per motif, chosen for having
  the fewest pieces on the board.
- **In your games** — the same thing where the miner found it in your corpus,
  with a link to that move in the game.

The board shows the position just after the move that creates it; **Before the
move** steps back and draws the move as an arrow.

*Overloaded defender* is the one term with no matching puzzle tag to check
against, so its examples rest on the detector alone and the panel says so.

Rebuild the examples with `python scripts/build_examples.py`.

### Profile

Who is training, and which accounts are theirs.

- **Link account** — a Lichess or Chess.com username. Link as many as you like;
  together they count as one player.
- **Read my games**, later **Bring in new games** — the first time, up to 200 of
  the latest rated blitz and slower games from each account; after that, whatever
  is new. Bullet is left out. **Stop here** keeps what has been read, and the
  next read picks up the rest.
- **Count these games** — untick it to keep an account linked but out of your
  numbers, cards and positions. An account its site has marked for breaking the
  rules starts unticked.
- **Leave out the latest games** — for when a friend borrowed the account, or
  you were playing for fun. Those games stay in Review and out of everything
  that trains you, and whatever you play next counts as usual.
- **Usual session** — 30, 60 or 90 minutes.
- **People using Orbit here** — everyone has their own accounts, results and
  plan. Switch here, or with **Training as** at the bottom of the sidebar.
- **Remove** deletes a person's training results. Their games stay.

### Paste PGN

For games that do not come from a linked account: a tournament game, another
site, or an export from a site this computer cannot reach.

- Paste one game or many, or a **Lichess link** (`lichess.org/xxxxxxxx`).
- Games one of your linked accounts played are recognised and counted exactly as
  if they had been read from the site. For anything else, type the name you used.
- Bigger files go through
  `python scripts/import_pgn.py my-games.pgn --username You`.

The panels on the right answer what decides whether games produce anything:

- **In your corpus** — games, mistakes found, patterns, players.
- **Engine** — green means games without evaluations are analysed here. Red means
  only games that already carry them can be mined, which rules out every
  Chess.com export.
- **Opening names** — the ECO list, 0.4 MB. Orbit fetches it the first time it
  reads your games; **Refresh names** does it again.

---

## The evaluation

A reviewed game also reports **accuracy** per player beside the blunder counts:
one number for how much of your winning chances survived the game. It uses
Lichess's curve without their volatility weighting, so read it as close to
theirs rather than identical.


Every main board — Analysis, Openings, Review, Play, Endgames and Study — carries
the same engine toolbar:

| Switch | What it does |
| --- | --- |
| **Evaluation** | The score of the position, the bar beside the board, and a score against every move in the list |
| **Best moves** | The engine's top choices, drawn as arrows. Hover a line to see its move; on Analysis and Openings, click it to play it |
| **Lines** | How many choices to show, one to five |
| **Perspective** | Which side the numbers are written from |

Analysis, Openings and Review open with everything on. Play, Endgames and Study
open with it off, because there the engine's answer is the thing being tested; it
is one click away. Each board remembers its own switches.

**Reading a score.** Scores are in pawns from **White's point of view**, the
convention on every chess site including Lichess: `+1.20` means White is better by
a little over a pawn, `-1.20` means Black is, `#3` is mate in three and a bare `#`
is mate on the board. Choose **Black** under Perspective and every number flips
sign, so `+` means Black is better. The chips beside the moves are shaded like the
side that is better — light for White, dark for Black — whichever perspective you
choose, so the colours never change meaning. The line above the score says what
the last move did to it: `Qh5 Δ −0.74`.

A move list reads like this, with the marks graded on how much winning chance
each move gave away — the same thresholds a whole-game review uses:

```
3. Qh5 ?!  -0.45    Nf6 ??  #1
4. Qxf7#   #
```

Scores arrive two ways. The position you are looking at is analysed properly.
Everything else is filled in by a **background sweep** that starts nearest the
move you are on, uses a short search, and gets out of the way the instant the
position on screen needs the engine — there is one Stockfish process, and making
you wait for the number in front of you in order to fill in move 4 would be the
wrong trade. Scores belong to positions rather than to places in the list, so
stepping back and forth is instant and a transposition is only scored once.

---

## Keyboard

| Where | Keys |
| --- | --- |
| Anywhere | <kbd>/</kbd> or <kbd>Ctrl</kbd>+<kbd>K</kbd> search · <kbd>Esc</kbd> close |
| The board | <kbd>Tab</kbd> to focus · arrows move the cursor · <kbd>Enter</kbd> pick up and put down · <kbd>Esc</kbd> cancel |
| Drills | <kbd>H</kbd> hint · <kbd>A</kbd> answer · <kbd>N</kbd> skip · <kbd>Enter</kbd> got it · <kbd>F</kbd> flip |
| Critical moments | <kbd>1</kbd> something's here · <kbd>2</kbd> nothing special · <kbd>Enter</kbd> next |
| Review, Analysis, Openings | <kbd>←</kbd> <kbd>→</kbd> step · <kbd>Home</kbd> <kbd>End</kbd> jump |

The board is a real focus target with a screen-reader live region, so a move can
be played and heard without a pointer. Arrow keys follow what you see — they
invert with the board when it is flipped.

---

## Settings

**Settings** in the sidebar, or from search.

- **Board** — six square-colour pairs. Each is chosen as a pair, so the light
  square stays light enough behind a dark piece and the dark square stays dark
  enough behind a light one.
- **Coordinates** — rank and file letters on the board.
- **Move sounds** — short synthesised tones. Nothing is downloaded; there are no
  audio files, so there is nothing to wait for and nothing to license.
- **Animate moves** — slide pieces rather than jumping them.
- **Evaluation while playing** — the same switch as Evaluation on the Play board.
- **Scores from Black's side** — the same as choosing Black under Perspective on
  any board.

**Light theme / Dark theme** is next to it. Both are designed, not inverted.

Everything here is stored in your browser, per device.

---

## Scripts

| Command | What it does |
| --- | --- |
| `python run.py` | Start the app. `--port`, `--reload` |
| `python scripts/seed.py` | Three worked patterns plus 14 sample opening games. `--reset` clears the old ones first; your own games, cards and results stay |
| `python scripts/seed.py --verify` | Check every seeded pattern against the engine, writing nothing |
| `python scripts/build_ratings.py` | Standings and the Elo audit, counted from the master library |
| `python scripts/build_tabiya.py` | Count the standard position of each major defence from the master library |
| `python scripts/build_structures.py` | Mine pawn-structure diagrams (isolated, doubled, backward, hole, outpost, bad bishop) from the master library |
| `python scripts/build_starter.py` | Rebuild the critical moments for people without an account, from the puzzle sample and the master library |
| `python scripts/build_examples.py` | Mine a worked example of each motif from the cached puzzle set |
| `python scripts/verify_endgames.py` | Check every theoretical endgame against the engine. Run it after editing the library |
| `python scripts/fetch_reference.py` | 3,810 opening names (0.4 MB), and names games already imported. Reading your games for the first time does this by itself |
| `python scripts/fetch_reference.py --list-months` | Sizes of the Lichess monthly archives |
| `python scripts/fetch_reference.py --puzzles` | ~5M themed puzzles (304 MB, asks first) |
| `python scripts/fetch_reference.py --games 2013-01` | One month of games (asks first) |
| `python scripts/import_pgn.py FILE --username You` | Bulk-mine a local PGN |
| `python scripts/demo.py` | End-to-end proof of the precursor chain |
| `python tests/test_motifs.py` | Detector tests against known positions |
| `python tests/test_pipeline.py` | Pooling and transposition tests |
| `python tests/test_ratings.py` | Rating arithmetic against FIDE's dp table and Glickman's own worked example |
| `python tests/test_training.py` | The coach, profiles, critical moments and the card queue, on made-up players |
| `python tests/test_reading.py` | That reading a stack of games finishes, and stops when told to. Needs Stockfish |

### Getting a large games database

Sizes span five orders of magnitude, so check before downloading:

| Dataset | Size |
| --- | --- |
| Openings, 3,810 named lines | 0.4 MB |
| Puzzles, ~5M rated and themed | 304 MB |
| Games, January 2013 | 18 MB |
| Games, January 2016 | 872 MB |
| Games, January 2024 | **32.4 GB** |

For a realistic sample, 2013-01 holds roughly 120,000 games in 18 MB. Expand it
and mine a slice:

```powershell
python scripts/import_pgn.py data/lichess_2013-01.pgn --limit 2000
```

---

## Data and privacy

- Everything is local. Games, profiles and results are one DuckDB file at
  `data/trainer.duckdb`. To use a different one, set `ORBIT_DB` before starting:

  ```powershell
  $env:ORBIT_DB = 'D:\chess\orbit.duckdb'
  ```

- The only outbound requests are read-only GETs to Lichess, Chess.com, and
  GitHub, for usernames and datasets you ask for. Nothing is uploaded.
- **Keep it off the open internet.** Several people can share it on one computer,
  but there are no logins: anybody who can open the page can read and delete
  everybody's training. Linking an account does not prove it is yours either,
  since anybody can read a public history.
- Games you import are stored as PGN so the explorer and review screens can be
  rebuilt without going back to the network. When Stockfish supplies the
  evaluations, they are written back into the stored PGN so you never pay for
  them twice.

---

## Troubleshooting

**The engine dot stays red.**
Orbit searches known install locations and ranks binaries by instruction set.
If yours is somewhere unusual, point at it directly:

```powershell
$env:STOCKFISH_PATH = 'C:\path\to\stockfish.exe'
```

Restart Orbit afterwards.

**`trainer.duckdb is open in another process`.**
DuckDB allows one writer. `fetch_reference.py` handles this by asking a running
Orbit to do the work for it. `seed.py` and `import_pgn.py` genuinely need
exclusive access — stop the server with Ctrl+C and run them again. The message
checks whether Orbit is actually the process holding the file.

**A site cannot be reached.**
Something on this computer or network is blocking it. An account that is already
linked still works: export its games on another device and use **Paste PGN**.
Linking a new account needs the site to be reachable once.

**An import found no mistakes.**
The games had no evaluations and there was no engine to supply them. Install
Stockfish, or run computer analysis on the games in Lichess first.

**The board looks stale after editing a file.**
Assets are served `no-store`, but a hash-only navigation does not reload
stylesheets. Do a full page reload.

**A `#/review?game=...` link says the game is not here.**
It was probably one of the worked examples, cleared by `seed.py --reset`. The
page offers a way back.

---

## How it works, briefly

```
src/trainer/        the mining pipeline, usable on its own
  evalscale.py      centipawns -> win%, severity bands
  motifs.py         nine tactical detectors + static exchange evaluation
  precursor.py      backward search for the move that created the shape
  mine.py           PGN -> critical nodes with motifs and precursors
  openings.py       transposition-merging position graph
  book.py           ECO names, keyed on position
  glossary.py       the vocabulary, and which of it is detected
  drills.py         card selection, two-axis grading, SM-2 scheduling
  facts.py          what one game says about one player: chances, blunders, clock
  changed.py        what the last move changed, in words, without an engine
  moments.py        critical moments: finding, choosing and marking them
  coach.py          costs, openings, the path and today's session
  pipeline.py       a stack of games through several engines at once
  store.py          DuckDB persistence and the roll-ups
  engine.py         UCI wrapper around Stockfish

app/                the web app
  server.py         FastAPI routes, review payload, exports
  games.py          in-memory sessions and the state the browser consumes
  training.py       profiles, linked accounts, coach and critical-moment routes
  importer.py       Lichess / Chess.com fetch, PGN paste, eval write-back
  jobs.py           background work with progress, ETA and cancellation
  static/           board component, router and views, design tokens
```

**The browser never knows the rules.** python-chess is the single source of
truth; the server sends a map of legal destinations with every position. The
board component cannot disagree with legality because it has no opinion
about it.

**Reading an account is three passes.** 20,000 nodes on every position, 80,000 on
the moves that pass flagged, and 250,000 over five lines on the few positions
that become training. Several engines share the work.

**Pasting under another name is two.** A 60k-node screen runs over every
position, then a 500k-node search re-checks only the plies whose verdict is in
genuine doubt — moves sitting within a few points of a severity boundary.
Typical cost is one to four seconds per game.

For the full history of what was built and why, see
[CHANGELOG.md](CHANGELOG.md).
