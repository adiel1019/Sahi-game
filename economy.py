"""Server-side in-game coin wallet, upgrades and cart purchases.

Only virtual coins are supported. The running game remains client-side; the
server owns the balance, prices, random coin reward, claims and inventory.
"""
import json
import re
import secrets
from datetime import datetime, timezone

# Temporary diagnostics for the already-registered account, not a public cheat.
TEST_ACCOUNT = "עדיאל"
TEST_REGISTERED_AT = "2026-12-30 11:28:21.412718+00"
TEST_UNTIL = datetime(2027, 1, 7, 22, tzinfo=timezone.utc)
MAX_TEST_COINS = 1000000

def test_until(conn, key):
    if key != TEST_ACCOUNT or datetime.now(timezone.utc) >= TEST_UNTIL:
        return 0
    row = conn.execute("SELECT 1 FROM sahi_players WHERE nickname_key=%s AND created_at=%s::timestamptz", (key, TEST_REGISTERED_AT)).fetchone()
    return int(TEST_UNTIL.timestamp() * 1000) if row else 0

MAX_LEVEL = 5
LEVEL_COSTS = [12, 24, 42, 65]
CART_COSTS = [18, 32, 50, 75]
POWERS = {
    "powerWide": {"label": "עגלה גדולה", "base": 7, "step": 1.5},
    "powerSlow": {"label": "האטת זמן", "base": 6, "step": 1.5},
    "powerClear": {"label": "ניקוי מכשולים", "base": 5, "step": 1.25},
    "powerShield": {"label": "מגן", "base": 6, "step": 1.5},
    "powerMagnet": {"label": "מגנט", "base": 1, "step": 0.5},
    "powerSterile": {"label": "שטח סטרילי", "base": 8, "step": 2},
    "delivery": {"label": "חלוקת חסד", "base": 36, "step": 5},
}
CARTS = {'classic': {'label': 'העגלה הקלאסית', 'desc': 'העגלה המקורית של סח״י', 'price': 0, 'size': 1, 'speed': 1, 'capacity': 5, 'color': '#3289ff', 'body': '#124bbd', 'trim': '#ffc63b', 'unlock_score': 0}, 'swift': {'label': 'שליח זריז', 'desc': 'מהירה יותר, עם שטח איסוף וקיבולת משופרים', 'price': 50, 'size': 1.08, 'speed': 1.16, 'capacity': 7, 'color': '#42e5d6', 'body': '#087f83', 'trim': '#9dfff1', 'unlock_score': 100}, 'cargo': {'label': 'לב רחב', 'desc': 'עגלה חזקה ורחבה לחבילות רבות', 'price': 100, 'size': 1.16, 'speed': 1.32, 'capacity': 9, 'color': '#bc9bff', 'body': '#6332ad', 'trim': '#e0c5ff', 'unlock_score': 200}, 'gold': {'label': 'אלופת החסד', 'desc': 'העגלה המתקדמת ביותר של סח״י', 'price': 180, 'size': 1.24, 'speed': 1.48, 'capacity': 12, 'color': '#ffd571', 'body': '#be8a27', 'trim': '#ffe8a1', 'unlock_score': 300}}
CART_STATS = ("size", "speed", "capacity")
BACKGROUNDS = {'original': {'label': 'סח״י קלאסי', 'price': 0}, 'graffiti': {'label': 'סח״י גרפיטי', 'price': 30}, 'retro': {'label': 'סח״י רטרו', 'price': 45}, 'future': {'label': 'סח״י 2077', 'price': 65}, 'ocean': {'label': 'סח״י באוקיינוס', 'price': 55}}

BACKGROUND_REQUIREMENTS = {"graffiti": "donations", "retro": "kindness", "ocean": "streak", "future": "clean"}
GATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_background_achievements (
    nickname_key TEXT NOT NULL REFERENCES sahi_wallets(nickname_key) ON DELETE CASCADE,
    achievement TEXT NOT NULL,
    PRIMARY KEY(nickname_key, achievement)
)
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_wallets (
    nickname_key TEXT PRIMARY KEY REFERENCES sahi_players(nickname_key) ON DELETE CASCADE,
    coins BIGINT NOT NULL DEFAULT 0 CHECK (coins >= 0),
    power_levels JSONB NOT NULL DEFAULT '{}'::jsonb,
    owned_carts TEXT[] NOT NULL DEFAULT ARRAY['classic']::TEXT[],
    cart_levels JSONB NOT NULL DEFAULT '{}'::jsonb,
    selected_cart TEXT NOT NULL DEFAULT 'classic',
    owned_backgrounds TEXT[] NOT NULL DEFAULT ARRAY['original']::TEXT[],
    selected_background TEXT NOT NULL DEFAULT 'original',
    revision BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0)
)
"""
CLAIMS_SCHEMA = """
CREATE TABLE IF NOT EXISTS sahi_coin_claims (
    nickname_key TEXT NOT NULL REFERENCES sahi_wallets(nickname_key) ON DELETE CASCADE,
    claim_id TEXT NOT NULL,
    amount INTEGER NOT NULL CONSTRAINT sahi_coin_claims_amount_v2_check CHECK (amount BETWEEN 1 AND 10),
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (nickname_key, claim_id)
)
"""
SELECT = """SELECT coins,power_levels,owned_carts,cart_levels,selected_cart,revision,owned_backgrounds,selected_background
FROM sahi_wallets WHERE nickname_key=%s"""
# Expand the historical claim constraint without touching past balances or
# claims (old coin bags legitimately awarded up to 10).
CLAIMS_MIGRATION = """
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'sahi_coin_claims'::regclass
          AND conname = 'sahi_coin_claims_amount_check'
    ) THEN
        ALTER TABLE sahi_coin_claims
          DROP CONSTRAINT sahi_coin_claims_amount_check,
          ADD CONSTRAINT sahi_coin_claims_amount_v2_check CHECK (amount BETWEEN 1 AND 10);
    END IF;
