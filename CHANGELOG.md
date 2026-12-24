# Changelog

How Orbit got built, what was decided along the way and why, what broke, and
what is still open.

Written in build order rather than by release, because there have been no
releases — this is the record of one extended build session.

---

## Stage 0 — Research, before any code

The starting question was broad: how do you train a chess AI, which open-source
trainers are best, and separately, how do you build an app to train *yourself*
using an engine.

**What was established:**

- **Two architectures, not one.** Alpha–beta search with an NNUE evaluation
  (supervised, one GPU, days) versus AlphaZero-style policy/value networks with
  MCTS (reinforcement, thousands of GPUs, months). Almost every practical
  question resolves once you pick.
- **`bullet` is the current NNUE trainer of choice**, not especially close.
  `nnue-pytorch` is Stockfish's own and more flexible; `Grapheus` and
  `marlinflow` are alternatives; `lczero-training` is the AlphaZero path.
- **Testing discipline matters more than the trainer.** `fastchess` with SPRT,
  and OpenBench for pooling machines. Engine changes routinely look like +15 Elo
  over 200 games and turn out neutral over 20,000.
- **Stockfish and Torch trade #1** depending on the rating list; the top ten sit
  within a few dozen Elo.

**Decision that shaped everything after:** *don't train a network at all.*
Stockfish is free, ships with its NNUE weights, and is the strongest thing
available. A training app needs an oracle, and one already exists. That freed
the entire budget for the mining layer, which is where the actual novelty is.

**Also flagged early:** Stockfish is GPL-3. Running it server-side as a
subprocess is not distribution and obliges nothing. Shipping `stockfish.wasm`
to a browser *is* distribution and does. Orbit takes the first path.

---

## Stage 1 — The mining pipeline

The brief: extract recurring nodes from games — openings and defences, most-used
and best lines, terminology like *fork*, and crucially **the things that lead up
to a fork**. Flag any move where the evaluation swings past a threshold, then
find what those moves have in common and give it a name.

### Built

| Module | What it does |
| --- | --- |
| `evalscale.py` | Centipawns → win probability, severity bands, the "is this even worth looking at" filter |
| `motifs.py` | Nine rule-based detectors plus static exchange evaluation |
| `precursor.py` | Backward search for the move that *created* the shape |
| `mine.py` | PGN → critical nodes with motifs and precursors attached |
| `openings.py` | Transposition-merging position graph |
| `store.py` | DuckDB persistence and the roll-ups |

### Four corrections to the original brief

1. **Don't threshold on the ±1 pawn scale.** Losing 200cp at +0.1 is
   catastrophic; at +9.0 it is irrelevant. Everything thresholds on win
   percentage instead, using the curve Lichess fits to its own results.
   Positions already past ±600cp are dropped entirely.
2. **Filter out time scrambles.** A move played with eight seconds left is a
   reflex, not a gap in understanding. Clock times come free in Lichess PGNs and
   those moves are flagged so drills exclude them. Almost nothing does this.
3. **Key on position, not move order** — otherwise transpositions split the
   statistics across branches of a move-order trie.
4. **Don't invent the tactical vocabulary.** The Lichess puzzle database is
   millions of themed, verified positions in the public domain. Use it to
   *validate* the detectors rather than trusting them blind.

### The precursor idea, which is the point of the whole thing

When you lose to a fork, the fork is not the lesson. The lesson is the quiet
move four plies earlier that put your king and queen on a shared knight orbit.
`precursor.py` walks backwards from each blunder to the ply where the enabling
*geometry* first appeared, then names it in ordinary chess vocabulary.

The demo proves it end to end: a naive blunder-finder reports `...g6`; Orbit
reports that `...Qd5` four plies earlier is what made `...g6` losing rather
than harmless.

### Fixed

- **`game_id` collisions.** Ids were hashed from PGN headers alone, so two
  games with the same players on the same day collapsed into one row. Now the
  moves are folded into the hash.

---

## Stage 2 — The app

Built **Orbit**: FastAPI backend, hand-rolled board, no build step.

**Architectural call:** python-chess is the single source of truth for
legality. The browser never generates moves — it receives a map of legal
destinations with every position update, so the board cannot drift out of sync
with the rules.

### Fixed

- **Chess pieces rendered identically for both sides.** Unicode chess glyphs
  lose the font-fallback race to Segoe UI *Emoji*, which is a colour font and
  ignores CSS `color` entirely. Forcing a monochrome font stack did not fix it
  either. Pieces are now inline SVG — deterministic, no assets, tinted from one
  CSS rule.
- The drill board flipped orientation mid-drill.
- A function-level `import chess.polyglot` shadowed the module-level `chess`,
  producing `UnboundLocalError` in an unrelated line above it.
- Custom-FEN games were seeding an opening tree nothing else could reach.

---

## Stage 3 — Getting games in

- **Paste PGN** alongside username fetch.
- **Honest reporting.** Imports were silently skipping games that had no
  evaluations. Now they say `Read 40 games, mined none` with the reason.
- **Player picker**, since pasted games take their name from the PGN headers.
- `scripts/import_pgn.py` for files too big to paste.

### Fixed

- **A CSS class collision.** A new `.hint` class for help text collided with the
  board's `.hint` for legal-move dots, which is `position: absolute` — so the
  import form's paragraphs stacked on top of the input row. Board hints are now
  scoped to `.board .hint`.
- The dev server served cached JS against fresh CSS (`no-store` on `/static/`).
- Pasting garbage counted as "1 game" — python-chess returns an empty `Game`
  rather than `None` for junk input.
- `"Imported 1 games"`.

---

## Stage 4 — Stockfish arrives, and exposes four real bugs

Installing the engine immediately broke things that had looked fine.

1. **Discovery was broken.** winget installs the binary as
   `stockfish-windows-x86-64-avx2.exe` and puts nothing called `stockfish` on
   `PATH`. Discovery now scans known install locations, ranks candidates by
   instruction set, and tries them in order — an unsupported build refuses to
   launch and the next is tried.

2. **The seed position was chess-unsound.** With the white queen on e2 *behind*
   the knight, `Nf6+` was a **double check** — so `gxf6` was illegal and the
   fork had been available all along. `...g6` was never the enabling move, which
   made the app's flagship lesson wrong. Rebuilt on a materially equal position
   with the queen on c2. Stockfish confirms the timing: best move is `Nd4`
   before `...g6` and only becomes `Nf6+` after.

3. **MultiPV returned stub variations.** Top lines showed one-move "principal
   variations" while rank 3 had twelve. Stockfish emits partial `info` lines for
   the line it re-searches first when the clock stops, and `SimpleEngine.analyse`
   keeps only the last. Switched to the streaming API, taking the score from the
   deepest report and the variation from the longest one *starting with the same
   move* — the first attempt mixed depths and printed lines that did not start
   with the move being scored.

4. **Motifs were misattributed.** Back-rank weakness fired for the wrong side; a
   Black blunder was labelled "White king on g1 has no luft". And the Fried
   Liver's `Nxf7` — a textbook sacrifice — was labelled "hanging piece".

### Drill grading was pedagogically backwards

`Be6` and `h6` scored **blunder −27%** purely because `Nd4` happened to be much
better, despite being enormously better than what the player actually played.
Verdicts now report two axes: distance from the engine's best, *and* the share
of your own damage undone. Either can pass.

```
O-O   PASS  Better, but not best   -6.0% vs best   +73.2% vs played   92% recovered
Qxe4  fail  Slightly better       -77.9% vs best    +2.3% vs played    3% recovered
```

### A measurement that changed a decision

Built a two-pass miner assuming shallow screening was manufacturing false
blunders. **It wasn't** — 60k nodes and 500k nodes agreed on all nine mistakes
in a tactically wild test game. The evaluation really was swinging; the players
kept missing the best continuation. Tripling import time for zero change in the
answer is not a trade worth making, so the deep pass now runs only on moves
within a few points of a severity boundary.

### Also this stage

- **Fallback motifs**, so positional mistakes are not silently dropped. Most
  real errors are not forks; a corpus of only photogenic mistakes would
  misrepresent where the rating goes.
- **Background import jobs** with progress, ETA and cancellation, on their own
  engine process.
- **Thread-safe store.**
- **Review view** with an evaluation graph.
- **Non-destructive move navigation** — clicking an earlier move used to delete
  the rest of the game.

---

## Stage 5 — Play, responsive, recovery

- **Play rebuilt.** The engine's reply used to happen *inside* the move request,
  so the board froze silently for up to 1.6s. It is now a separate step: your
  move renders immediately, then the opponent card shows "thinking". Added
  player cards, captured material, resign, plain-English strength descriptions.
- **Analysis accepts PGN**, with hand-offs from Play and Review.
- **Responsive.** At 950px the board swallowed the viewport. It is now capped by
  available *height* (it is square, so that is what binds), and below 760px the
  rail becomes a horizontal top bar.
- **Sessions return 410, not 404**, and boards rebuild themselves. Restarting
  the server is the normal way to pick up a new engine; it should not leave open
  tabs dead.
- **Drill keyboard shortcuts**, and a reveal that is a board switcher rather
  than a dead end — setup, your turn, what you played, the refutation landing.

---

