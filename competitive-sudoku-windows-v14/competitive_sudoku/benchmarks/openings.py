"""Rebuild the nine fixed, scoreless openings used by the paired matches."""

from pathlib import Path
from random import Random

from competitive_sudoku.sudoku import Move, parse_game_state

EMPTY = Path("boards/empty-3x3.txt")
OPENINGS = (EMPTY,) + tuple(Path(f"benchmarks/openings/start-{n:02d}.txt") for n in range(1, 10))


def opening(index):
    state = parse_game_state(EMPTY.read_text(), "rows")
    if not index:
        return state
    random = Random(2600 + index)

    def permutation():
        return [3 * band + r for band in random.sample(range(3), 3)
                for r in random.sample(range(3), 3)]

    rows, cols = permutation(), permutation()
    digits = random.sample(range(1, 10), 9)
    for _ in range(2 + 2 * index):
        # Choose a reachable square that doesn't complete a scoring region.
        eligible = []
        for r, c in state.player_squares():
            units = ([(r, x) for x in range(9)], [(x, c) for x in range(9)],
                     [(r // 3 * 3 + x, c // 3 * 3 + y) for x in range(3) for y in range(3)])
            if all(sum(state.board.get(cell) == 0 for cell in unit) > 1 for unit in units):
                eligible.append((r, c))
        r, c = random.choice(eligible)
        # All digits come from the same complete, permuted Sudoku solution.
        value = digits[(rows[r] * 3 + rows[r] // 3 + cols[c]) % 9]
        state.board.put((r, c), value)
        state.occupied_squares().append((r, c))
        state.moves.append(Move((r, c), value))
        state.current_player = 3 - state.current_player
    return state


if __name__ == "__main__":
    for index, path in enumerate(OPENINGS[1:], 1):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(opening(index)), encoding="utf-8")
