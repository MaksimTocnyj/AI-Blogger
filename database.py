import json, os, sqlite3, hashlib
from datetime import datetime, timedelta
from config import STATS_FILE, CHAT_HISTORY_FILE, DB_FILE


def init_db():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY, password_hash TEXT, channel_id TEXT, tg_channel TEXT, vk_channel TEXT,
        role TEXT DEFAULT 'user', plan_code TEXT DEFAULT 'free', theme TEXT, goal TEXT, ai_mode TEXT DEFAULT 'normal', ai_prompt TEXT,
        state TEXT, posting_time TEXT DEFAULT '09:00,12:00,18:00', timezone TEXT DEFAULT '3', trial_end TEXT, paid_until TEXT,
        ref_code TEXT UNIQUE, referred_by TEXT, created_at TEXT, max_user_id TEXT UNIQUE,
        content_pillars TEXT, avoid_topics TEXT, preferred_tone TEXT,
        ad_rates TEXT, ad_contact TEXT)''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, chat_id TEXT, message TEXT, status TEXT DEFAULT 'open', created_at TEXT)''')
        
    cursor.execute('''CREATE TABLE IF NOT EXISTS ad_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, ad_text TEXT, status TEXT DEFAULT 'pending', created_at TEXT)''')

    cursor.execute("""CREATE TABLE IF NOT EXISTS subscription_plans (
        code TEXT PRIMARY KEY, title TEXT NOT NULL, price_rub INTEGER NOT NULL,
        period_days INTEGER NOT NULL, ai_mode TEXT NOT NULL DEFAULT 'normal',
        monthly_requests INTEGER NOT NULL DEFAULT 100, is_active INTEGER NOT NULL DEFAULT 1
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS payment_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, external_id TEXT NOT NULL,
        username TEXT NOT NULL, amount_rub REAL NOT NULL, plan_code TEXT,
        status TEXT NOT NULL DEFAULT 'applied', created_at TEXT NOT NULL,
        UNIQUE(provider, external_id)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS donation_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, external_id TEXT NOT NULL,
        amount_rub REAL NOT NULL, donor_note TEXT, created_at TEXT NOT NULL,
        UNIQUE(provider, external_id)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS ai_usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, mode TEXT NOT NULL,
        provider TEXT NOT NULL, model TEXT NOT NULL, input_chars INTEGER NOT NULL DEFAULT 0,
        output_chars INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
    )""")
    plans = [
        ('free','Бесплатный',0,7,'normal',30),
        ('daily','День',10,1,'normal',100),
        ('start','Старт',299,30,'normal',300),
        ('pro','Про',799,30,'genius',1500),
        ('genius','Гений',1500,30,'genius',5000),
    ]
    cursor.executemany("INSERT OR IGNORE INTO subscription_plans(code,title,price_rub,period_days,ai_mode,monthly_requests) VALUES(?,?,?,?,?,?)", plans)
        
    # Миграция старых баз
    for col, col_type in [("paid_until", "TEXT"), ("plan_code", "TEXT DEFAULT 'free'"), ("tg_channel", "TEXT"), ("vk_channel", "TEXT"), 
                          ("role", "TEXT DEFAULT 'user'"), ("theme", "TEXT"), ("goal", "TEXT"),
                          ("ai_mode", "TEXT DEFAULT 'normal'"), ("ai_prompt", "TEXT"), ("state", "TEXT"),
                          ("ref_code", "TEXT UNIQUE"), ("referred_by", "TEXT"),
                          ("timezone", "TEXT DEFAULT '3'"),
                          ("posting_time", "TEXT DEFAULT '09:00,12:00,18:00'"), ("max_user_id", "TEXT"),
                          ("profanity_consent", "INTEGER NOT NULL DEFAULT 0"), ("autopilot_enabled", "INTEGER NOT NULL DEFAULT 0"),
                          ("donation_url", "TEXT"), ("channel_theme", "TEXT"),
                          ("content_pillars", "TEXT"), ("avoid_topics", "TEXT"), ("preferred_tone", "TEXT"),
                          ("ad_rates", "TEXT"), ("ad_contact", "TEXT")]:
        try: cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError: pass
        
    try: cursor.execute("ALTER TABLE support_tickets ADD COLUMN chat_id TEXT")
    except sqlite3.OperationalError: pass
    
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_max_user_id ON users(max_user_id)")
    cursor.execute("CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_user_id ON chat_messages(username,id)")
    cursor.execute("CREATE TABLE IF NOT EXISTS autopost_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, local_date TEXT NOT NULL, slot TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'claimed', created_at TEXT NOT NULL, UNIQUE(username,local_date,slot))")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_autopost_runs_user_date ON autopost_runs(username,local_date)")
    cursor.execute("CREATE TABLE IF NOT EXISTS published_posts (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, channel_id TEXT NOT NULL, topic TEXT, content TEXT NOT NULL, image_url TEXT, max_message_id TEXT, post_url TEXT, views INTEGER, created_at TEXT NOT NULL)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_published_posts_user_date ON published_posts(username,created_at)")
    cursor.execute("CREATE TABLE IF NOT EXISTS webhook_events (event_key TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL)")
    cursor.execute("""CREATE TABLE IF NOT EXISTS channel_objectives (
        username TEXT PRIMARY KEY, goal_text TEXT NOT NULL, target_followers INTEGER,
        current_followers INTEGER, strategy_note TEXT, status TEXT NOT NULL DEFAULT 'active',
        last_review_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        next_review_at TEXT
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS follower_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, follower_count INTEGER NOT NULL,
        snapshot_date TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(username,snapshot_date)
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_follower_snapshots_user_date ON follower_snapshots(username,snapshot_date)")
    try: cursor.execute("ALTER TABLE channel_objectives ADD COLUMN next_review_at TEXT")
    except sqlite3.OperationalError: pass
    cursor.execute("UPDATE users SET ai_mode='normal' WHERE ai_mode IN ('giga','') OR ai_mode IS NULL")
    cursor.execute("UPDATE users SET ai_mode='genius' WHERE ai_mode='ai'")
    conn.commit(); conn.close()
    ensure_owner_exists()

def ensure_owner_exists():
    """Optionally bootstrap an owner only when explicit credentials are configured."""
    import os
    username = os.getenv("OWNER_USERNAME")
    password = os.getenv("OWNER_PASSWORD")
    if not username or not password:
        return
    conn = sqlite3.connect(DB_FILE, timeout=30)
    exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
    if not exists:
        far_future = (datetime.now() + timedelta(days=3650)).isoformat()
        conn.execute("INSERT INTO users (username,password_hash,role,trial_end,paid_until,created_at) VALUES (?,?,?,?,?,?)",
                     (username, hash_password(password), "owner", far_future, far_future, datetime.now().isoformat()))
    else:
        # Explicit Railway secret is authoritative for the configured owner account.
        conn.execute("UPDATE users SET password_hash=?, role='owner' WHERE username=?", (hash_password(password), username))
    conn.commit()
    conn.close()

def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    import base64
    return "pbkdf2_sha256$310000$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()

def verify_password(password, stored):
    if not stored: return False
    if stored.startswith("pbkdf2_sha256$"):
        import base64, hmac
        try:
            _, rounds, salt, digest = stored.split("$", 3)
            actual = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(rounds))
            return hmac.compare_digest(actual, base64.b64decode(digest))
        except Exception: return False
    # Legacy SHA-256 support; successful login upgrades the stored hash.
    legacy = hashlib.sha256(password.encode()).hexdigest()
    return hashlib.compare_digest(stored, legacy) if hasattr(hashlib, "compare_digest") else stored == legacy


def create_user(username, password, ref_code=None):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    try:
        trial_end = (datetime.now() + timedelta(days=7)).isoformat()
        # Owner privileges are granted only through explicit Railway configuration,
        # never by choosing a particular username during registration.
        role = 'user'
        my_ref_code = hashlib.md5(username.encode()).hexdigest()[:8]
        cursor.execute("INSERT INTO users (username, password_hash, role, trial_end, ref_code, referred_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, hash_password(password), role, trial_end, my_ref_code, ref_code, datetime.now().isoformat()))
        referrer = cursor.execute("SELECT username FROM users WHERE ref_code = ?", (ref_code,)).fetchone() if ref_code else None
        if referrer:
            add_paid_time(referrer[0], 300)
        conn.commit(); return True
    except sqlite3.IntegrityError: return False
    finally: conn.close()

def get_or_create_max_user(max_user_id, display_name=""):
    """Resolve a MAX account to a persistent local user; no password is sent in chat."""
    import os, re, secrets
    max_user_id = str(max_user_id or "").strip()
    if not max_user_id or max_user_id == "None":
        return None
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        row = conn.execute("SELECT username,role FROM users WHERE max_user_id=?", (max_user_id,)).fetchone()
        if row:
            owner_id = str(os.getenv("OWNER_MAX_USER_ID", "")).strip()
            if owner_id and owner_id == max_user_id and row[1] != "owner":
                conn.execute("UPDATE users SET role='owner' WHERE max_user_id=?", (max_user_id,))
                conn.commit()
            return row[0]
        # Stable, opaque local username; MAX's numeric ID remains private to the DB.
        suffix = hashlib.sha256(max_user_id.encode()).hexdigest()[:16]
        username = f"max_{suffix}"
        owner_id = str(os.getenv("OWNER_MAX_USER_ID", "")).strip()
        role = "owner" if owner_id and owner_id == max_user_id else "user"
        owner_username = str(os.getenv("OWNER_USERNAME", "")).strip()
        if role == "owner" and owner_username:
            existing_owner = conn.execute("SELECT username FROM users WHERE username=?", (owner_username,)).fetchone()
            if existing_owner:
                conn.execute("UPDATE users SET max_user_id=?,role='owner' WHERE username=?", (max_user_id, owner_username))
                conn.commit()
                return owner_username
        now = datetime.now()
        trial_end = (now + timedelta(days=7)).isoformat()
        ref_code = hashlib.sha256(("ref:" + max_user_id).encode()).hexdigest()[:10]
        conn.execute(
            "INSERT INTO users (username,password_hash,role,trial_end,ref_code,created_at,max_user_id) VALUES (?,?,?,?,?,?,?)",
            (username, None, role, trial_end, ref_code, now.isoformat(), max_user_id),
        )
        conn.commit()
        return username
    except sqlite3.IntegrityError:
        row = conn.execute("SELECT username FROM users WHERE max_user_id=?", (max_user_id,)).fetchone()
        return row[0] if row else None
    finally:
        conn.close()

def user_exists(username):
    """Return whether a local account exists without attempting password verification."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        return conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone() is not None
    finally:
        conn.close()


def link_legacy_user_to_max(username, max_user_id):
    """Move an unused auto-created MAX placeholder onto a verified legacy account.

    Never merge or discard an active MAX account. If the placeholder has any
    customized settings or business activity, require manual support.
    """
    username = str(username or "").strip()
    max_user_id = str(max_user_id or "").strip()
    if not username or not max_user_id or max_user_id == "None":
        return False

    related_tables = (
        "published_posts", "autopost_runs", "ai_usage", "support_tickets",
        "ad_requests", "channel_objectives", "follower_snapshots",
        "payment_events", "chat_messages",
    )
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            "SELECT max_user_id, trial_end, role FROM users WHERE username=?", (username,)
        ).fetchone()
        if not target:
            conn.rollback()
            return False
        if str(target[0] or "") == max_user_id:
            conn.commit()
            return True
        if target[0]:
            conn.rollback()
            return False

        mapped = conn.execute(
            """SELECT username, role, channel_id, tg_channel, vk_channel,
                      autopilot_enabled, plan_code, paid_until, trial_end,
                      theme, goal, ai_mode, ai_prompt, state, posting_time,
                      timezone, profanity_consent, donation_url, channel_theme,
                      content_pillars, avoid_topics, preferred_tone, ad_rates, ad_contact
               FROM users WHERE max_user_id=?""",
            (max_user_id,),
        ).fetchone()
        if mapped and mapped[0] != username:
            mapped_role = str(mapped[1] or "user")
            target_role = str(target[2] or "user")
            # An unused MAX owner placeholder must never promote an arbitrary
            # legacy account to owner. The legacy account must already be the
            # configured owner account; the handler separately verifies its MAX ID.
            if mapped_role == "owner" and target_role != "owner":
                conn.rollback()
                return False
            (mapped_username, mapped_role, channel_id, tg_channel, vk_channel,
             autopilot_enabled, plan_code, paid_until, mapped_trial, theme, goal,
             ai_mode, ai_prompt, state, posting_time, timezone, profanity_consent,
             donation_url, channel_theme, content_pillars, avoid_topics,
             preferred_tone, ad_rates, ad_contact) = mapped
            has_existing_data = any((
                bool(channel_id), bool(tg_channel), bool(vk_channel),
                bool(autopilot_enabled), bool(paid_until),
                (plan_code or "free") != "free",
                bool(theme), bool(goal), (ai_mode or "normal") != "normal",
                bool(ai_prompt), bool(state),
                (posting_time or "09:00,12:00,18:00") != "09:00,12:00,18:00",
                (timezone or "3") != "3", bool(profanity_consent),
                bool(donation_url), bool(channel_theme), bool(content_pillars),
                bool(avoid_topics), bool(preferred_tone), bool(ad_rates), bool(ad_contact),
            ))
            if not has_existing_data:
                for table in related_tables:
                    exists = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                    ).fetchone()
                    if exists and conn.execute(
                        f"SELECT 1 FROM {table} WHERE username=? LIMIT 1", (mapped_username,)
                    ).fetchone():
                        has_existing_data = True
                        break
            if has_existing_data:
                conn.rollback()
                return False

            # Preserve the longer trial; the target account's existing role is unchanged.
            preserved_trial = max(target[1] or "", mapped_trial or "") or None
            conn.execute("UPDATE users SET max_user_id=NULL, role='user', state='' WHERE username=?", (mapped_username,))
            conn.execute(
                "UPDATE users SET max_user_id=?, trial_end=COALESCE(?,trial_end) WHERE username=?",
                (max_user_id, preserved_trial, username),
            )
        else:
            conn.execute("UPDATE users SET max_user_id=? WHERE username=?", (max_user_id, username))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        conn.rollback()
        return False
    finally:
        conn.close()
def claim_existing_owner_for_max_user(max_user_id):
    """Bind the sole pre-existing owner account to a MAX ID observed in the configured private owner chat.

    The caller must first verify chat_id == OWNER_CHAT_ID. This helper never
    grants an owner role; it only links an account that is already marked owner.
    """
    max_user_id = str(max_user_id or "").strip()
    if not max_user_id or max_user_id == "None":
        return None
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        owners = conn.execute(
            "SELECT username, max_user_id FROM users WHERE role='owner' ORDER BY created_at"
        ).fetchall()
        if len(owners) != 1:
            return None
        username, linked_id = owners[0]
        if linked_id and str(linked_id) != max_user_id:
            return None
        if linked_id == max_user_id:
            return username
    finally:
        conn.close()
    return username if link_legacy_user_to_max(username, max_user_id) else None


def check_user(username, password):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    row = conn.execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    if not row or not verify_password(password, row[0]): return False
    if not row[0].startswith("pbkdf2_sha256$"):
        conn = sqlite3.connect(DB_FILE, timeout=30)
        conn.execute("UPDATE users SET password_hash=? WHERE username=?", (hash_password(password), username))
        conn.commit(); conn.close()
    return True

def get_user_data(username):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, tg_channel, vk_channel, role, plan_code, theme, goal, ai_mode, ai_prompt, state, posting_time, timezone, trial_end, paid_until, ref_code, profanity_consent, autopilot_enabled, donation_url, channel_theme, content_pillars, avoid_topics, preferred_tone, ad_rates, ad_contact, max_user_id FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row: return dict(zip(["channel_id", "tg_channel", "vk_channel", "role", "plan_code", "theme", "goal", "ai_mode", "ai_prompt", "state", "posting_time", "timezone", "trial_end", "paid_until", "ref_code", "profanity_consent", "autopilot_enabled", "donation_url", "channel_theme", "content_pillars", "avoid_topics", "preferred_tone", "ad_rates", "ad_contact", "max_user_id"], row))
    return {}

def update_user_field(username, field, value):
    allowed_fields = {
        "ai_mode", "ai_prompt", "autopilot_enabled", "channel_theme", "donation_url",
        "goal", "posting_time", "profanity_consent", "state", "tg_channel", "timezone", "vk_channel",
        "content_pillars", "avoid_topics", "preferred_tone", "ad_rates", "ad_contact",
    }
    if field not in allowed_fields:
        raise ValueError(f"Unsupported user field: {field}")
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute(f"UPDATE users SET {field} = ? WHERE username = ?", (value, username))
    finally:
        conn.close()

def set_channel_objective(username, goal_text, target_followers=None, current_followers=None):
    now = datetime.now().isoformat()
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("""INSERT INTO channel_objectives(username,goal_text,target_followers,current_followers,status,last_review_at,created_at,updated_at)
                VALUES(?,?,?,?,'active',NULL,?,?)
                ON CONFLICT(username) DO UPDATE SET goal_text=excluded.goal_text,
                target_followers=excluded.target_followers,
                current_followers=CASE WHEN excluded.target_followers IS NULL THEN NULL
                    ELSE COALESCE(excluded.current_followers,channel_objectives.current_followers) END,
                status='active',updated_at=excluded.updated_at""",
                (username, str(goal_text)[:500], target_followers, current_followers, now, now))
    finally:
        conn.close()


def get_all_active_objective_users():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        rows = conn.execute("SELECT username FROM channel_objectives WHERE status='active'").fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def parse_follower_target(text):
    """Parse common Russian audience targets such as 1 млн, 100 тысяч or 2500 подписчиков."""
    import re
    value = str(text or "").lower().replace("\u00a0", " ")
    if re.search(r"миллион|млн", value):
        match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:млн|миллион\w*)", value)
        return int(float(match.group(1).replace(",", ".")) * 1_000_000) if match else 1_000_000
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:тыс\w*|тысяч\w*)", value)
    if match:
        return int(float(match.group(1).replace(",", ".")) * 1_000)
    match = re.search(r"(\d[\d ]*)\s*(?:подписчик\w*|чел\w*)", value)
    if match:
        return int(match.group(1).replace(" ", ""))
    return None


def update_objective_current_followers(username, current_followers):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE channel_objectives SET current_followers=?,updated_at=? WHERE username=?",
                         (int(current_followers), datetime.now().isoformat(), username))
    finally:
        conn.close()


def record_follower_snapshot(username, follower_count, snapshot_date=None):
    count = int(follower_count)
    if count < 0 or count > 1_000_000_000:
        raise ValueError("Invalid follower count")
    day = snapshot_date or datetime.now().date().isoformat()
    now = datetime.now().isoformat()
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("""INSERT INTO follower_snapshots(username,follower_count,snapshot_date,created_at)
                VALUES(?,?,?,?) ON CONFLICT(username,snapshot_date) DO UPDATE SET
                follower_count=excluded.follower_count,created_at=excluded.created_at""",
                (username, count, day, now))
    finally:
        conn.close()


def get_follower_growth(username):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        rows = conn.execute("SELECT follower_count,snapshot_date FROM follower_snapshots WHERE username=? ORDER BY snapshot_date DESC LIMIT 2", (username,)).fetchall()
        if len(rows) < 2:
            return None
        current_count, current_date = rows[0]
        previous_count, previous_date = rows[1]
        try:
            days = (datetime.fromisoformat(current_date) - datetime.fromisoformat(previous_date)).days
        except ValueError:
            days = None
        return {"current": int(current_count), "previous": int(previous_count),
                "delta": int(current_count) - int(previous_count), "days": days,
                "current_date": current_date, "previous_date": previous_date}
    finally:
        conn.close()


def get_channel_objective(username):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        row = conn.execute("SELECT goal_text,target_followers,current_followers,strategy_note,status,last_review_at,created_at,updated_at,next_review_at FROM channel_objectives WHERE username=?", (username,)).fetchone()
        if not row:
            return None
        return dict(zip(("goal_text","target_followers","current_followers","strategy_note","status","last_review_at","created_at","updated_at","next_review_at"), row))
    finally:
        conn.close()


def save_objective_strategy(username, strategy_note):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE channel_objectives SET strategy_note=?,updated_at=? WHERE username=?",
                         (str(strategy_note)[:5000], datetime.now().isoformat(), username))
    finally:
        conn.close()


def set_channel_objective_status(username, status):
    if status not in ("active", "paused"):
        raise ValueError("Invalid objective status")
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE channel_objectives SET status=?,updated_at=? WHERE username=?", (status, datetime.now().isoformat(), username))
    finally:
        conn.close()


def claim_objective_review(username, interval_days=7):
    """Atomically reserve a review and schedule the next attempt; prevents hourly retry storms."""
    now = datetime.now()
    next_review = (now + timedelta(days=interval_days)).isoformat()
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            cur = conn.execute("""UPDATE channel_objectives
                SET last_review_at=?, next_review_at=?, updated_at=?
                WHERE username=? AND status='active'
                AND (next_review_at IS NULL OR next_review_at<=?)""",
                (now.isoformat(), next_review, now.isoformat(), username, now.isoformat()))
            return cur.rowcount == 1
    finally:
        conn.close()


def release_objective_review(username, retry_after_hours=24):
    """Release a failed review with a cooldown instead of retrying every scheduler pass."""
    retry_at = (datetime.now() + timedelta(hours=max(1, int(retry_after_hours)))).isoformat()
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE channel_objectives SET next_review_at=?,updated_at=? WHERE username=? AND status='active'",
                         (retry_at, datetime.now().isoformat(), username))
    finally:
        conn.close()


def check_subscription(username):
    data = get_user_data(username)
    if not data or data.get("role") in ["owner", "admin"]: return True if data else False
    now = datetime.now()
    if data.get("paid_until") and now < datetime.fromisoformat(data["paid_until"]): return True
    if data.get("trial_end") and now < datetime.fromisoformat(data["trial_end"]): return True
    return False

def add_paid_time(username, rub_amount):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    data = get_user_data(username)
    now = datetime.now()
    base_date = datetime.fromisoformat(data["paid_until"]) if data.get("paid_until") and datetime.fromisoformat(data["paid_until"]) > now else now
    new_date = (base_date + timedelta(days=rub_amount / 10.0)).isoformat()
    conn.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_date, username))
    conn.commit(); conn.close()

def get_all_active_users():
    """Users who explicitly enabled scheduled publishing and connected at least one channel."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT username FROM users WHERE autopilot_enabled=1 AND channel_id IS NOT NULL AND channel_id != ''").fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_all_registered_users():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT username FROM users ORDER BY created_at").fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_all_max_user_ids():
    """Return only linked MAX IDs for bot-to-user broadcasts; local usernames are not chat IDs."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT max_user_id FROM users WHERE max_user_id IS NOT NULL AND max_user_id<>'' ORDER BY created_at").fetchall()
    conn.close()
    return [str(r[0]) for r in rows]


def claim_autopost_slot(username, local_date, slot):
    """Durably claim a daily slot; unique constraint prevents duplicate posts after restarts."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            cur = conn.execute("INSERT OR IGNORE INTO autopost_runs(username,local_date,slot,status,created_at) VALUES(?,?,?,'claimed',?)",
                               (username, local_date, slot, datetime.now().isoformat()))
            return cur.rowcount == 1
    finally:
        conn.close()


def finish_autopost_slot(username, local_date, slot, success):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    with conn:
        conn.execute("UPDATE autopost_runs SET status=? WHERE username=? AND local_date=? AND slot=?",
                     ("published" if success else "failed", username, local_date, slot))
    conn.close()

# --- ПОДДЕРЖКА ---
def create_support_ticket(username, chat_id, message):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("INSERT INTO support_tickets (username, chat_id, message, created_at) VALUES (?, ?, ?, ?)", 
                 (username, chat_id, message, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_open_support_tickets():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT id, username, chat_id, message FROM support_tickets WHERE status = 'open'").fetchall()
    conn.close()
    return rows

def close_support_ticket(ticket_id):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("UPDATE support_tickets SET status = 'closed' WHERE id = ?", (ticket_id,))
    conn.commit(); conn.close()

# --- РЕКЛАМА ---
def create_ad_request(username, ad_text):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("INSERT INTO ad_requests (username, ad_text, created_at) VALUES (?, ?, ?)", (username, ad_text, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_pending_ads():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT id, username, ad_text FROM ad_requests WHERE status = 'pending'").fetchall()
    conn.close()
    return rows

def approve_ad(ad_id):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            row = conn.execute("SELECT ad_text,status FROM ad_requests WHERE id = ?", (int(ad_id),)).fetchone()
            if not row or row[1] != "pending":
                return False
            cur = conn.execute("UPDATE ad_requests SET status = 'approved' WHERE id = ? AND status='pending'", (int(ad_id),))
            return cur.rowcount == 1
    finally:
        conn.close()


def get_approved_ads():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        rows = conn.execute("SELECT id,username,ad_text,created_at FROM ad_requests WHERE status='approved' ORDER BY id DESC").fetchall()
        return rows
    finally:
        conn.close()


def reject_ad(ad_id):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            cur = conn.execute("UPDATE ad_requests SET status='rejected' WHERE id=? AND status='pending'", (int(ad_id),))
            return cur.rowcount == 1
    finally:
        conn.close()

# --- ИСТОРИЯ И СТАТИСТИКА ---
def load_stats():
    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, "r", encoding="utf-8") as f: return json.load(f)
    return {"total_posts": 0}
def log_post(text):
    stats = load_stats()
    stats["total_posts"] += 1
    with open(STATS_FILE, "w", encoding="utf-8") as f: json.dump(stats, f, ensure_ascii=False, indent=2)

def load_chat_history(username, limit=12):
    """Return recent conversation turns in chronological order."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute(
        "SELECT role,content FROM chat_messages WHERE username=? ORDER BY id DESC LIMIT ?",
        (username, max(1, min(int(limit), 30))),
    ).fetchall()
    conn.close()
    return [{"role": role, "content": content} for role, content in reversed(rows)]


def save_chat_message(username, role, content):
    if role not in ("user", "assistant") or not username:
        return
    conn = sqlite3.connect(DB_FILE, timeout=30)
    with conn:
        conn.execute(
            "INSERT INTO chat_messages(username,role,content,created_at) VALUES(?,?,?,?)",
            (username, role, str(content)[:12000], datetime.now().isoformat()),
        )
        # Keep a bounded history per account to control database growth.
        conn.execute(
            "DELETE FROM chat_messages WHERE username=? AND id NOT IN "
            "(SELECT id FROM chat_messages WHERE username=? ORDER BY id DESC LIMIT 100)",
            (username, username),
        )
    conn.close()


def get_subscription_plans():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT code,title,price_rub,period_days,ai_mode,monthly_requests FROM subscription_plans WHERE is_active=1 ORDER BY price_rub").fetchall()
    conn.close()
    return [dict(zip(("code","title","price_rub","period_days","ai_mode","monthly_requests"), r)) for r in rows]

def record_payment(provider, external_id, username, amount_rub, plan_code=None):
    """Idempotently apply a trusted, already-verified payment matching an active plan."""
    import math
    try:
        amount = float(amount_rub)
    except (TypeError, ValueError):
        return False
    if not provider or not external_id or not username or not math.isfinite(amount) or amount <= 0:
        return False

    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            if not plan_code:
                matched = conn.execute(
                    "SELECT code FROM subscription_plans WHERE price_rub=? AND is_active=1 ORDER BY period_days LIMIT 1",
                    (int(round(amount)),),
                ).fetchone()
                if not matched:
                    return False
                plan_code = matched[0]

            plan = conn.execute(
                "SELECT price_rub,period_days FROM subscription_plans WHERE code=? AND is_active=1",
                (str(plan_code),),
            ).fetchone()
            if not plan or not math.isclose(amount, float(plan[0]), rel_tol=0.0, abs_tol=0.01):
                return False
            row = conn.execute("SELECT paid_until FROM users WHERE username=?", (username,)).fetchone()
            if not row:
                return False

            cur = conn.execute(
                "INSERT OR IGNORE INTO payment_events(provider,external_id,username,amount_rub,plan_code,status,created_at) VALUES(?,?,?,?,?,'applied',?)",
                (str(provider), str(external_id), username, amount, str(plan_code), datetime.now().isoformat()),
            )
            if cur.rowcount == 0:
                return False

            now = datetime.now()
            try:
                base = datetime.fromisoformat(row[0]) if row[0] else now
            except ValueError:
                base = now
            if base < now:
                base = now
            conn.execute(
                "UPDATE users SET paid_until=?,plan_code=? WHERE username=?",
                ((base + timedelta(days=int(plan[1]))).isoformat(), str(plan_code), username),
            )
        return True
    finally:
        conn.close()

def log_ai_usage(username, mode, provider, model, input_chars, output_chars):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    with conn:
        cur = conn.execute("UPDATE ai_usage SET provider=?,model=?,input_chars=?,output_chars=? WHERE id=(SELECT id FROM ai_usage WHERE username=? AND mode=? AND provider='pending' ORDER BY id DESC LIMIT 1)",
                           (provider, model, int(input_chars), int(output_chars), username, mode))
        if cur.rowcount == 0:
            conn.execute("INSERT INTO ai_usage(username,mode,provider,model,input_chars,output_chars,created_at) VALUES(?,?,?,?,?,?,?)",
                         (username, mode, provider, model, int(input_chars), int(output_chars), datetime.now().isoformat()))
    conn.close()


def consume_ai_quota(username, mode):
    """Atomically checks plan allowance and records one AI request."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            user = conn.execute("SELECT role,plan_code FROM users WHERE username=?", (username,)).fetchone()
            if not user: return False, "Пользователь не найден."
            role, plan_code = user
            if role in ("owner", "admin"): return True, ""
            dates = conn.execute("SELECT paid_until,trial_end FROM users WHERE username=?", (username,)).fetchone()
            now = datetime.now()
            active = False
            for value in dates or ():
                try:
                    if value and datetime.fromisoformat(value) > now: active = True
                except ValueError: pass
            if not active: return False, "Подписка закончилась. Откройте /plans, чтобы выбрать тариф."
            plan = conn.execute("SELECT ai_mode,monthly_requests FROM subscription_plans WHERE code=? AND is_active=1", (plan_code or "free",)).fetchone()
            if not plan: plan = ("normal", 30)
            allowed_mode, monthly_limit = plan
            if mode == "genius" and allowed_mode != "genius":
                return False, "Режим «Гениальный» доступен на тарифах Про и Гений. Откройте /plans."
            start = datetime.now().replace(day=1,hour=0,minute=0,second=0,microsecond=0).isoformat()
            used = conn.execute("SELECT COUNT(*) FROM ai_usage WHERE username=? AND created_at>=?", (username,start)).fetchone()[0]
            if used >= monthly_limit:
                return False, f"Лимит тарифа исчерпан ({monthly_limit} запросов в месяц). Выберите тариф выше: /plans."
            conn.execute("INSERT INTO ai_usage(username,mode,provider,model,input_chars,output_chars,created_at) VALUES(?,?, 'pending','pending',0,0,?)",
                         (username, mode, datetime.now().isoformat()))
        return True, ""
    finally: conn.close()


def get_account_metrics(username):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    user = conn.execute("SELECT plan_code,paid_until,trial_end FROM users WHERE username=?", (username,)).fetchone()
    plan = conn.execute("SELECT title,monthly_requests FROM subscription_plans WHERE code=?", ((user[0] or "free") if user else "free",)).fetchone()
    month_start = datetime.now().replace(day=1,hour=0,minute=0,second=0,microsecond=0).isoformat()
    used = conn.execute("SELECT COUNT(*) FROM ai_usage WHERE username=? AND created_at>=?", (username, month_start)).fetchone()[0]
    conn.close()
    if not user:
        return None
    return {"plan_code": user[0] or "free", "paid_until": user[1], "trial_end": user[2],
            "plan_title": plan[0] if plan else "Неизвестный", "monthly_limit": plan[1] if plan else 0,
            "requests_used": used}


def record_donation(provider, external_id, amount_rub, donor_note=""):
    """Store a confirmed donation separately; donations never grant subscription access."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO donation_events(provider,external_id,amount_rub,donor_note,created_at) VALUES(?,?,?,?,?)",
                (provider, str(external_id), float(amount_rub), str(donor_note or "")[:500], datetime.now().isoformat()),
            )
            return cur.rowcount == 1
    finally:
        conn.close()


def get_finance_metrics():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    month_start = datetime.now().replace(day=1,hour=0,minute=0,second=0,microsecond=0).isoformat()
    total = conn.execute("SELECT COALESCE(SUM(amount_rub),0),COUNT(*) FROM payment_events WHERE status='applied'").fetchone()
    month = conn.execute("SELECT COALESCE(SUM(amount_rub),0),COUNT(*) FROM payment_events WHERE status='applied' AND created_at>=?", (month_start,)).fetchone()
    users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    active = conn.execute("SELECT COUNT(*) FROM users WHERE role IN ('owner','admin') OR paid_until>? OR trial_end>?", (datetime.now().isoformat(), datetime.now().isoformat())).fetchone()[0]
    requests = conn.execute("SELECT COUNT(*) FROM ai_usage WHERE created_at>=?", (month_start,)).fetchone()[0]
    donations_total = conn.execute("SELECT COALESCE(SUM(amount_rub),0),COUNT(*) FROM donation_events").fetchone()
    donations_month = conn.execute("SELECT COALESCE(SUM(amount_rub),0),COUNT(*) FROM donation_events WHERE created_at>=?", (month_start,)).fetchone()
    conn.close()
    return {"revenue_total": float(total[0]), "payments_total": int(total[1]),
            "revenue_month": float(month[0]), "payments_month": int(month[1]),
            "donations_total": float(donations_total[0]), "donations_count": int(donations_total[1]),
            "donations_month": float(donations_month[0]), "donations_month_count": int(donations_month[1]),
            "users_total": int(users), "users_active": int(active), "ai_requests_month": int(requests)}


def save_published_post(username, channel_id, topic, content, image_url=None, response=None):
    response = response or {}
    message = response.get("message") if isinstance(response, dict) else {}
    message = message if isinstance(message, dict) else {}
    stat = message.get("stat") or {}
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("INSERT INTO published_posts(username,channel_id,topic,content,image_url,max_message_id,post_url,views,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                         (username, str(channel_id), str(topic or "")[:300], str(content)[:4000], image_url,
                          message.get("body", {}).get("mid") or message.get("mid"), message.get("url"),
                          stat.get("views"), datetime.now().isoformat()))
    finally:
        conn.close()


def get_recent_published_posts(username, limit=12):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    rows = conn.execute("SELECT topic,content,created_at FROM published_posts WHERE username=? ORDER BY id DESC LIMIT ?", (username, int(limit))).fetchall()
    conn.close()
    return [{"topic": r[0], "content": r[1], "created_at": r[2]} for r in rows]


def claim_webhook_event(event_key, stale_after_minutes=5):
    """Deduplicate webhook delivery, but recover events abandoned by a crashed process."""
    now = datetime.now()
    stale_before = (now - timedelta(minutes=max(1, int(stale_after_minutes)))).isoformat()
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            cur = conn.execute("INSERT OR IGNORE INTO webhook_events(event_key,status,created_at) VALUES(?,'processing',?)",
                               (event_key, now.isoformat()))
            if cur.rowcount == 1:
                return True
            retry = conn.execute("UPDATE webhook_events SET status='processing',created_at=? WHERE event_key=? AND status='processing' AND created_at<=?",
                                 (now.isoformat(), event_key, stale_before))
            return retry.rowcount == 1
    finally:
        conn.close()


def finish_webhook_event(event_key, success):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            if success:
                conn.execute("UPDATE webhook_events SET status='done' WHERE event_key=?", (event_key,))
            else:
                conn.execute("DELETE FROM webhook_events WHERE event_key=?", (event_key,))
    finally:
        conn.close()


def bind_max_channel_to_user(max_user_id, channel_id):
    """Bind a channel to one MAX account only; stop any previous owner first."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            owner = conn.execute("SELECT username FROM users WHERE max_user_id=?", (str(max_user_id),)).fetchone()
            if not owner:
                return False
            username = owner[0]
            # A channel must never be controlled by two paid accounts at once.
            conn.execute("UPDATE users SET channel_id=NULL, autopilot_enabled=0 WHERE channel_id=? AND username<>?",
                         (str(channel_id), username))
            cur = conn.execute("UPDATE users SET channel_id=?, autopilot_enabled=0, state='' WHERE username=?",
                               (str(channel_id), username))
            return cur.rowcount == 1
    finally:
        conn.close()


def bind_max_channel_by_username(username, channel_id):
    """Manual binding uses the same single-owner invariant as webhook binding."""
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE users SET channel_id=NULL, autopilot_enabled=0 WHERE channel_id=? AND username<>?",
                         (str(channel_id), username))
            cur = conn.execute("UPDATE users SET channel_id=?, autopilot_enabled=0, state='' WHERE username=?",
                               (str(channel_id), username))
            return cur.rowcount == 1
    finally:
        conn.close()


def disable_channel_by_id(channel_id):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE users SET autopilot_enabled=0, channel_id=NULL WHERE channel_id=?", (str(channel_id),))
    finally:
        conn.close()


def pause_channel_by_id(channel_id):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        with conn:
            conn.execute("UPDATE users SET autopilot_enabled=0 WHERE channel_id=?", (str(channel_id),))
    finally:
        conn.close()


def get_autopilot_metrics(username):
    conn = sqlite3.connect(DB_FILE, timeout=30)
    try:
        count = conn.execute("SELECT COUNT(*) FROM published_posts WHERE username=?", (username,)).fetchone()[0]
        last = conn.execute("SELECT topic,created_at,post_url,views FROM published_posts WHERE username=? ORDER BY id DESC LIMIT 1", (username,)).fetchone()
        failed = conn.execute("SELECT COUNT(*) FROM autopost_runs WHERE username=? AND status='failed'", (username,)).fetchone()[0]
        view_row = conn.execute("SELECT COALESCE(SUM(views),0),AVG(views),COUNT(views) FROM published_posts WHERE username=?", (username,)).fetchone()
        return {
            "published": int(count), "last": last, "failed": int(failed),
            "views_total": int(view_row[0] or 0), "views_average": float(view_row[1]) if view_row[1] is not None else None,
            "posts_with_views": int(view_row[2] or 0),
        }
    finally:
        conn.close()
