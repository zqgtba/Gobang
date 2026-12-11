"""Small fixed-opening baseline. Short matches and puzzle accuracy are not an Elo estimate."""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import platform
from time import perf_counter

from gobang_studio.ai import analyze, legal
from gobang_studio.game import Game, Options

LEVELS = ("easy", "medium", "hard")
OPENINGS = (
    [[7, 7], [7, 8]],
    [[7, 7], [8, 8], [6, 7], [5, 7]],
)


def valid(game, point):
    return (point is not None and not game.board[point[0]][point[1]]
            and legal(game.board, point, game.turn, game.options.rule))


def run(max_plies):
    puzzles = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ai-puzzles.json").read_text())
    latency = {level: [] for level in LEVELS}
    depths = {level: Counter() for level in LEVELS}
    results = {level: {} for level in LEVELS}

    def choose(game, level):
        start = perf_counter()
        choice = analyze(game, level)
        latency[level].append(round((perf_counter() - start) * 1000, 3))
        if not choice or not valid(game, choice.point):
            raise AssertionError(f"{level} returned an illegal move")
        depths[level][choice.depth] += 1
        return list(choice.point)

    for level in LEVELS:
        for puzzle in puzzles:
            game = Game.replay(Options("local", rule=puzzle["rule"]), puzzle["moves"])
            move = choose(game, level)
            results[level][puzzle["name"]] = {
                "point": move, "passed": (move in puzzle["answers"] if "answers" in puzzle
                                         else move not in puzzle["excluded"]),
            }

    matches = []
    for first, second in combinations(LEVELS, 2):
        for opening_no, opening in enumerate(OPENINGS, 1):
            for black, white in ((first, second), (second, first)):
                game = Game.replay(Options("local"), opening)
                while not game.finished and len(game.moves) < max_plies:
                    game.play(choose(game, black if game.turn == 1 else white))
                victor = (black if game.winner == 1 else white) if game.winner else None
                matches.append({"opening": opening_no, "black": black, "white": white,
                                "winner": victor, "plies": len(game.moves),
                                "result": game.reason or "cutoff"})

    def percentile(values, p):
        return sorted(values)[math.ceil(len(values) * p) - 1]

    summary = {}
    for level in LEVELS:
        games = [game for game in matches if level in (game["black"], game["white"])]
        summary[level] = {
            "puzzles_passed": sum(item["passed"] for item in results[level].values()),
            "puzzles_total": len(puzzles), "wins": sum(game["winner"] == level for game in games),
            "losses": sum(game["winner"] not in (None, level) for game in games),
            "draws": sum(game["result"] == "draw" for game in games),
            "cutoffs": sum(game["result"] == "cutoff" for game in games),
            "moves_timed": len(latency[level]), "p50_ms": percentile(latency[level], .50),
            "p95_ms": percentile(latency[level], .95), "completed_depths": dict(sorted(depths[level].items())),
        }
    return {"machine": platform.machine(), "python": platform.python_version(), "max_plies": max_plies,
            "summary": summary, "puzzles": results, "matches": matches}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-plies", type=int, default=50)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.max_plies)
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
