import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from zipfile import ZipFile

from gobang_studio.ai import analyze, legal
from gobang_studio.game import BLACK, Game, GameError, Options, read_record
from gobang_studio.library import Conflict, Library
from gobang_studio.server import dispatch_library

FORCING = [[7, 4], [7, 3], [7, 5], [0, 3], [7, 6], [0, 5], [5, 7], [0, 7], [6, 7], [2, 1]]
TERMINAL = [[0, 0], [5, 0], [0, 1], [5, 2], [0, 2], [5, 4], [0, 3], [5, 6], [0, 4]]
LEGACY = (Path(__file__).parent / "fixtures" / "winforms-double-three.txt").read_text()


class TacticsTest(unittest.TestCase):
    def test_consecutive_fours_have_a_forced_reply_and_two_winning_ends(self):
        game = Game.replay(Options("local"), FORCING)
        before = game.snapshot()
        choice = analyze(game, "hard", budget=1)
        self.assertEqual(game.snapshot(), before)
        self.assertEqual(choice.variation[:2], ((7, 7), (7, 8)))
        self.assertEqual(len(choice.variation), 3)
        self.assertEqual(choice.alternatives, ())
        game.play(choice.point)
        self.assertEqual(analyze(game).point, choice.variation[1])
        for point in choice.variation[1:]:
            game.play(point)
        game.play((14, 14))
        ends = (min(5, choice.variation[2][0]) - 1, max(7, choice.variation[2][0]) + 1)
        for row in ends:
            won = Game.replay(game.options, game.moves + [(row, 7)])
            self.assertEqual(won.winner, BLACK)

    def test_counter_four_cannot_be_ignored(self):
        moves = FORCING[:]
        moves[3], moves[5], moves[7] = [4, 8], [5, 8], [6, 8]
        game = Game.replay(Options("local"), moves)
        choice = analyze(game, "hard", budget=.15)
        self.assertNotEqual(choice.variation[:2], ((7, 7), (7, 8)))

    def test_occupied_and_out_of_bounds_never_legal(self):
        game = Game.replay(Options("local"), FORCING)
        for point in [(7, 4), (-1, 3), (15, 4)]:
            for rule in ("freestyle", "exact5", "black_forbidden"):
                self.assertFalse(legal(game.board, point, BLACK, rule))
        self.assertEqual(game.board[7][4], BLACK)


class StudioLibraryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "games.sqlite3"
        self.library = Library(self.path)

    def request(self, action, saved=None, **fields):
        if saved:
            fields.update(id=saved["id"], revision=saved["revision"])
        return dispatch_library(self.library, dict(action=action, **fields))

    def test_replay_analysis_only_uses_visible_prefix_and_never_writes(self):
        record = self.request("import", record={"moves": TERMINAL})
        hint = self.request("hint", record, step=8)
        self.assertEqual(hint["hint"], (0, 4))
        self.assertEqual(hint["moves"], TERMINAL)
        self.assertEqual(self.library.get(record["id"]), record)
        self.assertIsNone(self.request("hint", record, step=9)["hint"])
        for step in (True, 10, -1, None):
            with self.assertRaises(GameError):
                self.request("hint", record, step=step)
        with self.assertRaises(GameError):
            self.request("hint", self.request("import", text=LEGACY), step=8)

    def test_edit_preserves_archived_result_and_checks_revision(self):
        record = self.request("import", text=LEGACY)
        changed = self.request("edit", record, title="  原始终局  ", favorite=True)
        self.assertTrue(changed["favorite"])
        self.assertEqual(changed["title"], "原始终局")
        self.assertEqual(changed["revision"], record["revision"] + 1)
        for key in ("id", "moves", "updated", "reason", "source", "archived", "winner"):
            self.assertEqual(changed[key], record[key])
        with self.assertRaises(Conflict):
            self.request("edit", record, title="过期", favorite=False)
        self.assertEqual(Library(self.path).get(record["id"]), changed)
        self.assertFalse(self.request("edit", changed, title="原始终局", favorite=False)["favorite"])

    def test_invalid_edits_are_atomic(self):
        record = self.request("create")
        for title, flag in (("", True), (" ", False), ("a" * 81, False), ("test", 1)):
            with self.assertRaises(GameError):
                self.request("edit", record, title=title, favorite=flag)
        self.assertEqual(self.library.get(record["id"]), record)

    def test_stale_fork_is_rejected_and_explicit_copy_uses_old_moves(self):
        game = self.request("create", options={"mode": "local"})
        stale = self.request("move", game, point=[0, 0])
        undone = self.request("undo", stale)
        self.request("move", undone, point=[1, 1])
        with self.assertRaises(Conflict):
            self.request("fork", stale, step=1)
        self.assertEqual(self.request("fork", stale, record=stale)["moves"], [[0, 0]])
        self.assertEqual(self.library.get(game["id"])["moves"], [[1, 1]])

    def test_resume_finds_latest_playable_game(self):
        self.assertIsNone(self.request("recent")["game"])
        current = self.request("create", title="练习")
        self.request("import", record={"moves": TERMINAL})
        self.request("import", text=LEGACY)
        self.assertEqual(self.request("recent")["game"], {"id": current["id"], "title": "练习", "count": 0})

    def test_zip_contains_portable_records_including_legacy_and_favorites(self):
        old = self.request("import", text=LEGACY)
        self.request("edit", old, title="../旧档", favorite=True)
        self.request("create", options={"engine": "bailian"}, bailian={"key": "fixture-key"})
        stream = io.BytesIO()
        self.library.export(stream)
        with ZipFile(stream) as archive:
            self.assertEqual(len(archive.namelist()), 2)
            for name in archive.namelist():
                self.assertNotIn("/", name)
                data = archive.read(name)
                self.assertNotIn(b"fixture-key", data)
                record = json.loads(data)
                original = self.library.get(record["id"])
                imported = self.request("import", record=record, title=record["title"])
                self.assertNotEqual(imported["id"], original["id"])
                self.assertEqual(imported["favorite"], original["favorite"])
                self.assertEqual(read_record(imported).snapshot(), read_record(original).snapshot())

    def test_upgrade_preserves_original_games_schema_and_data(self):
        path = self.path.with_name("old.sqlite3")
        snapshot = json.dumps(Game().snapshot())
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE games (id TEXT PRIMARY KEY, revision INTEGER, title TEXT, "
                       "updated TEXT, snapshot TEXT, migration TEXT UNIQUE)")
            db.execute("INSERT INTO games VALUES (?, 1, '旧存档', '2026', ?, NULL)", ("a" * 36, snapshot))
        db.close()
        upgraded = Library(path)
        self.assertEqual(upgraded.get("a" * 36)["title"], "旧存档")
        self.assertFalse(upgraded.list()[0]["favorite"])
        upgraded.create(Game().snapshot())
        self.assertEqual(len(upgraded.list()), 2)
