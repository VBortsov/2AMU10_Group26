import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from benchmarks import matches, openings, search
from competitive_sudoku.sudoku import parse_game_state
from team26_A1 import alpha_beta as original


class BenchmarkTests(unittest.TestCase):
    def test_control_instrumentation_is_temporary(self):
        state = parse_game_state(search.POSITIONS["early"].read_text(), "rows")
        before = str(state)
        function = original._alpha_beta
        rows, total = search.run(state, "S0", 0, 2)
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(r["nodes"] for r in rows), total["nodes"])
        self.assertIs(original._alpha_beta, function)
        self.assertEqual(search.run(state, "S0", 1e-8, None)[1]["depth"], 0)
        self.assertIs(original._alpha_beta, function)
        self.assertEqual(str(state), before)

    def test_balanced_matches(self):
        games = list(matches.schedule(20))
        self.assertEqual(len(games), 100)
        self.assertIn("team26_E2", matches.OPPONENTS)
        self.assertIn("team26_A2_v1", matches.OPPONENTS)
        for opponent in matches.OPPONENTS:
            seats = [first for _, opp, first, _ in games if opp == opponent]
            self.assertEqual(seats.count(matches.AGENT), 10)
            self.assertEqual(seats.count(opponent), 10)
            for board in openings.OPENINGS:
                pair = [(first, second) for game, opp, first, second in games
                        if opp == opponent and matches.board_for(game) == board]
                self.assertEqual(pair, [(matches.AGENT, opponent), (opponent, matches.AGENT)])

    def test_openings_are_reproducible_legal_and_distinct(self):
        grids = set()
        for i, path in enumerate(openings.OPENINGS):
            state = parse_game_state(path.read_text(), "rows")
            self.assertEqual(state.board.squares, openings.opening(i).board.squares)
            self.assertEqual((state.current_player, state.scores), (1, [0, 0]))
            replay = openings.opening(0)
            for move in state.moves:
                self.assertIn(move.square, replay.player_squares())
                replay.board.put(move.square, move.value)
                replay.occupied_squares().append(move.square)
                replay.current_player = 3 - replay.current_player
            self.assertEqual(replay.board.squares, state.board.squares)
            self.assertEqual(set(replay.occupied_squares1), set(state.occupied_squares1))
            self.assertEqual(set(replay.occupied_squares2), set(state.occupied_squares2))
            grids.add(tuple(state.board.squares))
        self.assertEqual(len(grids), 10)

    def test_incidents_are_attributed_to_the_player_on_move(self):
        log = """Calculate a move for player 1
The sudoku has no solution after the move (1,2) -> 4.
Calculate a move for player 2
Error: (2,1) -> 5 is a taboo move. Player 1 wins the game."""
        counts = matches.incidents(log, 2)
        self.assertEqual(counts["opponent_rejected"], 1)
        self.assertEqual(counts["a2_invalid"], 1)
        self.assertEqual(sum(counts.values()), 2)
        log = "Calculate a move for player 2\nNo move was supplied. Player 1 wins the game."
        self.assertEqual(matches.incidents(log, 1)["opponent_missing"], 1)
        with self.assertRaises(RuntimeError):
            matches.incidents("Error: an exception occurred:", 1)
        summary = matches.game_details("Score: 0 - 0\nCalculate a move for player 2\n"
                                       "Player 2 cannot move\nScore: 13 - 25", 2)
        self.assertEqual((summary["margin"], summary["a2_passes"]), (12, 1))

    def test_wilson_interval(self):
        lower, upper = matches.wilson(10, 20)
        self.assertAlmostEqual(lower, 0.299298, places=5)
        self.assertAlmostEqual(upper, 0.700702, places=5)

    def test_batch_resumes_after_interruption(self):
        with tempfile.TemporaryDirectory() as output, redirect_stdout(io.StringIO()):
            args = ["matches", "--count", "2", "--output", output, "--opponents", *matches.OPPONENTS[:3]]
            with (patch.object(sys, "argv", args),
                  patch.object(matches, "SUDOKU_SOLVER", __file__),
                  patch.object(matches, "check_oracle", lambda: print("The sudoku_solve program works.")),
                  patch.object(matches, "play_game") as play):
                def fake_game(*args, **kwargs):
                    print("Score: 0 - 0")
                    if play.call_count == 3:
                        raise KeyboardInterrupt
                    if play.call_count == 2:
                        return (0.5, 0.5)
                    print("Score: 13 - 12")
                    return (1, 0)

                play.side_effect = fake_game
                with self.assertRaises(KeyboardInterrupt):
                    matches.main()
                matches.main()
                self.assertEqual(play.call_count, 7)
                with (Path(output) / "summary.csv").open(newline="") as file:
                    summary = list(csv.DictReader(file))
                self.assertEqual(len(summary), 9)
                self.assertEqual(summary[0]["games"], "2")
                self.assertEqual(summary[0]["wins"], "1")
                self.assertEqual(summary[0]["losses"], "1")
                self.assertEqual(summary[3]["draws"], "1")
                self.assertEqual(summary[3]["losses"], "1")
                self.assertEqual(summary[3]["win_rate"], "0.0")


if __name__ == "__main__":
    unittest.main()
