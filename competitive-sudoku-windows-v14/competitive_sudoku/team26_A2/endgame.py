"""Search remaining squares directly once Sudoku propagation fixes their digits."""

from __future__ import annotations

from copy import copy

from .move_generation import POINTS, build_candidate_state, propagate


MAX_EMPTY = 20
DETAILED_EMPTY = 12
MAX_SOLUTIONS = 16
MAX_ENTRIES = 250_000
REFINEMENT_ENTRIES = 120_000
INF = float("inf")


class _RefinementLimit(Exception):
    """Keep the completed placement search if the larger reply tree is too big."""


def _solutions(geo, candidates, squares):
    """Enumerate a small unresolved ending. Never use a partial solution set."""
    ok, _, masks, grid = propagate(candidates, squares, geo)
    if not ok:
        return
    if 0 not in grid:
        yield grid
        return
    if squares.count(0) > DETAILED_EMPTY:
        return
    cell = min((i for i, v in enumerate(grid) if not v), key=lambda i: masks[i].bit_count())
    options = masks[cell]
    while options:
        bit = options & -options
        options ^= bit
        branch = masks.copy()
        branch[cell] = bit
        yield from _solutions(geo, branch, grid)


def prepare(state, *, detailed=False):
    board = state.board
    count = board.squares.count(board.empty)
    if not 1 < count <= MAX_EMPTY:
        return None
    geo, candidates, *_ = build_candidate_state(state)
    solutions = []
    for grid in _solutions(geo, candidates, board.squares):
        solutions.append(grid)
        if len(solutions) > MAX_SOLUTIONS:
            return None
    if not solutions:
        return None
    return Endgame(state, geo, candidates, solutions, detailed=detailed)


def refine_replies(state, moves):
    """For larger fixed endings, only publish the second pass if it finishes."""
    solver = prepare(state, detailed=True)
    if solver is None:
        return None
    best = None
    try:
        for value, move in solver.improvements(moves):
            if value is not None:
                best = move
    except _RefinementLimit:
        return None
    return best


