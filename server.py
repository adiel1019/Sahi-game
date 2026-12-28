"""Sahi game HTTP server. DATABASE_URL must be configured as a secret in production."""
import json
import os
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
DB_URL = os.environ.get("DATABASE_URL")

def connection():
    if not DB_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    import psycopg
    return psycopg.connect(DB_URL, connect_timeout=10)

def initialize():
    with connection() as conn:
        conn.execute(SCHEMA)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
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
        if urlsplit(self.path).path != "/api/scores":
            return self.reply(404, {"error": "not_found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048 or self.headers.get_content_type() != "application/json":
                raise ValueError("invalid request")
            doc = json.loads(self.rfile.read(length))
            name, score = doc["name"], doc["score"]
            if not isinstance(name, str) or type(score) is not int:
                raise ValueError("invalid values")
            name = " ".join(unicodedata.normalize("NFKC", name).split())
            if not 1 <= len(name) <= 24 or not 0 <= score <= 100000:
                raise ValueError("out of range")
            if any(unicodedata.category(ch).startswith("C") for ch in name):
                raise ValueError("invalid nickname")
        except (ValueError, KeyError, TypeError, UnicodeError):
            return self.reply(400, {"error": "invalid_score"})
        try:
            with connection() as c:
                c.execute("""
                    INSERT INTO sahi_scores(nickname_key,name,score)
                    VALUES (%s,%s,%s)
                    ON CONFLICT (nickname_key) DO UPDATE
                    SET name=EXCLUDED.name, score=EXCLUDED.score, achieved_at=CURRENT_TIMESTAMP
                    WHERE sahi_scores.score < EXCLUDED.score
                """, (name.casefold(), name, score))
            return self.reply(201, {"ok": True})
        except Exception as e:
            print("Leaderboard write failed:", type(e).__name__, flush=True)
            return self.reply(503, {"error": "database_unavailable"})

if __name__ == "__main__":
    if DB_URL:
        initialize()
    else:
        print("DATABASE_URL not configured; leaderboard is unavailable.", flush=True)
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))), Handler).serve_forever()
