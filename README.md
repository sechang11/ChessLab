# Orbit

A training-first chess app. Not a place to play games — a place to find out
which mistakes you keep making, and drill them until you stop.

**[DOCS.md](DOCS.md)** — how to use it, view by view, with troubleshooting.
**[CHANGELOG.md](CHANGELOG.md)** — how it got built, what was decided and why,
the backlog and the suggested next steps.

Link the accounts you play on and Orbit reads your games, works out what is
costing you the most points, and plans the next hour: a set of positions from
your own games, a slow game or a master game, and a review. It works for anybody
with a Lichess or Chess.com username, and several people can share one install.

The distinguishing idea: when you lose to a fork, the fork is not the lesson.
The lesson is the quiet move four plies earlier that put your king and queen on
a shared knight orbit. Orbit finds that move, names the shape in ordinary chess
vocabulary, pools every occurrence across your whole game history, and turns it
into a spaced-repetition drill.

```
Queen and king on a shared knight orbit -> Royal fork
   6x across 6 games, costing 45 win% each, visible 4 plies early
```

## Run it

```powershell
python -m pip install -r requirements.txt
```

```powershell
python run.py
```

Then open <http://127.0.0.1:8000>.

Home asks which accounts you play on, and everything else follows from those
games. To look around first, `python scripts/seed.py` adds worked examples and
fourteen short games across real openings. `--reset` clears the old examples
before adding them again and leaves real games, cards and results alone;
`--no-samples` skips the opening games.

## Install Stockfish

Everything runs without an engine — you can play through positions, review
games, browse patterns and drill. But analysis, opponents, and *engine-graded*
drill answers all need one. Without it, a drill answer is only checked against
the move you originally played, which is a much weaker signal.

```powershell
winget install --id Stockfish.Stockfish
```

Or download from <https://stockfishchess.org/download/> and set the path:

```powershell
$env:STOCKFISH_PATH = 'C:\path\to\stockfish.exe'
```

Restart Orbit afterwards. The dot at the bottom of the sidebar turns green when
it finds one.

You do **not** need to train your own network. Stockfish ships with its NNUE
weights included, it is the strongest thing available, and the app needs an
oracle rather than a bespoke one.

## The views

| View | What it does |
| --- | --- |
| **Coach** | Today's session for the time you have, the most expensive mistakes in your recent games, whether they are getting rarer, and a four-stage path with targets. |
| **Critical moments** | Your opponent has just moved. Say whether anything is there, then play. Missed chances, natural moves that lose, and positions where nothing is happening, all from your own games and never labelled. |
| **Drills** | The position you got wrong, scheduled by SM-2. Two graduated hints, a running session tally, and a reveal that walks the board through the setup, your move, and the punishment landing. |
| **Patterns** | Every recurring shape, ranked by *total* damage rather than frequency. Click one to drill only that pattern. Also lists root causes pooled across whatever tactic punished them. |
| **Review** | Walk a whole game with the evaluation graph beside it. Mistakes are marked in the move list and on the graph; so are the quiet moves that set them up. Arrow keys step through. |
| **Analysis** | Board with an eval bar and the engine's top three lines. Load a game by PGN, then **Analyse whole game** runs the miner over it — the same evaluation graph and `?!` `?` `??` annotations as Review, for a game you never imported. Right-drag to draw arrows. Navigating the move list never destroys the game; playing a move from an earlier point is what branches. |
| **Play** | Eight strength rungs, each described in words. Player cards show whose turn it is, what has been captured, and when the engine is thinking. Resign, take back, flip, and hand the finished game straight to Analysis. |
| **Openings** | Your own repertoire, keyed on position so transpositions merge. Names the position you are looking at, shows your most-played line, where your preparation runs out, the positions your games genuinely split at, and which openings your mistakes actually happen in. |
| **Glossary** | The tactical and strategic vocabulary -- 39 terms -- marked by whether Orbit detects each one in your games, and counted against your own corpus. |
| **Profile** | Who is training and which accounts are theirs. Link by username, bring in new games, leave an account out of the numbers, or switch person. |

## Reference data

```powershell
python scripts/fetch_reference.py
```

