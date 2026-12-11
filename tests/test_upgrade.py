import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gobang_studio.ai import analyze, legal
from gobang_studio.game import BLACK, WHITE, SIZE, Game, GameError, Options, import_legacy, move_outcome, read_record
from gobang_studio.library import Conflict, Library
from gobang_studio.server import dispatch_library

LEGACY = (Path(__file__).parent / "fixtures" / "winforms-double-three.txt").read_text()


def board_with(black, white=()):
    board = [[0] * SIZE for _ in range(SIZE)]
    for stones, color in ((black, BLACK), (white, WHITE)):
        for row, col in stones:
            board[row][col] = color
    return board


class RuleUpgradeTest(unittest.TestCase):
    def outcome(self, black, white=(), color=BLACK):
        return move_outcome(board_with(black, white), 7, 7, color, "black_forbidden")[0]

    def test_double_three_game(self):
        archived = import_legacy(LEGACY)
        current = Game.replay(Options("local", rule="black_forbidden"), archived.moves)
        self.assertEqual((current.reason, current.winner), ("double_three", WHITE))

    def test_one_open_four_is_one_threat(self):
        self.assertIsNone(self.outcome([(7, c) for c in (6, 7, 8, 9)]))

    def test_double_four_cross(self):
        self.assertEqual(self.outcome([(7, c) for c in (6, 7, 8, 9)] + [(r, 7) for r in (5, 6, 8)]),
                         "double_four")

    def test_double_four_in_one_direction(self):
        self.assertEqual(self.outcome([(7, c) for c in (4, 6, 7, 8, 10)]), "double_four")

    def test_five_priority_and_overline(self):
        five = [(7, c) for c in range(5, 10)]
        vertical = [(r, 7) for r in (5, 6, 8)]
        diagonal = [(5, 5), (6, 6), (8, 8)]
        self.assertEqual(self.outcome(five + vertical + diagonal), "five")
        self.assertEqual(self.outcome(five + [(7, 10)] + vertical + [(9, 7)]), "overline")

    def test_white_overline_wins(self):
        self.assertEqual(self.outcome([], [(7, c) for c in range(4, 10)], WHITE), "five")

    def test_board_edge_is_not_open_three(self):
        stones = [(1, c) for c in (6, 7, 8)] + [(r, 7) for r in (0, 2)]
        board = board_with(stones)
        self.assertIsNone(move_outcome(board, 1, 7, BLACK, "black_forbidden")[0])

    def test_old_record_retains_result_after_round_trip(self):
        snapshot = import_legacy(LEGACY).snapshot()
        restored = read_record(json.loads(json.dumps(snapshot)))
        self.assertEqual(restored.snapshot(), snapshot)
        self.assertEqual(restored.reason, "legacy_result")
        self.assertEqual(restored.winner, WHITE)
        self.assertEqual(snapshot["options"]["rule"], "unknown")
        self.assertIsNone(snapshot["turn"])
        with self.assertRaises(GameError):
            restored.play((1, 1))

    def test_ai_fallback_is_legal_and_board_unchanged(self):
        game = Game.replay(Options("local", rule="black_forbidden"), import_legacy(LEGACY).moves[:-1])
        before = [row[:] for row in game.board]
        choice = analyze(game, "hard", budget=0)
        self.assertNotEqual(choice.point, (7, 7))
        self.assertTrue(legal(game.board, choice.point, BLACK, game.options.rule))
        self.assertEqual(game.board, before)


class LibraryUpgradeTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "games.sqlite3"
        self.library = Library(self.path)

    def request(self, action, **fields):
        return dispatch_library(self.library, {"action": action, **fields})

    def test_independent_games_persist_on_restart(self):
        ids = []
        for point in ([7, 7], [0, 0]):
            record = self.request("create", options={"mode": "local"})
            moved = self.request("move", id=record["id"], revision=record["revision"], point=point)
            ids.append(moved["id"])
        reopened = Library(self.path)
        self.assertEqual([reopened.get(game_id)["moves"][0] for game_id in ids], [[7, 7], [0, 0]])
        self.assertEqual(len(reopened.list()), 2)

    def test_two_tabs_same_revision_one_commit(self):
        record = self.request("create", options={"mode": "local"})
        game_id, revision = record["id"], record["revision"]

        def update(point):
            try:
                return self.request("move", id=game_id, revision=revision, point=point)
            except Conflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(update, ([7, 7], [0, 0])))
        committed = [result for result in outcomes if result]
        self.assertEqual(len(committed), 1)
        self.assertEqual(self.library.get(game_id), committed[0])
        copy = self.request("fork", id=game_id, record=record)
        self.assertNotEqual(copy["id"], game_id)
        self.assertEqual(copy["moves"], [])

    def test_white_player_undo_keeps_computer_opening(self):
        game = self.request("create", options={"mode": "cpu", "human": WHITE, "level": "easy"})
        self.assertEqual(game["moves"], [[7, 7]])
        self.assertEqual(game["turn"], WHITE)
        moved = self.request("move", id=game["id"], revision=game["revision"], point=[7, 8])
        self.assertEqual(len(moved["moves"]), 3)
        undone = self.request("undo", id=game["id"], revision=moved["revision"])
        self.assertEqual(undone["moves"], game["moves"])

    def test_failed_import_changes_nothing(self):
        game = self.request("create")
        with self.assertRaises(GameError):
            self.request("import", record={"moves": [[1, 1], [1, 1]]})
        self.assertEqual(self.library.get(game["id"]), game)
        self.assertEqual(len(self.library.list()), 1)

    def test_migration_is_idempotent_and_archived_fork_requires_rules(self):
        raw = {"version": 1, "moves": [[7, 7], [7, 8]]}
        first = self.request("migrate", record=raw)
        self.assertEqual(first, self.request("migrate", record=raw))
        legacy = self.request("import", text=LEGACY)
        with self.assertRaises(GameError):
            self.request("fork", id=legacy["id"])
        branch = self.request("fork", id=legacy["id"], options={"mode": "local", "rule": "freestyle"})
        self.assertIsNone(branch["winner"])
        self.assertEqual(branch["source"], {"format": "fork", "parentId": legacy["id"]})
        self.assertEqual(self.library.get(legacy["id"])["winner"], WHITE)
