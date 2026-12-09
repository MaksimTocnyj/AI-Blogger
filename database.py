import json
import os
import sqlite3
import hashlib
from datetime import datetime, timedelta
from config import STATS_FILE, CHAT_HISTORY_FILE

DB_FILE = "users.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY, password_hash TEXT, channel_id TEXT, tg_channel TEXT, vk_channel TEXT,
            role TEXT DEFAULT 'user', theme TEXT, goal TEXT, ai_mode TEXT DEFAULT 'giga', ai_prompt TEXT,
            state TEXT, posting_time TEXT DEFAULT '09:00,12:00,18:00', trial_end TEXT, paid_until TEXT,
            ref_code TEXT UNIQUE, referred_by TEXT, created_at TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ad_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, ad_text TEXT, 
            status TEXT DEFAULT 'pending', created_at TEXT
        )
    ''')
    for col, col_type in [("paid_until", "TEXT"), ("tg_channel", "TEXT"), ("vk_channel", "TEXT"), 
                          ("role", "TEXT DEFAULT 'user'"), ("theme", "TEXT"), ("goal", "TEXT"),
                          ("ai_mode", "TEXT DEFAULT 'giga'"), ("ai_prompt", "TEXT"), ("state", "TEXT"),
                          ("ref_code", "TEXT UNIQUE"), ("referred_by", "TEXT"),
                          ("posting_time", "TEXT DEFAULT '09:00,12:00,18:00'")]:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError: pass
    conn.commit()
    conn.close()
    ensure_owner_exists()

def ensure_owner_exists():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    username = "maksimkhmelev"
    if not cursor.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        far_future = (datetime.now() + timedelta(days=3650)).isoformat()
        cursor.execute('''
            INSERT INTO users (username, password_hash, channel_id, role, trial_end, paid_until, created_at)
            VALUES (?, ?, ?, 'owner', ?, ?, ?)
        ''', (username, hashlib.sha256("Maks2708!".encode()).hexdigest(), "-77672041969890", far_future, far_future, datetime.now().isoformat()))
        conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str, ref_code: str = None) -> bool:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        trial_end = (datetime.now() + timedelta(days=7)).isoformat()
        role = 'owner' if username == "maksimkhmelev" else 'user'
        my_ref_code = hashlib.md5(username.encode()).hexdigest()[:8]
        cursor.execute("INSERT INTO users (username, password_hash, role, trial_end, ref_code, referred_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, hash_password(password), role, trial_end, my_ref_code, ref_code, datetime.now().isoformat()))
        if ref_code:
            inviter = cursor.execute("SELECT username FROM users WHERE ref_code = ?", (ref_code,)).fetchone()
            if inviter: add_paid_time(inviter[0], 30)
        conn.commit(); return True
    except sqlite3.IntegrityError: return False
    finally: conn.close()

def check_user(username: str, password: str) -> bool:
    conn = sqlite3.connect(DB_FILE)
    row = conn.execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return bool(row and row[0] == hash_password(password))

def get_user_data(username: str) -> dict:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, tg_channel, vk_channel, role, theme, goal, ai_mode, ai_prompt, state, posting_time, trial_end, paid_until, ref_code FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row: return {"channel_id": row[0], "tg_channel": row[1], "vk_channel": row[2], "role": row[3], "theme": row[4], "goal": row[5], "ai_mode": row[6], "ai_prompt": row[7], "state": row[8], "posting_time": row[9], "trial_end": row[10], "paid_until": row[11], "ref_code": row[12]}
    return {}

def update_user_field(username: str, field: str, value: str):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(f"UPDATE users SET {field} = ? WHERE username = ?", (value, username))
    conn.commit(); conn.close()

def check_subscription(username: str) -> bool:
    data = get_user_data(username)
    if not data or data.get("role") in ["owner", "admin"]: return True if data else False
    now = datetime.now()
    if data.get("paid_until") and now < datetime.fromisoformat(data["paid_until"]): return True
    if data.get("trial_end") and now < datetime.fromisoformat(data["trial_end"]): return True
    return False

def add_paid_time(username: str, rub_amount: float):
    conn = sqlite3.connect(DB_FILE)
    data = get_user_data(username)
    now = datetime.now()
    base_date = datetime.fromisoformat(data["paid_until"]) if data.get("paid_until") and datetime.fromisoformat(data["paid_until"]) > now else now
    new_date = (base_date + timedelta(days=rub_amount / 10.0)).isoformat()
    conn.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_date, username))
    conn.commit(); conn.close()

def get_all_active_users():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT username FROM users WHERE channel_id IS NOT NULL OR tg_channel IS NOT NULL").fetchall()
    conn.close()
    return [r[0] for r in rows]

# --- БИРЖА РЕКЛАМЫ ---
def create_ad_request(username: str, ad_text: str):
    conn = sqlite3.connect(DB_FILE)
    conn.execute("INSERT INTO ad_requests (username, ad_text, created_at) VALUES (?, ?, ?)", (username, ad_text, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_pending_ads():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT id, username, ad_text FROM ad_requests WHERE status = 'pending'").fetchall()
    conn.close()
    return rows

def approve_ad(ad_id: int):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT ad_text FROM ad_requests WHERE id = ?", (ad_id,))
    row = cursor.fetchone()
    if row:
        with open("ads.txt", "a", encoding="utf-8") as f:
            f.write(f"\n\n{row[0]}")
        cursor.execute("UPDATE ad_requests SET status = 'approved' WHERE id = ?", (ad_id,))
        conn.commit()
    conn.close()

# --- СТАТИСТИКА И ИСТОРИЯ ---
def load_stats() -> dict:
    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, "r", encoding="utf-8") as f: return json.load(f)
    return {"posts": [], "total_posts": 0}
def save_stats(stats: dict):
    with open(STATS_FILE, "w", encoding="utf-8") as f: json.dump(stats, f, ensure_ascii=False, indent=2)
def log_post(text: str, msg_id: str = None):
    stats = load_stats()
    stats["posts"].append({"text": text[:100], "timestamp": datetime.now().isoformat()})
    stats["total_posts"] = stats.get("total_posts", 0) + 1
    save_stats(stats)
def load_chat_history(chat_id: str) -> list:
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f: return json.load(f).get(chat_id, [])
    return []
def save_chat_message(chat_id: str, role: str, content: str):
    all_history = {}
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f: all_history = json.load(f)
    if chat_id not in all_history: all_history[chat_id] = []
    all_history[chat_id].append({"role": role, "content": content})
    with open(CHAT_HISTORY_FILE, "w", encoding="utf-8") as f: json.dump(all_history, f, ensure_ascii=False, indent=2)
