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
    # Добавили channel_id, bot_token, trial_end
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            channel_id TEXT,
            bot_token TEXT,
            trial_end TEXT,
            is_owner INTEGER DEFAULT 0,
            created_at TEXT
        )
    ''')
    conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str) -> bool:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        # Даем 7 дней триала
        trial_end = (datetime.now() + timedelta(days=7)).isoformat()
        is_owner = 1 if username == "maksimkhmelev" else 0
        
        cursor.execute(
            "INSERT INTO users (username, password_hash, trial_end, is_owner, created_at) VALUES (?, ?, ?, ?, ?)",
            (username, hash_password(password), trial_end, is_owner, datetime.now().isoformat())
        )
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
    cursor.execute("SELECT channel_id, trial_end, is_owner FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"channel_id": row[0], "trial_end": row[1], "is_owner": row[2]}
    return {}

def bind_channel(username: str, channel_id: str):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET channel_id = ? WHERE username = ?", (channel_id, username))
    conn.commit()
    conn.close()

def check_subscription(username: str) -> bool:
    data = get_user_data(username)
    if not data: return False
    if data.get("is_owner") == 1: return True # Владелец всегда бесплатно
    
    trial_end_str = data.get("trial_end")
    if not trial_end_str: return False
    
    trial_end = datetime.fromisoformat(trial_end_str)
    return datetime.now() < trial_end # Если сейчас меньше даты окончания триала

# ... (функции статистики и истории диалогов остаются без изменений) ...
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