Pulls the ECO opening list -- 3,810 named lines, 0.4 MB -- and names every game
already in your corpus. Names are keyed on the *position*, so a line reached by
transposition is still named: `1.Nf3 Nc6 2.e4 e5 3.Bb5` is the Ruy Lopez even
though nobody played 1.e4 first.

The same script fetches the two large open datasets, but only when asked,
because "a chess database" spans five orders of magnitude:

| Dataset | Size | Flag |
| --- | --- | --- |
| Openings, 3,810 named lines | 0.4 MB | default |
| Puzzles, ~5M rated and themed | 304 MB | `--puzzles` |
| Games, January 2013 | 18 MB | `--games 2013-01` |
| Games, January 2016 | 872 MB | `--games 2016-01` |
| Games, January 2024 | **32.4 GB** | `--games 2024-01` |

```powershell
python scripts/fetch_reference.py --list-months
```

A recent month of Lichess games is thirty-two gigabytes compressed, so nothing
large downloads without printing the size and asking first. For a realistic
sample, 2013-01 is 18 MB and holds roughly 120,000 games; mine it with
`scripts/import_pgn.py --limit`.

## Getting games in

**By username** — *Profile*. Lichess or Chess.com, rated blitz and slower,
public games only. There is no password to give.

**By link or paste** — *Profile* → *Paste PGN instead*. Paste the link to any
Lichess game (`lichess.org/xxxxxxxx`, or just the id) and Orbit fetches it,
evaluations included if it has been analysed. Or paste PGN directly: one game
or many.

**By file**, for anything too big to paste:

```powershell
python scripts/import_pgn.py my-games.pgn --username YourName
```

### Games need evaluations

This is the thing that catches people out. A game can only be mined if it has
evaluations attached, from one of two places:

- **Embedded in the PGN.** Lichess includes them for games you have run computer
  analysis on. Export with `lichess.org/@/<you>/download` and tick *Include
  analysis evals* and *Include clock times*. Chess.com exports never carry them.
- **From a local Stockfish**, worked out at import time.

With neither, games are stored for the opening explorer but no mistakes come
out of them, and the import tells you so rather than pretending it worked.

> DuckDB allows one writer at a time. `fetch_reference.py` handles this by
> asking a running Orbit to do the database work for it, so it works either
> way. `seed.py` and `import_pgn.py` do need the server stopped, and say so
> plainly -- they check whether Orbit is actually the process holding the file
> rather than guessing.

Imports run in the background: the page shows progress and an estimate, and you
can stop one part-way without losing the games already mined. When Stockfish
supplies the evaluations, they are written back into the stored PGN, so the
review graph and the opening explorer never pay for them twice.

## Taking your mistakes elsewhere

The Patterns view exports the whole mined corpus:

- **CSV** — one row per mistake with the position, what you played, what
  punished it, the pattern, and the setup move. Sixteen columns, for a
  spreadsheet or a script.
- **PGN** — one game per mistake, each with a `FEN` header and a comment naming
  the severity, the setup and the punishment. It is deliberately *not* dressed
  up as a puzzle file: what is stored is the move that lost and the move that
  refuted it, not a proven best line, and the export says so.

## Keyboard

| Where | Keys |
| --- | --- |
| The board | <kbd>Tab</kbd> to focus · <kbd>←</kbd><kbd>→</kbd><kbd>↑</kbd><kbd>↓</kbd> move the cursor · <kbd>Enter</kbd> pick up and put down · <kbd>Esc</kbd> cancel |
| Drills | <kbd>H</kbd> hint · <kbd>A</kbd> answer · <kbd>N</kbd> skip / show again · <kbd>Enter</kbd> got it · <kbd>F</kbd> flip |
| Review, Analysis | <kbd>←</kbd> <kbd>→</kbd> step · <kbd>Home</kbd> <kbd>End</kbd> jump |

The board is a real focus target with a live region, so a move can be played
and heard without a pointer. Arrow keys follow what you see: they invert with
the board when it is flipped. View-level shortcuts stand down while the board
has focus, so its arrows never fight the move list's.

## Design decisions that matter

**Say what is not detected.** The glossary separates the fourteen terms Orbit
finds automatically from the twenty-five that are there because you will meet
the word anyway. Listing them all without that line would imply coverage that
does not exist.

**Name positions, not move orders.** Opening names are stored against the EPD
of the position they reach, for the same reason the explorer hashes positions:
a transposition is the same opening and should say so.

