"""Local control. Use identical A2 candidates, fallback and E2 with A1 search."""

from team26_A1 import alpha_beta
from team26_A2_v1.sudokuai import SudokuAI as CombinedAI


class SudokuAI(CombinedAI):
    def refine_best_move(self, game_state, moves):
        alpha_beta.refine_best_move(self, game_state, moves)
