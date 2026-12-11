import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from gobang_studio.server import Handler, ThreadingHTTPServer


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.url = "http://127.0.0.1:" + str(cls.server.server_port)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, path, payload=None, content_type="application/json"):
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.url + path, data=data, headers={"Content-Type": content_type})
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.read()
        except HTTPError as error:
            with error:
                return error.code, error.read()

    def test_serves_application_and_health(self):
        self.assertIn(b"Gobang Studio", self.request("/")[1])
        self.assertEqual(self.request("/app.js")[0], 200)
        self.assertEqual(json.loads(self.request("/health")[1])["status"], "ok")
        self.assertEqual(self.request("/missing")[0], 404)

    def test_game_round_trip(self):
        status, body = self.request("/api/game", {"action": "move", "point": [7, 7]})
        self.assertEqual(status, 200)
        record = json.loads(body)
        self.assertEqual(record["moves"][0], [7, 7])
        self.assertEqual(len(record["moves"]), 2)
        status, body = self.request("/api/game", {"action": "undo", "record": record})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["moves"], [])

    def test_rejects_invalid_requests(self):
        self.assertEqual(self.request("/api/game", [], "text/plain")[0], 415)
        self.assertEqual(self.request("/api/game", [])[0], 422)
        self.assertEqual(self.request("/api/game", {"action": "move", "point": [15, 6]})[0], 422)
        self.assertEqual(self.request("/api/game", {"record": " " * 32768})[0], 413)

    def test_loopback_rejects_unrelated_host_header(self):
        request = Request(self.url + "/health", headers={"Host": "other.example"})
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=5)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()
