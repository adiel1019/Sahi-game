"""Sahi game HTTP server. DATABASE_URL must be configured as a secret in production."""
import hashlib
import hmac
import json
import os
import re
import unicodedata
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_scores (
  nickname_key TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100000),
  achieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""
# Separate reservations from completed scores; keep all historical scores intact.
PLAYERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_players (
  nickname_key TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  owner_hash TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""
DB_URL = os.environ.get("DATABASE_URL")

def canonical_name(value):
    if not isinstance(value, str):
        raise ValueError("invalid nickname")
    value = " ".join(unicodedata.normalize("NFKC", value).split())
    if not 1 <= len(value) <= 24 or any(unicodedata.category(ch).startswith("C") for ch in value):
        raise ValueError("invalid nickname")
    return value

def owner_hash(token):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("invalid device token")
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def owned_name(conn, key, digest):
    row = conn.execute(
        "SELECT name, owner_hash FROM sahi_players WHERE nickname_key = %s", (key,)
    ).fetchone()
    return row[0] if row and hmac.compare_digest(row[1], digest) else None

def register_name(conn, name, digest):
    key = name.casefold()
    # A single unique-key insert rules out two simultaneous claims. Old scoreboard
    # names are protected even if they aren't in the top ten or have no owner token.
    conn.execute("""
        INSERT INTO sahi_players(nickname_key,name,owner_hash)
        SELECT %s,%s,%s
        WHERE NOT EXISTS (SELECT 1 FROM sahi_scores WHERE nickname_key = %s)
        ON CONFLICT (nickname_key) DO NOTHING
    """, (key, name, digest, key))
    return owned_name(conn, key, digest)

def save_owned_score(conn, name, digest, score):
    key = name.casefold()
    registered = owned_name(conn, key, digest)
    if registered is None:
        return False
    conn.execute("""
        INSERT INTO sahi_scores(nickname_key,name,score)
        VALUES (%s,%s,%s)
        ON CONFLICT (nickname_key) DO UPDATE
        SET name=EXCLUDED.name, score=EXCLUDED.score, achieved_at=CURRENT_TIMESTAMP
        WHERE sahi_scores.score < EXCLUDED.score
    """, (key, registered, score))
    return True

def connection():
    if not DB_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    import psycopg
    return psycopg.connect(DB_URL, connect_timeout=10)

def initialize():
    with connection() as conn:
        conn.execute(SCHEMA)
        conn.execute(PLAYERS_SCHEMA)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if urlsplit(self.path).path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def reply(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            return self.reply(200, {"ok": True})
        if path == "/api/scores":
            try:
                with connection() as c:
                    rows = c.execute(
                        "SELECT name, score FROM sahi_scores ORDER BY score DESC, achieved_at ASC, nickname_key ASC LIMIT 10"
                    ).fetchall()
                return self.reply(200, [{"name": n, "score": s} for n, s in rows])
            except Exception as e:
                print("Leaderboard read failed:", type(e).__name__, flush=True)
                return self.reply(503, {"error": "database_unavailable"})
        if path in ("/", "/index.html"):
            self.path = "/index.html"
            return super().do_GET()
        return self.send_error(404)

    def do_HEAD(self):
        return self.do_GET()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/api/players", "/api/scores"):
            return self.reply(404, {"error": "not_found"})
        # Limit requests and use parameterized SQL; never log the device token.
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048 or self.headers.get_content_type() != "application/json":
                raise ValueError("invalid request")
            doc = json.loads(self.rfile.read(length))
            if not isinstance(doc, dict):
                raise ValueError("invalid request")
            name = canonical_name(doc["name"])
            digest = owner_hash(doc["device_token"])
            if path == "/api/scores":
                score = doc["score"]
                if type(score) is not int or not 0 <= score <= 100000:
                    raise ValueError("invalid score")
        except (ValueError, KeyError, TypeError, UnicodeError):
            return self.reply(400, {"error": "invalid_request"})
        try:
            with connection() as conn:
                if path == "/api/players":
                    registered = register_name(conn, name, digest)
                else:
                    saved = save_owned_score(conn, name, digest, score)
            if path == "/api/players":
                if registered is None:
                    return self.reply(409, {"error": "nickname_taken"})
                return self.reply(200, {"ok": True, "name": registered})
            if not saved:
                return self.reply(403, {"error": "nickname_not_owned"})
            return self.reply(201, {"ok": True})
        except Exception as e:
            print("Player request failed:", type(e).__name__, flush=True)
            return self.reply(503, {"error": "database_unavailable"})


if __name__ == "__main__":
    if DB_URL:
        initialize()
    else:
        print("DATABASE_URL not configured; leaderboard is unavailable.", flush=True)
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))), Handler).serve_forever()
