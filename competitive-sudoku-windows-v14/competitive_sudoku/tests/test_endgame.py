import unittest
from pathlib import Path
from unittest.mock import patch

from competitive_sudoku.sudoku import Move, TabooMove, parse_game_state
from team26_A2 import alpha_beta as ab, endgame, evaluation, move_generation as mg
from team26_A2.sudokuai import SudokuAI


ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return parse_game_state((ROOT / "benchmarks/positions" / (name + ".txt")).read_text(), "rows")


class RejectionTests(unittest.TestCase):
    def setUp(self):
        self.ai = SudokuAI()
        self.state = fixture("before-rejection")
        # Replay placement 73, which left A1 a locally plausible but impossible 6.
        self.state.board.put((6, 0), 5)
        self.state.occupied_squares1.append((6, 0))
        self.state.current_player = 2
        self.rejected = TabooMove((3, 1), 6)

    def test_only_opponent_branch_includes_proven_rejection(self):
        normal = self.ai.generate_moves(self.state)
        self.assertIn(Move((3, 1), 5), normal)
        self.assertNotIn(self.rejected, normal)
        self.assertNotIn(self.rejected, self.ai.generate_moves(self.state, True, include_rejections=True))
        replies = self.ai.generate_moves(self.state, include_rejections=True)
        self.assertEqual([x for x in replies if isinstance(x, TabooMove)], [self.rejected])
        self.state.taboo_moves.append(self.rejected)
        self.assertNotIn(self.rejected, self.ai.generate_moves(self.state, include_rejections=True))

    def test_rejection_changes_turn_and_key_only_and_unwinds_on_timeout(self):
        search = ab.Search(self.ai, self.state)
        pos = search.position
        before = str(self.state)
        key = search._key(False)

        def check(depth, alpha, beta):
            self.assertEqual((depth, alpha, beta), (8, -9, 4))
            self.assertEqual(pos.current_player, 1)
            self.assertEqual(pos.board.squares, self.state.board.squares)
            self.assertEqual(pos.scores, self.state.scores)
            self.assertEqual(pos.occupied_squares2, self.state.occupied_squares2)
            self.assertEqual(search.remaining, 8)
            self.assertIn(self.rejected, pos.taboo_moves)
            self.assertNotIn(self.rejected, self.state.taboo_moves)
            self.assertNotEqual(search._key(False)[-2], key[-2])
            raise ab.SearchTimeout

        with patch.object(search, "alpha_beta", side_effect=check):
            with self.assertRaises(ab.SearchTimeout):
                search._child_value(self.rejected, 0, None, 8, -4, 9)
        self.assertEqual(search._key(False), key)
        self.assertEqual(str(pos), before)
        self.assertEqual(str(self.state), before)


class EndgameTests(unittest.TestCase):
    def test_replayed_endings(self):
        # Margins independently computed from the recorded games by minimax.
        # The two larger cases assume accepted moves. The two shorter cases
        # include the opponent's locally legal but unsolvable attempts.
        cases = [
            ("before-rejection", -11, [Move((7, 7), 5), Move((8, 7), 7)]),
            ("after-rejection", -14, None),
            ("territory", 11, [Move((1, 5), 1)]),
            ("corner", -10, [Move((8, 0), 2)]),
        ]
        ai = SudokuAI()
        for name, margin, best in cases:
            with self.subTest(name=name):
                state = fixture(name)
                before = str(state)
                moves = ai.generate_moves(state, True)
                game = endgame.prepare(state)
                self.assertIsNotNone(game)
                sequence = list(game.improvements(moves))
                value, chosen = sequence[-1]
                self.assertEqual(value, margin)
                self.assertIn(chosen, moves)
                if best:
                    self.assertIn(chosen, best)
                if name == "territory":
                    self.assertEqual(sequence[0][1], chosen)
                self.assertEqual(str(state), before)

    def test_two_searches_agree_with_rejection_and_multiple_solutions(self):
        state = fixture("before-rejection")
        ai = SudokuAI()
        moves = ai.generate_moves(state, True)
        solver = endgame.prepare(state)
        self.assertEqual(solver.detail[0].bit_count(), 2)
        value, _ = ab.Search(ai, state).alpha_beta(9, root_moves=moves)
        self.assertEqual(value, -11)
        ai.compute_best_move(state)
        self.assertIn(ai.best_move, [[7, 7, 5], [8, 7, 7]])

    def test_incomplete_second_pass_cannot_replace_the_first(self):
        state = fixture("corner")
        ai = SudokuAI()
        with patch.object(endgame, "REFINEMENT_ENTRIES", 10):
            ai.compute_best_move(state)
            self.assertEqual(ai.best_move, [8, 0, 2])
        ai.compute_best_move(state)
        self.assertEqual(ai.best_move, [8, 5, 3])

    def test_forced_pass_keeps_all_remaining_points(self):
        state = fixture("after-rejection")
        state.allowed_squares2 = []
        state.occupied_squares2 = []
        ai = SudokuAI()
        moves = ai.generate_moves(state, True)
        solver = endgame.prepare(state)
        self.assertEqual(solver.theirs, 0)
        expected = ab.Search(ai, state).alpha_beta(8, root_moves=moves)[0]
        self.assertEqual(list(solver.improvements(moves))[-1][0], expected)

    def test_unresolved_positions_use_general_search(self):
        self.assertIsNone(endgame.prepare(fixture("middle")))
        empty = parse_game_state((ROOT / "boards/empty-2x2.txt").read_text(), "rows")
        self.assertIsNone(endgame.prepare(empty))
        with patch.object(endgame, "MAX_SOLUTIONS", 1):
            self.assertIsNone(endgame.prepare(fixture("before-rejection")))

    def test_territory_features_detect_disconnected_cells(self):
        geo = mg._get_geometry(2, 2)
        # From (0,0), (1,1) and (2,2) are reachable in two steps, (0,3) is isolated.
        empty = (1 << 0) | (1 << 5) | (1 << 10) | (1 << 3)
        self.assertEqual(evaluation.territory_features(geo.adjacent, empty, 1), (1, 1))
        self.assertEqual(evaluation.territory_features(geo.adjacent, empty, 0), (0, 4))
        state = fixture("territory")
        self.assertAlmostEqual(evaluation.evaluate(state, 1), -evaluation.evaluate(state, 2))
        state.board.put((1, 5), 1)
        state.occupied_squares2.append((1, 5))
        self.assertGreater(evaluation.evaluate(state, 2), evaluation.evaluate(fixture("territory"), 2))


if __name__ == "__main__":
    unittest.main()
