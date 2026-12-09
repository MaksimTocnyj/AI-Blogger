import json, os, sqlite3, hashlib
from datetime import datetime, timedelta
from config import STATS_FILE, CHAT_HISTORY_FILE

DB_FILE = "users.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY, password_hash TEXT, channel_id TEXT, tg_channel TEXT, vk_channel TEXT,
        role TEXT DEFAULT 'user', theme TEXT, goal TEXT, ai_mode TEXT DEFAULT 'giga', ai_prompt TEXT,
        state TEXT, posting_time TEXT DEFAULT '09:00,12:00,18:00', timezone TEXT DEFAULT '3', trial_end TEXT, paid_until TEXT,
        ref_code TEXT UNIQUE, referred_by TEXT, created_at TEXT)''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, chat_id TEXT, message TEXT, status TEXT DEFAULT 'open', created_at TEXT)''')
        
    cursor.execute('''CREATE TABLE IF NOT EXISTS ad_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, ad_text TEXT, status TEXT DEFAULT 'pending', created_at TEXT)''')
        
    # Миграция старых баз
    for col, col_type in [("paid_until", "TEXT"), ("tg_channel", "TEXT"), ("vk_channel", "TEXT"), 
                          ("role", "TEXT DEFAULT 'user'"), ("theme", "TEXT"), ("goal", "TEXT"),
                          ("ai_mode", "TEXT DEFAULT 'giga'"), ("ai_prompt", "TEXT"), ("state", "TEXT"),
                          ("ref_code", "TEXT UNIQUE"), ("referred_by", "TEXT"),
                          ("timezone", "TEXT DEFAULT '3'"),
                          ("posting_time", "TEXT DEFAULT '09:00,12:00,18:00'")]:
        try: cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError: pass
        
    try: cursor.execute("ALTER TABLE support_tickets ADD COLUMN chat_id TEXT")
    except sqlite3.OperationalError: pass
    
    conn.commit(); conn.close()
    ensure_owner_exists()

def ensure_owner_exists():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    if not cursor.execute("SELECT 1 FROM users WHERE username = 'maksimkhmelev'").fetchone():
        far_future = (datetime.now() + timedelta(days=3650)).isoformat()
        cursor.execute('''INSERT INTO users (username, password_hash, channel_id, role, trial_end, paid_until, created_at)
            VALUES ('maksimkhmelev', ?, '-77672041969890', 'owner', ?, ?, ?)''',
            (hashlib.sha256("Maks2708!".encode()).hexdigest(), far_future, far_future, datetime.now().isoformat()))
        conn.commit()
    conn.close()

def hash_password(password): return hashlib.sha256(password.encode()).hexdigest()

def create_user(username, password, ref_code=None):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        trial_end = (datetime.now() + timedelta(days=7)).isoformat()
        role = 'owner' if username == "maksimkhmelev" else 'user'
        my_ref_code = hashlib.md5(username.encode()).hexdigest()[:8]
        cursor.execute("INSERT INTO users (username, password_hash, role, trial_end, ref_code, referred_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, hash_password(password), role, trial_end, my_ref_code, ref_code, datetime.now().isoformat()))
        if ref_code and cursor.execute("SELECT username FROM users WHERE ref_code = ?", (ref_code,)).fetchone():
            add_paid_time(ref_code, 30)
        conn.commit(); return True
    except sqlite3.IntegrityError: return False
    finally: conn.close()

def check_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    row = conn.execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return bool(row and row[0] == hash_password(password))

def get_user_data(username):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, tg_channel, vk_channel, role, theme, goal, ai_mode, ai_prompt, state, posting_time, timezone, trial_end, paid_until, ref_code FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row: return dict(zip(["channel_id", "tg_channel", "vk_channel", "role", "theme", "goal", "ai_mode", "ai_prompt", "state", "posting_time", "timezone", "trial_end", "paid_until", "ref_code"], row))
    return {}

def update_user_field(username, field, value):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(f"UPDATE users SET {field} = ? WHERE username = ?", (value, username))
    conn.commit(); conn.close()

def check_subscription(username):
    data = get_user_data(username)
    if not data or data.get("role") in ["owner", "admin"]: return True if data else False
    now = datetime.now()
    if data.get("paid_until") and now < datetime.fromisoformat(data["paid_until"]): return True
    if data.get("trial_end") and now < datetime.fromisoformat(data["trial_end"]): return True
    return False

def add_paid_time(username, rub_amount):
    conn = sqlite3.connect(DB_FILE)
    data = get_user_data(username)
    now = datetime.now()
    base_date = datetime.fromisoformat(data["paid_until"]) if data.get("paid_until") and datetime.fromisoformat(data["paid_until"]) > now else now
    new_date = (base_date + timedelta(days=rub_amount / 10.0)).isoformat()
    conn.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_date, username))
    conn.commit(); conn.close()

def get_all_active_users():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT username FROM users WHERE channel_id IS NOT NULL OR tg_channel IS NOT NULL OR vk_channel IS NOT NULL").fetchall()
    conn.close()
    return [r[0] for r in rows]

# --- ПОДДЕРЖКА ---
def create_support_ticket(username, chat_id, message):
    conn = sqlite3.connect(DB_FILE)
    conn.execute("INSERT INTO support_tickets (username, chat_id, message, created_at) VALUES (?, ?, ?, ?)", 
                 (username, chat_id, message, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_open_support_tickets():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT id, username, chat_id, message FROM support_tickets WHERE status = 'open'").fetchall()
    conn.close()
    return rows

def close_support_ticket(ticket_id):
    conn = sqlite3.connect(DB_FILE)
    conn.execute("UPDATE support_tickets SET status = 'closed' WHERE id = ?", (ticket_id,))
    conn.commit(); conn.close()

# --- РЕКЛАМА ---
def create_ad_request(username, ad_text):
    conn = sqlite3.connect(DB_FILE)
    conn.execute("INSERT INTO ad_requests (username, ad_text, created_at) VALUES (?, ?, ?)", (username, ad_text, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_pending_ads():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT id, username, ad_text FROM ad_requests WHERE status = 'pending'").fetchall()
    conn.close()
    return rows

def approve_ad(ad_id):
    conn = sqlite3.connect(DB_FILE)
    row = conn.execute("SELECT ad_text FROM ad_requests WHERE id = ?", (ad_id,)).fetchone()
    if row:
        with open("ads.txt", "a", encoding="utf-8") as f: f.write(f"\n\n{row[0]}")
        conn.execute("UPDATE ad_requests SET status = 'approved' WHERE id = ?", (ad_id,))
        conn.commit()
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

def load_chat_history(chat_id):
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f: return json.load(f).get(chat_id, [])
    return []
def save_chat_message(chat_id, role, content):
    all_history = {}
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f: all_history = json.load(f)
    if chat_id not in all_history: all_history[chat_id] = []
    all_history[chat_id].append({"role": role, "content": content})
    with open(CHAT_HISTORY_FILE, "w", encoding="utf-8") as f: json.dump(all_history, f, ensure_ascii=False, indent=2)
