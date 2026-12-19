"""Local tactical ordering, iterative alpha-beta and bounded threat extensions."""
from dataclasses import dataclass
from time import monotonic

from .game import BLACK, DIRECTIONS, FORBIDDEN, SIZE, inside, move_outcome, winning_line, wins_with_length

CENTER = SIZE // 2
MATE = 1_000_000
PATTERNS = {(4, 2): 24_000, (4, 1): 3_500, (3, 2): 950, (3, 1): 110,
            (2, 2): 85, (2, 1): 12, (1, 2): 3}
# budget in seconds, maximum depth, candidate width, forced extensions
LEVELS = {"easy": (0.040, 1, 6, 0), "medium": (0.125, 3, 8, 2),
          "hard": (0.420, 6, 12, 4)}


@dataclass(frozen=True)
class Choice:
    point: tuple[int, int]
    explanation: str
    depth: int = 0
    nodes: int = 0
    alternatives: tuple[tuple[int, int], ...] = ()
    variation: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class Candidate:
    point: tuple[int, int]
    attack: int
    defense: int


class SearchLimit(Exception):
    pass


def shape_score(board, row, col, color, rule):
    score = 0
    for dr, dc in DIRECTIONS:
        length = 1
        ends = []
        for step in (-1, 1):
            r, c = row + step * dr, col + step * dc
            while inside(r, c) and board[r][c] == color:
                length += 1
                r, c = r + step * dr, c + step * dc
            if inside(r, c) and not board[r][c]:
                ends.append((r, c, step))
        if wins_with_length(length, rule, color):
            score += MATE
            continue
        score += PATTERNS.get((length, len(ends)), 0)
        for r, c, step in ends:
            span = length + 1
            r, c = r + step * dr, c + step * dc
            while inside(r, c) and board[r][c] == color:
                span += 1
                r, c = r + step * dr, c + step * dc
            if span > length + 1 and wins_with_length(span, rule, color):
                score += 2_800
    return min(MATE, score)


def candidates(board):
    stones = [(r, c) for r, row in enumerate(board) for c, value in enumerate(row) if value]
    if not stones:
        return {(CENTER, CENTER)}
    return {(row, col) for r, c in stones
            for row in range(max(0, r - 2), min(SIZE, r + 3))
            for col in range(max(0, c - 2), min(SIZE, c + 3)) if not board[row][col]}


def legal(board, point, color, rule):
    r, c = point
    if not inside(r, c) or board[r][c]:
        return False
    if rule != "black_forbidden" or color != BLACK:
        return True
    board[r][c] = color
    try:
        reason, _ = move_outcome(board, r, c, color, rule)
        return reason not in FORBIDDEN
    finally:
        board[r][c] = 0


def distance(point):
    return abs(point[0] - CENTER) + abs(point[1] - CENTER)


