"""SQLite-backed game library with optimistic concurrency."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from time import time
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from .game import GameError

SELECT_GAMES = """
    SELECT g.*, f.id IS NOT NULL AS favorite
    FROM games g LEFT JOIN favorites f ON g.id=f.id
"""


class Conflict(GameError):
    """An attempt to update an older revision of a game."""


class Missing(GameError):
    """A game no longer available in the library."""


class ReplyPending(GameError):
    """Another request is already calculating this computer turn."""


def encode(snapshot):
    return json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))


class Library:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS games (
                    id TEXT PRIMARY KEY, revision INTEGER NOT NULL, title TEXT NOT NULL,
                    updated TEXT NOT NULL, snapshot TEXT NOT NULL, migration TEXT UNIQUE
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS computer_replies (
                    id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
                    owner TEXT NOT NULL, expires REAL NOT NULL
                )
            """)
            # Keep the games table compatible with Studio 2.1's positional INSERT.
            db.execute("CREATE TABLE IF NOT EXISTS favorites (id TEXT PRIMARY KEY REFERENCES games(id))")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    @staticmethod
    def _document(row):
        return {**json.loads(row["snapshot"]), "id": row["id"], "revision": row["revision"],
                "title": row["title"], "updated": row["updated"], "favorite": bool(row["favorite"])}

    def list(self):
        with self.connection() as db:
            rows = db.execute(SELECT_GAMES + " ORDER BY updated DESC, g.id")
            return [{key: record[key] for key in ("id", "revision", "title", "updated", "options",
                                                  "reason", "winner", "archived", "favorite", "moves")}
                    | {"count": len(record["moves"])} for record in map(self._document, rows)]

    def recent(self):
        with self.connection() as db:
            for record in map(self._document, db.execute(SELECT_GAMES + " ORDER BY updated DESC, g.id")):
                if not record["reason"] and not record["archived"]:
                    return {"id": record["id"], "title": record["title"], "count": len(record["moves"])}
        return None

    def export(self, stream):
        """One consistent SQLite read, one portable JSON document per game."""
        with self.connection() as db, ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            for row in db.execute(SELECT_GAMES + " ORDER BY updated DESC, g.id"):
                record = self._document(row)
                fields = ("version", "id", "title", "options", "moves", "source", "winner", "reason", "favorite")
                archive.writestr(f"gobang-{record['id']}.json", encode({k: record[k] for k in fields}))

    def _read(self, db, game_id):
        if not isinstance(game_id, str) or len(game_id) != 36:
            raise Missing("找不到棋谱。")
        row = db.execute(SELECT_GAMES + " WHERE g.id=?", (game_id,)).fetchone()
        if row is None:
            raise Missing("找不到棋谱。")
        return self._document(row)

    def get(self, game_id):
        with self.connection() as db:
            return self._read(db, game_id)

    def create(self, snapshot, title=None, *, migrate=False, favorite=False):
        title = title.strip() if isinstance(title, str) else ""
        timestamp = datetime.now(timezone.utc)
        title = title[:80] or ("旧版棋谱" if snapshot["archived"] else "对局") + " " + timestamp.astimezone().strftime("%m-%d %H:%M")
        game_id = str(uuid4())
        payload = encode(snapshot)
        migration = hashlib.sha256(payload.encode()).hexdigest() if migrate else None
        with self.connection() as db:
            db.execute("""
                INSERT INTO games VALUES (?, 1, ?, ?, ?, ?)
                ON CONFLICT(migration) DO NOTHING
            """, (game_id, title, timestamp.isoformat(), payload, migration))
            if migration:
                game_id = db.execute("SELECT id FROM games WHERE migration=?", (migration,)).fetchone()[0]
            elif favorite:
                db.execute("INSERT INTO favorites VALUES (?)", (game_id,))
            return self._read(db, game_id)

    def edit(self, game_id, revision, title, favorite):
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            raise GameError("请输入 1 至 80 个字符的棋谱名称。")
        if type(favorite) is not bool:
            raise GameError("收藏状态无效。")
        with self.connection() as db:
            result = db.execute("""
                UPDATE games SET title=?, revision=revision+1 WHERE id=? AND revision=?
            """, (title.strip(), game_id, revision))
            if result.rowcount != 1:
                raise Conflict("另一窗口已保存更新。请刷新棋谱库后重试。")
            if favorite:
                db.execute("INSERT OR IGNORE INTO favorites VALUES (?)", (game_id,))
            else:
                db.execute("DELETE FROM favorites WHERE id=?", (game_id,))
            return self._read(db, game_id)

    def update(self, game_id, revision, snapshot):
        if type(revision) is not int or revision < 1:
            raise Conflict("缺少有效的棋谱修订号。")
        with self.connection() as db:
            result = db.execute("""
                UPDATE games SET revision=revision+1, updated=?, snapshot=?
                WHERE id=? AND revision=?
            """, (datetime.now(timezone.utc).isoformat(), encode(snapshot), game_id, revision))
            if result.rowcount != 1:
                raise Conflict("另一窗口已保存更新。请载入最新版或另存当前局面。")
            return self._read(db, game_id)

    @contextmanager
    def claim_reply(self, game_id, revision):
        """Claim one revision before inference, without locking SQLite during a network call."""
        owner, now = str(uuid4()), time()
        with self.connection() as db:
            result = db.execute("""
                INSERT INTO computer_replies (id, revision, owner, expires)
                SELECT id, revision, ?, ? FROM games WHERE id=? AND revision=?
                ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,
                    owner=excluded.owner, expires=excluded.expires
                WHERE computer_replies.revision < excluded.revision OR computer_replies.expires <= ?
            """, (owner, now + 30, game_id, revision, now))
            if result.rowcount != 1:
                if self._read(db, game_id)["revision"] != revision:
                    raise Conflict("另一窗口已保存更新。请载入最新版或另存当前局面。")
                raise ReplyPending("另一窗口正在为这一步思考。请稍后重试或载入最新棋局。")
        try:
            yield
        finally:
            with self.connection() as db:
                db.execute("DELETE FROM computer_replies WHERE id=? AND owner=?", (game_id, owner))
