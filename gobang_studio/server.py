"""Local HTTP application and stateless game API."""
import argparse
import json
import os
import shutil
import sqlite3
from pathlib import Path
from tempfile import SpooledTemporaryFile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

from . import __version__
from . import bailian
from .ai import analyze
from .game import Game, GameError, Options, import_legacy, read_record
from .library import Conflict, Library, Missing, ReplyPending

MAX_BODY = 32 * 1024
STATIC = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/storage.js": ("storage.js", "text/javascript"),
    "/effects.js": ("effects.js", "text/javascript"),
    "/bailian-settings.js": ("bailian-settings.js", "text/javascript"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/landscape.webp": ("landscape.webp", "image/webp"),
    "/library.js": ("library.js", "text/javascript"),
}


def computer_reply(game, cloud=None):
    if not game.computer_turn:
        return None
    choice = analyze(game)
    if choice is None:
        raise GameError("电脑没有可用落点。")
    point = choice.point
    result = {"engine": "local"}
    if game.options.engine == "bailian":
        if choice.alternatives:
            try:
                settings = bailian.Settings.parse(cloud)
                point = bailian.choose(settings, game.board, game.turn, game.options.rule,
                                       (point, *choice.alternatives))
                result = {"engine": "bailian", "model": settings.model}
            except bailian.BailianError as error:
                result["note"] = f"{error}，本手由本地引擎接续。"
        else:
            result["note"] = "本手由本地引擎落子 · " + choice.explanation
    game.play(point)
    return result


def apply_action(game, action, payload):
    if action == "inspect":
        return game.snapshot()
    if action == "move":
        if game.computer_turn:
            raise GameError("请先让电脑完成本回合。")
        game.play(payload.get("point"))
        if payload.get("deferReply") is not True and game.options.engine == "local":
            computer_reply(game)
    elif action == "reply":
        computer_reply(game)
    elif action == "undo":
        game = game.undo()
    elif action == "hint":
        if "step" in payload:
            step = payload["step"]
            if game.archived or type(step) is not int or not 0 <= step <= len(game.moves):
                raise GameError("无法分析该复盘位置。")
            game = Game.replay(game.options, game.moves[:step], game.source)
        choice = analyze(game, "hard")
        return {**game.snapshot(), "hint": choice.point if choice else None,
                "explanation": choice.explanation if choice else None,
                "variation": choice.variation if choice else ()}
    else:
        raise GameError("未知对局操作。")
    return game.snapshot()


def dispatch(payload):
    if not isinstance(payload, dict):
        raise GameError("请求格式无效。")
    action = payload.get("action", "inspect")
    if action == "legacy":
        return import_legacy(payload.get("text")).snapshot()
    return apply_action(read_record(payload.get("record", {})), action, payload)


def dispatch_library(library, payload):
    if not isinstance(payload, dict):
        raise GameError("请求格式无效。")
    action = payload.get("action")
    game_id = payload.get("id")
    if action == "bailian_check":
        return bailian.check(payload.get("bailian"))
    if action == "recent":
        return {"game": library.recent()}
    if action == "create":
        game = Game(Options.parse(payload.get("options", {})))
        if payload.get("deferReply") is not True and game.options.engine == "local":
            computer_reply(game)
        return library.create(game.snapshot(), payload.get("title"))
    if action in ("import", "migrate"):
        game = (import_legacy(payload["text"]) if "text" in payload
                else read_record(payload.get("record")))
        favorite = "text" not in payload and payload["record"].get("favorite") is True
        return library.create(game.snapshot(), payload.get("title"), migrate=action == "migrate",
                              favorite=favorite)
    if action == "fork":
        original = library.get(game_id)
        current = original["moves"]
        # A conflict can preserve the old tab's exact local snapshot in a new record.
        if "record" in payload:
            current = read_record(payload["record"]).snapshot()["moves"]
        elif "revision" in payload and (type(payload["revision"]) is not int
                                       or payload["revision"] != original["revision"]):
            raise Conflict("另一窗口已保存更新。请载入最新版或另存当前局面。")
        step = payload.get("step", len(current))
        if type(step) is not int or not 0 <= step <= len(current):
            raise GameError("派生位置无效。")
        if original["archived"] and "options" not in payload:
            raise GameError("请明确选择新副本的规则。")
        options = Options.parse(payload.get("options", original["options"]))
        game = Game.replay(options, current[:step], {"format": "fork", "parentId": game_id})
        return library.create(game.snapshot(), original["title"][:76] + " 副本")
    if action not in ("open", "move", "undo", "reply", "hint", "edit"):
        raise GameError("未知棋谱库操作。")
    record = library.get(game_id)
    if action == "open":
        return record
    if type(payload.get("revision")) is not int or payload["revision"] != record["revision"]:
        raise Conflict("另一窗口已保存更新。请载入最新版或另存当前局面。")
    if action == "edit":
        return library.edit(game_id, record["revision"], payload.get("title"), payload.get("favorite"))
    game = read_record(record)
    if action == "reply":
        if not game.computer_turn:
            return record
        with library.claim_reply(game_id, record["revision"]):
            computer = computer_reply(game, payload.get("bailian"))
            saved = library.update(game_id, record["revision"], game.snapshot())
        return {**saved, "computer": computer}
    snapshot = apply_action(game, action, payload)
    if action == "hint":
        return {**record, **{key: snapshot[key] for key in ("hint", "explanation", "variation")}}
    return library.update(game_id, record["revision"], snapshot)