class Search:
    def __init__(self, board, rule, level, budget, node_limit):
        self.board, self.rule = board, rule
        self.level = level
        seconds, self.depth, self.width, self.extensions = LEVELS[level]
        self.deadline = monotonic() + (seconds if budget is None else budget)
        self.node_limit = node_limit
        self.nodes = 0
        self.table = {}
        self.order_cache = {}

    def check(self):
        if monotonic() >= self.deadline or (self.node_limit and self.nodes >= self.node_limit):
            raise SearchLimit

    def ordered(self, color):
        key = (tuple(bytes(row) for row in self.board), color)
        if key in self.order_cache:
            return self.order_cache[key]
        result = []
        for row, col in sorted(candidates(self.board)):
            self.check()
            point = row, col
            attack = shape_score(self.board, row, col, color, self.rule)
            defend = shape_score(self.board, row, col, 3 - color, self.rule)
            if defend == MATE and not legal(self.board, point, 3 - color, self.rule):
                defend = 0
            result.append(Candidate(point, attack, defend))
        result.sort(key=lambda move: (
            -int(move.attack == MATE), -int(move.defense == MATE),
            -(move.attack * (2 if self.level == "easy" else 1) + move.defense),
            distance(move.point), move.point,
        ))
        # Check black restrictions for forcing moves and for all searched candidates.
        selected, threats = [], []
        for move in result:
            self.check()
            if move.defense == MATE:
                threats.append(move)
            if (len(selected) < self.width or move.defense == MATE or move.attack == MATE):
                if legal(self.board, move.point, color, self.rule):
                    selected.append(move)
        self.order_cache[key] = selected, threats
        return selected, threats

    def winning_points(self, move, color):
        """New winning replies must share a line with this stone."""
        if move.attack < 2_800:
            return []
        row, col = move.point
        self.board[row][col] = color
        try:
            wins = []
            for dr, dc in DIRECTIONS:
                self.check()
                for step in (-1, 1):
                    for offset in range(1, 5):
                        r, c = row + offset * step * dr, col + offset * step * dc
                        if not inside(r, c) or self.board[r][c] == 3 - color:
                            break
                        if not self.board[r][c]:
                            if (winning_line(self.board, r, c, color, self.rule)
                                    and legal(self.board, (r, c), color, self.rule)):
                                wins.append((r, c))
                            break
            return wins
        finally:
            self.board[row][col] = 0

    def forcing_line(self, moves, color, remaining):
        """Prove a win through consecutive fours, including the forced blocks.

        At entry the opponent has no immediate win, or moves contains only
        the unique legal block. Never assume the opponent ignores a counter-four.
        """
        forcing = []
        for move in moves:
            self.check()
            if move.attack == MATE:
                return (move.point,)
            wins = self.winning_points(move, color)
            if len(wins) >= 2:
                return (move.point,)
            if wins:
                forcing.append((move.point, wins[0]))
        for attack, block in forcing:
            self.check()
            r, c = attack
            br, bc = block
            self.board[r][c] = color
            try:
                if not legal(self.board, block, 3 - color, self.rule):
                    return (attack,)
                if remaining <= 1:
                    continue
                self.board[br][bc] = 3 - color
                self.nodes += 1
                replies, threats = self.ordered(color)
                if not replies:
                    continue
                if replies[0].attack == MATE:
                    return (attack, block, replies[0].point)
                if len(threats) > 1:
                    continue
                if threats:
                    replies = [reply for reply in replies if reply.defense == MATE]
                rest = self.forcing_line(replies, color, remaining - 1)
                if rest:
                    return (attack, block, *rest)
            finally:
                self.board[r][c] = self.board[br][bc] = 0
        return ()

    def search(self, color, depth, extensions, alpha, beta, ply):
        self.check()
        self.nodes += 1
        key = (tuple(bytes(row) for row in self.board), color, depth, extensions, ply)
        if key in self.table:
            return self.table[key]
        moves, threats = self.ordered(color)
        if not moves:
            if candidates(self.board):
                # A neighboring candidate can be forbidden while a distant one remains legal.
                return -5_000
            return 0
        if moves[0].attack == MATE:
            return MATE - ply
        defense = [move for move in moves if move.defense == MATE]
        if len(threats) > 1 or (threats and not defense):
            return -MATE + ply + 1
        if depth <= 0 and not (defense and extensions > 0):
            return max(move.attack for move in moves) - max(move.defense for move in moves)
        lower_bound = alpha
        best = -2 * MATE
        for move in defense or moves[:max(5, self.width // 2)]:
            r, c = move.point
            self.board[r][c] = color
            try:
                score = -self.search(3 - color, depth - 1, extensions - (depth <= 0),
                                     -beta, -alpha, ply + 1)
            finally:
                self.board[r][c] = 0
            best = max(best, score)
            alpha = max(alpha, score)
            if alpha >= beta:
                break
        if lower_bound < best < beta:
            self.table[key] = best
        return best

    def root(self, moves, color, depth):
        best, score = moves[0], -2 * MATE
        for move in moves:
            self.check()
            r, c = move.point
            self.board[r][c] = color
            try:
                value = -self.search(3 - color, depth - 1, self.extensions,
                                     -2 * MATE, -score, 1)
            finally:
                self.board[r][c] = 0
            if value > score:
                best, score = move, value
        return best, score


def analyze(game, level=None, *, budget=None, node_limit=None):
    if game.finished:
        return None
    color, rule = game.turn, game.options.rule
    board = [row[:] for row in game.board]
    search = Search(board, rule, level or game.options.level, budget, node_limit)
    nearby = candidates(board)
    point = next((p for p in sorted(nearby, key=lambda p: (distance(p), p))
                  if legal(board, p, color, rule)), None)
    if point is None:
        point = next((p for r, row in enumerate(board) for c, value in enumerate(row)
                      if not value and (p := (r, c)) not in nearby and legal(board, p, color, rule)), None)
    if point is None:
        return None
    fallback = Choice(point, "合法备选落点")
    try:
        blocks = []
        for r, c in sorted(nearby, key=lambda p: (distance(p), p)):
            search.check()
            if winning_line(board, r, c, color, rule) and legal(board, (r, c), color, rule):
                return Choice((r, c), "此手成五")
            if (winning_line(board, r, c, 3 - color, rule)
                    and legal(board, (r, c), 3 - color, rule)):
                blocks.append((r, c))
                if legal(board, (r, c), color, rule):
                    fallback = Choice((r, c), "封堵对手的胜点")
        if len(blocks) == 1 and fallback.point == blocks[0] and legal(board, blocks[0], color, rule):
            return Choice(blocks[0], "挡住对手下一手成五")
        moves, threats = search.ordered(color)
    except SearchLimit:
        return fallback
    if not moves:
        return fallback
    best = moves[0]
    if best.attack == MATE:
        return Choice(best.point, "此手成五")
    defense = [move for move in moves if move.defense == MATE]
    if defense:
        reason = "挡住对手下一手成五" if len(threats) == 1 else "对手有多个胜点，先封堵一个"
        return Choice(defense[0].point, reason)
    if not threats and search.level != "easy":
        deadline = search.deadline
        search.deadline = min(deadline, monotonic() + (0.085 if search.level == "hard" else 0.025))
        try:
            line = search.forcing_line(moves, color, 3 if search.level == "hard" else 1)
            if line:
                reason = "连续冲四，迫使对方应手" if len(line) > 1 else "形成对方无法完全封堵的胜点"
                return Choice(line[0], reason, nodes=search.nodes, variation=line)
        except SearchLimit:
            pass
        finally:
            search.deadline = deadline
    completed = 0
    decisive = False
    if len(moves) > 1:
        for depth in range(1, search.depth + 1):
            try:
                best, score = search.root(moves, color, depth)
            except SearchLimit:
                break
            completed = depth
            if abs(score) >= MATE - 32:
                decisive = True
                break
            # Put the previous principal move first to tighten bounds.
            moves = [best] + [move for move in moves if move != best]
    explanation = "兼顾成形和封堵" if completed else "按攻防棋形选点"
    alternatives = () if threats or decisive else tuple(
        move.point for move in moves if move.point != best.point
    )[:4]
    return Choice(best.point, explanation, completed, search.nodes, alternatives)


def choose_move(game, level=None):
    choice = analyze(game, level)
    return choice.point if choice else None
