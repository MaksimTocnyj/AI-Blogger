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
    
    # --- ТАБЛИЦА ПОЛЬЗОВАТЕЛЕЙ ---
    # Здесь хранятся все твои юзеры. Username - это уникальный ключ (PRIMARY KEY),
    # поэтому два Васи с одинаковым логином зарегистрироваться не смогут.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            channel_id TEXT,
            tg_channel TEXT,
            trial_end TEXT,
            paid_until TEXT,
            is_owner INTEGER DEFAULT 0,
            created_at TEXT
        )
    ''')
    
    # Безопасное добавление колонок, если база старая
    for col in ["paid_until", "tg_channel"]:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()
    
    ensure_owner_exists()

def ensure_owner_exists():
    """Принудительно создает владельца при запуске, если его нет."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    username = "maksimkhmelev"
    password = "Maks2708!"
    tg_channel = "@your_tg_channel_name"  # <--- ВПИШИ СВОЙ ТГ-КАНАЛ
    
    cursor.execute("SELECT username FROM users WHERE username = ?", (username,))
    if not cursor.fetchone():
        far_future = (datetime.now() + timedelta(days=3650)).isoformat()
        cursor.execute(
            "INSERT INTO users (username, password_hash, trial_end, paid_until, tg_channel, is_owner, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (username, hashlib.sha256(password.encode()).hexdigest(), far_future, far_future, tg_channel, datetime.now().isoformat())
        )
        conn.commit()
        print(f"👑 [DB] Владелец {username} успешно добавлен в базу!")
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_user(username: str, password: str) -> bool:
    """Регистрация нового пользователя. Возвращает False, если логин занят."""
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
        return False # Логин уже существует
    finally:
        conn.close()

def check_user(username: str, password: str) -> bool:
    """Проверка логина и пароля при входе."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    return bool(row and row[0] == hash_password(password))

def get_user_data(username: str) -> dict:
    """Получает данные конкретного пользователя (его каналы, подписку)."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, trial_end, paid_until, is_owner, tg_channel FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"channel_id": row[0], "trial_end": row[1], "paid_until": row[2], "is_owner": row[3], "tg_channel": row[4]}
    return {}

def bind_channel(username: str, channel_id: str):
    """Привязывает канал MAX к конкретному пользователю."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET channel_id = ? WHERE username = ?", (channel_id, username))
    conn.commit()
    conn.close()

def bind_tg_channel(username: str, tg_channel: str):
    """Привязывает канал Telegram к конкретному пользователю."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET tg_channel = ? WHERE username = ?", (tg_channel, username))
    conn.commit()
    conn.close()

def check_subscription(username: str) -> bool:
    """Проверяет, есть ли у юзера активная подписка (или триал, или он владелец)."""
    data = get_user_data(username)
    if not data: return False
    if data.get("is_owner") == 1: return True
    
    now = datetime.now()
    paid_until_str = data.get("paid_until")
    if paid_until_str and now < datetime.fromisoformat(paid_until_str):
        return True
            
    trial_end_str = data.get("trial_end")
    if trial_end_str and now < datetime.fromisoformat(trial_end_str):
        return True
    return False

def add_paid_time(username: str, rub_amount: float):
    """Начисляет дни подписки за донаты."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    data = get_user_data(username)
    now = datetime.now()
    base_date = now
    
    if data.get("paid_until"):
        current_paid = datetime.fromisoformat(data["paid_until"])
        if current_paid > now:
            base_date = current_paid 
            
    days_to_add = rub_amount / 10.0 
    new_paid_until = (base_date + timedelta(days=days_to_add)).isoformat()
    cursor.execute("UPDATE users SET paid_until = ? WHERE username = ?", (new_paid_until, username))
    conn.commit()
    conn.close()

# --- ФУНКЦИИ ДЛЯ ТЕБЯ (АДМИНА) ---

def get_all_users():
    """Возвращает список всех зарегистрированных пользователей."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT username, is_owner, channel_id, tg_channel FROM users")
    rows = cursor.fetchall()
    conn.close()
    return rows

# --- ФУНКЦИИ СТАТИСТИКИ И ИСТОРИИ (Остаются без изменений) ---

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
