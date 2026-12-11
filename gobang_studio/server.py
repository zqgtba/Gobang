"""Local HTTP application and stateless game API."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

from . import __version__
from .ai import choose_move
from .game import Game, GameError, Options, WHITE, import_legacy

MAX_BODY = 32 * 1024
STATIC = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}


def computer_reply(game):
    if not game.finished and game.options.mode == "cpu" and game.turn == WHITE:
        game.play(choose_move(game))


def dispatch(payload):
    if not isinstance(payload, dict):
        raise GameError("请求格式无效。")
    action = payload.get("action", "inspect")
    if action == "legacy":
        return import_legacy(payload.get("text")).snapshot()

    record = payload.get("record", {})
    if not isinstance(record, dict):
        raise GameError("棋谱格式无效。")
    if type(record.get("version", 1)) is not int or record.get("version", 1) != 1:
        raise GameError("棋谱版本不受支持。")
    game = Game.replay(Options.parse(record.get("options", {})), record.get("moves", []))
    if action == "inspect":
        return game.snapshot()
    if action == "move":
        if game.options.mode == "cpu" and game.turn == WHITE and not game.finished:
            raise GameError("请先让电脑完成本回合。")
        game.play(payload.get("point"))
        computer_reply(game)
    elif action == "reply":
        computer_reply(game)
    elif action == "undo":
        game = game.undo()
    elif action == "hint":
        hint = choose_move(game, "hard")
        return {**game.snapshot(), "hint": hint}
    else:
        raise GameError("未知对局操作。")
    return game.snapshot()


class Handler(BaseHTTPRequestHandler):
    server_version = "GobangStudio/" + __version__

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def send_data(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob:; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, code, payload):
        self.send_data(code, "application/json", json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self.send_json(200, {"status": "ok", "version": __version__})
        elif path in STATIC:
            name, content_type = STATIC[path]
            self.send_data(200, content_type, files("gobang_studio").joinpath("web", name).read_bytes())
        else:
            self.send_json(404, {"error": "请求的地址不存在。"})

    do_HEAD = do_GET

    def do_POST(self):
        if urlsplit(self.path).path != "/api/game":
            self.send_json(404, {"error": "请求的地址不存在。"})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "请使用 application/json。"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.send_json(400, {"error": "请求长度无效。"})
            return
        if not 0 < length <= MAX_BODY:
            self.send_json(413, {"error": "棋谱或请求大小超出限制。"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            result = dispatch(payload)
        except GameError as error:
            self.send_json(422, {"error": str(error)})
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "JSON 格式无效。"})
        else:
            self.send_json(200, result)


def main():
    parser = argparse.ArgumentParser(description="启动 Gobang Studio 本地服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        print(f"Gobang Studio {__version__} · http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
