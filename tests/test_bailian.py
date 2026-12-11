import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from gobang_studio import bailian
from gobang_studio.game import BLACK, WHITE, Game, GameError, Options
from gobang_studio.library import Conflict, Library, ReplyPending
from gobang_studio.server import dispatch_library


CONFIG = {"key": "fixture-key", "region": "cn-beijing", "model": "qwen-flash"}


class BailianClientTest(unittest.TestCase):
    def test_chat_protocol_and_connectivity_check(self):
        result = json.dumps({"choices": [{"message": {"content": '{"point":[7,7]}'}}]}).encode()
        config = {**CONFIG, "workspace": "ws-test", "region": "ap-southeast-1"}
        with patch("gobang_studio.bailian.build_opener") as factory:
            send = factory.return_value.open
            send.return_value = io.BytesIO(result)
            self.assertEqual(bailian.check(config), {"model": "qwen-flash"})
        request = send.call_args.args[0]
        self.assertEqual(request.full_url,
                         "https://ws-test.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
        self.assertEqual(send.call_args.kwargs["timeout"], bailian.TIMEOUT)
        self.assertIsInstance(factory.call_args.args[0], bailian.NoRedirect)
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "qwen-flash")
        self.assertFalse(payload["enable_thinking"])
        self.assertEqual(json.loads(payload["messages"][1]["content"])["candidates"], [[7, 7]])
        self.assertNotIn(CONFIG["key"], request.data.decode())

    def test_custom_model_is_kept_and_key_is_not_in_repr(self):
        config = {**CONFIG, "model": "qwen-custom:preview"}
        settings = bailian.Settings.parse(config)
        self.assertNotIn(CONFIG["key"], repr(settings))
        self.assertEqual(settings.endpoint, "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions")
        with patch("gobang_studio.bailian.build_opener") as factory:
            send = factory.return_value.open
            send.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
            bailian.completion(settings, "test")
        self.assertNotIn("enable_thinking", json.loads(send.call_args.args[0].data))
        for invalid in ({**config, "workspace": "ws.evil.example"}, {**config, "region": []},
                        {**config, "key": "a\r\nb"}):
            with self.subTest(invalid=invalid.keys()), self.assertRaises(bailian.BailianError):
                bailian.Settings.parse(invalid)

    def test_provider_replies_must_be_legal_candidates(self):
        game = Game()
        settings = bailian.Settings.parse(CONFIG)
        allowed = ((7, 7), (7, 8))
        for content in ('{"point":[true,7]}', '{"point":[15,15]}', '{"point":[2,2]}', '[7,7]'):
            with self.subTest(content=content), patch("gobang_studio.bailian.completion", return_value=content):
                with self.assertRaises(bailian.BailianError):
                    bailian.choose(settings, game.board, BLACK, "freestyle", allowed)
        with patch("gobang_studio.bailian.completion", return_value='```json\n{"point":[7,8]}\n```'):
            self.assertEqual(bailian.choose(settings, game.board, BLACK, "freestyle", allowed), (7, 8))

    def test_problems_are_acted_on_without_returning_response_details(self):
        settings = bailian.Settings.parse(CONFIG)
        self.assertIsNone(bailian.NoRedirect().redirect_request(None, None, 302, "", {}, "https://else.example"))
        errors = [
            (HTTPError(settings.endpoint, 401, "", {}, io.BytesIO(b"fixture-key")), "拒绝访问"),
            (HTTPError(settings.endpoint, 429, "", {}, io.BytesIO()), "限流"),
            (URLError(TimeoutError("fixture-key")), "超时"),
        ]
        for error, note in errors:
            with self.subTest(note=note), patch("gobang_studio.bailian.build_opener") as factory:
                factory.return_value.open.side_effect = error
                with self.assertRaisesRegex(bailian.BailianError, note) as raised:
                    bailian.completion(settings, "test")
                self.assertNotIn(CONFIG["key"], str(raised.exception))


class ComputerTurnTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "games.sqlite3"
        self.library = Library(self.path)

    def create(self, **options):
        return dispatch_library(self.library,
                                {"action": "create", "deferReply": True, "options": options})

    def request(self, record, action, **fields):
        return dispatch_library(self.library,
                                {"id": record["id"], "revision": record["revision"],
                                 "action": action, **fields})

    def test_local_opening_and_response_are_separate_revisions(self):
        records = self.create(human=WHITE, level="easy")
        self.assertEqual(records["moves"], [])
        self.assertEqual(records["turn"], BLACK)
        first = self.request(records, "reply")
        human = self.request(first, "move", point=[7, 8], deferReply=True)
        self.assertEqual(human["moves"], [[7, 7], [7, 8]])
        self.assertEqual(human, self.library.get(human["id"]))
        self.assertEqual(human["turn"], BLACK)
        with self.assertRaises(GameError):
            self.request(human, "move", point=[6, 8], deferReply=True)
        second = self.request(human, "reply")
        self.assertEqual(len(second["moves"]), 3)
        self.assertEqual(second["revision"], human["revision"] + 1)
        self.assertEqual(self.request(second, "reply"), self.library.get(second["id"]))

    def test_model_selection_only_after_player_move_was_saved(self):
        game = self.create(engine="bailian", level="easy")
        with patch("gobang_studio.bailian.choose") as choose:
            player = self.request(game, "move", point=[7, 7], deferReply=True)
            choose.assert_not_called()
            self.assertEqual(player["moves"], [[7, 7]])
            self.assertEqual(player["turn"], WHITE)

            def select(settings, board, color, rule, allowed):
                self.assertEqual(self.library.get(player["id"]), player)
                self.assertEqual(settings.model, CONFIG["model"])
                self.assertEqual(color, WHITE)
                self.assertEqual(board[7][7], BLACK)
                return allowed[-1]

            choose.side_effect = select
            reply = self.request(player, "reply", bailian=CONFIG)
        self.assertEqual(reply["computer"], {"engine": "bailian", "model": "qwen-flash"})
        stored = self.library.get(player["id"])
        self.assertEqual(len(stored["moves"]), 2)
        self.assertNotIn(CONFIG["key"], json.dumps(stored))
        self.assertNotIn("computer", stored)

    def test_forcing_move_and_model_failure_fall_back(self):
        game = self.create(engine="bailian", level="easy")
        player = self.request(game, "move", point=[7, 7])
        with patch("gobang_studio.bailian.choose", side_effect=bailian.BailianError("百炼响应超时")):
            reply = self.request(player, "reply", bailian=CONFIG)
        self.assertEqual(reply["computer"]["engine"], "local")
        self.assertIn("超时", reply["computer"]["note"])
        self.assertEqual(len(reply["moves"]), 2)

        moves = [[1, 0], [4, 4], [1, 1], [6, 5], [1, 2], [9, 5], [1, 3]]
        game = Game.replay(Options(engine="bailian"), moves)
        record = self.library.create(game.snapshot())
        with patch("gobang_studio.bailian.choose") as choose:
            reply = self.request(record, "reply", bailian=CONFIG)
            choose.assert_not_called()
        self.assertEqual(reply["moves"][-1], [1, 4])
        self.assertIn("挡住对手下一手成五", reply["computer"]["note"])

    def test_only_one_request_can_calculate_the_same_saved_turn(self):
        game = self.create(engine="bailian", level="easy")
        player = self.request(game, "move", point=[7, 7])
        original_started, release = Event(), Event()

        def slow_model(settings, board, color, rule, allowed):
            original_started.set()
            if not release.wait(4):
                raise AssertionError("test did not release model")
            return allowed[0]

        parallel = Library(self.path)
        with patch("gobang_studio.bailian.choose", side_effect=slow_model) as choose:
            with ThreadPoolExecutor(max_workers=1) as pool:
                running = pool.submit(self.request, player, "reply", bailian=CONFIG)
                try:
                    self.assertTrue(original_started.wait(3))
                    with self.assertRaises(ReplyPending):
                        dispatch_library(parallel, {"action": "reply", "id": player["id"],
                                                    "revision": player["revision"], "bailian": CONFIG})
                finally:
                    release.set()
                self.assertEqual(len(running.result(timeout=4)["moves"]), 2)
            choose.assert_called_once()
            with self.assertRaises(Conflict):
                self.request(player, "reply", bailian=CONFIG)

    def test_terminal_player_move_never_requests_a_reply(self):
        moves = [[0, 0], [5, 0], [0, 1], [5, 2], [0, 2], [5, 4], [0, 3], [5, 6]]
        record = self.library.create(Game.replay(Options(engine="bailian"), moves).snapshot())
        with patch("gobang_studio.bailian.choose") as choose:
            result = self.request(record, "move", point=[0, 4], deferReply=True)
            self.assertEqual((result["winner"], result["turn"]), (BLACK, None))
            self.assertEqual(result, self.request(result, "reply", bailian=CONFIG))
            choose.assert_not_called()

    def test_delayed_model_cannot_overwrite_an_undo(self):
        game = self.create(engine="bailian", level="easy")
        player = self.request(game, "move", point=[7, 7])

        def undo_from_second_window(settings, board, color, rule, allowed):
            other_window = Library(self.path)
            undone = dispatch_library(other_window, {"action": "undo", "id": player["id"],
                                                       "revision": player["revision"]})
            self.assertEqual(undone["moves"], [])
            return allowed[0]

        with patch("gobang_studio.bailian.choose", side_effect=undo_from_second_window):
            with self.assertRaises(Conflict):
                self.request(player, "reply", bailian=CONFIG)
        self.assertEqual(self.library.get(player["id"])["moves"], [])