class Handler(BaseHTTPRequestHandler):
    server_version = "GobangStudio/" + __version__

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def send_data(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type if content_type.startswith("image/")
                         else content_type + "; charset=utf-8")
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

    def local_host_allowed(self):
        if self.server.server_address[0] not in ("127.0.0.1", "::1"):
            return True
        try:
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
        except ValueError:
            return False
        return host in ("127.0.0.1", "localhost", "::1")

    def do_GET(self):
        if not self.local_host_allowed():
            self.send_json(403, {"error": "此实例仅接受本机地址。"})
            return
        path = urlsplit(self.path).path
        if path == "/health":
            self.send_json(200, {"status": "ok", "version": __version__})
        elif path == "/api/library.zip" and getattr(self.server, "library", None):
            with SpooledTemporaryFile(max_size=2 ** 20) as stream:
                try:
                    self.server.library.export(stream)
                except (sqlite3.Error, OSError):
                    self.send_json(503, {"error": "棋谱库暂时无法导出。"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="gobang-library.zip"')
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(stream.tell()))
                self.end_headers()
                if self.command != "HEAD":
                    stream.seek(0)
                    shutil.copyfileobj(stream, self.wfile)
        elif path == "/api/library" and getattr(self.server, "library", None):
            try:
                self.send_json(200, {"games": self.server.library.list()})
            except sqlite3.Error:
                self.send_json(503, {"error": "棋谱库暂时无法读取。"})
        elif path in STATIC:
            name, content_type = STATIC[path]
            self.send_data(200, content_type, files("gobang_studio").joinpath("web", name).read_bytes())
        else:
            self.send_json(404, {"error": "请求的地址不存在。"})

    do_HEAD = do_GET

    def do_POST(self):
        if not self.local_host_allowed():
            self.send_json(403, {"error": "此实例仅接受本机地址。"})
            return
        path = urlsplit(self.path).path
        library = getattr(self.server, "library", None)
        if path != "/api/game" and not (path == "/api/library" and library):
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
            result = dispatch_library(library, payload) if path == "/api/library" else dispatch(payload)
        except Conflict as error:
            self.send_json(409, {"error": str(error)})
        except ReplyPending as error:
            self.send_json(423, {"error": str(error)})
        except Missing as error:
            self.send_json(404, {"error": str(error)})
        except sqlite3.Error:
            self.send_json(503, {"error": "棋谱库暂时无法保存，请重试。"})
        except GameError as error:
            self.send_json(422, {"error": str(error)})
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "JSON 格式无效。"})
        else:
            self.send_json(200, result)


def default_data():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "GobangStudio" / "games.sqlite3"
    folder = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return folder / "gobang-studio" / "games.sqlite3"


def main(*, desktop=False):
    parser = argparse.ArgumentParser(description="启动 Gobang Studio 本地服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data", type=Path, default=None, help="本机棋谱库文件")
    parser.add_argument("--browser", action=argparse.BooleanOptionalAction, default=desktop)
    args = parser.parse_args()
    library = Library(args.data or default_data())
    try:
        server = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError:
        if not desktop or args.port != 8765:
            raise
        server = ThreadingHTTPServer((args.host, 0), Handler)
    with server:
        server.library = library
        url = f"http://{args.host}:{server.server_port}"
        print(f"Gobang Studio {__version__} · {url}", flush=True)
        if args.browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
