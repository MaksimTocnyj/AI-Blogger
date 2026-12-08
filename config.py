import os

# --- MAX ---
MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://platform-api2.max.ru"
CHANNEL_ID = os.environ.get("MAX_CHANNEL_ID", "-77672041969890")
MAX_WEBHOOK_SECRET = os.environ.get("MAX_WEBHOOK_SECRET", "your_secret_here")

# --- GigaChat ---
GIGACHAT_AUTH_KEY = os.environ.get("GIGACHAT_AUTH_KEY")
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = "GigaChat-3-Ultra"

# --- MaxStat ---
MAXSTAT_API_TOKEN = os.environ.get("MAXSTAT_API_TOKEN")
MAXSTAT_ENDPOINT = "https://maxstat.ru/api/mcp"

# --- Donatty ---
DONATTY_TOKEN = os.environ.get("DONATTY_TOKEN", "ТУТ_ТВОЙ_ТОКЕН_ОТ_DONATTY")

# --- Telegram ---
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")

# --- Файлы ---
STATS_FILE = "stats.json"
CHAT_HISTORY_FILE = "chat_history.json"
