"""Sahi game HTTP server. DATABASE_URL must be configured as a secret in production."""
import base64
from assets_3d import ASSETS_3D
import hashlib
import hmac
import json
import os
import re
import unicodedata
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import economy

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
CRUSH_SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_crush_progress (
  nickname_key TEXT NOT NULL REFERENCES sahi_players(nickname_key) ON DELETE CASCADE,
  level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 12),
  stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 3),
  PRIMARY KEY (nickname_key, level)
)
"""
DB_URL = os.environ.get("DATABASE_URL")

# Public PWA assets (generated from original icon artwork).
PWA_ASSETS = {'/manifest.webmanifest': ('application/manifest+json; charset=utf-8', 'eyJpZCI6ICIvIiwgIm5hbWUiOiAi16HXl9e015kg4oCTINee16jXldelINeU15fXodeTIiwgInNob3J0X25hbWUiOiAi157XqNeV16Ug15TXl9eh15MiLCAibGFuZyI6ICJoZSIsICJkaXIiOiAicnRsIiwgInN0YXJ0X3VybCI6ICIvIiwgInNjb3BlIjogIi8iLCAiZGlzcGxheSI6ICJzdGFuZGFsb25lIiwgIm9yaWVudGF0aW9uIjogInBvcnRyYWl0IiwgInRoZW1lX2NvbG9yIjogIiMwZDFlNDAiLCAiYmFja2dyb3VuZF9jb2xvciI6ICIjMGQxZTQwIiwgImljb25zIjogW3sic3JjIjogIi9hcHAtaWNvbi0xOTIucG5nP3Y9MyIsICJzaXplcyI6ICIxOTJ4MTkyIiwgInR5cGUiOiAiaW1hZ2UvcG5nIiwgInB1cnBvc2UiOiAiYW55In0sIHsic3JjIjogIi9hcHAtaWNvbi01MTIucG5nP3Y9MyIsICJzaXplcyI6ICI1MTJ4NTEyIiwgInR5cGUiOiAiaW1hZ2UvcG5nIiwgInB1cnBvc2UiOiAiYW55In0sIHsic3JjIjogIi9hcHAtaWNvbi1tYXNrYWJsZS5wbmc/dj0zIiwgInNpemVzIjogIjUxMng1MTIiLCAidHlwZSI6ICJpbWFnZS9wbmciLCAicHVycG9zZSI6ICJtYXNrYWJsZSJ9XX0='), '/sw.js': ('application/javascript; charset=utf-8', 'Ly8gTmV0d29yay1maXJzdCBuYXZpZ2F0aW9uLiBOZXZlciBjYWNoZSBzY29yZXMsIHBsYXllciB0b2tlbnMgb3IgQVBJIHJlcXVlc3RzLgpzZWxmLmFkZEV2ZW50TGlzdGVuZXIoJ2luc3RhbGwnLCgpPT5zZWxmLnNraXBXYWl0aW5nKCkpOwpzZWxmLmFkZEV2ZW50TGlzdGVuZXIoJ2FjdGl2YXRlJyxldmVudD0+ZXZlbnQud2FpdFVudGlsKHNlbGYuY2xpZW50cy5jbGFpbSgpKSk7CnNlbGYuYWRkRXZlbnRMaXN0ZW5lcignZmV0Y2gnLGV2ZW50PT57CiBjb25zdCB1PW5ldyBVUkwoZXZlbnQucmVxdWVzdC51cmwpOwogaWYoZXZlbnQucmVxdWVzdC5tZXRob2QhPT0nR0VUJ3x8dS5vcmlnaW4hPT1zZWxmLmxvY2F0aW9uLm9yaWdpbnx8dS5wYXRobmFtZS5zdGFydHNXaXRoKCcvYXBpLycpfHxldmVudC5yZXF1ZXN0Lm1vZGUhPT0nbmF2aWdhdGUnKXJldHVybjsKIGV2ZW50LnJlc3BvbmRXaXRoKGZldGNoKGV2ZW50LnJlcXVlc3QpLmNhdGNoKCgpPT5uZXcgUmVzcG9uc2UoIjwhZG9jdHlwZSBodG1sPjxodG1sIGxhbmc9XCJoZVwiIGRpcj1cInJ0bFwiPjxtZXRhIGNoYXJzZXQ9XCJ1dGYtOFwiPjxtZXRhIG5hbWU9XCJ2aWV3cG9ydFwiIGNvbnRlbnQ9XCJ3aWR0aD1kZXZpY2Utd2lkdGgsaW5pdGlhbC1zY2FsZT0xXCI+PG1ldGEgbmFtZT1cInRoZW1lLWNvbG9yXCIgY29udGVudD1cIiMwZDFlNDBcIj48dGl0bGU+157XqNeV16Ug15TXl9eh15M8L3RpdGxlPjxzdHlsZT5ib2R5e2JhY2tncm91bmQ6IzBkMWU0MDtjb2xvcjojZmZmO2ZvbnQ6MThweCBBcmlhbCxzYW5zLXNlcmlmO2Rpc3BsYXk6Z3JpZDtwbGFjZS1pdGVtczpjZW50ZXI7bWluLWhlaWdodDo5NXZoO21hcmdpbjowO3RleHQtYWxpZ246Y2VudGVyfW1haW57cGFkZGluZzoyNHB4O21heC13aWR0aDozNTBweH1he2Rpc3BsYXk6YmxvY2s7YmFja2dyb3VuZDojZmZkMzZhO2NvbG9yOiMwZDFlNDA7cGFkZGluZzoxNnB4O2JvcmRlci1yYWRpdXM6MTJweDt0ZXh0LWRlY29yYXRpb246bm9uZTtmb250LXdlaWdodDpib2xkfTwvc3R5bGU+PG1haW4+PGgxPtee16jXldelINeU15fXodeTPC9oMT48cD7XkNeZ158g15fXmdeR15XXqCDXnNep16jXqiDXm9eo15LXoi4g15nXqSDXnNeU16rXl9eR16gg15zXkNeZ16DXmNeo16DXmCDXm9eT15kg15zXqdeX16cg15XXnNep157XldeoINep15nXkNeZ150uPC9wPjxhIGhyZWY9XCIvXCI+16DXmdeh15nXldefINeg15XXodejPC9hPjwvbWFpbj48L2h0bWw+Iix7c3RhdHVzOjUwMyxoZWFkZXJzOnsnQ29udGVudC1UeXBlJzondGV4dC9odG1sOyBjaGFyc2V0PXV0Zi04JywnQ2FjaGUtQ29udHJvbCc6J25vLXN0b3JlJ319KSkpOwp9KTsK')}

PWA_ASSETS.update(ASSETS_3D)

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
        economy.initialize(conn)
        conn.execute(CRUSH_SCHEMA)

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
        # The new app icon and brand illustration are ordinary static files.
        # The manifest remains available through its embedded fallback.
        hub_icons = {
            "/app-icon-192.png": "hub-icon-192.png",
            "/app-icon-512.png": "hub-icon-512.png",
            "/app-icon-maskable.png": "hub-icon-maskable.png",
            "/apple-touch-icon.png": "hub-touch-icon.png",
            "/manifest.webmanifest": "hub-manifest.webmanifest",
        }
        art = hub_icons.get(path)
        if art is None and re.fullmatch(r"/assets/hub-(?:cover|bg-(?:graffiti|retro|future|ocean)|cart-(?:classic|swift|cargo|gold|sprites)|drift-sprites|ocean-sprites|retro-sky)\.webp", path):
            art = path.rsplit("/", 1)[1]
        if art is None and re.fullmatch(r"/assets/hub-music-(?:graffiti|retro|future|ocean)\.mp3", path):
            art = path.rsplit("/", 1)[1]
        if art is not None:
            asset = ROOT / "hub-assets" / art
            if asset.is_file():
                data = asset.read_bytes()
                ctype = "image/png" if art.endswith(".png") else "application/manifest+json" if art.endswith(".webmanifest") else "audio/mpeg" if art.endswith(".mp3") else "image/webp"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache" if art.endswith(".webmanifest") else "public, max-age=3600")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
                return
            if path not in PWA_ASSETS:
                return self.send_error(404)
        if path in PWA_ASSETS:
            ctype, encoded = PWA_ASSETS[path]
            data = base64.b64decode(encoded)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
            return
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
        if path not in ("/api/players", "/api/scores", "/api/economy", "/api/crush"):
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
            if path == "/api/crush":
                level, stars = doc.get("level"), doc.get("stars")
                if level is not None or stars is not None:
                    if type(level) is not int or not 1 <= level <= 12 or type(stars) is not int or not 1 <= stars <= 3:
                        raise ValueError("invalid progress")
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
                    state = economy.wallet(conn, registered.casefold()) if registered else None
                    pass_data = economy.pass_snapshot(conn, registered.casefold()) if registered else None
                elif path == "/api/crush":
                    registered = owned_name(conn, name.casefold(), digest)
                    if registered is None:
                        return self.reply(403, {"error": "nickname_not_owned"})
                    key = registered.casefold()
                    if level is not None:
                        if level > 1 and not conn.execute(
                            "SELECT 1 FROM sahi_crush_progress WHERE nickname_key=%s AND level=%s",
                            (key, level - 1)
                        ).fetchone():
                            return self.reply(409, {"error": "level_locked"})
                        conn.execute("""
                            INSERT INTO sahi_crush_progress(nickname_key,level,stars)
                            VALUES (%s,%s,%s)
                            ON CONFLICT(nickname_key,level) DO UPDATE SET stars=EXCLUDED.stars
                            WHERE sahi_crush_progress.stars < EXCLUDED.stars
                        """, (key,level,stars))
                    rows = conn.execute("SELECT level,stars FROM sahi_crush_progress WHERE nickname_key=%s", (key,)).fetchall()
                    result = {"ok": True, "progress": {str(l): n for l,n in rows}}
                elif path == "/api/economy":
                    registered = owned_name(conn, name.casefold(), digest)
                    if registered is None:
                        return self.reply(403, {"error": "nickname_not_owned"})
                    status, result = economy.action(conn, registered.casefold(), doc)
                else:
                    saved = save_owned_score(conn, name, digest, score)
            if path == "/api/players":
                if registered is None:
                    return self.reply(409, {"error": "nickname_taken"})
                return self.reply(200, {"ok": True, "name": registered, "economy": state, "battle_pass": pass_data})
            if path == "/api/economy":
                return self.reply(status, result)
            if path == "/api/crush":
                return self.reply(200, result)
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
