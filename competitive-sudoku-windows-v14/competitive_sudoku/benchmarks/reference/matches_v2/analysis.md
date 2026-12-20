# Team 26 A2 v2 match results

[Download all 100 simulator transcripts](transcripts.zip). The filenames below refer to files inside the archive.

**A2 v2 won 92 of 100 games, including 19 of 20 against A2 v1.** There were eight losses and no draws. V2 won both seats against v1 on nine of ten openings. Its mean advantage against v1 was 23.50 points.

## Results by opponent

Records show v2 wins and losses. Each opponent played twice on each of ten 9×9 openings, once in each seat. Mean margin is v2's score minus its opponent's score.

| Opponent | V2 first | V2 second | Combined | Win rate | Mean margin | Openings won in both seats |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | 10–0 | 9–1 | 19–1 | 95% | +20.80 | 9/10 |
| E2 | 9–1 | 7–3 | 16–4 | 80% | +15.45 | 7/10 |
| A2 v1 | 9–1 | 10–0 | 19–1 | 95% | +23.50 | 9/10 |
| V1 search control | 9–1 | 9–1 | 18–2 | 90% | +21.30 | 8/10 |
| Greedy | 10–0 | 10–0 | 20–0 | 100% | +32.40 | 10/10 |
| **Overall** | **47–3** | **45–5** | **92–8** | **92%** | **+22.69** | **43/50** |

V2 swept 43 opening pairs, split six and lost both games in one pair. The [paired scores](opening_pairs.csv) place the two seat assignments side by side.

## Where v2 scored

V2 trailed in 78 games with 20 squares left and won 72 of them. Across all games it scored 1,903 points to its opponents' 132 over the final five placements. That 1,771-point advantage accounts for 78% of its total winning margin of 2,269 points.

**Access to the remaining squares mattered.** V2 made all five final placements in 79 games. It won all 90 games where the opponent had to pass and lost all six where v2 had to pass. The four games without passes split 2–2. A pass occurs when no empty square is accessible to the player.

**The clearest comparison is the direct match with v1.** The bundled v1 source matches the previous agent byte for byte. V2 won 19–1 even though v1 had zero solver rejections. V1 had to pass in 19 of those games, while v2 never did. The matches measure all v2 changes together, so they cannot isolate how much each change contributed.

## Comparison with the first run

The previous run used the empty board throughout. V2 played that opening and nine scoreless positions with 4 to 20 squares filled. These historical figures provide context. The schedules differ, and games that share an opening can be correlated.

| Shared opponent | V1 wins–draws–losses | V2 wins–draws–losses | V1 mean margin | V2 mean margin |
| --- | ---: | ---: | ---: | ---: |
| A1 | 3–1–16 | 19–0–1 | −11.00 | +20.80 |
| V1 search control | 13–0–7 | 18–0–2 | +10.00 | +21.30 |
| Greedy | 17–0–3 | 20–0–0 | +22.00 | +32.40 |

Against A1, the [first run](../matches/analysis.md) showed a 218-point deficit over the final five placements combined. V2 outscored A1 345–24 over the same stage, a 321-point advantage. V2 also won the two empty-board games against A1, 34–9 and 28–14.

## All eight losses

Scores are v2 first. The margin with five squares left shows which games slipped away late. Each match number is followed by its transcript filename.

| Match | Opponent | Opening | V2 seat | Margin with five left | V2 passes | Final score |
| ---: | --- | --- | --- | ---: | ---: | ---: |
| 4 (`team26_A2_control-01.txt`) | Control | Empty | First | −8 | 3 | 11–31 |
| 7 (`team26_E2-02.txt`) | E2 | Empty | Second | −5 | 23 | 9–31 |
| 27 (`team26_E2-06.txt`) | E2 | 02 | Second | −2 | 19 | 11–30 |
| 33 (`team26_A2_v1-07.txt`) | A2 v1 | 03 | First | −11 | 0 | 20–25 |
| 39 (`team26_A2_control-08.txt`) | Control | 03 | Second | +10 | 4 | 20–25 |
| 62 (`team26_E2-13.txt`) | E2 | 06 | First | −6 | 0 | 21–27 |
| 67 (`team26_E2-14.txt`) | E2 | 06 | Second | +4 | 3 | 22–26 |
| 96 (`team26_A1-20.txt`) | A1 | 09 | Second | −10 | 2 | 14–27 |

**Review E2 first.** On [opening 06](../../openings/start-06.txt), E2 won from both seats. In match 67, v2 led 22–11 with three squares left. It had to pass on every remaining turn, giving E2 seven, one and seven points. Matches 7 and 27 show an earlier loss of access. V2 led 9–6 and 11–7 at its first forced pass, then never placed another digit in either game.

## Verification and files

Ran `python -m benchmarks.matches` from 19 December 2026 at 19:20:25 to 20 December at 01:40:51 Amsterdam time, approximately 6 h 20 min. The official simulator used rows mode and three seconds per turn. The process exited with code 0 and no standard error output.

- Verified all ten starting boards and all 100 scheduled seat assignments. The transcripts contained 100 distinct move sequences. Replaying all 7,020 new placements confirmed access, Sudoku constraints, rewards, cumulative scores and outcomes. Every board was completed.
- The solver rejected two of v2's 4,114 proposals (0.049%), both on opening 04. V2 won match 43 (`team26_A2_v1-09.txt`) and match 50 (`greedy_player-10.txt`). Rejections score zero and consume a turn. Neither side made an invalid move or missed a proposal.
- [Per-game analysis](scores.csv) records scores, passes, rejections and endgame margins. The columns for 61, 76, 79 and 80 filled squares include any initial placements. The last-five and last-twenty columns count points over accepted placements. First-pass columns give the number of filled squares at the first forced pass. Blank means no pass.
- The runner saved [game results](games.csv), [summary and descriptive Wilson intervals](summary.csv) and the [run log](run.log).
