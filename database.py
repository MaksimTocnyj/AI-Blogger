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
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            channel_id TEXT,
            tg_channel TEXT,
            vk_channel TEXT,
            role TEXT DEFAULT 'user',
            theme TEXT,
            goal TEXT, -- НОВАЯ КОЛОНКА ДЛЯ ЦЕЛИ
            posting_time TEXT DEFAULT '09:00,12:00,18:00',
            trial_end TEXT,
            paid_until TEXT,
            created_at TEXT
        )
    ''')
    # Миграция старых баз
    for col, col_type in [("paid_until", "TEXT"), ("tg_channel", "TEXT"), ("vk_channel", "TEXT"), 
                          ("role", "TEXT DEFAULT 'user'"), ("theme", "TEXT"), ("goal", "TEXT"),
                          ("posting_time", "TEXT DEFAULT '09:00,12:00,18:00'")]:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()
    ensure_owner_exists()

def ensure_owner_exists():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    username = "maksimkhmelev"
    password = "Maks2708!"
    max_channel = "-77672041969890"
    tg_channel = "@your_tg_channel" 
    
    cursor.execute("SELECT username FROM users WHERE username = ?", (username,))
    if not cursor.fetchone():
        far_future = (datetime.now() + timedelta(days=3650)).isoformat()
        cursor.execute('''
            INSERT INTO users (username, password_hash, channel_id, tg_channel, role, trial_end, paid_until, created_at)
            VALUES (?, ?, ?, ?, 'owner', ?, ?, ?)
        ''', (username, hashlib.sha256(password.encode()).hexdigest(), max_channel, tg_channel, far_future, far_future, datetime.now().isoformat()))
        conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str) -> bool:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        trial_end = (datetime.now() + timedelta(days=7)).isoformat()
        role = 'owner' if username == "maksimkhmelev" else 'user'
        cursor.execute("INSERT INTO users (username, password_hash, role, trial_end, created_at) VALUES (?, ?, ?, ?, ?)",
            (username, hash_password(password), role, trial_end, datetime.now().isoformat()))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def check_user(username: str, password: str) -> bool:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    return bool(row and row[0] == hash_password(password))

def get_user_data(username: str) -> dict:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    # Добавили goal в SELECT
    cursor.execute("SELECT channel_id, tg_channel, vk_channel, role, theme, goal, posting_time, trial_end, paid_until FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "channel_id": row[0], "tg_channel": row[1], "vk_channel": row[2],
            "role": row[3], "theme": row[4], "goal": row[5], "posting_time": row[6],
            "trial_end": row[7], "paid_until": row[8]
        }
    return {}

def update_user_field(username: str, field: str, value: str):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(f"UPDATE users SET {field} = ? WHERE username = ?", (value, username))
    conn.commit()
    conn.close()

def check_subscription(username: str) -> bool:
    data = get_user_data(username)
    if not data: return False
    if data.get("role") in ["owner", "admin"]: return True
    
    now = datetime.now()
    paid_until_str = data.get("paid_until")
    if paid_until_str and now < datetime.fromisoformat(paid_until_str): return True
            
    trial_end_str = data.get("trial_end")
    if trial_end_str and now < datetime.fromisoformat(trial_end_str): return True
    return False

def add_paid_time(username: str, rub_amount: float):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    data = get_user_data(username)
    now = datetime.now()
    base_date = now
    if data.get("paid_until"):
        current_paid = datetime.fromisoformat(data["paid_until"])
        if current_paid > now: base_date = current_paid 
            
    days_to_add = rub_amount / 10.0 
    new_paid_until = (base_date + timedelta(days=days_to_add)).isoformat()
    cursor.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_paid_until, username))
    conn.commit()
    conn.close()

def get_all_active_users():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT username FROM users WHERE channel_id IS NOT NULL OR tg_channel IS NOT NULL OR vk_channel IS NOT NULL")
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]

# Статистика
def load_stats() -> dict:
    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, "r", encoding="utf-8") as f: return json.load(f)
    return {"posts": [], "total_posts": 0, "last_post": None}

def save_stats(stats: dict):
    with open(STATS_FILE, "w", encoding="utf-8") as f: json.dump(stats, f, ensure_ascii=False, indent=2)

def log_post(text: str, msg_id: str = None):
    stats = load_stats()
    stats["posts"].append({"text": text[:100] + "...", "timestamp": datetime.now().isoformat(), "msg_id": msg_id})
    stats["total_posts"] += 1
    stats["last_post"] = datetime.now().isoformat()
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
