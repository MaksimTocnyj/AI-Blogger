import json
import os
import sqlite3
import hashlib
from datetime import datetime
from config import STATS_FILE, CHAT_HISTORY_FILE

DB_FILE = "users.db"

def init_db():
    """Создает базу данных и таблицу пользователей при старте."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            channel_id TEXT,
            bot_token TEXT,
            created_at TEXT
        )
    ''')
    conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    """Хеширует пароль, чтобы он не хранился в открытом виде."""
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str) -> bool:
    """Регистрирует нового пользователя. Возвращает True, если успешно."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, hash_password(password), datetime.now().isoformat())
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False  # Логин уже занят
    finally:
        conn.close()

def check_user(username: str, password: str) -> bool:
    """Проверяет логин и пароль. Возвращает True, если верно."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row and row[0] == hash_password(password):
        return True
    return False

# --- Функции для работы со статистикой (из прошлого кода) ---
def load_stats() -> dict:
    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"posts": [], "total_posts": 0, "last_post": None}

def save_stats(stats: dict):
    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

def log_post(text: str, msg_id: str = None):
    stats = load_stats()
    stats["posts"].append({
        "text": text[:100] + "...",
        "timestamp": datetime.now().isoformat(),
        "msg_id": msg_id,
    })
    stats["total_posts"] += 1
    stats["last_post"] = datetime.now().isoformat()
    save_stats(stats)

def load_chat_history(chat_id: str) -> list:
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f:
            all_history = json.load(f)
            return all_history.get(chat_id, [])
    return []

def save_chat_message(chat_id: str, role: str, content: str):
    all_history = {}
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f:
            all_history = json.load(f)
    if chat_id not in all_history:
        all_history[chat_id] = []
    all_history[chat_id].append({"role": role, "content": content})
    with open(CHAT_HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(all_history, f, ensure_ascii=False, indent=2)
