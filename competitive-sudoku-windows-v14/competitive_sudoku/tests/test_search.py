import math
import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmarks.search import POSITIONS, ROOT
from competitive_sudoku.sudoku import GameState, Move, SudokuBoard, TabooMove, parse_game_state
from team26_A1 import alpha_beta as reference
from team26_A2 import alpha_beta as ab
from team26_A2.sudokuai import SudokuAI
from team26_A2_v1.sudokuai import SudokuAI as Previous
from team26_A2_control.sudokuai import SudokuAI as Control


def load(name, mode="rows"):
    path = POSITIONS.get(name, ROOT / "boards" / (name + ".txt"))
    return parse_game_state(path.read_text(), mode)


def reference_value(ai, state, moves, depth):
    choices = reference._ordered_moves(ai, state, moves)
    return reference._alpha_beta(ai, state, depth, -math.inf, math.inf, choices)[0]


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.ai = SudokuAI()

    def test_first_proposal_is_legal_and_precedes_search(self):
        for size in ("2x2", "2x3", "3x3", "3x4", "4x4"):
            with self.subTest(size=size):
                state = load("empty-" + size)
                state.taboo_moves = [TabooMove((0, 0), 1)]
                root = self.ai.generate_moves(state, for_root=True)
                self.assertLessEqual(len(root), 24)
                self.assertLessEqual(len(self.ai.generate_moves(state)), 12)
                self.assertNotIn(root[0], state.taboo_moves)
                self.assertIn(root[0].square, state.player_squares())
                self.assertTrue(1 <= root[0].value <= state.board.N)
                self.ai.best_move = [0, 0, 0]
                with patch.object(self.ai, "refine_best_move") as refine:
                    self.ai.compute_best_move(state)
                    refine.assert_called_once_with(state, root)
                self.assertEqual(self.ai.best_move, [*root[0].square, root[0].value])

    def test_single_move_and_terminal_board(self):
        board = SudokuBoard(2, 2)
        board.squares = [1, 2, 3, 4, 3, 4, 1, 2, 2, 3, 4, 1, 4, 1, 2, 0]
        state = GameState(board=board, scores=[0, 3])
        with patch.object(self.ai, "refine_best_move") as refine:
            self.ai.compute_best_move(state)
            refine.assert_not_called()
        self.assertEqual(self.ai.best_move, [3, 3, 3])
        self.assertEqual(ab.Search(self.ai, state).alpha_beta(1)[0], 4)
        board.put((3, 3), 3)
        with patch.object(self.ai, "propose_move") as propose:
            self.ai.compute_best_move(state)
            propose.assert_not_called()
        self.assertEqual(ab.Search(self.ai, state).alpha_beta(3), (-3, None))

    def test_control_matches_frozen_v1_and_all_agents_preserve_state(self):
        state = load("board-2x2")
        before = str(state)
        control = Control()
        previous = Previous()
        for root in (False, True):
            self.assertEqual(control.generate_moves(state, root), previous.generate_moves(state, root))
        for ai in (self.ai, control, previous):
            ai.compute_best_move(state)
            i, j, v = ai.best_move
            self.assertIn(Move((i, j), v), ai.generate_moves(state, True))
            self.assertEqual(str(state), before)

    def test_completed_depths_match_original_and_move_is_optimal(self):
        for name, limit in (("empty-2x2", 4), ("board-2x2", 5), ("board-2x3", 3),
                            ("early", 3), ("middle", 2), ("late", 3)):
            state = load(name)
            before = str(state)
            moves = self.ai.generate_moves(state, True)
            expected = {d: reference_value(self.ai, state, moves, d) for d in range(1, limit + 1)}
            for table, aspiration in ((False, False), (True, False), (True, True)):
                with self.subTest(name=name, table=table, aspiration=aspiration):
                    # Reference A1 supports accepted placements and forced passes only.
                    search = ab.Search(self.ai, state, use_table=table, model_rejections=False)
                    results = list(search.iterations(moves, aspiration=aspiration, max_depth=limit))
                    self.assertEqual(len(results), limit)
                    for depth, value, best in results:
                        self.assertEqual(value, expected[depth])
                        self.assertIn(best, moves)
                        # Re-search that move independently to allow for ties.
                        self.assertEqual(reference_value(self.ai, state, [best], depth), value)
                    self.assertEqual(str(search.position), before)
                    self.assertEqual(str(state), before)

    def test_pass_keeps_depth_and_two_passes_end_game(self):
        state = load("empty-2x2")
        state.scores = [6, 2]
        state.allowed_squares1 = []
        search = ab.Search(self.ai, state)
        value, move = search.alpha_beta(2)
        self.assertIsNone(move)
        self.assertEqual(search.position.current_player, 1)
        state.current_player = 2
        self.assertEqual(value, -ab.Search(self.ai, state).alpha_beta(2)[0])
        state.allowed_squares2 = []
        self.assertEqual(ab.Search(self.ai, state).alpha_beta(3), (-4, None))

    def test_stable_order_without_losing_candidates(self):
        state = load("early")
        search = ab.Search(self.ai, state)
        moves = self.ai.generate_moves(state, True)
        favored = moves[4]
        search.history[(1, favored.square, favored.value)] = 9
        ordered = [m for m, _, _ in search._ordered_moves(moves, moves[3], moves[5])]
        self.assertEqual(ordered[:3], [moves[3], moves[5], moves[4]])
        self.assertEqual(ordered[3:], moves[:3] + moves[6:])

    def test_timeout_unwinds_moves_and_pass(self):
        state = load("empty-2x3")
        state.allowed_squares1 = []
        stats = ab.SearchStats()
        search = ab.Search(self.ai, state, stats=stats, deadline=1)
        before = (str(state), search._key(False), search.remaining,
                  search.rows.copy(), search.cols.copy(), search.blocks.copy())
        with patch.object(ab, "monotonic", side_effect=lambda: int(stats.nodes >= 4)):
            with self.assertRaises(ab.SearchTimeout):
                search.alpha_beta(5)
        self.assertEqual(before, (str(search.position), search._key(False), search.remaining,
                                  search.rows, search.cols, search.blocks))
        self.assertEqual(str(state), before[0])
        self.assertFalse(search.table.entries)

    def test_expired_retry_cannot_publish_an_unconfirmed_move(self):
        state = load("board-2x2")
        stats = ab.SearchStats()
        search = ab.Search(self.ai, state, stats=stats, deadline=1)
        iterations = search.iterations(self.ai.generate_moves(state, True), max_depth=5)
        with patch.object(ab, "monotonic", side_effect=lambda: stats.retries):
            self.assertEqual(next(iterations)[0], 1)
            with self.assertRaises(ab.SearchTimeout):
                next(iterations)
        self.assertEqual(stats.retries, 1)
        self.assertEqual(str(search.position), str(state))


