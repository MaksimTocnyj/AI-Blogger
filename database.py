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
    # Создаем таблицу со всеми нужными колонками (включая paid_until)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            channel_id TEXT,
            bot_token TEXT,
            trial_end TEXT,
            paid_until TEXT,
            is_owner INTEGER DEFAULT 0,
            created_at TEXT
        )
    ''')
    # Добавляем колонку paid_until, если база уже была создана ранее (чтобы не удалять старых юзеров)
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN paid_until TEXT")
    except sqlite3.OperationalError:
        pass # Колонка уже существует
    conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str) -> bool:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        # Даем 7 дней триала при регистрации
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
    # Добавили paid_until в запрос
    cursor.execute("SELECT channel_id, trial_end, paid_until, is_owner FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"channel_id": row[0], "trial_end": row[1], "paid_until": row[2], "is_owner": row[3]}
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
    
    # Владелец всегда бесплатно
    if data.get("is_owner") == 1: 
        return True
        
    now = datetime.now()
    
    # Проверка оплаченных дней
    paid_until_str = data.get("paid_until")
    if paid_until_str:
        if now < datetime.fromisoformat(paid_until_str):
            return True
            
    # Проверка триала
    trial_end_str = data.get("trial_end")
    if trial_end_str:
        if now < datetime.fromisoformat(trial_end_str):
            return True
            
    return False

def add_paid_time(username: str, rub_amount: float):
    """Начисляет время подписки (10 руб = 1 день)"""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    data = get_user_data(username)
    now = datetime.now()
    base_date = now
    
    if data.get("paid_until"):
        current_paid = datetime.fromisoformat(data["paid_until"])
        if current_paid > now:
            base_date = current_paid 
            
    # 10 рублей = 1 день
    days_to_add = rub_amount / 10.0 
    new_paid_until = (base_date + timedelta(days=days_to_add)).isoformat()
    
    cursor.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_paid_until, username))
    conn.commit()
    conn.close()

# --- ФУНКЦИИ СТАТИСТИКИ И ИСТОРИИ ДИАЛОГОВ ---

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
    stats["posts"].append({"text": text[:100] + "...", "timestamp": datetime.now().isoformat(), "msg_id": msg_id})
    stats["total_posts"] += 1
    stats["last_post"] = datetime.now().isoformat()
    save_stats(stats)

def load_chat_history(chat_id: str) -> list:
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f: 
            return json.load(f).get(chat_id, [])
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