## Stage 6 — Accessibility, repertoire, hints

- **The board is playable without a mouse.** Tab to focus, arrows move a cursor,
  Enter picks up and puts down, Escape cancels, with a live region announcing
  squares and legal moves. Arrows invert with the board when flipped.

  Building it surfaced a subtle bug: the cursor had been gated on a `hasFocus`
  flag set from focus events, but `document.activeElement` can be the board
  while **no focus event has fired** — because the window itself is unfocused.
  It now asks for real focus state at render time.

- **Openings gained decision points** — the branch-point analysis had been
  written and never exposed.

- **Cut a feature rather than patch it.** "Best scoring line" displayed 0.0% and
  the number was nearly fixed before noticing the concept is incoherent: when
  each side picks its own best-scoring move, the final score belongs to neither.
  Replaced with **"your book ends here"** — where the same position stops
  recurring across your games.

- **Hints in two steps** — the first names the threat, the second names the
  piece but never the square. A hinted pass returns at half the interval.

### Fixed

- **A drill session could not end.** `pick_card` never filtered out cards
  scheduled for the future, so it kept serving them while the counters read
  "0 due". Spacing you cannot finish is not spacing. There is now an explicit
  *Drill ahead anyway* for wanting more than the schedule allows.

---

## Stage 7 — Whole-game analysis and export

- **Analyse whole game.** Paste any PGN, hit the button, and the miner runs over
  it in a background job — evaluation graph, mistake dots, annotated move list.
  The same computer analysis Review gives an imported game, for a game never
  imported. 2.4s for a 26-ply game.
- **One description, used twice.** The server builds one payload shape for both
  stored games and live boards, and the graph became a shared component, so the
  two screens cannot drift apart.
- **Export CSV and PGN.** Deliberately *not* dressed up as a puzzle file: what
  is stored is the move that lost and the move that refuted it, not a proven
  best line, and the export says so.

---

## Stage 8 — Reference data and vocabulary

The question: can we copy a database of games somewhere, and what is all the
terminology?

**Sizes matter enormously here**, so they are printed before anything downloads:

| Dataset | Size |
| --- | --- |
| Openings, 3,810 named lines | 0.4 MB |
| Puzzles, ~5M rated and themed | 304 MB |
| Games, January 2013 | 18 MB |
| Games, January 2016 | 872 MB |
| Games, January 2024 | **32.4 GB** |

- **Openings integrated.** ECO names keyed on the *position*, so a transposition
  is still named: `1.Nf3 Nc6 2.e4 e5 3.Bb5` resolves to C60 Ruy Lopez. Wired
  into the explorer, game names, and a new "where your mistakes happen" table.
- **Glossary** — 39 terms, split into the 14 Orbit detects (with your own
  counts) and the 25 that are reference-only. Listing all of them without that
  line would imply coverage that does not exist.

### Fixed

- **A patch silently did not apply.** `backfill_names` existed but was never
  called; the `str.replace` had not matched and there was no assert on it.
- **A duplicate dict key** meant `"opening"` was set from the database and then
  overwritten by an empty PGN header.
- **A `LEFT JOIN` quietly became an inner join** — the player filter was in the
  `WHERE` instead of the `ON`, dropping every opening you play *without*
  blundering, which is exactly the comparison the table exists to make.

---

## Stage 9 — The database lock

The corpus is DuckDB, which allows one writer. The running server held it, so
command-line scripts failed with a traceback.

- `fetch_reference.py` now **probes for a running Orbit and asks it to do the
  database work**, falling back to direct access when the server is down. Same
  command either way.
- `seed.py` and `import_pgn.py` genuinely need exclusive access. They now fail
  with a checked message rather than a traceback — a `DatabaseLocked` exception
  probes port 8000 and gives different advice depending on what actually holds
  the file.

---

## Stage 10 — Measuring the detectors instead of trusting them

The detectors in `motifs.py` were backed by seven hand-written positions. Those
prove a detector *fires*; they say nothing about how often it is right on real
material. The Lichess puzzle database has millions of positions carrying
human-verified theme labels, which can answer that properly.

`scripts/validate_motifs.py` fetches a 4 MB byte range of the archive — it is
zstd-compressed and decompresses incrementally, so that yields ~78,000 puzzles
in seconds instead of pulling 304 MB — and scores each detector against the
labels. `--short-only` restricts to one-move and short puzzles, where a
single-move detector is a fair test.

### The first result was measuring the wrong move

A puzzle is a blunder followed by its refutation. `hangingPiece` and
`trappedPiece` describe what the *blunder* did; `fork`, `pin`, `skewer` and the
discoveries describe what the *refutation* did. Scoring all of them on the
solution put `hangingPiece` at 3.7% recall. Splitting the map by which move each
detector is supposed to read moved it to 74.7% without touching a detector.

### Four detectors were then genuinely wrong

| Motif | F1 before | F1 after | What was actually wrong |
| --- | --- | --- | --- |
| `skewer` | 0.19 | **0.67** | Reported every front-heavier alignment. A skewer needs something *worth collecting* behind — a queen shielding a pawn is not one. |
| `trapped_piece` | 0.02 | **0.50** | Framed as "my piece is trapped", checked on the losing move — when the piece is usually not even attacked yet. A trap springs on the move that removes the last flight square, so it belongs to the refutation. |
| `hanging_piece` | 0.21 | **0.32** | Counted loose pawns, and defended pieces losing a small exchange. There is a loose pawn on nearly every board. |
| `pin` | 0.27 | 0.28 | Relative pins were approximated ("the piece behind outvalues the pinner") rather than tested, and were reported only when *created* — but a pin pays off later, when a second attacker arrives. |

Macro F1 across the eight scorable motifs went **0.39 → 0.53**.

Reading the numbers honestly, two caveats hold, and both are printed by the
script itself: Lichess themes are not exhaustive, so precision is a **floor**
rather than a rate — a position we call a fork may simply not carry the tag; and
a theme appearing on move three of a solution counts as a miss.

### Two fixes that did not work, and were measured rather than assumed

The first skewer fix — requiring the front piece to be under attack — left the
detection count *byte-identical*, because a rook attacking a queen always passes
that test. The first trapped-piece fix made it fire nearly three times more
often with worse precision. Both were only visible because the run took two
minutes.

The pin work also stopped when the measurement said to stop. Splitting pin
reports by sub-case showed absolute pins at 50.1% precision and relative pins at
4.6%; further tightening of the relative-pin rule moved F1 by 0.01, at which
point the oracle was too noisy to optimise against and the work moved on.

---

### Then measuring the label the app actually shows

Per-detector scoring answers "when this rule fires, is the puzzle tagged that?"
The app never asks that question. It runs every detector on a mistake and prints
exactly **one** label, chosen by `MOTIF_PRIORITY`, so a hanging piece is only
ever named when no fork, pin, skewer or discovery explains the position better.
`--primary` scores that single label instead, and the picture changed:

| Label | Printed | Share of all | Confirmed |
| --- | ---: | ---: | ---: |
| `fork` | 4,023 | 26.8% | 41.7% |
| `absolute_pin` | 494 | 3.3% | 49.0% |
| `discovered_check` | 108 | 0.7% | **94.4%** |
| `skewer` | 334 | 2.2% | 58.1% |
| `discovered_attack` | 705 | 4.7% | 55.2% |
| `trapped_piece` | 194 | 1.3% | 66.0% |
| `hanging_piece` | 1,170 | 7.8% | 20.3% |
| `overloaded_defender` | 950 | 6.3% | *no theme* |
| `back_rank_weakness` | 1,000 | 6.7% | 35.9% |

`trapped_piece` reads 66% here against 33% in isolation, because priority means
it is only printed when nothing sharper explains the position. That gap is the
whole argument for measuring the label rather than the rule.

### The relative pin was wrong 95% of the time it was the headline

`pin` printed on 5% of all positions and the puzzle agreed 4.7% of the time.
Rather than tune it, the useful question was what those puzzles are *actually*
about. Lichess calls them:

| kingsideAttack | hangingPiece | sacrifice | backRankMate | **pin** |
| ---: | ---: | ---: | ---: | ---: |
| 19.8% | 7.9% | 5.8% | 5.2% | **4.7%** |

So a relative pin is a static geometric relation — a knight standing in front of
a queen — that happens to be present in most sharp middlegames. It is not the
mechanism, and Orbit was naming it as one. It is now detected and listed as
context but **never chosen as the headline**, which is what `NEVER_PRIMARY` in
`mine.py` exists for.

Two knock-on effects, both wanted. `discovered_check`, which the relative pin had
been outranking at 94% accuracy, prints more often. And 460 mistakes now produce
no motif at all and fall through to the material-loss fallback — *"you lost a
piece here"* is a better answer than a confidently wrong one. Overall
confirmation across checkable labels went **38.0% → 41.4%**.

`overloaded_defender` is the one detector that cannot be scored either way:
Lichess has no matching theme. It prints on 6.3% of positions, which is enough to
be suspicious of, but suspicion is not evidence and it has been left alone.

---

## Stage 11 — Layout, charts, and a way in

### The board views had a dead gutter