END;
$$;
"""
BACKGROUND_MIGRATION = """
ALTER TABLE sahi_wallets
    ADD COLUMN IF NOT EXISTS owned_backgrounds TEXT[] NOT NULL DEFAULT ARRAY['original']::TEXT[],
    ADD COLUMN IF NOT EXISTS selected_background TEXT NOT NULL DEFAULT 'original'
"""
def initialize(conn):
    conn.execute(SCHEMA)
    conn.execute(BACKGROUND_MIGRATION)
    conn.execute(GATE_SCHEMA)
    conn.execute(CLAIMS_SCHEMA)
    conn.execute(CLAIMS_MIGRATION)

def wallet(conn, key, lock=False):
    conn.execute("INSERT INTO sahi_wallets(nickname_key) VALUES (%s) ON CONFLICT (nickname_key) DO NOTHING", (key,))
    row = conn.execute(SELECT + (" FOR UPDATE" if lock else ""), (key,)).fetchone()
    high = conn.execute("SELECT score FROM sahi_scores WHERE nickname_key=%s", (key,)).fetchone()
    gates = conn.execute("SELECT achievement FROM sahi_background_achievements WHERE nickname_key=%s ORDER BY achievement", (key,)).fetchall()
    return {"test_until": test_until(conn, key), "best_score": int(high[0]) if high else 0, "coins": int(row[0]), "power_levels": dict(row[1]), "owned_carts": list(row[2]),
            "cart_levels": {k: dict(v) for k, v in row[3].items()}, "selected_cart": row[4], "revision": int(row[5]),
            "owned_backgrounds": list(row[6]), "selected_background": row[7],
            "background_achievements": [r[0] for r in gates]}

def response(state, **extra):
    return {"ok": True, "economy": state, **extra}

def error(code, state=None, status=400):
    return status, {"ok": False, "error": code, **({"economy": state} if state is not None else {})}

def changed(conn, key, state):
    state["revision"] += 1
    conn.execute("""UPDATE sahi_wallets SET coins=%s,power_levels=%s::jsonb,owned_carts=%s::text[],
        cart_levels=%s::jsonb,selected_cart=%s,revision=%s,owned_backgrounds=%s::text[],selected_background=%s WHERE nickname_key=%s""",
        (state["coins"], json.dumps(state["power_levels"]), state["owned_carts"], json.dumps(state["cart_levels"]),
         state["selected_cart"], state["revision"], state["owned_backgrounds"], state["selected_background"], key))

def valid_level(value):
    return type(value) is int and 1 <= value <= MAX_LEVEL

def action(conn, key, doc):
    """Caller has already authenticated ownership; the wallet row serializes writes."""
    verb = doc.get("action", "read")
    if not isinstance(verb, str) or verb not in ("read", "claim", "upgrade_power", "buy_cart", "equip_cart", "upgrade_cart", "buy_background", "equip_background", "test_edit", "sync_achievements"):
        return error("invalid_action")
    state = wallet(conn, key, lock=verb != "read")
    if verb == "read":
        return 200, response(state)
    if verb == "sync_achievements":
        # Achievement tracking lives in the client, like the existing game scoring.
        # Only an authenticated owner can register the fixed set of gate achievements;
        # existing unlocks are monotonic and cannot be removed by a stale client.
        earned = doc.get("achievements")
        allowed = set(BACKGROUND_REQUIREMENTS.values())
        if not isinstance(earned, list) or len(earned) > len(allowed) or any(not isinstance(a, str) or a not in allowed for a in earned):
            return error("invalid_achievements", state)
        new = set(earned) - set(state["background_achievements"])
        if new:
            for a in sorted(new):
                conn.execute("INSERT INTO sahi_background_achievements(nickname_key,achievement) VALUES (%s,%s) ON CONFLICT DO NOTHING", (key,a))
            state["background_achievements"] = sorted(set(state["background_achievements"]) | new)
            changed(conn, key, state)
        return 200, response(state)
    if verb == "test_edit":
        # Authentication of the device's ownership is performed before action().
        if not state["test_until"]:
            return error("test_forbidden", state, 403)
        field, value = doc.get("field"), doc.get("value")
        limit = MAX_TEST_COINS if field == "coins" else 100000 if field == "best_score" else -1
        if type(value) is not int or not 0 <= value <= limit:
            return error("invalid_test_value", state)
        if field == "coins":
            state["coins"] = value
        else:
            registered = conn.execute("SELECT name FROM sahi_players WHERE nickname_key=%s", (key,)).fetchone()[0]
            conn.execute("""
                INSERT INTO sahi_scores(nickname_key,name,score)
                VALUES (%s,%s,%s)
                ON CONFLICT(nickname_key) DO UPDATE
                SET name=EXCLUDED.name, score=EXCLUDED.score, achieved_at=CURRENT_TIMESTAMP
            """, (key, registered, value))
            state["best_score"] = value
        changed(conn, key, state)
        return 200, response(state)
    if verb == "claim":
        claim_id = doc.get("claim_id")
        if not isinstance(claim_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{12,100}", claim_id):
            return error("invalid_claim", state)
        existing = conn.execute("SELECT amount FROM sahi_coin_claims WHERE nickname_key=%s AND claim_id=%s",
                                (key, claim_id)).fetchone()
        if existing:
            return 200, response(state, awarded=int(existing[0]), duplicate=True)
        # Client-generated claim IDs are durable for retry; server determines
        # the reward, never a caller-supplied amount. Gameplay is client-side.
        amount = 1 if claim_id.startswith("combo_claim_") else secrets.randbelow(5) + 1
        conn.execute("INSERT INTO sahi_coin_claims(nickname_key,claim_id,amount) VALUES (%s,%s,%s)",
                     (key, claim_id, amount))
        state["coins"] += amount
        changed(conn, key, state)
        return 200, response(state, awarded=amount, duplicate=False)
    item = doc.get("item")
    if not isinstance(item, str):
        return error("invalid_item", state)
    if verb in ("buy_background", "equip_background"):
        if item not in BACKGROUNDS:
            return error("invalid_item", state)
        if item not in state["owned_backgrounds"]:
            if verb == "equip_background":
                return error("background_locked", state, 403)
            required = BACKGROUND_REQUIREMENTS.get(item)
            if state["coins"] < BACKGROUNDS[item]["price"]:
                return error("insufficient_coins", state, 409)
            if required and required not in state["background_achievements"]:
                return error("achievement_locked", state, 403)
            price = BACKGROUNDS[item]["price"]
            if state["coins"] < price:
                return error("insufficient_coins", state, 409)
            state["coins"] -= price
            state["owned_backgrounds"].append(item)
        elif verb == "buy_background":
            return 200, response(state)
        if state["selected_background"] != item:
            state["selected_background"] = item
            changed(conn, key, state)
        return 200, response(state)
    if verb == "upgrade_power":
        if item not in POWERS:
            return error("invalid_item", state)
        level = state["power_levels"].get(item, 1)
        expected = doc.get("expected_level")
        if not valid_level(expected) or expected != level:
            return error("level_changed", state, 409)
        if level >= MAX_LEVEL:
            return error("max_level", state, 409)
        price = LEVEL_COSTS[level-1]
        if state["coins"] < price:
            return error("insufficient_coins", state, 409)
        state["coins"] -= price
        state["power_levels"][item] = level + 1
        changed(conn, key, state)
        return 200, response(state)
    if item not in CARTS:
        return error("invalid_item", state)
    if verb == "buy_cart":
        if item in state["owned_carts"]:
            return 200, response(state)
        # Already purchased carts remain available. New carts require a persisted personal record.
        if state["best_score"] < CARTS[item]["unlock_score"]:
            return error("score_locked", state, 403)
        price = CARTS[item]["price"]
        if state["coins"] < price:
            return error("insufficient_coins", state, 409)
        state["coins"] -= price
        state["owned_carts"].append(item)
        state["selected_cart"] = item
        changed(conn, key, state)
        return 200, response(state)
    if item not in state["owned_carts"]:
        return error("cart_locked", state, 403)
    if verb == "equip_cart":
        if state["selected_cart"] != item:
            state["selected_cart"] = item
            changed(conn, key, state)
        return 200, response(state)
    stat = doc.get("stat")
    if not isinstance(stat, str) or stat not in CART_STATS:
        return error("invalid_stat", state)
    levels = state["cart_levels"].setdefault(item, {})
    level = levels.get(stat, 1)
    expected = doc.get("expected_level")
    if not valid_level(expected) or expected != level:
        return error("level_changed", state, 409)
    if level >= MAX_LEVEL:
        return error("max_level", state, 409)
    price = CART_COSTS[level-1]
    if state["coins"] < price:
        return error("insufficient_coins", state, 409)
    state["coins"] -= price
    levels[stat] = level + 1
    changed(conn, key, state)
    return 200, response(state)
