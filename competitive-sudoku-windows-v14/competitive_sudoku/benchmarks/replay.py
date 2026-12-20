"""Time the actual v2 entry point on the four recorded A1 regression cases."""

import csv
from pathlib import Path
from time import perf_counter

from competitive_sudoku.sudoku import Move, parse_game_state
from team26_A2.sudokuai import SudokuAI

CASES = (
    ("before-rejection", 1, 72, "(6,0) -> 5"),
    ("after-rejection", 1, 73, "(3,0) -> 6"),
    ("territory", 2, 62, "(0,2) -> 6"),
    ("corner", 2, 68, "(2,0) -> 4"),
)


def main():
    root = Path(__file__).resolve().parent
    rows = []
    for case, game, placements, previous in CASES:
        state = parse_game_state((root / "positions" / (case + ".txt")).read_text(), "rows")
        before = str(state)
        agent = SudokuAI()
        start = perf_counter()
        agent.compute_best_move(state)
        seconds = perf_counter() - start
        r, c, value = agent.best_move
        chosen = Move((r, c), value)
        if str(state) != before or chosen not in agent.generate_moves(state, for_root=True):
            raise RuntimeError(f"Invalid replay result for {case}")
        print(f"{case:18} {previous}  =>  {chosen}   {seconds:.4f}s")
        rows.append(dict(case=case, a1_game=game, placements=placements,
                         v1_move=previous, v2_move=str(chosen), elapsed_s=round(seconds, 6)))
    output = root / "results/replay_v2.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
