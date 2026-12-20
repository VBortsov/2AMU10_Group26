# Team 26 A2 v2 experiments

Use Python 3.10 or later. From the repository root, change to
`competitive-sudoku-windows-v14/competitive_sudoku` before running these commands.
No additional packages are needed.

## Saved experiments

New runs write to `benchmarks/results/`, which Git ignores. The verified runs
in [reference/](reference/) stay separate so they do not affect resuming a new batch.

- [V1 matches](reference/matches/analysis.md) cover 60 games starting on an empty board.
- [V2 matches](reference/matches_v2/analysis.md) cover 100 games with paired starts.
  Both folders include CSVs and a ZIP of the original simulator transcripts.
- [Search measurements](reference/search/) include the original v1 experiment and
  two v2 checks. In `v2_search_check.csv`, the A1 recursion and v2 search both
  use v2 candidates and evaluation. Fixed runs stop at depth 4. Timed runs
  allow three seconds. In `v2_late_check.csv`, the specialised solver records
  elapsed time to each completed pass instead of a regular depth counter.
- [Mac replays](reference/replay_v2.csv) and [Windows replays](reference/replay_v2_windows.csv)
  record the moves selected on four saved positions.

The submission [team26_A2.zip](../team26_A2.zip) contains the unchanged A1 and
the v2 agent. The experiment code and opponents are separate.

## Local checks

```sh
python -m unittest discover -s tests -v
python -m benchmarks.replay
python -m benchmarks.search --output benchmarks/results/new-run
```

The replay command checks the current agent against four positions from A1
games 1 and 2 in the first batch. All coordinates are zero-based. The first
two positions are immediately before placement 73 and after A1's rejection.
The territory and corner positions follow placements 62 and 68 in game 2.
Replayed choices are diagnostics. They do not predict a match win rate.

The `benchmarks.search` command reproduces the original search experiment using
the frozen `team26_A2_v1` package. The original CSVs in `reference/search`
were collected on macOS arm64 with Python 3.13.5.

| Variant | Enabled search features |
| --- | --- |
| S0 | A1 search using A2's candidates and E2 |
| S1 | Previous root move, immediate points, cutoff history and incremental region counts |
| S2 | S1 with a per-turn transposition table and cached move ordering |
| S3 | S2 with aspiration windows and full-window retries. This was the v1 default. |

The opening uses the supplied empty 9×9 board in rows mode. The middle and late
fixtures contain 39 and 64 placements from one reproducible game. Starting with
Python's `Random(26)`, choose a square from `state.player_squares()` each turn
and play the digit `1 + (3 * row + row // 3 + col) % 9`. This keeps the
positions consistent with a complete grid. Both fixtures contain the move history.

The default experiment rotates the four variants over five repetitions for each
position. A zero budget denotes an untimed search through depth 4. Timed runs
use independent one- and three-second limits. The benchmark checks equal scores
at shared completed depths and allows ties between moves.

- `depths.csv` records work done at each completed depth including retries.
  `depth_s` is the iteration cost and `elapsed_s` is cumulative.
- `runs.csv` records the last completed depth and the total work, including any
  unfinished iteration. Compare equal-depth runs when measuring work saved.
- `medians.csv` groups the runs by position, time budget and variant.
- `leaves` counts actual evaluations. `tt_hits` counts matching-depth entries.
  `tt_cutoffs` counts immediate returns from those hits. `cutoffs` counts
  alpha-beta breaks in the move loop.

The simulator supplies no time limit to the agent. Only the local benchmark
uses a clock deadline. In play, the simulator takes the most recent proposal.

## Windows matches

In the directory containing `simulate_game.py`, double-click
`run_windows_matches.cmd` to
start or resume. The launcher checks the supplied oracle, then runs the
official simulator at three seconds per turn. Allow roughly six to seven
hours. To preview the schedule or start the same batch from PowerShell, use

```powershell
python -m benchmarks.matches --dry-run
python -m benchmarks.matches
```

The runner calls the same `play_game` function as the supplied match script.
It saves each finished game under `benchmarks/results/matches_v2`. Re-run the same
command to resume a stopped batch. Use a fresh `--output` directory after
changing agents or time controls. The 100 games compare v2 against A1,
the original standalone E2, frozen A2 v1, the v1 search control and Greedy.
Each opponent faces v2 twice on each of ten 9×9 openings with the seats
swapped. Each pair starts from the same board. The first pair starts empty.
The other nine begin with 4, 6, …, 20 legal placements, even turns and no
points. Run `python -m benchmarks.openings` to regenerate the fixed positions.

To run only A1 and E2, pass `--opponents team26_A1 team26_E2`. The optional
`--empty-only` schedule uses the tournament opening throughout and saves into
`benchmarks/results/empty_v2`. Use a separate output directory for a trial run.

- `games.csv` records openings, results, point margins, passes, oracle
  rejections, invalid moves and missing proposals. The sequence column
  fingerprints the moves so identical games can be counted separately.
- `summary.csv` gives wins, draws, losses and Wilson 95% intervals by opponent
  and starting seat, plus the number of openings and distinct games. Win
  rate is wins divided by all games, including draws. Treat intervals as
  descriptive because games sharing an opening can be correlated.
- Per-game text logs contain simulator transcripts.

Only `team26_A1` and `team26_A2` belong in the submission archive.

## Search limits

The general search keeps A2's root proposals separate from simulated
opponent attempts. It includes up to two proven rejections at most nodes
and expands more alternatives in small endings. It does not call the oracle.
The specialized search handles up to 20 empty cells with forced digits.
With 12 or fewer it can also track up to 16 different Sudoku completions and
the opponent's rejected replies. Larger forced endings first search accepted
placements, then try a second pass including rejections. That result replaces
the first only if it finishes within 120,000 cached positions and the turn
is still running. All other positions use iterative deepening.
