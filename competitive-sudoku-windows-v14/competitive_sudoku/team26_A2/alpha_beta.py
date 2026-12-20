"""Iterative deepening negamax. All mutable search data belongs to one turn."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from time import monotonic
from typing import NamedTuple

from competitive_sudoku.sudoku import GameState, Move, TabooMove

from . import endgame
from .move_generation import POINTS

INFINITY = float("inf")
TABLE_LIMIT = 50_000
EXACT, LOWERBOUND, UPPERBOUND = "exact", "lower", "upper"


@dataclass
class SearchStats:
    """Optional counters for a local benchmark. The playing agent does no logging."""

    nodes: int = 0
    leaves: int = 0
    cutoffs: int = 0
    tt_hits: int = 0
    tt_cutoffs: int = 0
    retries: int = 0


class Entry(NamedTuple):
    depth: int
    value: float
    flag: str
    move: Move | None


class TranspositionTable:
    """One entry per position. Evict a shallower search first at capacity."""

    def __init__(self, limit: int = TABLE_LIMIT):
        self.limit = limit
        self.entries = {}
        self.by_depth = {}

    def store(self, key, entry: Entry) -> None:
        old = self.entries.get(key)
        if old is not None:
            if old.depth > entry.depth or (old.depth == entry.depth and old.flag == EXACT):
                return
            if old.depth == entry.depth:
                self.entries[key] = entry
                return
            del self.by_depth[old.depth][key]
        elif len(self.entries) >= self.limit:
            shallowest = min(self.by_depth)
            if shallowest >= entry.depth:
                return
            evicted, _ = self.by_depth[shallowest].popitem()
            del self.entries[evicted]
            if not self.by_depth[shallowest]:
                del self.by_depth[shallowest]

        if old is not None and not self.by_depth[old.depth]:
            del self.by_depth[old.depth]
        self.entries[key] = entry
        self.by_depth.setdefault(entry.depth, {})[key] = None


class SearchTimeout(Exception):
    """Only raised when a caller explicitly supplies a benchmark deadline."""


class Search:
    def __init__(self, ai, state: GameState, *, use_table: bool = True,
                 model_rejections: bool = True,
                 stats: SearchStats | None = None, deadline: float | None = None):
        self.ai = ai
        self.stats = stats
        self.deadline = deadline
        self.table = TranspositionTable() if use_table else None
        self.history = {}
        self.root_player = state.current_player
        self.model_rejections = model_rejections

        # A simulated rejected attempt changes the taboo list but never the board.
        pos = self.position = copy(state)
        pos.taboo_moves = state.taboo_moves.copy()
        self.taboos = frozenset((m.square, m.value) for m in pos.taboo_moves)
        pos.board = board = copy(state.board)
        board.squares = state.board.squares.copy()
        pos.scores = state.scores.copy()
        pos.occupied_squares1 = list(state.occupied_squares1 or ())
        pos.occupied_squares2 = list(state.occupied_squares2 or ())
        self.owners = [
            sum(1 << board.square2index(sq) for sq in occupied)
            for occupied in (pos.occupied_squares1, pos.occupied_squares2)
        ]
        self.pack = bytes if board.N <= 255 else tuple

        # Keep region counts up to date during make/unmake instead of scanning
        # the board a second time after each call to the move generator.
        self.rows = [0] * board.N
        self.cols = [0] * board.N
        self.blocks = [0] * board.N
        for i, value in enumerate(board.squares):
            if value == board.empty:
                row, col = board.index2square(i)
                self.rows[row] += 1
                self.cols[col] += 1
                self.blocks[self._block(row, col)] += 1
        self.remaining = sum(self.rows)

    def _block(self, row, col):
        board = self.position.board
        return (row // board.m) * (board.N // board.n) + col // board.n

    def _key(self, passed: bool):
        pos = self.position
        return (self.pack(pos.board.squares), pos.current_player, *pos.scores,
                *self.owners, self.taboos, passed)

    def _ordered_moves(self, moves, previous, cached):
        player = self.position.current_player
        choices = []
        for move in moves:
            if isinstance(move, TabooMove):
                choices.append((move, 0, None))
                continue
            row, col = move.square
            block = self._block(row, col)
            completed = ((self.rows[row] == 1) + (self.cols[col] == 1)
                         + (self.blocks[block] == 1))
            choices.append((move, POINTS[completed], block))

        def rank(choice):
            move, points, _ = choice
            return (previous is not None and move == previous,
                    cached is not None and move == cached,
                    points, self.history.get((player, move.square, move.value), 0))

        # Stable ties preserve the generator's forced-move and candidate order.
        choices.sort(key=rank, reverse=True)
        return choices

    def _rejected_value(self, move, depth, alpha, beta):
        """A rejection uses the turn, but consumes no placement or territory."""
        pos = self.position
        player, previous = pos.current_player, self.taboos
        pos.taboo_moves.append(move)
        self.taboos = previous | {(move.square, move.value)}
        pos.current_player = 3 - player
        try:
            value, _ = self.alpha_beta(depth, -beta, -alpha)
            return -value
        finally:
            pos.current_player = player
            self.taboos = previous
            pos.taboo_moves.pop()

    def _child_value(self, move, points, block, depth, alpha, beta):
        if isinstance(move, TabooMove):
            return self._rejected_value(move, depth, alpha, beta)
        pos = self.position
        player = pos.current_player
        occupied = pos.occupied_squares()
        row, col = move.square
        index = pos.board.square2index(move.square)
        bit = 1 << index
        pos.board.squares[index] = move.value
        pos.scores[player - 1] += points
        occupied.append(move.square)
        self.owners[player - 1] |= bit
        self.rows[row] -= 1
        self.cols[col] -= 1
        self.blocks[block] -= 1
        self.remaining -= 1
        pos.current_player = 3 - player
        try:
            value, _ = self.alpha_beta(depth - 1, -beta, -alpha)
            return -value
        finally:
            pos.current_player = player
            self.remaining += 1
            self.blocks[block] += 1
            self.cols[col] += 1
            self.rows[row] += 1
            self.owners[player - 1] ^= bit
            occupied.pop()
            pos.scores[player - 1] -= points
            pos.board.squares[index] = pos.board.empty

    def alpha_beta(self, depth, alpha=-INFINITY, beta=INFINITY, *,
                   root_moves=None, previous=None, passed=False):
        if self.deadline is not None and monotonic() >= self.deadline:
            raise SearchTimeout
        stats = self.stats
        if stats is not None:
            stats.nodes += 1

        cached = None
        if self.table is not None:
            key = self._key(passed)
            entry = self.table.entries.get(key)
            if entry is not None:
                cached = entry.move
                # Other horizons can guide ordering, but E2 scores at different
                # horizons are not interchangeable. Use bounds only if decisive.
                if entry.depth == depth:
                    if stats is not None:
                        stats.tt_hits += 1
                    if (entry.flag == EXACT
                            or (entry.flag == LOWERBOUND and entry.value >= beta)
                            or (entry.flag == UPPERBOUND and entry.value <= alpha)):
                        if stats is not None:
                            stats.tt_cutoffs += 1
                        return entry.value, entry.move

        pos = self.position
        player = pos.current_player
        original_alpha = alpha
        best = None
        flag = EXACT
        if not self.remaining or depth == 0:
            if stats is not None:
                stats.leaves += 1
            if self.remaining:
                value = self.ai.evaluation_function(pos, player)
            else:
                value = self.ai.evaluation_function_difference(pos, player)
        else:
            if root_moves is not None:
                moves = root_moves
            elif self.model_rejections and player != self.root_player and not passed:
                moves = self.ai.generate_moves(pos, include_rejections=True)
            else:
                moves = self.ai.generate_moves(pos)
            if not moves and passed:
                if stats is not None:
                    stats.leaves += 1
                value = self.ai.evaluation_function_difference(pos, player)
            elif not moves:
                # A pass changes the perspective without consuming a placement.
                pos.current_player = 3 - player
                try:
                    child, _ = self.alpha_beta(depth, -beta, -alpha, passed=True)
                    value = -child
                finally:
                    pos.current_player = player
            else:
                value = -INFINITY
                for move, points, block in self._ordered_moves(moves, previous, cached):
                    score = self._child_value(move, points, block, depth, alpha, beta)
                    if score > value:
                        value, best = score, move
                    alpha = max(alpha, value)
                    if alpha >= beta:
                        if stats is not None:
                            stats.cutoffs += 1
                        history_key = (player, move.square, move.value)
                        self.history[history_key] = self.history.get(history_key, 0) + depth * depth
                        break
            if value <= original_alpha:
                flag = UPPERBOUND
            elif value >= beta:
                flag = LOWERBOUND

        if self.table is not None:
            self.table.store(key, Entry(depth, value, flag, best))
        return value, best

    def iterations(self, moves, *, aspiration=True, max_depth=None):
        """Yield only completed, confirmed root scores and moves."""
        limit = self.remaining if max_depth is None else min(max_depth, self.remaining)
        previous, value = None, 0
        for depth in range(1, limit + 1):
            if aspiration and depth > 1:
                low, high = value - 1, value + 1
                score, best = self.alpha_beta(depth, low, high, root_moves=moves, previous=previous)
                if score <= low or score >= high:
                    if self.stats is not None:
                        self.stats.retries += 1
                    score, best = self.alpha_beta(depth, root_moves=moves, previous=previous)
            else:
                score, best = self.alpha_beta(depth, root_moves=moves, previous=previous)
            if self.deadline is not None and monotonic() >= self.deadline:
                raise SearchTimeout
            previous, value = best, score
            yield depth, value, best


def refine_best_move(ai, game_state, moves) -> None:
    if len(moves) <= 1:
        return
    proposed = moves[0]
    ending = endgame.prepare(game_state)
    if ending is not None:
        for _, move in ending.improvements(moves):
            if move != proposed:
                ai.propose_move(move)
                proposed = move
        if ending.detail is None:
            # The first pass has already published a playable placement. Free
            # its cache before trying the larger tree of possible rejections.
            del ending
            revised = endgame.refine_replies(game_state, moves)
            if revised is not None and revised != proposed:
                ai.propose_move(revised)
        return
    search = Search(ai, game_state)
    for _, _, move in search.iterations(moves):
        if move != proposed:
            ai.propose_move(move)
            proposed = move
