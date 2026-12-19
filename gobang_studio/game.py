"""Authoritative rules and record validation for a 15 × 15 board."""
from dataclasses import asdict, dataclass

SIZE = 15
BLACK, WHITE = 1, 2
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
RULES = ("freestyle", "exact5", "black_forbidden")
LEVELS = ("easy", "medium", "hard")
MODES = ("local", "cpu")
ENGINES = ("local", "bailian")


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


def wins_with_length(length, rule, color=BLACK):
    return length == 5 or (length > 5 and
        (rule == "freestyle" or (rule == "black_forbidden" and color == WHITE)))


def winning_line(board, row, col, color, rule):
    for dr, dc in DIRECTIONS:
        points = line(board, row, col, dr, dc, color)
        if wins_with_length(len(points), rule, color):
            return points
    return []


def windows(board, row, col, direction):
    dr, dc = direction
    for start in range(-4, 1):
        points = tuple((row + step * dr, col + step * dc) for step in range(start, start + 5))
        if inside(*points[0]) and inside(*points[-1]):
            yield points


def fours(board, row, col, directions=DIRECTIONS):
    threats = {}
    for direction in directions:
        for points in windows(board, row, col, direction):
            stones = frozenset(point for point in points if board[point[0]][point[1]] == BLACK)
            holes = [point for point in points if board[point[0]][point[1]] == 0]
            if len(stones) != 4 or len(holes) != 1:
                continue
            r, c = holes[0]
            if len(line(board, r, c, *direction, BLACK)) == 5 and not overline(board, r, c):
                threats.setdefault(stones, set()).add((r, c))
    return threats


def overline(board, row, col):
    return any(len(line(board, row, col, dr, dc, BLACK)) > 5 for dr, dc in DIRECTIONS)


def open_threes(board, row, col):
    threes = set()
    for direction in DIRECTIONS:
        dr, dc = direction
        nearby = [(row + step * dr, col + step * dc) for step in range(-3, 4) if step]
        # A straight four containing the new stone needs two existing partners
        # within three intersections, even before testing the extension.
        if sum(1 for r, c in nearby if inside(r, c) and board[r][c] == BLACK) < 2:
            continue
        for r, c in nearby:
            if not inside(r, c) or board[r][c]:
                continue
            board[r][c] = BLACK
            try:
                threats = fours(board, row, col, (direction,))
                extensions = [stones - {(r, c)} for stones, ends in threats.items()
                              if (r, c) in stones and len(ends) == 2]
                if (extensions and not overline(board, r, c)
                        and not winning_line(board, r, c, BLACK, "exact5")
                        and len(fours(board, r, c)) < 2):
                    threes.update(extensions)
            finally:
                board[r][c] = 0
    return threes


def move_outcome(board, row, col, color, rule):
    """Inspect a stone already placed in the board."""
    if rule == "black_forbidden" and color == BLACK and overline(board, row, col):
        return "overline", []
    win = winning_line(board, row, col, color, rule)
    if win:
        return "five", win
    if rule == "black_forbidden" and color == BLACK:
        if len(fours(board, row, col)) > 1:
            return "double_four", []
        if len(open_threes(board, row, col)) > 1:
            return "double_three", []
    return None, []


FORBIDDEN = ("overline", "double_four", "double_three")


@dataclass(frozen=True)
class Options:
    mode: str = "cpu"
    level: str = "medium"
    rule: str = "freestyle"
    human: int = BLACK
    engine: str = "local"

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise GameError("对局设置格式无效。")
        options = cls(data.get("mode", "cpu"), data.get("level", "medium"),
                      data.get("rule", "freestyle"), data.get("human", BLACK),
                      data.get("engine", "local"))
        if (options.mode not in MODES or options.level not in LEVELS or options.rule not in RULES
                or type(options.human) is not int or options.human not in (BLACK, WHITE)):
            raise GameError("对局模式、执子、难度或规则无效。")
        if options.engine not in ENGINES or (options.mode == "local" and options.engine != "local"):
            raise GameError("电脑对手设置无效。")
        return options


