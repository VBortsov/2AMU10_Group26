"""Play alternating starts with the official simulator and save each result."""

import argparse
import csv
import hashlib
import io
import math
import re
from contextlib import redirect_stdout
from pathlib import Path

from simulate_game import SUDOKU_SOLVER, check_oracle, play_game
from .openings import OPENINGS

AGENT = "team26_A2"
OPPONENTS = ("team26_A1", "team26_E2", "team26_A2_v1", "team26_A2_control", "greedy_player")


def schedule(count, opponents=OPPONENTS):
    for game in range(1, count + 1):
        for opponent in opponents:
            first, second = (AGENT, opponent) if game % 2 else (opponent, AGENT)
            yield game, opponent, first, second


def board_for(game, empty_only=False):
    return OPENINGS[0 if empty_only else (game - 1) // 2]


def incidents(log, a2_player):
    counts = {f"{side}_{event}": 0 for side in ("a2", "opponent")
              for event in ("rejected", "invalid", "missing", "passes")}
    side = None
    for line in log.splitlines():
        if line.startswith("Calculate a move for player "):
            side = "a2" if int(line[-1]) == a2_player else "opponent"
        elif line.startswith("The sudoku has no solution after the move"):
            counts[f"{side}_rejected"] += 1
        elif line.startswith("No move was supplied"):
            counts[f"{side}_missing"] += 1
        elif line.endswith("cannot move"):
            counts[f"{side}_passes"] += 1
        elif line.startswith("Error:"):
            if any(reason in line for reason in ("a taboo move", "not a valid move", "not a legal move")):
                counts[f"{side}_invalid"] += 1
            else:
                raise RuntimeError(line)
    return counts


def game_details(transcript, player):
    """Keep actual simulator scores and a fingerprint for duplicate detection."""
    events = [line for line in transcript.splitlines() if line.startswith(
        ("Calculate a move", "Best move:", "The sudoku has no solution", "Reward:"))
        or line.endswith("cannot move")]
    sequence = hashlib.sha256("\n".join(events).encode()).hexdigest()[:16]
    scores = re.findall(r"^Score: (\d+) - (\d+)", transcript, re.M)
    if not scores:
        raise RuntimeError("The simulator did not log scores")
    points = tuple(map(int, scores[-1]))
    return dict(sequence=sequence, score=points[player - 1], rival_score=points[2 - player],
                margin=points[player - 1] - points[2 - player], **incidents(transcript, player))


def wilson(wins, games):
    """95% Wilson score interval for the probability of a win, draws included in n."""
    z = 1.959963984540054
    p = wins / games
    center = p + z * z / (2 * games)
    radius = z * math.sqrt((p * (1 - p) + z * z / (4 * games)) / games)
    denom = 1 + z * z / games
    return max(0, (center - radius) / denom), min(1, (center + radius) / denom)


def summarize(games):
    for opponent in OPPONENTS:
        for seat in ("both", "first", "second"):
            group = [r for r in games if r["opponent"] == opponent
                     and (seat == "both" or r[seat] == AGENT)]
            if not group:
                continue
            outcomes = [r["outcome"] for r in group]
            wins = outcomes.count("win")
            lo, hi = wilson(wins, len(group))
            yield dict(opponent=opponent, a2_seat=seat, games=len(group), wins=wins,
                       draws=outcomes.count("draw"), losses=outcomes.count("loss"),
                       win_rate=round(wins / len(group), 4), low95=round(lo, 4), high95=round(hi, 4),
                       openings=len({r["board"] for r in group}),
                       distinct_games=len({(r["board"], r["first"], r["sequence"]) for r in group}),
                       mean_margin=round(sum(int(r["margin"]) for r in group) / len(group), 2),
                       **{k: sum(int(r[k]) for r in group) for k in group[0]
                          if k.startswith(("a2_", "opponent_"))})


def write_csv(path, rows):
    # A stopped batch can resume after the last completed game.
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=20, help="Games per opponent, even")
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--opponents", nargs="+", choices=OPPONENTS, default=OPPONENTS)
    parser.add_argument("--empty-only", action="store_true", help="Repeat the original empty opening")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Print schedule without invoking the oracle")
    args = parser.parse_args()
    if not 2 <= args.count <= 2 * len(OPENINGS) or args.count % 2 or args.seconds <= 0 or not math.isfinite(args.seconds):
        parser.error("Use an even game count from 2 to 20 and positive thinking time")
    if len(args.opponents) != len(set(args.opponents)):
        parser.error("Choose each opponent only once")
    if args.output is None:
        args.output = Path("benchmarks/results") / ("empty_v2" if args.empty_only else "matches_v2")
    batch = list(schedule(args.count, args.opponents))
    if args.dry_run:
        for number, _, first, second in batch:
            print(f"{number:02d} {first} vs {second} ({args.seconds:g}s) {board_for(number, args.empty_only)}")
        return
    for game, _, _, _ in batch:
        if not board_for(game, args.empty_only).is_file():
            parser.error(f"Missing opening {board_for(game, args.empty_only)}")
    if not Path(SUDOKU_SOLVER).is_file():
        parser.error(f"Missing {SUDOKU_SOLVER}. Run from the course bundle root on Windows.")
    check = io.StringIO()
    with redirect_stdout(check):
        check_oracle()
    if "program works." not in check.getvalue():
        parser.error(check.getvalue())

    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / "games.csv"
    games = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            games = list(csv.DictReader(f))
        if any(float(g["seconds"]) != args.seconds or g.get("board") != board_for(int(g["game"]), args.empty_only).name
               or (int(g["game"]), g["opponent"], g["first"], g["second"]) not in batch for g in games):
            parser.error("The existing results use a different schedule. Choose another --output folder.")
    done = {(int(g["game"]), g["opponent"]) for g in games}
    warmup = True
    for game, opponent, first, second in batch:
        if (game, opponent) in done:
            continue
        board = board_for(game, args.empty_only)
        print(f"Game {len(games)+1}/{len(batch)}: {first} vs {second} ({board.name})", flush=True)
        log = io.StringIO()
        with redirect_stdout(log):
            result = play_game(str(board), first, second, args.seconds, verbose=True, warmup=warmup)
        warmup = False
        transcript = log.getvalue()
        (args.output / f"{opponent}-{game:02d}.txt").write_text(transcript, encoding="utf-8")
        player = 1 if first == AGENT else 2
        outcome = {1: "win", 0.5: "draw", 0: "loss"}[result[player - 1]]
        games.append(dict(game=game, opponent=opponent, first=first, second=second,
                          board=board.name, seconds=args.seconds, outcome=outcome,
                          **game_details(transcript, player)))
        write_csv(path, games)
        write_csv(args.output / "summary.csv", list(summarize(games)))
        print(f"  {AGENT} {outcome}", flush=True)
    print(f"Results: {args.output.resolve()}")


if __name__ == "__main__":
    main()