**Threshold on win probability, never centipawns.** Losing 200cp at +0.1 is
catastrophic; at +9.0 it is irrelevant. `evalscale.py` converts using the curve
Lichess fits to its own results, and every downstream threshold is in win
percentage points. Positions already past ±600cp are dropped — a blunder in a
won game teaches nothing.

**Separate time failures from knowledge failures.** A move played with eight
seconds left is a reflex, not a gap in understanding. Clock times come out of
the PGN and those moves are flagged so drills exclude them. Almost nothing does
this, and it badly pollutes the signal.

**The browser never knows the rules.** python-chess is the single source of
truth; the server sends a map of legal destinations with every position. The
board component cannot drift out of sync with legality because it has no
opinion about it.

**Key positions, not move orders.** The opening graph hashes the position, so
transpositions pool instead of splitting across branches of a move-order trie.

**Blame the setup, not the symptom.** `precursor.py` walks backwards from each
blunder to the ply where the enabling geometry first appeared, then names it —
"king and queen on a shared knight orbit", "undefended bishop (loose piece)".

**Grade a drill two ways, not one.** In a sharp position a single move can be
worth 25% more than every other legal move. Marking a player wrong for finding
a move that would have saved the game — merely because the engine prefers
something else — teaches nothing. So a verdict reports both distance from best
*and* the share of your own damage you undid, and either one can pass.

**Label every mistake, including the boring ones.** Most real errors are not
forks. If a move with no recognised motif were dropped, the corpus would keep
only the photogenic mistakes and silently discard the positional ones — which
for most players are the majority. Anything unnamed still gets an honest label,
down to "no tactic, just worse".

**Long work belongs on a thread.** Mining a hundred games takes minutes once
the engine has to supply the evaluations. That cannot happen inside a request,
so imports run as background jobs with progress, an ETA, and a stop button, on
their own engine process so the analysis board stays responsive.

**Draw your move before asking the opponent for theirs.** The engine's reply is
a separate request, so your move appears immediately and the wait reads as the
opponent thinking rather than the app hanging.

**Show the punishment, don't just name it.** The drill reveal is a board
switcher — the setup move, your turn, what you played, and the refutation
landing. Reading "royal fork" teaches less than watching the knight arrive.

**One description of a game, used twice.** A stored game and a board you just
pasted go through the same payload builder and render with the same graph
component, so reviewing an imported game and analysing a pasted one are the
same screen rather than two that drift apart.

**Sessions die; boards should not.** A forgotten session returns 410 rather
than 404, and the board quietly rebuilds itself. Restarting the server is the
normal way to pick up a newly installed engine, and it should not leave open
tabs dead.

**A hint that shows the move is just the answer.** Drill hints come in two
steps: the first names the threat, the second names the piece to move but never
the square. A card solved with help comes back at half the interval, because
being shown something is not the same as recalling it.

**A session has to be able to end.** Cards scheduled for the future are not
offered, so the queue empties and you get told you are done -- that is the
whole point of spacing. Wanting more practice than the schedule allows is a
reasonable thing to want, so there is an explicit "drill ahead anyway"; it just
is not the default, and it is not silent.

**"Best scoring line" was a tempting thing to show and means nothing.** With
each side picking its own highest-scoring move, the final score belongs to
neither of them. What the Openings view shows instead is where the same
position stops recurring across your games -- the point your preparation
genuinely ends.

## Cost structure

Lichess embeds evaluations in a subset of its PGN exports, so for those games
the filtering pass costs no engine time at all.

For games without them, mining is two passes. A screening search of 60k nodes
runs over every position — about 1.1 seconds for a forty-move game — and then a
500k-node search re-checks only the plies whose verdict is in genuine doubt,
meaning a swing within a few points of a severity boundary.

That second pass is deliberately narrow, and measurement is why. Running it on
*every* candidate changed no verdict at all in a tactically wild test game:
60k nodes and 500k nodes agreed on all nine mistakes, because the evaluation
really was swinging — the players kept missing the best continuation — rather
than the search being noisy. Tripling import time for no change in the answer
is not a trade worth making, so the deep pass now runs only where extra
accuracy could move a move across a band edge. Typical cost lands between one
and four seconds per game.