`.board-col` was capped at 660px inside a column 820px wide, so every
board view carried ~160px of empty space between the board and its panel that
nothing could fill. Both columns are now sized in the grid template and the pair
is centred, so leftover width splits at the edges. On a 1440×900 window the
board went from 660px to ~700px and the side panel from 336px to ~440px.

### Charts were labelled with the wrong axis

The accuracy chart's axis read `0% / 50% / 100%` along the **bottom** — y values
printed on the x axis, which is days. Worse, `preserveAspectRatio="none"` against
a pinned CSS height stretched the viewBox non-uniformly, so every dot was a
22%-narrow ellipse and every rounded bar end an oval.

Both charts are now one function called twice — they share an x axis, and any
difference between their axis treatments would be a bug rather than a choice.
Real y ticks at real values, dates on the x axis, uniform scaling, and a proper
hover layer: crosshair, highlighted mark, and a tooltip naming the day, in place
of a native `<title>` that appeared after a second's delay.

### Nothing could reach the opening book

The ECO reference table — ~3,500 named openings, keyed by position — was written
by the import job and read by nothing except the game-naming pass. Two ways in
were added.

**A command palette** (`Ctrl+K` or `/`) over views, actions, your patterns, your
games, glossary terms, and every named opening. Selecting an opening replays its
line into Analysis, so you arrive with the moves in the list rather than at a
bare FEN.