class Game:
    def __init__(self, options=None, source=None):
        self.options = options or Options()
        self.source = source
        self.board = [[0] * SIZE for _ in range(SIZE)]
        self.moves = []
        self.turn = BLACK
        self.winner = None
        self.reason = None
        self.win_line = []

    @property
    def archived(self):
        return bool(self.source and self.source["format"] == "winforms-txt")

    @property
    def finished(self):
        return self.archived or self.reason is not None

    @property
    def computer_turn(self):
        return not self.finished and self.options.mode == "cpu" and self.turn != self.options.human

    def play(self, point):
        if self.finished:
            raise GameError("对局已结束或为只读档案。")
        self._append(point)
        row, col = point
        self.reason, self.win_line = move_outcome(self.board, row, col, self.turn, self.options.rule)
        if self.reason:
            self.winner = 3 - self.turn if self.reason in FORBIDDEN else self.turn
        elif len(self.moves) == SIZE * SIZE:
            self.reason = "draw"
        self.turn = 3 - self.turn
        if not self.finished and self.turn == BLACK and self.options.rule == "black_forbidden":
            if not self._black_can_move():
                self.reason, self.winner = "no_legal_move", WHITE

    def _append(self, point):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise GameError("落子坐标格式无效。")
        row, col = point
        if type(row) is not int or type(col) is not int or not inside(row, col):
            raise GameError("落子点超出棋盘。")
        if self.board[row][col]:
            raise GameError("该交叉点已有棋子。")
        self.board[row][col] = self.turn
        self.moves.append((row, col))

    def _black_can_move(self):
        for r, row in enumerate(self.board):
            for c, value in enumerate(row):
                if value:
                    continue
                row[c] = BLACK
                try:
                    reason, _ = move_outcome(self.board, r, c, BLACK, self.options.rule)
                finally:
                    row[c] = 0
                if reason not in FORBIDDEN:
                    return True
        return False

    @classmethod
    def replay(cls, options, moves, source=None):
        if not isinstance(moves, list) or len(moves) > SIZE * SIZE:
            raise GameError("棋谱步数无效。")
        game = cls(options, source)
        if game.archived:
            for move in moves:
                game._append(move)
                game.turn = 3 - game.turn
            code = source["resultCode"]
            game.winner = code or None
            game.reason = "legacy_result" if code else "legacy_unfinished"
        else:
            for move in moves:
                game.play(move)
        return game

    def undo(self):
        if self.archived:
            raise GameError("历史档案为只读。")
        if self.options.mode == "local":
            end = max(0, len(self.moves) - 1)
        else:
            end = next((index for index in range(len(self.moves) - 1, -1, -1)
                        if index % 2 + 1 == self.options.human), len(self.moves))
        return self.replay(self.options, self.moves[:end], self.source)

    def snapshot(self):
        options = asdict(self.options)
        if self.options.engine == "local":
            # Keep existing local snapshots and their migration fingerprints stable.
            options.pop("engine")
        if self.archived:
            options["rule"] = "unknown"
        return {
            "version": 2, "options": options, "moves": self.moves[:],
            "turn": None if self.finished else self.turn, "winner": self.winner,
            "draw": self.reason == "draw", "reason": self.reason, "winLine": self.win_line[:],
            "source": self.source, "archived": self.archived,
        }


def read_record(record):
    if not isinstance(record, dict):
        raise GameError("棋谱格式无效。")
    version = record.get("version", 1)
    if type(version) is not int or version not in (1, 2):
        raise GameError("棋谱版本不受支持。")
    options = record.get("options", {})
    source = {"format": "studio-v2"} if version == 1 and record else record.get("source")
    if source is not None:
        if not isinstance(source, dict) or source.get("format") not in ("winforms-txt", "studio-v2", "fork"):
            raise GameError("棋谱来源无效。")
        if source["format"] == "winforms-txt":
            code = source.get("resultCode")
            if type(code) is not int or code not in (0, 1, 2) or not isinstance(options, dict):
                raise GameError("旧棋谱结果无效。")
            source = {"format": "winforms-txt", "resultCode": code}
            options = {**options, "rule": "freestyle"}
        elif source["format"] == "fork":
            parent = source.get("parentId", "")
            if not isinstance(parent, str) or len(parent) > 36:
                raise GameError("派生棋谱来源无效。")
            source = {"format": "fork", "parentId": parent}
        else:
            source = {"format": "studio-v2"}
    return Game.replay(Options.parse(options), record.get("moves", []), source)


def import_legacy(record):
    """Translate WinForms pixel positions and retain the author's result code."""
    try:
        result, mode, count, *fields = map(int, record.lstrip("\ufeff").split())
        if result not in (0, 1, 2) or mode not in (1, 2, 3) or not 0 <= count <= SIZE * SIZE:
            raise ValueError
        if len(fields) != 3 * count:
            raise ValueError
        coords, colors = fields[:2 * count], fields[2 * count:]
        if any((pixel - 50) % 30 for pixel in coords):
            raise ValueError
        if any(color != index % 2 + 1 for index, color in enumerate(colors)):
            raise ValueError
    except (ValueError, AttributeError) as error:
        raise GameError("无法识别旧版棋谱，或棋子坐标与顺序无效。") from error
    options = Options("local" if mode == 1 else "cpu", "hard" if mode == 3 else "easy")
    moves = [((y - 50) // 30, (x - 50) // 30) for x, y in zip(coords[::2], coords[1::2])]
    return Game.replay(options, moves, {"format": "winforms-txt", "resultCode": result})
