"""Rules and replay validation for a 15 × 15 board."""
from dataclasses import dataclass

SIZE = 15
BLACK, WHITE = 1, 2
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
RULES = ("freestyle", "exact5")
LEVELS = ("easy", "medium", "hard")
MODES = ("local", "cpu")


class GameError(ValueError):
    """An invalid game record or action."""


def inside(row, col):
    return 0 <= row < SIZE and 0 <= col < SIZE


def line(board, row, col, dr, dc, color):
    before, after = [], []
    for step, points in ((-1, before), (1, after)):
        r, c = row + step * dr, col + step * dc
        while inside(r, c) and board[r][c] == color:
            points.append((r, c))
            r, c = r + step * dr, c + step * dc
    return before[::-1] + [(row, col)] + after


def wins_with_length(length, rule):
    return length == 5 or (rule == "freestyle" and length > 5)


def winning_line(board, row, col, color, rule):
    for dr, dc in DIRECTIONS:
        points = line(board, row, col, dr, dc, color)
        if wins_with_length(len(points), rule):
            return points
    return []


@dataclass(frozen=True)
class Options:
    mode: str = "cpu"
    level: str = "medium"
    rule: str = "freestyle"

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise GameError("对局设置格式无效。")
        options = cls(data.get("mode", "cpu"), data.get("level", "medium"),
                      data.get("rule", "freestyle"))
        if options.mode not in MODES or options.level not in LEVELS or options.rule not in RULES:
            raise GameError("对局模式、难度或规则无效。")
        return options


class Game:
    def __init__(self, options=None):
        self.options = options or Options()
        self.board = [[0] * SIZE for _ in range(SIZE)]
        self.moves = []
        self.turn = BLACK
        self.winner = None
        self.win_line = []

    @property
    def finished(self):
        return self.winner is not None or len(self.moves) == SIZE * SIZE

    def play(self, point):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise GameError("落子坐标格式无效。")
        row, col = point
        if type(row) is not int or type(col) is not int or not inside(row, col):
            raise GameError("落子点超出棋盘。")
        if self.finished:
            raise GameError("对局已经结束。")
        if self.board[row][col]:
            raise GameError("该交叉点已有棋子。")
        self.board[row][col] = self.turn
        self.moves.append((row, col))
        self.win_line = winning_line(self.board, row, col, self.turn, self.options.rule)
        if self.win_line:
            self.winner = self.turn
        self.turn = 3 - self.turn

    @classmethod
    def replay(cls, options, moves):
        if not isinstance(moves, list) or len(moves) > SIZE * SIZE:
            raise GameError("棋谱步数无效。")
        game = cls(options)
        for move in moves:
            game.play(move)
        return game

    def undo(self):
        count = 1
        if self.options.mode == "cpu" and len(self.moves) % 2 == 0:
            count = 2
        return self.replay(self.options, self.moves[:-count])

    def snapshot(self):
        return {
            "version": 1, "options": vars(self.options), "moves": self.moves,
            "turn": None if self.finished else self.turn, "winner": self.winner,
            "draw": self.finished and self.winner is None, "winLine": self.win_line,
        }


def import_legacy(record):
    """Translate WinForms text saves from pixel positions into intersections."""
    try:
        result, mode, count, *fields = map(int, record.lstrip("\ufeff").split())
        if result not in (0, 1, 2) or mode not in (1, 2, 3) or not 0 <= count <= SIZE * SIZE:
            raise ValueError
        if len(fields) != 3 * count:
            raise ValueError
        coords, colors = fields[:2 * count], fields[2 * count:]
        if any((pixel - 50) % 30 for pixel in coords):
            raise ValueError
        if any(color != (index % 2) + 1 for index, color in enumerate(colors)):
            raise ValueError
    except (ValueError, AttributeError) as error:
        raise GameError("无法识别旧版棋谱，或棋子坐标与顺序无效。") from error
    options = Options("local" if mode == 1 else "cpu", "hard" if mode == 3 else "easy")
    moves = [((y - 50) // 30, (x - 50) // 30) for x, y in zip(coords[::2], coords[1::2])]
    return Game.replay(options, moves)