class TableTests(unittest.TestCase):
    def test_key_uses_ownership_scores_player_digits_and_pass(self):
        state = load("middle")

        def key(pos, passed=False):
            return ab.Search(SudokuAI(), pos)._key(passed)

        expected = key(state)
        self.assertNotEqual(expected, key(state, True))
        state.occupied_squares1.reverse()
        self.assertEqual(expected, key(state))
        for change in ("ownership", "scores", "player", "digits"):
            pos = deepcopy(state)
            if change == "ownership":
                pos.occupied_squares2.append(pos.occupied_squares1.pop())
            elif change == "scores":
                pos.scores[1] += 1
            elif change == "player":
                pos.current_player = 3 - pos.current_player
            else:
                pos.board.squares[0] = 9
            self.assertNotEqual(expected, key(pos))

    def test_bounds_and_depth_guard(self):
        ai, state = SudokuAI(), load("empty-2x2")
        moves = ai.generate_moves(state, True)
        exact = reference_value(ai, state, moves, 2)
        for low, high, flag in ((exact - 2, exact - 1, ab.LOWERBOUND),
                                (exact + 1, exact + 2, ab.UPPERBOUND)):
            stats = ab.SearchStats()
            search = ab.Search(ai, state, stats=stats)
            key = search._key(False)
            search.alpha_beta(2, low, high, root_moves=moves)
            self.assertEqual(search.table.entries[key].flag, flag)
            before = stats.tt_cutoffs
            search.alpha_beta(2, low, high, root_moves=moves)
            self.assertEqual(stats.tt_cutoffs, before + 1)
            self.assertEqual(search.alpha_beta(2, root_moves=moves)[0], exact)
            self.assertEqual(search.table.entries[key].flag, ab.EXACT)
            nodes = stats.nodes
            self.assertEqual(search.alpha_beta(2, root_moves=moves)[0], exact)
            self.assertEqual(stats.nodes, nodes + 1)
            self.assertEqual(search.alpha_beta(1, root_moves=moves)[0],
                             reference_value(ai, state, moves, 1))
            self.assertGreater(stats.nodes, nodes + 2)

    def test_repeated_leaf_is_evaluated_once(self):
        stats = ab.SearchStats()
        search = ab.Search(SudokuAI(), load("early"), stats=stats)
        search.alpha_beta(0)
        search.alpha_beta(0)
        self.assertEqual((stats.leaves, stats.tt_hits, stats.tt_cutoffs), (1, 1, 1))

    def test_capacity_favors_deeper_entries(self):
        table = ab.TranspositionTable(2)
        for key, depth in (("a", 0), ("b", 1), ("b", 3), ("c", 2), ("d", 0), ("c", 1)):
            table.store(key, ab.Entry(depth, 1, ab.EXACT, None))
        self.assertEqual({k: v.depth for k, v in table.entries.items()}, {"b": 3, "c": 2})
        self.assertEqual(set(table.by_depth), {2, 3})


if __name__ == "__main__":
    unittest.main()
