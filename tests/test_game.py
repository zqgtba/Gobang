import unittest
from copy import deepcopy

from gobang_studio.ai import choose_move
from gobang_studio.game import (
    BLACK, SIZE, WHITE, Game, GameError, Options, import_legacy, winning_line,
)
from gobang_studio.server import dispatch


class RulesTest(unittest.TestCase):
    def test_directions_at_edges(self):
        paths = [
            [(0, index) for index in range(5)],
            [(index, 14) for index in range(5)],
            [(index, index) for index in range(5)],
            [(index, 14 - index) for index in range(5)],
        ]
        for path in paths:
            with self.subTest(path=path):
                moves = [move for pair in zip(path, [(14, col) for col in (0, 2, 4, 6, 8)]) for move in pair][:-1]
                game = Game.replay(Options("local"), moves)
                self.assertEqual(game.winner, BLACK)
                self.assertEqual(set(game.win_line), set(path))
                self.assertIsNone(game.snapshot()["turn"])
                with self.assertRaises(GameError):
                    game.play((10, 10))

    def test_freestyle_and_exact_five_disagree_on_overline(self):
        black = [(4, col) for col in (0, 1, 3, 4, 5, 2)]
        white = [(12, col) for col in (0, 2, 4, 6, 8)]
        moves = [move for pair in zip(black, white) for move in pair] + [black[-1]]
        free = Game.replay(Options("local"), moves)
        exact = Game.replay(Options("local", rule="exact5"), moves)
        self.assertEqual(len(free.win_line), 6)
        self.assertFalse(exact.finished)
        self.assertEqual(exact.turn, WHITE)

    def test_exact_five_can_win_in_another_direction(self):
        board = [[0] * SIZE for _ in range(SIZE)]
        for col in range(6):
            board[2][col] = BLACK
        for row in range(5):
            board[row][2] = BLACK
        self.assertEqual(winning_line(board, 2, 2, BLACK, "exact5"), [(row, 2) for row in range(5)])

    def test_draw_on_full_board(self):
        black, white = [], []
        for row in range(SIZE):
            for col in range(SIZE):
                (black if (row + 2 * col) % 4 < 2 else white).append((row, col))
        moves = [move for pair in zip(black, white) for move in pair] + [black[-1]]
        game = Game.replay(Options("local"), moves)
        self.assertEqual(len(game.moves), SIZE * SIZE)
        self.assertTrue(game.snapshot()["draw"])
        self.assertIsNone(choose_move(game))

    def test_invalid_move_does_not_change_state(self):
        game = Game.replay(Options(), [[7, 7]])
        before = deepcopy(game.snapshot())
        for point in ([-1, 7], [True, 2], [2.5, 2], [15, 0], [7, 7], [], None):
            with self.subTest(point=point), self.assertRaises(GameError):
                game.play(point)
        self.assertEqual(game.snapshot(), before)
        self.assertEqual(sum(bool(value) for row in game.board for value in row), 1)

    def test_undo_rebuilds_board_and_allows_reusing_point(self):
        game = Game.replay(Options(), [[7, 7], [7, 8], [8, 8], [9, 8]])
        undone = game.undo()
        self.assertEqual(undone.moves, [(7, 7), (7, 8)])
        self.assertEqual(undone.board[8][8], 0)
        undone.play([8, 8])
        self.assertEqual(undone.board[8][8], BLACK)
        self.assertEqual(len(game.moves), 4)

    def test_undo_after_terminal_move_clears_win(self):
        moves = [[0, 0], [5, 0], [0, 1], [5, 2], [0, 2], [5, 4], [0, 3], [5, 6], [0, 4]]
        game = Game.replay(Options("local"), moves)
        self.assertTrue(game.finished)
        self.assertFalse(game.undo().finished)
        self.assertEqual(game.undo().win_line, [])


class RecordTest(unittest.TestCase):
    def test_import_legacy_pixel_coordinates(self):
        game = import_legacy("\ufeff0 3 2 260 260 290 320 1 2")
        self.assertEqual(game.options, Options("cpu", "hard"))
        self.assertEqual(game.moves, [(7, 7), (9, 8)])

    def test_reject_corrupt_records(self):
        for record in ("0 2 2 260 260 2", "0 2 1 261 260 1", "0 2 1 260 260 2", "0 2 1 500 50 1"):
            with self.subTest(record=record), self.assertRaises(GameError):
                import_legacy(record)
        with self.assertRaises(GameError):
            dispatch({"record": {"version": True, "moves": []}})

    def test_resume_v2_mid_cpu_turn(self):
        record = {"version": 1, "options": {"mode": "cpu", "level": "easy"}, "moves": [[7, 7]]}
        result = dispatch({"record": record, "action": "reply"})
        self.assertEqual(len(result["moves"]), 2)
        self.assertEqual(result["turn"], BLACK)


class ComputerTest(unittest.TestCase):
    def test_opening_and_legal_response_at_all_levels(self):
        for level in ("easy", "medium", "hard"):
            options = Options("cpu", level)
            game = Game(options)
            self.assertEqual(choose_move(game), (7, 7))
            game.play([7, 7])
            before = deepcopy(game.board)
            row, col = choose_move(game)
            self.assertEqual(game.board[row][col], 0)
            self.assertEqual(game.board, before)

    def test_win_before_block(self):
        game = Game.replay(Options(), [
            [0, 0], [7, 4], [0, 1], [7, 5], [0, 2], [7, 6], [0, 3], [7, 7], [7, 3],
        ])
        self.assertEqual(choose_move(game, "hard"), (7, 8))

    def test_urgent_block(self):
        game = Game.replay(Options(), [[1, 0], [4, 4], [1, 1], [6, 5], [1, 2], [9, 5], [1, 3]])
        for level in ("easy", "medium", "hard"):
            self.assertEqual(choose_move(game, level), (1, 4))

    def test_no_cpu_move_after_human_wins(self):
        moves = [[0, 0], [5, 0], [0, 1], [5, 2], [0, 2], [5, 4], [0, 3], [5, 6]]
        result = dispatch({"action": "move", "point": [0, 4], "record": {"moves": moves}})
        self.assertEqual(result["winner"], BLACK)
        self.assertEqual(len(result["moves"]), 9)


if __name__ == "__main__":
    unittest.main()
