"""Evaluation functions for Competitive Sudoku, compatible with Negamax."""
from competitive_sudoku.sudoku import GameState

POINTS = (0, 1, 3, 7)
VERSION = 'E5'
STATIC_WEIGHTS = (0.1, 0.5, 0.5, 0.3)
# mobility, expansion, scoring potential, contested scoring
WEIGHTS = {
    'early': (0.30, 0.50, 0.20, 0.10),
    'middle': (0.20, 0.25, 0.50, 0.30),
    'end': (0.05, 0.00, 0.80, 0.50),
}


def get_game_progress(state: GameState) -> float:
    board = state.board
    return 1 - board.squares.count(board.empty) / (board.N ** 2)


def get_game_stage(state: GameState) -> str:
    progress = get_game_progress(state)
    return 'early' if progress < 0.3 else 'middle' if progress < 0.7 else 'end'


def get_accessible_squares(state: GameState, player: int) -> set:
    # Use the official rules without changing the original state.
    position = GameState(initial_board=state.initial_board, board=state.board,
                         taboo_moves=state.taboo_moves, moves=state.moves,
                         scores=state.scores, current_player=player,
                         allowed_squares1=state.allowed_squares1,
                         allowed_squares2=state.allowed_squares2,
                         occupied_squares1=state.occupied_squares1 or [],
                         occupied_squares2=state.occupied_squares2 or [])
    squares = position.player_squares()
    if squares is None:
        return {state.board.index2square(i) for i, v in enumerate(state.board.squares)
                if v == state.board.empty}
    return set(squares)


def evaluate_expansion(state: GameState, accessible: set) -> int:
    board = state.board
    N = board.N
    best = 0
    for r, c in accessible:
        gain = 0
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == dc == 0:
                    continue
                rr, cc = r + dr, c + dc
                if (0 <= rr < N and 0 <= cc < N and
                        (rr, cc) not in accessible and board.get((rr, cc)) == board.empty):
                    gain += 1
        best = max(best, gain)
    return best


def scoring_opportunities(state: GameState, accessible: set) -> dict:
    """Positive immediate scores for locally legal, non-taboo moves.

    This does not prove that a move leaves a globally solvable board.
    """
    board = state.board
    N, m, n = board.N, board.m, board.n
    rows, cols, blocks = [set() for _ in range(N)], [set() for _ in range(N)], [set() for _ in range(N)]
    re, ce, be = [0]*N, [0]*N, [0]*N
    def block(r, c):
        return (r // m) * (N // n) + c // n
    for i, v in enumerate(board.squares):
        r, c = board.index2square(i)
        b = block(r, c)
        if v == board.empty:
            re[r] += 1; ce[c] += 1; be[b] += 1
        else:
            rows[r].add(v); cols[c].add(v); blocks[b].add(v)
    taboo = {}
    for move in state.taboo_moves:
        taboo.setdefault(move.square, set()).add(move.value)
    numbers = set(range(1, N+1))
    result = {}
    for r, c in accessible:
        b = block(r, c)
        k = (re[r] == 1) + (ce[c] == 1) + (be[b] == 1)
        if k and numbers - rows[r] - cols[c] - blocks[b] - taboo.get((r,c), set()):
            result[(r,c)] = POINTS[k]
    return result


def evaluate(state: GameState, player: int, version: str = None) -> float:
    version = VERSION if version is None else version
    if version not in ('E0', 'E1', 'E2', 'E3', 'E4', 'E5'):
        raise ValueError(f'Unknown evaluation version: {version}')
    opponent = 3 - player
    score = state.scores[player-1] - state.scores[opponent-1]
    if state.board.empty not in state.board.squares:
        return float(score)
    a = get_accessible_squares(state, player)
    b = get_accessible_squares(state, opponent)
    if not a and not b:
        return float(score)
    mobility = len(a) - len(b)
    if version == 'E0':
        return score + 0.1 * mobility
    #wm, we, wp, wc = WEIGHTS[get_game_stage(state)] if version == 'E4' else STATIC_WEIGHTS
    wm, we, wp, wc = (
        WEIGHTS[get_game_stage(state)]
        if version in ('E4', 'E5')
        else STATIC_WEIGHTS
    )
    value = score + wm * mobility
    if we:
        value += we * (evaluate_expansion(state, a) - evaluate_expansion(state, b))
    if version == 'E1':
        return value
    opportunities = scoring_opportunities(state, a | b)
    pa = max((v for s,v in opportunities.items() if s in a), default=0)
    pb = max((v for s,v in opportunities.items() if s in b), default=0)
    value += wp * (pa - pb)
    if version in ('E3', 'E4'):
        shared = max((v for s,v in opportunities.items() if s in a and s in b), default=0)
        value += wc * shared * (1 if state.current_player == player else -1)
    return value
