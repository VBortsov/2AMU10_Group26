from typing import Dict, List, Tuple
from competitive_sudoku.sudoku import GameState, Move, SudokuBoard, TabooMove

POINTS = (0, 1, 3, 7)

if hasattr(int, "bit_count"):
    def _popcount(mask: int) -> int:
        return mask.bit_count()
else:
    def _popcount(mask: int) -> int:
        return bin(mask).count("1")


class _BoardGeometry:
    """Precomputed rows, columns, blocks, and peer lists for an (m x n) Sudoku."""

    def __init__(self, m: int, n: int):
        self.m = m
        self.n = n
        self.N = m * n
        self.full_mask = (1 << self.N) - 1
        blocks_per_row = self.N // n  # equals m

        self.cell_row: List[int] = [idx // self.N for idx in range(self.N * self.N)]
        self.cell_col: List[int] = [idx % self.N for idx in range(self.N * self.N)]
        self.cell_block: List[int] = [
            ((idx // self.N) // m) * blocks_per_row + ((idx % self.N) // n)
            for idx in range(self.N * self.N)
        ]

        row_units = [
            tuple(r * self.N + c for c in range(self.N))
            for r in range(self.N)
        ]
        col_units = [
            tuple(r * self.N + c for r in range(self.N))
            for c in range(self.N)
        ]
        block_units = [
            tuple(
                r * self.N + c
                for r in range(br, br + m)
                for c in range(bc, bc + n)
            )
            for br in range(0, self.N, m)
            for bc in range(0, self.N, n)
        ]
        self.all_units: Tuple[Tuple[int, ...], ...] = tuple(
            row_units + col_units + block_units
        )

        peers: List[Tuple[int, ...]] = []
        for idx in range(self.N * self.N):
            r = self.cell_row[idx]
            c = self.cell_col[idx]
            b = self.cell_block[idx]
            peer_set = set(row_units[r]) | set(col_units[c]) | set(block_units[b])
            peer_set.discard(idx)
            peers.append(tuple(peer_set))
        self.peers: Tuple[Tuple[int, ...], ...] = tuple(peers)
        # A placement opens the eight neighboring cells under the territory rules.
        self.adjacent = tuple(
            sum(1 << (rr * self.N + cc)
                for rr in range(max(r - 1, 0), min(r + 2, self.N))
                for cc in range(max(c - 1, 0), min(c + 2, self.N))
                if (r, c) != (rr, cc))
            for r, c in zip(self.cell_row, self.cell_col)
        )


_GEOMETRY_CACHE: Dict[Tuple[int, int], _BoardGeometry] = {}


def _get_geometry(m: int, n: int) -> _BoardGeometry:
    key = (m, n)
    geo = _GEOMETRY_CACHE.get(key)
    if geo is None:
        geo = _BoardGeometry(m, n)
        _GEOMETRY_CACHE[key] = geo
    return geo


def build_candidate_state(game_state: GameState):
    """
    Step 1: Fast bitmask candidate table for the entire board in O(N^2).
    Bit (v - 1) is 1 iff digit v is a legal, non-taboo candidate for that cell.
    """
    board = game_state.board
    geo = _get_geometry(board.m, board.n)
    N = geo.N
    squares = board.squares
    empty = SudokuBoard.empty

    row_used = [0] * N
    col_used = [0] * N
    block_used = [0] * N
    row_empty = [0] * N
    col_empty = [0] * N
    block_empty = [0] * N

    cell_row = geo.cell_row
    cell_col = geo.cell_col
    cell_block = geo.cell_block

    for idx, val in enumerate(squares):
        r = cell_row[idx]
        c = cell_col[idx]
        b = cell_block[idx]
        if val != empty:
            bit = 1 << (val - 1)
            row_used[r] |= bit
            col_used[c] |= bit
            block_used[b] |= bit
        else:
            row_empty[r] += 1
            col_empty[c] += 1
            block_empty[b] += 1

    taboo_mask = [0] * (N * N)
    for tm in game_state.taboo_moves:
        tr, tc = tm.square
        taboo_mask[tr * N + tc] |= 1 << (tm.value - 1)

    full_mask = geo.full_mask
    cand = [0] * (N * N)
    for idx, val in enumerate(squares):
        if val == empty:
            r = cell_row[idx]
            c = cell_col[idx]
            b = cell_block[idx]
            used = row_used[r] | col_used[c] | block_used[b] | taboo_mask[idx]
            cand[idx] = full_mask & ~used

    return geo, cand, row_empty, col_empty, block_empty


def find_naked_singles(cand: List[int], squares: List[int]) -> Dict[int, int]:
    """Step 2: Empty cells with exactly one legal candidate."""
    empty = SudokuBoard.empty
    singles: Dict[int, int] = {}
    for idx, val in enumerate(squares):
        if val == empty:
            m = cand[idx]
            if m != 0 and (m & (m - 1)) == 0:
                singles[idx] = m.bit_length()
    return singles


def find_hidden_singles(
    cand: List[int],
    squares: List[int],
    geo: _BoardGeometry,
) -> Tuple[bool, Dict[int, int]]:
    """
    Step 3: Digits that can only fit in one empty cell inside a row, col, or block.
    Returns (is_consistent, hidden_singles_dict).
    """
    empty = SudokuBoard.empty
    full_mask = geo.full_mask
    hidden: Dict[int, int] = {}

    for unit in geo.all_units:
        placed = 0
        seen_once = 0
        seen_multi = 0
        for idx in unit:
            val = squares[idx]
            if val != empty:
                placed |= 1 << (val - 1)
            else:
                m = cand[idx]
                seen_multi |= seen_once & m
                seen_once |= m

        # If any digit is neither placed nor available in any empty cell -> dead end
        if (placed | seen_once) != full_mask:
            return False, hidden

        unique_mask = seen_once & ~seen_multi & ~placed
        while unique_mask:
            bit = unique_mask & -unique_mask
            unique_mask ^= bit
            val = bit.bit_length()
            for idx in unit:
                if squares[idx] == empty and (cand[idx] & bit):
                    if idx in hidden and hidden[idx] != val:
                        return False, hidden
                    hidden[idx] = val
                    break

    return True, hidden


def propagate(
    cand: List[int],
    squares: List[int],
    geo: _BoardGeometry,
    use_naked: bool = True,
    use_hidden: bool = True,
) -> Tuple[bool, Dict[int, int], List[int], List[int]]:
    """
    Step 4: Constraint propagation (unit propagation to a fixpoint).
    Repeatedly assigns Naked Singles and Hidden Singles on a virtual copy of the board,
    eliminating assigned values from peers until no more deductions can be made
    or a contradiction is found.

    Returns: (solvable, forced_assignments, propagated_cand, propagated_squares)
    """
    empty = SudokuBoard.empty
    full_mask = geo.full_mask
    peers = geo.peers
    all_units = geo.all_units

    cand = cand.copy()
    squares = squares.copy()
    forced: Dict[int, int] = {}

    def assign(idx: int, val: int) -> bool:
        bit = 1 << (val - 1)
        if squares[idx] != empty:
            return squares[idx] == val
        if not (cand[idx] & bit):
            return False
        squares[idx] = val
        cand[idx] = 0
        forced[idx] = val
        for p in peers[idx]:
            if squares[p] == empty:
                pm = cand[p]
                if pm & bit:
                    pm ^= bit
                    if pm == 0:
                        return False
                    cand[p] = pm
        return True

    # Quick initial empty-domain check
    for idx, val in enumerate(squares):
        if val == empty and cand[idx] == 0:
            return False, forced, cand, squares

    while True:
        changed = False

        # 1) Apply Naked Singles
        if use_naked:
            for idx, val in enumerate(squares):
                if val == empty:
                    m = cand[idx]
                    if m == 0:
                        return False, forced, cand, squares
                    if (m & (m - 1)) == 0:
                        if not assign(idx, m.bit_length()):
                            return False, forced, cand, squares
                        changed = True

        # 2) Apply Hidden Singles + check unit completeness
        if use_hidden:
            for unit in all_units:
                placed = 0
                seen_once = 0
                seen_multi = 0
                for idx in unit:
                    val = squares[idx]
                    if val != empty:
                        placed |= 1 << (val - 1)
                    else:
                        m = cand[idx]
                        seen_multi |= seen_once & m
                        seen_once |= m

                if (placed | seen_once) != full_mask:
                    return False, forced, cand, squares

                unique_mask = seen_once & ~seen_multi & ~placed
                while unique_mask:
                    bit = unique_mask & -unique_mask
                    unique_mask ^= bit
                    val = bit.bit_length()
                    target = -1
                    for idx in unit:
                        if squares[idx] == empty and (cand[idx] & bit):
                            target = idx
                            break
                    if target == -1 or not assign(target, val):
                        return False, forced, cand, squares
                    changed = True

        if not changed:
            break

    return True, forced, cand, squares


def is_move_consistent(
    idx: int,
    val: int,
    base_cand: List[int],
    base_squares: List[int],
    geo: _BoardGeometry,
) -> bool:
    """
    Step 5: Detect potentially invalid (oracle-rejected) moves via forward checking
    + constraint propagation. Returns False if playing (idx, val) causes a contradiction.
    """
    bit = 1 << (val - 1)
    if base_squares[idx] != SudokuBoard.empty or not (base_cand[idx] & bit):
        return False

    cand = base_cand.copy()
    squares = base_squares.copy()
    squares[idx] = val
    cand[idx] = 0

    for p in geo.peers[idx]:
        if squares[p] == SudokuBoard.empty and (cand[p] & bit):
            cand[p] ^= bit
            if cand[p] == 0:
                return False

    ok, _, _, _ = propagate(cand, squares, geo, use_naked=True, use_hidden=True)
    return ok


def generate_moves(
    game_state: GameState,
    for_root: bool = False,
    use_naked_singles: bool = True,
    use_hidden_singles: bool = True,
    use_propagation: bool = True,
    use_invalid_check: bool = True,
    max_moves_root: int = 24,
    max_moves_inner: int = 12,
    max_values_per_unconstrained_square: int = 2,
    extra_non_forced: int = 6,
    include_rejections: bool = False,
) -> List[Move]:
    """
    Step 6: Heuristic move generation that reduces branching factor and oracle rejections.
    - At the root (for_root=True): runs propagation + invalid-move checking to avoid
      oracle rejections, and keeps up to `max_moves_root` moves.
    - Inside Alpha-Beta: limits placements to `max_moves_inner`. Opponent replies
      can additionally include TabooMove markers for provable rejections.
    """
    board = game_state.board
    empty = SudokuBoard.empty
    geo, base_cand, row_empty, col_empty, block_empty = build_candidate_state(game_state)
    N = geo.N

    allowed_squares = game_state.player_squares()
    if allowed_squares is None:
        allowed_indices = [
            idx for idx, val in enumerate(board.squares)
            if val == empty and base_cand[idx] != 0
        ]
    else:
        allowed_indices = [
            r * N + c
            for (r, c) in allowed_squares
            if board.squares[r * N + c] == empty and base_cand[r * N + c] != 0
        ]

    if not allowed_indices:
        return []

    allowed_set = set(allowed_indices)
    empty_mask = sum(1 << idx for idx, v in enumerate(board.squares) if v == empty)
    inaccessible = empty_mask & ~sum(1 << idx for idx in allowed_indices)
    gain = {idx: _popcount(geo.adjacent[idx] & inaccessible) for idx in allowed_indices}

    # Immediate region-completion points per accessible square
    square_points: Dict[int, int] = {}
    for idx in allowed_indices:
        r = geo.cell_row[idx]
        c = geo.cell_col[idx]
        b = geo.cell_block[idx]
        completed = (row_empty[r] == 1) + (col_empty[c] == 1) + (block_empty[b] == 1)
        square_points[idx] = POINTS[completed]

    # --- Find forced (guaranteed non-taboo) moves ---
    forced_all: Dict[int, int] = {}
    check_cand = base_cand
    check_squares = board.squares

    if use_propagation and (for_root or len(allowed_indices) <= 25):
        ok, forced_prop, prop_cand, prop_squares = propagate(
            base_cand,
            board.squares,
            geo,
            use_naked=use_naked_singles,
            use_hidden=use_hidden_singles,
        )
        if ok:
            forced_all = forced_prop
            check_cand = prop_cand
            check_squares = prop_squares
    else:
        if use_naked_singles:
            forced_all.update(find_naked_singles(base_cand, board.squares))
        if use_hidden_singles:
            ok_h, hidden = find_hidden_singles(base_cand, board.squares, geo)
            if ok_h:
                for idx, val in hidden.items():
                    forced_all.setdefault(idx, val)

    # Filter forced moves to squares the current player can actually play
    forced_moves: List[Tuple[int, int, int]] = []  # (priority, idx, val)
    for idx, val in forced_all.items():
        if idx in allowed_set and (base_cand[idx] & (1 << (val - 1))):
            forced_moves.append((square_points[idx], idx, val))
    forced_moves.sort(key=lambda x: (x[0], gain[x[1]]), reverse=True)

    max_moves = max_moves_root if for_root else max_moves_inner
    selected: List[Move] = []

    # 1) Always prioritize guaranteed moves first
    for _, idx, val in forced_moves:
        if len(selected) >= max_moves:
            break
        selected.append(Move(board.index2square(idx), val))

    # 2) Build non-forced candidate pool (ordered by points desc, then fewest candidates / MRV)
    non_forced_squares = sorted(
        allowed_indices,
        key=lambda idx: (-square_points[idx], _popcount(base_cand[idx]), -gain[idx]),
    )

    # If we already have forced moves, only add a small strategic balance of non-forced moves;
    # otherwise (e.g., early game), fill up to `max_moves`.
    target_total = (
        min(max_moves, len(selected) + extra_non_forced)
        if selected
        else max_moves
    )

    small = _popcount(empty_mask) <= 10
    do_invalid_check = use_invalid_check and (for_root or small)
    include_rejections = include_rejections and not for_root
    rejected = []
    if include_rejections:
        # Capture local candidates removed by propagation. They are possible
        # opponent attempts, but cannot legally fill the square.
        for idx in allowed_indices:
            viable = 1 << (forced_all[idx] - 1) if idx in forced_all else check_cand[idx]
            removed = base_cand[idx] & ~viable
            while removed and (small or len(rejected) < 2):
                bit = removed & -removed
                removed ^= bit
                rejected.append(TabooMove(board.index2square(idx), bit.bit_length()))

    for idx in non_forced_squares:
        if len(selected) >= target_total:
            break

        # Never revive an alternative digit after propagation fixed this cell.
        if idx in forced_all:
            continue
        mask = check_cand[idx]
        if mask == 0:
            continue

        cand_count = _popcount(mask)
        per_square_cap = (
            max_values_per_unconstrained_square
            if cand_count >= 4 and square_points[idx] == 0
            else cand_count
        )
        added_for_square = 0

        m_iter = mask
        while m_iter and added_for_square < per_square_cap and len(selected) < target_total:
            bit = m_iter & -m_iter
            m_iter ^= bit
            val = bit.bit_length()
            if do_invalid_check and not is_move_consistent(
                idx, val, check_cand, check_squares, geo
            ):
                if include_rejections:
                    rejected.append(TabooMove(board.index2square(idx), val))
                continue

            selected.append(Move(board.index2square(idx), val))
            added_for_square += 1

    # 3) Safety fallback: never return [] if locally legal moves exist
    if not selected and not rejected and for_root:
        for idx in non_forced_squares:
            m_iter = base_cand[idx]
            while m_iter and len(selected) < max_moves:
                bit = m_iter & -m_iter
                m_iter ^= bit
                selected.append(Move(board.index2square(idx), bit.bit_length()))

    return selected + rejected
