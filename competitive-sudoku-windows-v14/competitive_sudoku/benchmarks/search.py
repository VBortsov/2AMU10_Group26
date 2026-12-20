"""Reproduce the original S0–S3 comparison against the frozen first version."""

import argparse
import csv
import math
from copy import deepcopy
from itertools import groupby
from pathlib import Path
from statistics import median
from time import monotonic
from unittest.mock import patch

from competitive_sudoku.sudoku import parse_game_state
from team26_A1 import alpha_beta as original
from team26_A2_v1.alpha_beta import Search, SearchStats, SearchTimeout
from team26_A2_v1.sudokuai import SudokuAI

ROOT = Path(__file__).resolve().parents[1]
POSITIONS = {
    "early": ROOT / "boards/empty-3x3.txt",
    "middle": ROOT / "benchmarks/positions/middle.txt",
    "late": ROOT / "benchmarks/positions/late.txt",
}
VARIANTS = ("S0", "S1", "S2", "S3")


def control_iterations(ai, state, moves, stats, deadline, max_depth):
    """Instrument the actual A1 recursion in this process only, on a private copy."""
    position = deepcopy(state)
    choices = original._ordered_moves(ai, position, moves)
    recurse = original._alpha_beta

    def counted(ai, pos, depth, alpha, beta, moves=None, passed=False):
        if deadline is not None and monotonic() >= deadline:
            raise SearchTimeout
        stats.nodes += 1
        score, choice = recurse(ai, pos, depth, alpha, beta, moves, passed)
        if choice is not None and score >= beta:
            stats.cutoffs += 1
        elif choice is None and (depth == 0 or passed or pos.board.empty not in pos.board.squares):
            stats.leaves += 1
        return score, choice

    limit = position.board.squares.count(position.board.empty)
    if max_depth is not None:
        limit = min(limit, max_depth)
    with patch.object(original, "_alpha_beta", counted):
        for depth in range(1, limit + 1):
            value, best = counted(ai, position, depth, -math.inf, math.inf, choices)
            if deadline is not None and monotonic() >= deadline:
                raise SearchTimeout
            choices.remove(best)
            choices.insert(0, best)
            yield depth, value, best[0]


def run(state, variant, budget, max_depth):
    """Return completed depths and total work, including any interrupted iteration."""
    ai, stats = SudokuAI(), SearchStats()
    start = monotonic()
    deadline = start + budget if budget else None
    moves = ai.generate_moves(state, for_root=True)
    if len(moves) < 2:
        raise ValueError("A benchmark needs at least two root moves")
    if variant == "S0":
        iterations = control_iterations(ai, state, moves, stats, deadline, max_depth)
    else:
        search = Search(ai, state, use_table=variant in ("S2", "S3"), stats=stats, deadline=deadline)
        iterations = search.iterations(moves, aspiration=variant == "S3", max_depth=max_depth)

    completed = []
    previous_time = start
    previous = vars(SearchStats())
    try:
        for depth, score, move in iterations:
            now = monotonic()
            delta = {k: v - previous[k] for k, v in vars(stats).items()}
            completed.append(dict(depth=depth, value=score, move=str(move),
                                  depth_s=round(now - previous_time, 6),
                                  elapsed_s=round(now - start, 6),
                                  nodes_per_s=round(delta["nodes"] / (now - previous_time)),
                                  **delta))
            previous_time, previous = now, vars(stats).copy()
    except SearchTimeout:
        pass
    elapsed = monotonic() - start
    last = completed[-1] if completed else {}
    total = dict(depth=last.get("depth", 0), move=last.get("move", str(moves[0])),
                 elapsed_s=round(elapsed, 6), nodes_per_s=round(stats.nodes / elapsed),
                 **vars(stats))
    return completed, total


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def summarize(runs):
    def group(row):
        return row["stage"], row["budget_s"], row["variant"]

    metrics = ["depth", "elapsed_s", "nodes_per_s", *vars(SearchStats())]
    for (stage, budget, variant), rows in groupby(sorted(runs, key=group), group):
        rows = list(rows)
        yield dict(stage=stage, budget_s=budget, variant=variant, repetitions=len(rows),
                   **{k: median(r[k] for r in rows) for k in metrics})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--budgets", type=float, nargs="*", default=[1, 3],
                        help="Timed searches in seconds. Supply no values for fixed depth only.")
    parser.add_argument("--depth", type=int, default=4, help="Depth for the separate untimed runs")
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks/results/search")
    args = parser.parse_args()
    if min(args.repeats, args.depth) <= 0 or any(b <= 0 or not math.isfinite(b) for b in args.budgets):
        parser.error("Use positive repetitions, depth and budgets")
    args.output.mkdir(parents=True, exist_ok=True)
    depths, runs, values = [], [], {}
    for stage, path in POSITIONS.items():
        state = parse_game_state(path.read_text(), "rows")
        for budget in [0, *args.budgets]:
            for repeat in range(1, args.repeats + 1):
                # Rotate variant order to distribute warm-up and clock effects.
                offset = (repeat - 1) % len(VARIANTS)
                for variant in VARIANTS[offset:] + VARIANTS[:offset]:
                    details, total = run(state, variant, budget, None if budget else args.depth)
                    meta = dict(stage=stage, budget_s=budget, repeat=repeat, variant=variant)
                    for row in details:
                        key = stage, row["depth"]
                        expected = values.setdefault(key, row["value"])
                        if not math.isclose(expected, row["value"], abs_tol=1e-10):
                            raise AssertionError((meta, row, expected))
                        depths.append({**meta, **row})
                    runs.append({**meta, **total})
                print(f"{stage} {budget or 'fixed'} {repeat}/{args.repeats}", flush=True)
            write_rows(args.output / "depths.csv", depths)
            write_rows(args.output / "runs.csv", runs)
            write_rows(args.output / "medians.csv", list(summarize(runs)))


if __name__ == "__main__":
    main()