class Endgame:
    """Cache future point differences. Prior scores are constant at the root.

    With fixed digits, successive placements depend only on remaining cells
    and the two sets of accessible cells. Small endings also retain the exact
    local digit choices and compatible solutions to model rejected replies.
    """

    def __init__(self, state, geo, candidates, solutions, *, detailed=False):
        board = state.board
        self.board = board
        player = state.current_player
        self.margin = state.scores[player - 1] - state.scores[2 - player]
        cells = [i for i, v in enumerate(board.squares) if v == board.empty]
        self.remaining = (1 << len(cells)) - 1
        self.table = {}
        self.older = {}
        self.bounded = detailed and len(cells) > DETAILED_EMPTY

        def access(who):
            position = copy(state)
            position.current_player = who
            squares = position.player_squares()
            if squares is None:
                return set(cells)
            return {board.square2index(sq) for sq in squares}

        ours, theirs = access(player), access(3 - player)
        exclusive = sum(1 << i for i in ours ^ theirs)
        # Low bits are visited first. Prefer cells that open or close routes
        # into restricted areas, then cells that already score.
        counts = [sum(board.squares[i] == 0 for i in unit) for unit in geo.all_units]
        cells.sort(key=lambda i: (
            (exclusive & geo.adjacent[i]).bit_count(),
            (counts[geo.cell_row[i]] == 1) + (counts[geo.N + geo.cell_col[i]] == 1)
            + (counts[2 * geo.N + geo.cell_block[i]] == 1)), reverse=True)
        self.indices = {i: k for k, i in enumerate(cells)}
        self.ours = sum(1 << self.indices[i] for i in ours)
        self.theirs = sum(1 << self.indices[i] for i in theirs)
        self.adjacent = []
        self.regions = []
        for i in cells:
            self.adjacent.append(sum(1 << j for j, k in enumerate(cells)
                                     if geo.adjacent[i] & (1 << k)))
            self.regions.append(tuple(
                sum(1 << j for j, k in enumerate(cells) if k != i and ids[k] == ids[i])
                for ids in (geo.cell_row, geo.cell_col, geo.cell_block)))

        self.units = {region | (1 << i) for i, groups in enumerate(self.regions)
                      for region in groups}
        self.scoring = {}
        self.detail = None
        self.options = []
        self.solution = solutions[0]
        if detailed or len(cells) <= DETAILED_EMPTY:
            # Each token is one initially locally legal (square, digit). A
            # placement rules out tokens in its cell and peers. A rejection
            # rules out only that particular token and changes the turn.
            tokens = [(i, v) for i in cells for v in range(1, board.N + 1)
                      if candidates[i] & (1 << (v - 1))]
            for i in cells:
                choices = []
                for j, (cell, digit) in enumerate(tokens):
                    if cell != i:
                        continue
                    supporting = sum(1 << k for k, grid in enumerate(solutions) if grid[i] == digit)
                    blocked = sum(1 << k for k, (other, val) in enumerate(tokens)
                                  if other == i or (val == digit and other in geo.peers[i]))
                    choices.append((digit, 1 << j, supporting, blocked))
                self.options.append(choices)
            self.detail = ((1 << len(solutions)) - 1, (1 << len(tokens)) - 1, False)

    def _points(self, index, remaining):
        row, col, block = self.regions[index]
        return POINTS[(not row & remaining) + (not col & remaining) + (not block & remaining)]

    def _search(self, remaining, ours, theirs, alpha, beta, detail):
        if not ours:
            if not theirs:
                return 0
            if detail is not None:
                solutions, legal, opponent = detail
                detail = (solutions, legal, not opponent)
            return -self._search(remaining, theirs, 0, -beta, -alpha, detail)

        # Fixed-digit nodes need just three masks of at most MAX_EMPTY bits.
        key = (remaining | (ours << MAX_EMPTY) | (theirs << (2 * MAX_EMPTY))
               if detail is None else (remaining, ours, theirs, detail))
        hit = self.table.get(key)
        if hit is None and self.older:
            hit = self.older.get(key)
        if hit is not None:
            value, bound = hit
            if bound == 0 or (bound > 0 and value >= beta) or (bound < 0 and value <= alpha):
                return value

        original_alpha = alpha
        best = -INF
        moves = ours
        # A region with one bit left will score on the next placement.
        scoring = self.scoring.get(remaining)
        if scoring is None:
            scoring = 0
            for unit in self.units:
                group = remaining & unit
                if not group & (group - 1):
                    scoring |= group
            if len(self.scoring) >= MAX_ENTRIES:
                self.scoring.clear()
            self.scoring[remaining] = scoring
        preferred = scoring & moves
        while moves and alpha < beta:
            bit = (preferred & -preferred) or (moves & -moves)
            preferred &= ~bit
            moves ^= bit
            idx = bit.bit_length() - 1
            left = remaining ^ bit
            points = self._points(idx, left)
            next_ours = (ours | self.adjacent[idx]) & left
            next_theirs = theirs & left
            # Values are relative to the player about to move. A scoring move
            # shifts both bounds by its points before reversing perspective.
            if detail is None:
                value = points - self._search(left, next_theirs, next_ours,
                                              points - beta, points - alpha, None)
                if value > best:
                    best = value
                if best > alpha:
                    alpha = best
                continue

            solutions, legal, opponent = detail
            for _, token, support, blocked in self.options[idx]:
                if not legal & token:
                    continue
                if solutions & support:
                    child = (solutions & support, legal & ~blocked, not opponent)
                    value = points - self._search(left, next_theirs, next_ours,
                                                  points - beta, points - alpha, child)
                elif opponent and theirs:
                    child = (solutions, legal ^ token, False)
                    value = -self._search(remaining, theirs, ours, -beta, -alpha, child)
                else:
                    continue
                best = max(best, value)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break

        # Rotate generations rather than freezing the cache when it fills.
        if len(self.table) >= MAX_ENTRIES:
            self.older, self.table = self.table, {}
        if self.bounded and len(self.table) >= REFINEMENT_ENTRIES:
            raise _RefinementLimit
        bound = -1 if best <= original_alpha else 1 if best >= beta else 0
        self.table[key] = best, bound
        return best

    def _rank(self, move):
        idx = self.indices[self.board.square2index(move.square)]
        gain = (self.adjacent[idx] & self.remaining & ~self.ours).bit_count()
        return gain, self._points(idx, self.remaining)

    def improvements(self, moves):
        """Publish a territory fallback, then each fully evaluated improvement."""
        best = -INF
        for move in sorted(moves, key=self._rank, reverse=True):
            cell = self.board.square2index(move.square)
            idx = self.indices[cell]
            detail = self.detail
            if detail is not None:
                solutions, legal, _ = detail
                choice = next((opt for opt in self.options[idx] if opt[0] == move.value), None)
                if choice is None or not solutions & choice[2]:
                    continue
                detail = (solutions & choice[2], legal & ~choice[3], True)
            elif move.value != self.solution[cell]:
                continue
            if best == -INF:
                yield None, move
            left = self.remaining ^ (1 << idx)
            points = self._points(idx, left)
            ours = (self.ours | self.adjacent[idx]) & left
            value = points - self._search(left, self.theirs & left, ours,
                                          -INF, points - best, detail)
            if value > best:
                best = value
                yield self.margin + value, move
