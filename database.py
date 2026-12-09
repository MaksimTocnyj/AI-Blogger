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
        state TEXT, posting_time TEXT DEFAULT '09:00,12:00,18:00', trial_end TEXT, paid_until TEXT,
        ref_code TEXT UNIQUE, referred_by TEXT, created_at TEXT)''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, message TEXT, status TEXT DEFAULT 'open', created_at TEXT)''')
        
    cursor.execute('''CREATE TABLE IF NOT EXISTS ad_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, ad_text TEXT, status TEXT DEFAULT 'pending', created_at TEXT)''')
        
    for col, col_type in [("paid_until", "TEXT"), ("tg_channel", "TEXT"), ("vk_channel", "TEXT"), 
                          ("role", "TEXT DEFAULT 'user'"), ("theme", "TEXT"), ("goal", "TEXT"),
                          ("ai_mode", "TEXT DEFAULT 'giga'"), ("ai_prompt", "TEXT"), ("state", "TEXT"),
                          ("ref_code", "TEXT UNIQUE"), ("referred_by", "TEXT"),
                          ("posting_time", "TEXT DEFAULT '09:00,12:00,18:00'")]:
        try: cursor.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError: pass
    conn.commit(); conn.close()
    ensure_owner_exists()

# ... (остальные функции: ensure_owner_exists, hash_password, create_user, check_user, get_user_data, update_user_field, check_subscription, add_paid_time, get_all_active_users, load_stats, log_post, load_chat_history, save_chat_message оставь как было) ...

# --- ПОДДЕРЖКА ---
def create_support_ticket(username, message):
    conn = sqlite3.connect(DB_FILE)
    conn.execute("INSERT INTO support_tickets (username, message, created_at) VALUES (?, ?, ?)", (username, message, datetime.now().isoformat()))
    conn.commit(); conn.close()

def get_open_support_tickets():
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT id, username, message FROM support_tickets WHERE status = 'open'").fetchall()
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
