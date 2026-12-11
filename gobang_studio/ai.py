"""Deterministic tactical move ordering and bounded alpha-beta search."""
from time import monotonic

from .game import DIRECTIONS, SIZE, inside, line, wins_with_length

CENTER = SIZE // 2
WIN = 1_000_000
PATTERNS = {
    (4, 2): 24_000, (4, 1): 4_000, (3, 2): 1_200, (3, 1): 110,
    (2, 2): 80, (2, 1): 15, (1, 2): 4,
}


def shape_score(board, row, col, color, rule):
    score = 0
    for dr, dc in DIRECTIONS:
        points = line(board, row, col, dr, dc, color)
        if wins_with_length(len(points), rule):
            return WIN
        first_r, first_c = points[0]
        last_r, last_c = points[-1]
        # A single gap can still complete a five, including on the board edge.
        open_ends = 0
        for r, c, step in ((first_r - dr, first_c - dc, -1), (last_r + dr, last_c + dc, 1)):
            if not inside(r, c) or board[r][c]:
                continue
            open_ends += 1
            span = len(points) + 1
            r, c = r + step * dr, c + step * dc
            while inside(r, c) and board[r][c] == color:
                span += 1
                r, c = r + step * dr, c + step * dc
            if span > len(points) + 1 and wins_with_length(span, rule):
                score += 2_400
        score += PATTERNS.get((len(points), open_ends), 0)
    return score


def candidates(board):
    stones = [(r, c) for r, row in enumerate(board) for c, value in enumerate(row) if value]
    if not stones:
        return {(CENTER, CENTER)}
    return {
        (row, col)
        for r, c in stones
        for row in range(max(0, r - 2), min(SIZE, r + 3))
        for col in range(max(0, c - 2), min(SIZE, c + 3))
        if not board[row][col]
    }


def ranked(board, color, rule):
    rows = []
    for row, col in candidates(board):
        attack = shape_score(board, row, col, color, rule)
        defend = shape_score(board, row, col, 3 - color, rule)
        distance = abs(row - CENTER) + abs(col - CENTER)
        rows.append((attack, defend, distance, (row, col)))
    rows.sort(key=lambda value: (
        -int(value[0] == WIN), -int(value[1] == WIN),
        -(value[0] + value[1]), value[2], value[3],
    ))
    return rows


class SearchLimit(Exception):
    pass


class Search:
    def __init__(self, board, rule):
        self.board = board
        self.rule = rule
        self.deadline = monotonic() + 0.28
        self.nodes = 0

    def negamax(self, color, depth, alpha, beta):
        self.nodes += 1
        if self.nodes > 300 or monotonic() >= self.deadline:
            raise SearchLimit
        moves = ranked(self.board, color, self.rule)
        if not moves:
            return 0
        if moves[0][0] == WIN:
            return WIN + depth
        blocks = [move for move in moves if move[1] == WIN]
        if len(blocks) > 1:
            return -WIN - depth
        if depth == 0:
            attack = max(move[0] for move in moves)
            danger = max(move[1] for move in moves)
            return attack - danger
        best = -2 * WIN
        for _, _, _, (row, col) in blocks or moves[:6]:
            self.board[row][col] = color
            try:
                value = -self.negamax(3 - color, depth - 1, -beta, -alpha)
            finally:
                self.board[row][col] = 0
            best = max(best, value)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return best

    def improve(self, moves, color, fallback):
        best, best_score = fallback, -2 * WIN
        for _, _, _, (row, col) in moves:
            self.board[row][col] = color
            try:
                score = -self.negamax(3 - color, 1, -2 * WIN, -best_score)
            except SearchLimit:
                break
            finally:
                self.board[row][col] = 0
            if score > best_score:
                best, best_score = (row, col), score
        return best


def choose_move(game, level=None):
    if game.finished:
        return None
    color = game.turn
    rule = game.options.rule
    level = level or game.options.level
    board = [row[:] for row in game.board]
    moves = ranked(board, color, rule)
    attack, defend, _, first = moves[0]
    if attack == WIN or defend == WIN or level == "medium" or len(moves) == 1:
        return first
    if level == "easy":
        return max(moves, key=lambda move: move[0] * 2 + move[1])[3]
    return Search(board, rule).improve(moves[:7], color, first)