`GET /api/openings/search` is deliberately forgiving, because nobody types names
the way the book spells them: apostrophes dropped (`kings indian` finds the
King's Indian), British spelling folded (`defence` finds a Defense), words in any
order, one row per name keeping the shallowest line, ECO codes matched exactly,
and families ranked above their own sub-variations.

**A Book panel in the opening explorer.** The explorer is built from imported
games, so it dead-ended the moment you left lines you had actually played —
exactly where you most want to know what theory says. The book is keyed on
position, so the named continuations from anywhere are one lookup per legal
move, and a transposition into a named line is found by the same lookup as the
direct route.

Ordering them was the interesting part. By name length the Borg Defense
outranked the Sicilian. The book can answer this itself: counting how many of
its ~3,500 named lines run through each move is a decent offline measure of
theoretical weight. From the start it now reads e4 (2023 lines), d4 (1287), c4
(202), Nf3 (109); after 1.e4, e5, c5, e6, c6. That count is shown in the panel,
because the difference between a main line and a curiosity is worth seeing.

### Quiz mode, because reading theory is not learning it

The Book panel says what theory plays from here. **Quiz me** hides it and hands
you the board instead: play a book move, and a hit names the line and walks you
into it while a miss puts the piece back. It works from any position, so
drilling one specific line means walking there first and starting the quiz —
no separate repertoire builder, no new data.

Only a first-try hit scores. Finding the move after three guesses is not the
same as knowing it, and scoring it identically would tell the player something
false about how well they know the line.

This is the *opening repertoire drilling* backlog item, and it cost about eighty
lines because walking the book was already built. It differs from what the
backlog described in one way worth noting: it drills what the book names rather
than what your rating band actually plays, because that needs the Lichess
explorer API and a network round-trip per position.

### The Review list could not tell two games apart

Every row read `You / Sparring partner / 1-0`. The opening name was already in
the payload and simply not displayed — it is the one column that distinguishes
one of your games from another. Added, with a filter over player, opening, ECO,
date and result.

### The front door said nothing about the house

Import is the first page a new user needs and the page they return to, and it
showed a form on an otherwise empty screen. It did not say what had already been
imported, and the two conditions that decide whether an import produces anything
— an engine to evaluate unanalysed games, and the ECO list to name positions —
were both invisible. Fetching the names required dropping to a shell script.

All three now sit in a sidebar, with **Fetch opening names** wired to the job
that already existed.

That last button exposed a bug in the job runner: `follow()` assumed every job it
watched was an import, so it handed the reference job's `{openings, named}`
result to the import's `done()`, which read `data.usable`, found `undefined`, and
reported *"Read undefined games, mined none"* along with advice to install
Stockfish. Jobs now say how their own result should be rendered.

### Also this stage

- **The narrow layout overflowed sideways.** `.shell`'s `1fr` track has
  `min-width: auto`, so the over-wide rail-foot stretched the grid instead of
  being clipped — which is why the nav's `overflow-x` never engaged. All nine
  views now sit at zero horizontal overflow at 375px.
- **The eval bar** went from a 15px sliver with no number to a 22px bar with
  quarter ticks and a readout written on the leader's own half, the way a player
  reads one.
- **Drill cards carry their context**: which move of the game, how many times
  you have seen this card, a link to the game. None of it gives the move away.
- **A session panel** beside the card — one dot per answered card, coloured for
  solved, hinted and missed — so drilling reads as a session with a shape rather
  than an unbounded stream.
- **The palette's open flag was removed** in favour of asking the dialog. A
  boolean mirroring a `<dialog>` desynchronises the first time Escape, a backdrop
  click and a programmatic close take different paths, and when it does, every
  shortcut in the app goes quiet with no error.
- **Three glossary definitions were rewritten to match the tightened
  detectors.** The skewer entry said the front piece moves "out of check", which
  is only the king case; the trapped-piece entry did not say that Orbit now
  reports the trap on the move that springs it. A glossary that describes
  something other than what the app detects is worse than no glossary.

---

## Stage 12 — Where is the engine?

Fair question. Stockfish was running on every position in Analysis, and the
score it produced was printed in the third column of the variation list, in
0.72rem grey, and nowhere else. The move list said nothing at all. If you did
not already know where to look, the engine was invisible.

### The score, where you look for it

An **Evaluation** panel now sits at the top of the side column in Analysis,
Play and Review: the signed number in pawns at 2.1rem, and a plain sentence
under it. `+1.24` means nothing to a beginner and *"White is better"* means
nothing precise to anyone else, so both are shown.

Centipawns are White-relative everywhere in Orbit — the engine wrapper calls
`.white()` before storing them — so a positive number always means White,
whoever is to move. That is the convention every chess site uses and the one
people read without thinking.

### A number against every move

The move list carries the score after each move, in a column that lines up down
the list. In Review this cost nothing at all: a reviewed game already had a
centipawn score for every ply, used to draw the graph and then thrown away. The
result is that a blunder now reads at a glance —

```
3.  g6 ??   +6.76     Nf6+   +7.00
```

— where before it read `g6 ??` and you had to consult the graph to find out what
that meant.

### The gap the readout could not close

Scoring the position on screen leaves holes. In Play the engine is busy choosing
its reply at the exact moment your own move lands, so your moves never got a
number. In Analysis only the plies you happened to stop on did.

Each history entry now carries the position it produced — one forward pass on
the server, not one replay per ply — so the client can score a move it is not
looking at. A **background sweep** walks the unscored plies newest first, one at
a time at a 0.3s movetime, and abandons itself the moment the position on screen
needs the engine. The engine is a single shared process; a sweep that competed
with the live analysis would make the number you are actually waiting for
arrive later, which is the wrong trade every time.

Loading a ten-ply game and waiting: every move has a score in about twenty
seconds, filling in from the end backwards.

### In Play, it is off by default

During a game the evaluation *is* the answer. If you are there to test yourself,
seeing it defeats the point — so it is opt-in, with a **Show score** button on
the board and a matching switch in Settings. Turned on, the eval bar appears
beside the board and the number tracks every move.

### Accuracy, and the bug it uncovered

A reviewed game already carried a centipawn score at every ply, so an accuracy
figure per player costs nothing but arithmetic. Counting blunders is coarse --
three near-misses and three catastrophes both read as "3 mistakes" -- while
accuracy folds in how much each move actually gave away. The curve is Lichess's;
their published figure additionally weights each move by the volatility of the
position around it, and this is the plain mean instead, which tracks it closely
and is far easier to explain. Expect a point or two of difference on the same
game.

The first game it ran on reported **White 100%, Black 96.1%** -- on a game whose
single blunder was Black's. The cause was older and much wider than the new
code: every move list in the app derived the mover's colour from whether the ply
index was even. That holds for a game from the starting position and fails for
every position set by FEN, which includes all the seeded examples, every drill
card, and any analysis board someone pastes a FEN into. A Black move was being
printed in White's column, and accuracy then credited it to the wrong player.

The board knows whose turn it was, so it is asked now -- server-side for
reviews, and in the same forward pass that builds the per-ply FENs for
sessions. The same game reads **White 96.5%, Black 65.1%**, and the move list
opens `1. ... Qd5` the way a scoresheet would.

The lesson is the ordinary one: the new feature was not what was broken. It was
just the first thing to put two independent facts side by side -- who moved, and
who lost material -- where a mismatch was visible.

### Also this stage

- **Engine variations are playable.** Hovering one draws its move on the board;
  clicking plays it. A variation you can only read is half a variation.
- **The two panels called "Evaluation" now have different names.** The one in
  the side column is the score of the position you are on; the one under the
  board is the shape of the whole game, and is called that.
- **Views can stop their background work.** The sweep's cancellation was a
  closure variable, which survives the view that owns it -- so leaving Analysis
  mid-sweep left it queueing engine searches for a board nobody was looking at.
  The router now calls an `_onLeave` hook, the counterpart to the `_onKey` one
  that already existed.

---

## Stage 13 — Stars, and a grandmaster library

Four questions arrived together, and they turned out to be one question: *the
app only knows the games you gave it, and only the parts of them the miner
picked out.*

### Stars

Everything Orbit surfaces is chosen by the miner: the positions that cost the
most win probability. That is the right default and a poor monopoly. The move
you want to come back to is often not the worst one -- it is the idea you nearly
found, the endgame you want to redo, the novelty someone showed you.

A star is deliberately dumb: a marker plus an optional note, on a game or on one
ply of one. No scheduling, no scoring. It is a bookmark. Stars appear as a
button in the Review header and beside the move you are on, as a marker in the
move list and the game list, as a filter chip over the game list, and as a panel
on Home. A starred move links back to that move rather than to the end of the
game.

The note is what makes it useful a month later: a star alone says something
mattered here and not what.

### A library of grandmaster games

Orbit's explorer only knew the games you imported, so the moment you left your
own repertoire there was nothing to compare against -- no way to ask what a
strong player does here.

The source is the PGN Mentor collection mirrored in `rozim/ChessData`: **998
collections, 206 of them individual players and 792 historical tournaments**,
one to three megabytes each. A collection is fetched whole, parsed and stored,
so the library grows to whatever you have actually looked at rather than
demanding a 10 GB download up front -- and once a player is here they work with
no network at all.

The payoff is in the explorer, which now takes a **source**. Same board, same
question, different games:

```
Your games  |  Alekhine (800)  |  + more

800 of Alekhine's games reached this position.
   e4   375   46.9%   50.9%
   d4   361   45.1%   58.2%
   Nf3   31    3.9%   59.7%
```

Each collection gets its own position graph, built on first use from the same
`PositionGraph` the personal explorer uses, so transpositions merge there too.

### Considered: Lichess's own explorer

The obvious source is `explorer.lichess.ovh` -- two million master games,
already indexed, with a per-player endpoint that would answer "what does this
grandmaster play here" for any Lichess account. It was written and then deleted
unused, for two reasons. It needs a live service on every position lookup, where
the local library works offline once fetched; and it could not be verified from
here at all, because this environment cannot reach `lichess.org` (connection
refused) and gets a proxy 401 from the explorer host. Shipping a network feature
that had never once returned a real response would have been shipping a guess.

`raw.githubusercontent.com` and `database.lichess.org` *are* reachable, which is
why the PGN Mentor route could be built and tested properly: 1,661 Alekhine
games parsed on the first attempt, and the numbers above are real.

---

## Stage 14 — Rosters, and the 1,000-entry cliff

"Can we grab all of Magnus's games? Top 50 GMs? Notable players of the past?"
Yes to all three, but the first thing the question exposed was a bug.

### The library was missing everyone from T to Z

The index was built from GitHub's contents API, which caps a directory listing
at 1,000 entries and offers no way to page past it. The directory has more than
that. The listing therefore stopped, silently and alphabetically, at
**Sutovsky** — so the library had no Tal, no Topalov, no Timman, no Tartakower,
no Vachier-Lagrave. Nothing announced this; the list simply ended and looked
complete.

Rebuilt on the git trees API, which returns the whole thing and sets a
`truncated` flag if it ever cannot: **1,215 collections, 245 players and 970
tournaments**, up from 998 and 206.

The general shape is worth remembering: a paginated API that returns a *plausible*
amount of data on page one is more dangerous than one that errors, because
nothing about the result looks wrong.

### Rosters

Picking players one at a time is fine when you know who you want. "Give me the
world champions" is the more common ask and typing seventeen surnames is not a
feature. Five curated groups, each name checked against the live index rather
than recalled:

| Roster | Players | Download |
| --- | ---: | ---: |
| World champions — Steinitz to Ding | 17 | 22.5 MB |
| The modern elite | 52 | 99.9 MB |
| The old masters — Philidor to Korchnoi | 36 | 23.0 MB |
| Women's champions | 14 | 18.4 MB |
| Attacking players | 14 | 22.7 MB |

`rosters()` resolves against the index at call time and reports anything the
library no longer carries, so a roster can go stale without silently fetching
fifteen of sixteen players.

Fetching a roster is one job with per-collection progress, a stop button, and
per-collection error isolation — one unavailable file must not lose the other
forty-nine.

### What it actually pulls

Measured, not estimated:

- **Carlsen: 4,314 games in 34 seconds**, through August 2022.
- **The old masters: 36 collections, 35,792 games, no failures, 5m 46s.**
  Korchnoi 4,566, Portisch 3,029, Larsen 2,378.
- 38 collections and 38,070 games sit in a **24 MB** database.

And the explorer reads any of them:

```
Carlsen, 4,314 games         Morphy, 197 games with 1.e4
  e4    1989   46.1%           e5   84.3%
  d4    1544   35.8%           c5    6.6%
  Nf3    352    8.2%           e6    4.6%
```

Against 1.e4 Carlsen answers 1...e5 43.8% and 1...c5 37.8%; against the Sicilian
he plays 2.Nf3 in 88% of games. Morphy's opponents answered 1.e4 with 1...e5 in
84% of theirs, which is the 1850s in one number.

### Known coverage limits, stated rather than discovered later

The archive stops where it stops. Carlsen's games run to August 2022, and the
newest generation — Gukesh, Erigaisi, Keymer, Esipenko, Artemiev, Vidit — is not
in it at all. Those names were in the first draft of the elite roster and were
removed after checking, rather than left in to fail quietly.

---

## Stage 15 — "It is supposed to be like tutoring from a grandmaster"

A fair challenge, and the honest answer was that Orbit is a very good
**diagnostician** and barely a **teacher**. It finds your mistakes, names them,
and schedules them. A lesson is mostly questions.

The single largest gap: **it tells you the answer instead of making you think.**
Grading the move you played cannot tell three completely different failures
apart —

* you never saw the move — board vision;
* you saw it and rejected it — evaluation;
* you only ever looked at one move — discipline, and the most common of the three.

All three produce the same wrong move, need different work, and are invisible to
a grader that only sees output.

### Shortlist mode

Turn it on and the board stops answering. Clicking a move adds it to a
shortlist and puts the position straight back, so the diagram never moves on and
you keep calculating from one picture. When you commit, `POST /api/candidates`
prices every move on the list, your answer is taken to be the best one you
actually considered — which is what you would have played — and the shortlist is
graded separately from the move.

```
f5   was on your list. Seeing it is most of the work.

  f5    best
  h5    ?  mistake   −15.3%
  Qd8   ?  mistake   −18.8%
```

Or, when it is not:

> **Nxe5** was the move, and it was not on your list — so this was a
> board-vision miss rather than a bad choice between ideas.

"Show answer" is hidden in this mode, because handing over the move is the thing
being trained out.

Everything is priced in win percentage points from the *mover's* side, through
the same `BANDS` thresholds the miner uses, so a candidate called a "mistake"
means exactly what a mistake means everywhere else in the app. That required
lifting the classifier out of `Swing.severity` into a shared `classify()` —
one set of thresholds, two callers, rather than a second copy that drifts.

### What is still missing, named rather than implied

The same question deserves the rest of the answer written down:

* **No prose.** "Royal fork" is a label. A teacher explains *why*, in words tied
  to this position, and connects it to a principle that transfers.
* **No endgames at all.** Zero. Disproportionately where lessons go, and the
  most trainable part of the game.
* **No plans, only moves.** The book knows the Najdorf's *name* and nothing about
  what to do in the structure it produces.
* **No curriculum.** Spaced repetition on your own mistakes is not a syllabus.
  Nothing says "this month, rook endings, and here is why".
* **No idea of your rating**, so nothing can be calibrated to you.
* **It never asks what your opponent wants** — prophylaxis is absent as a concept.

---

## Stage 16 — Endgames, and a library that checks itself

The largest hole named in the last stage. Everything else in Orbit is derived
from *your* games, which cannot teach an endgame you have never reached. These
are the opposite: a fixed syllabus of positions whose results are known exactly,
which makes them the one part of chess where memorising the answer is correct.

Eleven positions across five groups -- basic mates, pawn endings, rook endings,
minor pieces, queen endings -- each carrying the idea **in words** rather than a
move list. A move list is memorisable and useless one square over; the idea is
what transfers. Each also names the mistake it exists to punish, which is the
half a lesson usually spends its time on.

That also closes, in one corner of the app, the "no prose" gap: this is the
first thing Orbit says in sentences.

### Practice is a game, not a puzzle

"Find the move" is the wrong exercise for an endgame, because knowing the
technique and executing it are different skills. **Play it out** starts a game
from the position against the engine at full strength, and judges you on the
result the position is supposed to give -- convert the win, or hold the draw.
Playing 1.Rc4 in Lucena and watching the engine defend with 1...Rb2 is the
lesson; being told "Rc4 is best" is not.

### Three of the first eleven positions were wrong

Which is exactly why `scripts/verify_endgames.py` exists. A wrong position in a
teaching library is worse than no library, because the learner has no way to
tell and will trust it over their own calculation. The verifier caught:

* **the rook-behind-the-pawn diagram was checkmate on the board** -- White was in
  check from a rook it could not escape, and the engine reported the position as
  simply over;
* **the wrong-bishop draw had the bishop on the wrong colour.** h8 is a dark
  square, so a dark bishop is the *right* one; the engine mated in five to say
  so;
* **the queen-versus-pawn draw used a b-pawn**, which the queen beats. Rook and
  bishop pawns draw; knight and centre pawns lose.

### An endgame evaluation is not proof

The corrected wrong-bishop position still failed, at +0.81. Without tablebases
Stockfish keeps most of its material bonus in positions it cannot make progress
in -- its own principal variation was the king shuffling between two squares
forever.

So the verifier does not only score a position, it **plays it out**: engine on
both sides, up to 160 plies, and takes the actual result. The wrong bishop comes
back "draw in 13 moves" and the claim stands on a result rather than an opinion.
The score is still used where it is decisive -- a mate score settles a basic mate
in one call -- and the play-out runs only where the number is soft, so the check
stays quick.

**11 of 11 verified.** Re-run it after touching the library:

```
python scripts/verify_endgames.py
```

---

## Stage 17 — Study: guessing your way through a master game

"Do we have Fischer? Carlsen? How would it teach me?" The first two were yes.
The third was the real question, because the library was a **reference**, not a
teacher: 113,000 games you could look at and nothing that made you do anything.

Reading a master game teaches almost nothing. Every move looks obvious once you
have seen it. Covering the moves and choosing for yourself is how the game has
always actually been studied.

**Study** plays a game one move at a time. The opponent's moves play themselves;
at each of the studied player's moves the board is handed to you and asked what
they played. Match it and you are told so. Play something else and your move and
theirs are both priced by the engine:

```
Just as good.
  e5    You    47.1%
  c5    Game   46.3%
```

That is a real result, not a mock-up -- 1...e5 against Byrne--Fischer 1971,
where the engine rates it a fraction *above* Fischer's Sicilian. Marking it
wrong would have taught something false. The game then continues down its own
line regardless of what you chose, so the position stays the one the game
actually reached.

The score kept is deliberately not "how often did you match a world champion",
which is a number designed to make you feel bad. It is **win percentage given
away per move**, against their choice.

### The library was quietly losing its most famous games

Master games are keyed by a hash of the PGN, so the same game fetched twice is
stored once. Correct, and it broke ownership: Fischer--Spassky is in both
`Fischer.pgn` and `Spassky.pgn`, so whichever loaded second took the row and the
other collection lost the game outright. Carlsen's count fell from 4,314 to
4,192 as later collections claimed his games -- and the games being lost were
exactly the interesting ones, the ones between two famous players.

Membership is its own table now: one row per (game, collection). The game is
stored once and belongs to both.

### A background download froze the whole app

Opening any view during a big library fetch showed a blank window for several
seconds. `/api/status` reads the database, a bulk `executemany` over several
thousand games holds the write lock for the duration, and boot ran
`refreshStatus().then(route)` -- so the first render waited behind the import.
Measured at 2.3s to 6.4s per status call mid-fetch.

Two fixes, both worth having on their own:

* **Draw first, ask about the engine second.** Every view already copes with
  `app.status` being null; only the engine notices, so the app renders
  immediately and re-renders once if an engine turns up.
* **Bulk loads hold the lock in slices** of 400 rather than for the whole
  collection, so readers get a look in.

---

## Stage 18 — A glossary you can look at

A definition tells you the word. It cannot show you the shape, and the shape is
the part that transfers -- you have been forked plenty of times before you learn
what it is called, and reading "one piece attacking two at once" does not add
much to that. Clicking a detected term now opens a board underneath it.

Two sources, kept apart because they are not equally trustworthy:

* **Worked example** -- a position from the Lichess puzzle set where a human
  tagger *and* our own detector independently arrived at the same name. Two
  sources agreeing is a far stronger claim than one.
* **In your games** -- the same motif where the miner found it in your own
  corpus, with a link straight to that move in the game.

The board shows the position after the move that creates the motif, with the
move highlighted; **Before the move** steps back and draws it as an arrow
instead. Four of each, and the "1 of 4" is steppable.

### Why they are mined rather than written

Hand-authoring was the obvious route and the endgame library had just finished
demonstrating why not: three of eleven diagrams written from memory were wrong,
and there an engine could check them. `scripts/build_examples.py` reads the
78,000 cached puzzles instead and keeps a position only when `detect_all` fires
with the name the tagger used. Positions are ranked by **fewest pieces**,
because a fork with nine pieces around it teaches less than the same fork with
four:

```
motif                   kept   pieces  source
absolute_pin               4 5, 6, 6, 7  detector + tagger
fork                       4 5, 5, 5, 5  detector + tagger
skewer                     4 4, 4, 4, 4  detector + tagger
overloaded_defender        4 5, 6, 6, 6  detector only
```

All ten detected motifs got four. `overloaded_defender` is the one with no
Lichess theme to check against, so it is kept on the detector's word alone -- and
the panel says exactly that rather than implying a confirmation it does not have.

---

## Stage 19 — The coach: a page that prescribes

Orbit measured a great deal and prescribed nothing. Every input for this page
already existed and none of it had ever been put in one place and ranked: pass
rate per pattern from the drill log, damage per pattern from the miner, openings
by damage, and the clock on every mined mistake -- which until now had only ever
been used to *exclude* rushed blunders from the pattern list.

Three focus cards, ranked, each with the numbers under it and buttons into the
part of the app that addresses it. Three, because a coach who hands you nine
things has handed you none; the rest go under *After that*.

```
1  Import your own games
   6 of your own games, 14 bundled samples

2  Drill: Hanging piece
   68% solved, 21 of 31 attempts

3  Understand: Queen and king on a shared knight orbit
   6 occurrences across 6 games · 359 win% lost in total
```

That third card reads: *"It announces itself about 4 plies early -- study the
move that sets it up, not the tactic that finishes it."* The precursor number
has been in the database since Stage 1 and this is the first thing that ever
said it out loud.

### The part that matters is what it refuses to say

Every recommendation has an evidence threshold it must clear, stated as data in
`COACH_EVIDENCE` rather than buried in branches. Anything that cannot clear its
threshold is reported under **Not enough evidence yet**, with what is missing:

| Which opening to study | needs three games in one opening |
| Whether the clock is the problem | needs five mistakes made under thirty seconds |

A coach who always has an opinion is worth less than one who says "I have not
seen enough of your games to tell". The temptation on a page like this is to
soften a thin signal into confident advice, and the whole thing stops being
trustworthy the first time it does.

The same principle sets the ranking: a thin corpus outranks everything, because
advice drawn from six games is advice about six games however good the
arithmetic looks. `weight = 1000 + (20 - own) * 100` puts *import your games*
first until there are twenty of them.

### New underneath

`store.time_pressure_split()` compares what mistakes cost with the clock low
against the rest. If rushed errors are materially more expensive that is a
time-management gap, and no amount of tactics drilling closes it -- playing
slower does. It needs five of each before it will say so.

---

## Stage 20 — The course

The coach reacts to games already played. This is the other half: a route
through the material, written the way a coach would set one. **Eight modules,
23 lessons, about thirteen hours.** Each lesson has the idea, the work to do,
and a check for whether you have it -- plus buttons into the part of the app
that does it, because a lesson you cannot start in one click is one you will
not start.

### The ordering is the opinion

The request that prompted it was "I just need openings, defenses and some
advanced tactics", from someone strong at logical thinking. That is the most
common self-diagnosis there is and it is usually wrong, in a specific and
predictable way: openings are the part of chess that *looks* like a body of
knowledge -- finite, learnable, satisfying to a mind that likes systems -- and
below master strength they are the part that changes results least.

So openings are module 4, not module 1. In front of them:

0. Find out what is actually wrong -- import, read the diagnosis, check whether
   it is a clock problem rather than a chess one
1. Calculation discipline -- candidates before evaluation, forcing moves first,
   blunder-check as a habit
2. Tactical vocabulary at volume -- recognition, not understanding
3. What does the opponent want -- prophylaxis, installed as a question

Then openings, defences, endgames, and reviewing your own games properly.

Module 5 is the one that was actually asked for, and it is written as a set of
bargains rather than a list of lines: every defence gives something up to get
something, and the trade is what tells you both how to play it and how to meet
it.

### A NOT NULL that had to be read twice

Course progress belongs to whoever is sitting at the machine, not to whichever
player's games they are analysing, so it is stored globally. The first version
wrote it with `player = NULL` and read it back filtered by `player = "You"` --
two bugs that cancelled into one silent symptom: every tick vanished on
navigation with no error in the interface.

Fixing the read exposed the write: `player` is part of the primary key, so
DuckDB makes it NOT NULL and the insert had been failing all along with a 500
the UI never showed. Shared rows key on the empty string now. The optimistic
tick is what hid it -- the checkbox filled in instantly and the failure only
surfaced on reload.

---

### Polish pass: 23 lessons to 36

Reading the first draft back against what it claimed to be, three things were
missing and one request had been half-answered.

**"Advanced tactics" was not covered at all.** Module 2 teaches the motifs Orbit
detects -- fork, pin, skewer, discovery -- which is the alphabet. Almost no real
tactic is a bare motif; it is a motif that had to be *enabled*. A new module 3
covers the second layer: removing the defender, attraction and interference,
zwischenzug and desperado, the quiet move that finishes a combination, and
chaining -- a combination is two or three named ideas bolted together, and that
is the step most players never consciously take. These are precisely the ideas
the detectors cannot name, which is why they have to be learned by hand.

**Nothing covered playing.** Study without long games is theory: every habit in
modules 1 to 4 only installs under a real clock. Module 8 adds long games, a
clock budget, knowing when to stop deciding, and playing worse positions -- most
lost points come after the mistake rather than from it.

**Three modules were thin at two lessons.** Prophylaxis gained restraint;
endgames gained converting an extra pawn and knowing which trades help; review
gained the mistake diary, which is the only lesson whose point is re-reading the
others.

Now **10 modules, 36 lessons, about 22 hours**, and every lesson carries a check
you can fail -- a lesson without one is reading rather than training.

---

### Second polish: an audit found three holes

Rather than reread the prose again, the course was audited against a list of
topics a full curriculum has to contain. Counting mentions across every lesson
found what reading had missed:

* **`king activ` — 0 mentions.** The rule that decides more endgames than every
  theoretical position combined, absent from the endgame module. Added as *The
  king is a piece*.
* **`evaluat` — 2 mentions, both about guessing engine numbers.** The course
  could calculate and could name tactics and had nothing on deciding whether a
  position was any good. That is the skill the openings and endgame modules both
  rest on, so a new module 5, **Judging a position**, sits in front of them: the
  five elements in order, the pawn weaknesses that outlast everything, good and
  bad pieces, and when an attack is actually justified.
* **`schedule` — 1 mention.** A syllabus with no schedule is a reading list, so
  module 0 now opens by asking for a slot, a horizon, and what you will drop to
  make room.

Two `work` items were also unactionable — "set up a position where a queen
defends along a rank" is not something anyone can do in one click, and the
worst-piece lesson named two grandmasters without saying to fetch them first.
Both now start where the reader already is.

**11 modules, 42 lessons, about 26 hours.**

---

### Third polish: boards

Asked whether the lessons were sellable, the honest answer was no, for one
reason: **a chess course without positions is a study-skills course about
chess.** The structure was good and there was not a single diagram in it.
"Attraction forces a piece onto a square where it becomes a target" teaches
nobody anything without a board.

Twenty-one diagrams now sit inside nine lessons, drawn from three collections
that were each verified for their own reasons before the course existed:

* **motifs** — puzzle positions where a human tagger and our detector
  independently agreed on the name;
* **endgames** — positions confirmed by playing them out against the engine;
* **pawn structures** — new, mined from the master library.

### Detection and illustration are different questions

`structures.py` finds isolated and doubled and backward pawns, holes, outposts
and bad bishops from a position alone -- no engine, since a structural feature
is a fact rather than an evaluation. Two bugs surfaced immediately: `holes`
skipped occupied squares, and an outpost is *by definition* a knight standing on
one, so `outposts` found zero across three thousand games. Its rank range was
also the same for both colours, which reported d3 and d4 as holes in *Black's*
camp.

Fixing those produced correct output and bad teaching material: "a hole on d2",
"a knight on an outpost at h3", "Black's isolated pawn on a7". All true; all
useless. A knight on h3 is the stock example of a *bad* knight, and captioning
one as an outpost teaches the reverse of the lesson.

So `_teachable` sits beside the detectors and answers a separate question. The
detector answers *is this one*; the filter answers *is this worth showing* --
central files, the ranks a piece would actually want, one instance not five.
Conflating the two produces technically correct material nobody learns from.
After that, mining 12,000 games gives the classic pictures: an isolated pawn on
d5, a knight on d6, a hole on e6.

---

### Fourth polish: exercises, and a board for every defence

The two things still separating the lessons from a course somebody would pay
for. Both are filled from data that is **counted rather than chosen**.

**Exercises.** Every lesson had a check and none had a position with an answer.
The motif pool was deepened from four positions per motif to fourteen; the first
four stay as worked examples and the remaining ten are held back, because
setting an exercise you have just been given the answer to is not setting an
exercise. Five lessons now carry 24 of them: a board that accepts a move, a
verdict, and *Show me* if you want it. The answer arrives from the same source
as the diagram beside it -- a puzzle a human tagged and our detector confirmed.

**A tabiya for every defence.** Twelve defences described in words and not one
board. A tabiya is not a matter of opinion, so `build_tabiya.py` counts: match
each opening by ECO range, walk every library game carrying one to a target ply,
and take the position the most games passed through. All twelve resolved to
recognisable main lines --

```
Ruy Lopez            1287 of 3969   1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7
Sicilian Defence     1064 of 4641   1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6
Nimzo-Indian          159 of 2054   1.d4 Nf6 2.c4 e6 3.Nc3 Bb4 4.e3 O-O 5.Bd3 d5
```

The count ships with the diagram, which is the entire claim: "reached in 1,287
of 3,969 games" is checkable in a way "the main line runs" is not.

**34 diagrams and 24 exercises**, across fourteen lessons.

A note on the sequencing: the patch that added all this failed its own
`ast.parse` check on the server file partway through, so the client half was
never written -- and the symptom was 34 diagrams rendering with zero exercises
and no error anywhere. Writing files only after every edit validates is the
right design; noticing that a *partial* run leaves the rest unapplied is the
part that needed the DOM to say so.

---

### An audit, and the page about competing

Four things reported from actually using it, and one that was missing.

**One lesson rendered a bullet per letter.** `work=("For each library position, "
"say which…")` is not a one-item tuple -- it is one string in brackets, and the
two adjacent literals a wrapped line produces make it *look* like two items.
Nothing downstream noticed: `list()` of a string is its characters, so the page
printed `F`, `o`, `r`, `` `` , `e`… down the screen. Two lessons were affected.
The fix is four characters; the guard is the part worth keeping, because the
data is a literal and there was no reason to learn about this from a browser.
`_check_shapes()` now runs at import and names the lesson and the field.

**The drill queue did not add up.** *Due 1, New 4, Total 6* is three true
numbers that a reader sums, finds short by one, and stops trusting. The missing
one was a card the schedule was deliberately holding back, so it is now shown:
**Due now, Never seen, Scheduled later, Total**. And because spaced repetition
serves one card at a time, the page said nothing about there being a queue at
all -- hence "I'm only seeing 1 drill". It now says *card 3 of 13 waiting*.

**Patterns showed one pattern, and it was right to.** The seed corpus was six
variations of a single royal fork, by design and documented as such. Which is
honest and useless: Patterns exists to *rank* the shapes that cost you most, and
a list of one demonstrates nothing -- it reads as a page that failed to load,
which is how it was reported. The seed now carries three chess-sound patterns
with different punishments:

```
  [  ok] royal-fork       6 variants, punished by Nf6+
  [  ok] back-rank        4 variants, punished by Re8#
  [  ok] hanging-knight   3 variants, punished by Rxa5
```

`seed.py --verify` is what makes those examples rather than guesses: for each
variant the engine has to agree the position is level *before* the blunder, that
the scripted punishment is the move it would play, and that it wins. Its first
run failed the back rank four times over, for two reasons at once -- it asked
for White's punishment from a position where Black was to move, and python-chess
ignores the `#` suffix, so `Re8#` quietly parsed as *Black's* rook going to e8;
and it could not score a mate at all, because a mating move leaves a position
with no legal moves and therefore no engine lines. Both failures arrived as the
same confident nonsense, which is the argument for writing the checker before
trusting the content.

**A bad address silently rendered Home.** Now it says which page does not exist.

### Compete

Three questions that arrive the moment somebody starts taking chess seriously,
and that Orbit can answer better than a search engine *because* it holds 224,000
games.

**How rating works** — the arithmetic, live. Set two ratings and a K and it
gives the predicted score before it gives the points, because that is what a
rating is: a forecast, not a reward. Performance rating is solved on the real
curve rather than looked up in FIDE's table, which applies one number to the
*average* opponent and drifts as soon as the field is spread out. The
implementation is checked against outside answers rather than against itself:
Glickman's own worked example for Glicko-1 reproduces to the decimal
(1464.1, RD 151.4), and the Elo curve matches FIDE's published dp table to
within two points up to 80%.

**Elo, audited against the library.** The formula claims a 200-point favourite
takes 76% of the points. Orbit holds 159,019 rated games with which to check it:

```
  rating gap    games  Elo says   actual  off by
        0-25   24,437     51.8%    51.6%   -0.2
      75-100   17,470     62.3%    61.2%   -1.1
     150-200   16,753     73.3%    71.2%   -2.1
     300-500    9,987     90.9%    86.3%   -4.6
```

Close everywhere, and close *in one direction*: favourites underperform, and the
error grows with the gap. Two independent signals agree — this is also where
FIDE's own table stops tracking the pure curve and flattens. The page says all
of that, and says the confound too: these are elite games, and elite players
draw more, which pulls every band toward 50%. A number this interesting is
exactly the one to state the caveat on.

**Standings** are counted, not fetched. Peak, most recent, games and score for
every player with 25+ games in the library, which makes them checkable in a way
a scraped list is not — and labelled as *the library's record of a player*
rather than today's world ranking, which is a claim nobody here can support.
Players are merged on surname and first initial, the key chess archives are
written with; picking the display spelling by *length* rather than frequency put
"Kasparov, Garry:Crumiller, J" at the top of the list, because eighteen library
games name two people in one tag.

**Tournaments** is the one page in Orbit with no data behind it, and it opens by
saying so. It carries nothing that goes stale — no fees, no floors, no this
year's rules — and says where things vary by federation instead of picking one
and implying it is universal.

---

### The engine beside every board

The request: a move log on the main boards, the + / − value of every move from
White's side with a switch to Black's, the engine actually running, a toggle for
the engine's best moves — and all of it on the openings board, so a variation can
be tried and its score read.

Most of that already existed, in one place. Analysis had a live score, three
lines and a sweep that scored the rest of the move list; Play carried a copy of
the same code; Openings, Endgames and Study never asked the engine anything; and
Review went blank on any game imported without evaluations. So the first job was
a merge rather than a feature: one controller, `engineKit`, that every board now
mounts, giving each the same toolbar —

```
● Evaluation   ● Best moves   Lines [1][2][3][5]   Perspective [White|Black]
```

Boards for exploring — Analysis, Openings, Review — open with both switches on.
Boards where the engine's answer is the thing being tested — Play, Endgames,
Study — open with both off, one click away. Each board remembers its own.

**Scores.** Every move list carries a score against every move, as a chip shaded
like the side that is better and signed for the chosen perspective. White's side
is the convention on every chess site, Lichess included: `+1.20` is White a pawn
and a bit up. Flip to Black and every number on the page flips; the colours do
not, so a light chip always means White is ahead. The readout says what the last
move did as well as where the game stands — `Qh5 Δ −0.74` — and live `?!` `?`
`??` marks are graded on win % lost, with the thresholds served by
`/api/evalscale`: the same bands, and the same "a decided position teaches
nothing" rule, as the whole-game review. Loading 1.e4 e5 2.Bc4 Nc6 3.Qh5 Nf6??
4.Qxf7# marks Qh5 `?!`, Nf6 `??` with `#1`, and the mate `#`.

**Best moves.** One to five lines with move numbers, arrows for the top three,
hover to see a line's first move, click to play it, **Deeper** for a four-second
search.

**Openings became a board.** Any legal move extends the line, in the book or out
of it; ← → Home End walk it; **Open in Analysis** takes the line along. Every
continuation from the games and every book move carries an engine score, from one
search restricted to those moves — Stockfish's `searchmoves`, exposed as
`root_moves` on `Analyst.analyse` — rather than one search per move queued behind
the last. Each says how much win % it gives away against the engine's own choice,
and when that choice is on neither list it is shown on its own: the move the
games never tried and the book does not name is exactly the one worth seeing.

**Review** scores a game imported without evaluations as it is watched, and
draws the graph once every move has a number.

Three bugs came out of it.

1. **Old scores beside new moves.** Analysis stored scores by their place in the
   move list, so rewinding three moves and playing something different left the
   new moves wearing the old numbers. Scores are now keyed on the position — the
   first four FEN fields — which also lets a transposition share one. Checked by
   stepping back to 3.Qh5 in the game above and playing 3...g6 instead: the new
   move got its own −0.40, not the `#1` that had belonged to Nf6.
2. **Engine lines stitched together from different searches.** On the first look
   at the new toolbar, two of three lines began with e4 and a +0.28 line was
   ranked above a +0.37. When a timed search stops, Stockfish is part way through
   its next iteration, so taking each rank's deepest report on its own mixed
   depths. Every line now comes from the deepest completed iteration. Six
   searches afterwards — including a 0.1-second one that has to use the fallback
   — all returned distinct first moves in score order, and the Najdorf position
   after 6.Be3 correctly puts 6...Ng4 first. This one predates the toolbar; it was
   simply easy to miss with the lines tucked into one panel on one page.
3. **A checkmate had no score**, so the mating move sat in the list with a gap
   beside it. A finished position now scores ±10000 for mate and 0 for a draw.

---

## Stage 21 — A trainer, for whoever is using it

The first real history went in: a little over a thousand rated games. It broke
the Coach page at once. What replaced it does not know, or need to know, whose
games they are.

### Three confident pieces of bad advice

| It said | Why that was wrong |
| --- | --- |
| Work on "No tactic, just worse" | That is the label a mistake gets when no label fits. It was the biggest group because it is the leftovers. |
| The clock is the problem | Rushed mistakes cost more *each*. Only one in seventeen was rushed. |
| Study the opening you play most | Every game's mistakes were in it because every game was. |

All three came from ranking whatever was biggest. The page was also counting the
bundled demo games as the player's, and its drill accuracy came from 80 simulated
answers that earlier testing had left in the real database. Those are deleted.
The "68% solved" in Stage 19's example was never anybody's.

The rules now (`coach.py`):

- A leftover category is never advice.
- Every mistake belongs to exactly one cost — a chance missed, a blunder with
  time to think, one without, a smaller slip, a flag from a playable position —
  and costs are counted in points per hundred games.
- An opening is judged by its score against what the two ratings predicted, and
  blamed only at z ≤ −2 over at least 30 games.
- The opponents' numbers are printed beside the player's. They play at the same
  level, so they are the only honest yardstick for what is normal.

### Critical moments

A puzzle says there is something to find. A game does not, which is why people
solve puzzles hundreds of points above the level they play at. So this mixes
missed chances, natural moves that lose, and positions where nothing is going
on, says nothing about which is which, and asks *whether* before *what*.

"Something is here" needed a definition that was not a matter of taste. It is
the **stakes**: how much worse the fourth-best move is than the best. At least 12
win% is critical, at most 4 is quiet, and everything between is thrown away,
because a question with no clear answer teaches the wrong thing whichever way it
is marked.

The number alone was not enough. Eighty "quiet" positions turned out to be ones
where the last move had attacked a queen: several replies were equally good, so
the stakes were nil, and anybody at the board would have said something was going
on. `is_loud` drops them.

After the answer, `changed.py` says what the last move changed — a line opened, a
guard blocked, a new threat — from attacks and defenders alone. No engine says
whether it matters. That is the exercise.

### A path, and an hour

Four stages, ordered by what undoes what: see it in training, see it in your
games, bring won games home, understand your positions. There is no point
polishing an opening for somebody who will hang a rook on move twenty. The
targets are relative to where the player started, because one big blunder a game
is an ambition at one level and a disaster at another.

Playing days and study days take turns, and which is next depends on what was
done last rather than on the calendar, so every other day works as well as every
day. Days trained are counted by the week: a streak calls somebody who trains
every other day a failure every other day.

### Anybody's games

A profile is a name and the accounts that belong to it. Linking one is typing a
public username, looked up first so that a typo leaves nothing behind. An account
its site has marked for breaking the rules is linked but left out of the numbers
until its owner says otherwise: the mark does not say why, and a diagnosis built
on the wrong games is worse than a thin one. Someone with no account gets a
starter set of 426 positions, checked the same way as everybody else's.

Friends borrow accounts, so the latest games on any of them can be left out.
They are kept as a list of games rather than a date, so what is played next
counts without anybody having to remember to switch it back.

### Reading a history fast enough to wait for

The importer took games one at a time. `pipeline.py` runs several engines and
spends its nodes where they change an answer: 20,000 on every position, 80,000 on
the moves that pass flagged, 250,000 over five lines on the few positions that
become training. 562 games took under five minutes on a desktop.

1. **It read every game and never finished.** Each worker process was waiting on
   its own engine's thread, which was waiting for the worker. A `Finalize` hook
   closes the engine first, and `test_reading.py` exists because of it.
2. **Being polite made it several times slower.** Below-normal priority put the
   workers on the small cores. They run at normal priority and there are fewer of
   them than cores.
3. **A read stopped half way counted as complete**, so the rest was never asked
   for. Only a finished one is recorded now.

The Openings page had the same history to face and took 48 seconds: two requests
each built the whole graph, side by side, parsing every clock and comment in
every game to use the first forty plies. It is built once, from those plies only,
with one hash per position, and starts as soon as new games arrive. Under four
seconds, and the graph is identical. Starting early brought its own bug: change
two settings quickly and the build begun after the first one was kept as the
answer to both. Every graph is now stamped with the games it was built from, and
one that is out of date before it is finished is built again.

### Also this stage

- **Review opens with the engine's opinion hidden.** Say where the game turned
  and who stood better, then look.
- **Fifteen new cards a day.** Hundreds of unseen cards had been burying the ones
  that were due.
- **Endings, Study games and reviews are saved.** Nothing outside Drills used to
  be, so nothing outside Drills could be seen to improve.
- **Study could be won by not playing.** "Show me" counted as a move chosen at no
  cost, so clicking it through a whole game scored a perfect 0% given away. Shown
  moves are not counted, and a game can be stopped early with its score kept.
- **A set of old positions did not count as today's set**, because only first
  answers were counted. From the second day on, every set has old positions in it.
- **Paste PGN announced that nothing had been imported while importing.** It read
  the job as if it were the result.
- **The quick start could wipe a history.** Its third step was
  `seed.py --reset`, which emptied the tables rather than clearing its own
  examples: harmless on day one, and on any later day the end of every game and
  every card's schedule. It now touches nothing it did not make, and a test runs
  it twice over real data.
- **Primary buttons failed contrast in the light theme**, 3.5:1 where text needs
  4.5. The dark text was hard-coded; it uses the page colour now.

---

## Design decisions worth remembering

| Decision | Why |
| --- | --- |
| Threshold on win probability, never centipawns | 200cp at +0.1 is catastrophic; at +9.0 it is nothing |
| Separate time failures from knowledge failures | Eight seconds left is a reflex, not a gap in understanding |
| Key positions, not move orders | A transposition is the same thing and should pool |
| Blame the setup, not the symptom | The fork is not the lesson; the move four plies earlier is |
| Grade drills two ways | One clearly-best move should not make every other saving move a "blunder" |
| Label every mistake, including boring ones | Keeping only tactical errors misrepresents where the rating goes |
| Long work belongs on a thread | Mining a hundred games takes minutes; a request cannot wait |
| Draw your move before asking for the reply | Otherwise the wait reads as the app hanging |
| Show the punishment, do not just name it | Watching the knight arrive beats reading "royal fork" |
| Sessions die; boards should not | Restarting to pick up an engine should not kill open tabs |
| The number on screen outranks the sweep | One engine, one process: filling in old plies must never delay the position you are looking at |
| Positive is always White | Whoever is to move, `+0.40` means the same thing — the convention people read without thinking |
| Fetch a collection, don't query a service | A grandmaster's games are worth having offline; an explorer that needs the network on every click is not |
| Check a curated list against the data | A roster of remembered surnames fetches fifteen of sixteen and never says which one it dropped |
| Grade the shortlist, not just the move | Three different failures produce the same wrong move; only the shortlist separates them |
| Play the endgame out, don't score it | Without tablebases an engine keeps a material bonus in dead-drawn positions; a result is proof and an evaluation is not |
| Never render behind a database read | A status call that waits on an import turns a background download into a frozen window |
| "Not what they played" is not "worse" | Often it is a second good move, and saying otherwise teaches something false |
| Mine the examples, don't write them | Two independent sources agreeing beats one written from memory -- which had already been wrong three times in eleven |
| Say what you cannot say | A coach with an opinion on everything is worth less than one that names the evidence it is missing |
| Three things, not nine | A ranked list long enough to be complete is short enough to be ignored |
| Teach in the order that works | Openings are what gets asked for and the least load-bearing thing below master level |
| Audit a curriculum, do not reread it | Counting topic mentions found a course with no lesson on king activity; three re-reads had not |
| A course needs positions | Prose about a hole is a lesson about the word, not the thing |
| Key a score on the position, never on its place in a list | A list index outlives the move it described; a position cannot |
| Take engine lines from one completed iteration | Mixing depths put one move on two lines and ranked +0.28 above +0.37 |
| State the prediction with its track record | Elo says 90.9% at a 300-point gap; the library says 86.3%. Printing one without the other is where confident nonsense comes from |
| A demo that shows one of something demos nothing | A Patterns page that ranks by damage needs more than one pattern, or it reads as broken |
| Count the tabiya, do not pick it | "Reached in 1,287 of 3,969 games" is checkable; "the main line runs" is not |
| Correct is not the same as instructive | "A hole on d2" is true and teaches the wrong idea of what a hole is for |
| A hint that shows the move is just the answer | Two graduated steps, and a hinted pass returns sooner |
| Say what is not detected | 14 of 39 glossary terms are found automatically; the rest say so |
| Rank by cost, not by size | The biggest group is the leftovers, or simply whatever gets played most |
| Count each mistake once | A missed chance is also a blunder; counted twice, it will always be the advice |
| Compare with the opponents | They play at the same level, so they are what normal looks like |
| Two rates or none | "Found" and "false alarms" can each be made perfect by always giving the same answer |
| Drop the unclear positions | A question with no clear answer teaches the wrong lesson whichever way it is marked |
| Count days, not streaks | Every other day is a good habit, and a streak calls it a broken one |
| Never test on somebody's record | Eighty simulated answers became a real person's accuracy; `ORBIT_DB` points a test at a copy |

## Considered and rejected

- **Training our own NNUE.** Stockfish ships with weights and is stronger than
  anything we would produce. The app needs an oracle, not a bespoke one.
- **Reproducing AlphaZero.** Leela's self-play loop is thousands of GPU-months.
  Studying it is worthwhile; reproducing it solo is not.
- **"Best scoring line"** in the opening explorer — incoherent, see Stage 6.
- **Verifying every mining candidate at high depth** — measured, changed no
  verdicts, tripled import time.
- **Dressing the PGN export up as a puzzle file** — we do not store a proven
  best line, so calling it a solution would claim more than the data supports.

---

## Backlog

Roughly in the order worth doing.

### Likely worth it

- **Putting it on the internet.** Orbit handles several people on one computer.
  A public site also needs logins, proof that an account belongs to whoever
  links it, results kept somewhere better than one single-writer file, and
  engines for more than one reader at a time. Lichess offers sign-in with
  exactly that proof; Chess.com would need another way.
- **More endgames, and mined ones.** Eleven theoretical positions is a start,
  not a syllabus -- opposite-coloured bishops, rook and two pawns, Vancura, and
  the minor-piece endings are all missing. Beyond that, the master library now
  holds 38,000 games full of real endgames the miner could pull practice
  positions from. Syzygy tablebases would also let the verifier prove results
  instead of playing them out.
- **Explain in words, everywhere else.** The endgame library is written in
  sentences and it is the only part of the app that is. Every motif still has a
  one-line label and no prose; a drill that said *why* the fork was there, and
  named the principle, would teach something transferable.
- **Check the path against results.** Its targets are judgement, not
  measurement. A few months of somebody's games would show whether meeting one
  actually moves a rating.

- **Find a way to check `overloaded_defender`.** It is the only detector with
  no Lichess theme to score against, and it prints on 6.3% of positions — the
  same frequency that turned out to be a warning sign for the relative pin.
  Lichess's `deflection` is the nearest concept and agrees 6.7% of the time,
  but without base rates that number means nothing. Hand-labelling 200 of its
  own hits would settle it.
- **`hanging_piece` at 20.3% confirmed** is the weakest label that *can* be
  checked. Its own theme is still the most common tag on those puzzles
  (20.3% against kingsideAttack's 14.3%), so it is finding something real; the
  question is whether it should defer to the attack more often than it does.
- **A book-vs-you column in the opening explorer.** The Book panel and the
  Continuations table sit one above the other showing the same kind of thing:
  what follows from here in theory, and what followed in your games. Merging
  them would show at a glance which main lines you have never played.
- **Maia sparring.** Human-calibrated bots lose the way people lose, so wins
  teach something transferable. Stockfish at reduced strength does not.
- **Opening repertoire drilling** against what your rating band actually plays,
  using the Lichess opening explorer API — so you drill the lines you face
  rather than the lines theory says matter.
- **Setup-position drills.** Currently you drill the tactic and the setup is
  shown in the reveal. Drilling the setup directly needs looser grading, because
  the inferior move there is not yet tactically losing.

### Speculative

- **Unsupervised clustering of the unnamed residual.** Positions where a big
  swing fires but no known motif matches — cluster by feature vector, check
  whether clusters correlate with damage, name the coherent ones. Deferred since
  the original design because it is research rather than engineering and may
  produce nothing usable. The named-pattern layer carries most of the value.
- **Tablebase endgame drills.** Syzygy gives perfect play for ≤7 pieces; score
  on distance-to-conversion rather than move matching.
- **Lichess study importer.**
- **A `Docs` view inside the app** rather than a separate page.

### Known limitations

- Chess.com exports carry no evaluations at all, so those games always need a
  local engine.
- The precursor search only handles geometric preconditions (forks, alignments,
  loose pieces, luft). The engine-driven "when did my safe options collapse"
  fallback is written but not wired into the mining path.
- Opening names cover games from the standard starting position only.
- The corpus is single-writer; two Orbit instances cannot share one database.
- Detector precision is measured against Lichess puzzle themes, which are not
  exhaustive — a real fork that the tagger did not lead with counts against us.
  Every precision figure in Stage 10 is therefore a floor, and the last
  fractions of it cannot be optimised against this oracle.
- Book continuations are ranked by how many named lines descend from a move,
  which is a proxy for theoretical weight, not for how often the move is played.
  It has no game counts behind it.
- `overloaded_defender` has no Lichess theme, so nothing in the validation loop
  can confirm or refute it.
- About 40% of mistakes produce no named motif and fall through to the
  material-loss and king-exposure fallbacks. That is by design — a wrong name is
  worse than no name — but it does mean the pattern layer explains a minority of
  what it finds.

---

## Suggested next steps

If picking this up cold, in this order:

1. **Link your accounts and train for two weeks without changing anything.** What
   you notice while actually training will be better direction than anything on
   this backlog.
2. **Then look at "Is it working?"** Twenty games in, it says whether the targets
   and the order of the path are right for you.
3. **Re-run `python scripts/validate_motifs.py --short-only --limit 15000`
   after any detector change.** It takes about two minutes and it has now caught
   three "fixes" that changed nothing and one that made things worse. Do not
   trust a detector edit that has not been through it.
