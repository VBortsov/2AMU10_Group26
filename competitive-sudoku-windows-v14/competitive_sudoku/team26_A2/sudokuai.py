"""Team 26's combined competitive Sudoku agent."""

from competitive_sudoku.sudoku import GameState, Move
from competitive_sudoku.sudokuai import SudokuAI as BaseAI

from . import alpha_beta, evaluation, move_generation


class SudokuAI(BaseAI):
    def generate_moves(self, game_state: GameState, for_root: bool = False, *,
                       include_rejections: bool = False) -> list[Move]:
        return move_generation.generate_moves(game_state, for_root=for_root,
                                              include_rejections=include_rejections)

    def evaluation_function(self, game_state: GameState, ai_player: int) -> float:
        return evaluation.evaluate(game_state, ai_player)

    def evaluation_function_difference(self, game_state: GameState, ai_player: int) -> int:
        return game_state.scores[ai_player - 1] - game_state.scores[2 - ai_player]

    def compute_best_move(self, game_state: GameState) -> None:
        moves = self.generate_moves(game_state, for_root=True)
        if not moves:
            return
        # The simulator can terminate the process at any time.
        self.propose_move(moves[0])
        if len(moves) > 1:
            self.refine_best_move(game_state, moves)

    def refine_best_move(self, game_state: GameState, moves: list[Move]) -> None:
        alpha_beta.refine_best_move(self, game_state, moves)