Games also stop being evaluated once they have been decided for several plies
running. Nothing after that point is teachable.

## Layout

```
src/trainer/        the mining pipeline, usable on its own
  evalscale.py      centipawns -> win%, severity bands, the "is this worth looking at" filter
  motifs.py         nine tactical detectors + static exchange evaluation
  precursor.py      backward search for the move that created the shape
  mine.py           PGN -> critical nodes with motifs and precursors attached
  openings.py       transposition-merging position graph
  book.py           ECO names, keyed on position so transpositions still name
  glossary.py       the vocabulary, and which of it is actually detected
  drills.py         card selection, two-axis engine grading, SM-2 scheduling
  facts.py          what one game says about one player: chances, blunders, clock
  changed.py        what the last move changed, in words, without an engine
  moments.py        critical moments: finding, choosing and marking them
  coach.py          costs, openings, the path and today's session
  pipeline.py       a stack of games through several engines at once
  store.py          DuckDB persistence and the roll-ups
  engine.py         optional UCI wrapper around Stockfish

app/                the web app
  server.py         FastAPI routes, review payload, exports
  games.py          in-memory sessions and the state shape the browser consumes
  training.py       profiles, linked accounts, coach and critical-moment routes
  importer.py       Lichess / Chess.com fetch, PGN paste, eval write-back
  jobs.py           background work with progress, ETA and cancellation
  static/board.js   the board component (inline SVG pieces, no assets)
  static/app.js     router and views
  static/training.js  coach, critical moments, profile and first run
  static/app.css    design tokens and all styling (dark-first, light override)

scripts/seed.py       worked examples so a fresh install isn't empty
scripts/demo.py       end-to-end proof of the precursor chain
scripts/import_pgn.py bulk-mine a local PGN file
scripts/fetch_reference.py  ECO names, and the big open datasets on request
scripts/build_starter.py  critical moments for people without an account
tests/              detectors, pipeline, ratings, training and reading
```

## Tests

```powershell
python tests/test_motifs.py; python tests/test_pipeline.py; python tests/test_ratings.py; python tests/test_training.py; python tests/test_reading.py; python scripts/demo.py
```

`test_motifs.py` checks every detector against positions with known tactics.
`test_pipeline.py` checks that three different move orders reaching the same
shape pool into one pattern, and that transpositions merge into one node.
`test_training.py` checks the coach, profiles, critical moments and the card
queue on made-up players. `test_reading.py` checks that reading a stack of games
finishes and stops when told to; it needs Stockfish.
`demo.py` builds a game with a known setup→blunder→punishment chain and proves
the miner recovers it.

## Free data worth knowing about

| Source | What it gives you |
| --- | --- |
| `database.lichess.org` | Monthly PGN dumps, billions of games, CC0. A subset carries `[%eval]` and `[%clk]`. |
| Lichess puzzle database | Millions of rated, themed, verified puzzles as one CSV, public domain. Use its theme labels to validate `motifs.py` rather than trusting it blind. |
| Lichess opening explorer API | Move frequencies by rating band — what opponents *at your level* actually play. |
| Syzygy tablebases | Perfect play for ≤7 pieces, for endgame drilling with real ground truth. |

## Licensing, before you get attached

Stockfish is **GPL-3**, not AGPL. Running it server-side as a subprocess, the
way Orbit does, is not distribution and obliges you to publish nothing. If you
ever ship `stockfish.wasm` to the browser instead, that **is** distribution and
does trigger the obligation for the work it is combined with. Decide before you
build on it.

## Not built yet

- **Putting it on the internet.** Several people can share one install, but there
  are no logins, linking an account does not prove whose it is, and everybody's
  results sit in one local file. A public site needs all three solved, plus
  enough engine capacity for more than one person at a time.
- **Clustering the residual.** Positions where a big swing fires but no known
  motif matches. Research-flavoured, may produce nothing; deliberately last.
- **Setup-position drills.** Currently you drill the tactic and the setup is
  shown in the reveal. Drilling the setup directly needs looser grading, since
  the inferior move there is not yet tactically losing.
- **Opening repertoire drilling** against what your rating band actually plays.
- **Maia sparring.** Human-calibrated bots lose the way people lose, so wins
  teach something transferable; Stockfish at reduced strength does not.
