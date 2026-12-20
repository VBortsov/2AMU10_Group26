# Team 26 A2 v1 match results

[Download all 60 simulator transcripts](transcripts.zip). The filenames below refer to files inside the archive.

**A2 won 33, drew 1 and lost 26 of 60 games (55% wins).** A2 had a winning record against greedy and the search control. A1 was its toughest opponent. Across the 20 A1 games, A2 trailed by just two points in total with five squares left in each game. A1 then outscored it 265–47 over those final placements.

## Results by opponent

Records are wins–draws–losses from A2's perspective. Win rate includes draws in the denominator. The margin is A2's score minus its opponent's score, averaged over the games.

| Opponent | All games | A2 first | A2 second | Win rate | Mean margin | Distinct sequences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `team26_A2_control` | 13–0–7 | 10–0–0 | 3–0–7 | 65% | +10 | 7 of 20 |
| `team26_A1` | 3–1–16 | 0–0–10 | 3–1–6 | 15% | −11 | 8 of 20 |
| `greedy_player` | 17–0–3 | 8–0–2 | 9–0–1 | 85% | +22 | 20 of 20 |
| **Overall** | **33–1–26** | **18–0–12** | **15–1–14** | **55%** | **+7** | **35 of 60** |

## What decided the games

**Control.** The [control](../../../team26_A2_control/sudokuai.py) uses A2's candidate generation, fallback move and E2 evaluation with A1's search. All ten games with A2 starting followed the same sequence (`team26_A2_control-01.txt`) to a 30–10 win. A2 won only three games when moving second. The 65% result is promising for this setup, but the repeated opening and strong seat effect limit what it tells us about search strength on other boards.

**A1.** A1 took the last seven-point square 19 times. A2 was already behind before that move in all 16 losses. In six games as second player, A2 led 13–11 with two empty squares. A1 scored seven, A2 had to pass, and A1 scored another seven to win 25–13. Match 5 (`team26_A1-02.txt`) and match 23 (`team26_A1-08.txt`) show the two distinct sequences that produced this ending.

**Greedy.** A2 led after 80 placements in all 20 games. Its three losses came when greedy took the last square and erased leads of four, six and one point in match 9 (`greedy_player-03.txt`), match 12 (`greedy_player-04.txt`) and match 27 (`greedy_player-09.txt`).

**Access to squares.** A2 lost all 14 games where it had to pass and won all 27 where its opponent had to pass. In the 19 games with no passes, A2 went 6–1–12. A pass occurs when a player has no accessible empty square. It is separate from a rejected move or failure to propose a move.

## A recurring decision against A1

Matches 5, 17, 23, 35, 41 and 47 reached the same position after 68 placements. A2 trailed 8–9. On placement 69, A2 put 4 at `(2,0)` using the simulator's zero-based coordinates. A1 put 2 at `(8,0)`, the bottom-left corner. A1 now owned every square adjacent to `(7,0)` and could save it for the last turn.

A2's move generator included the corner when I reconstructed the position. With all 13 remaining digits forced, I evaluated the remaining choices of square by exhaustive minimax, allowing forced passes and only placements that preserve a solution. Two independent calculations agreed. Against optimal replies, A2 could guarantee a margin of −10 by taking the corner, compared with −18 for the move played. The actual margin was −12. In this model, all nine candidates still lose. To look for a winning alternative, review A2's earlier decisions while it still had access to the lower-left area.

## Verification and scope

Ran `python -m benchmarks.matches` on 19 December 2026 from 14:02:50 to 18:23:44 Amsterdam time (4 h 20 min 54 s). The official simulator used the empty 9×9 board in rows mode, three seconds per turn, and alternating starts for each opponent.

- The process exited with code 0 and wrote no standard errors. All 60 scheduled matchups had a transcript and a result. Replaying all 4,860 placements confirmed square access, Sudoku constraints, rewards, cumulative scores and outcomes. Every board was filled. Neither side made an invalid move or missed a proposal.
- The solver rejected 1 of 2,665 A2 proposals (0.04%), in match 3 (`greedy_player-01.txt`). It rejected 0 control, 121 A1 and 152 greedy proposals. A rejection leaves the board unchanged, scores zero and consumes the turn.
- The table counts every scheduled game. Distinct sequences compare the full ordered moves and passes within each opponent and starting seat, including rejected proposals. Repeated games limit the independent evidence behind the benchmark's Wilson intervals. For example, the control's nominal 95% interval spans 43.3% to 81.9%.

## Files

[Per-game scores](scores.csv) include score margins after 76, 79 and 80 placements, passes, scoring moves and transcript names. `match` is the overall run order, and `game` is the number within that opponent. `sequence_first_match` identifies the first occurrence of a sequence and `sequence_games` counts all occurrences.

The benchmark also saved the [original outcomes](games.csv), [summary and intervals](summary.csv) and [run log](run.log).
