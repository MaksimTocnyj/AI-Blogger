import os
import shutil

# Railway Volume: mount at /data. Local development falls back to project directory.
DATA_DIR = os.getenv("DATA_DIR", "/data" if os.path.isdir("/data") else os.path.dirname(os.path.abspath(__file__)))
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.getenv("DATABASE_PATH", os.path.join(DATA_DIR, "users.db"))
LEGACY_DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db")
if DB_FILE != LEGACY_DB_FILE and not os.path.exists(DB_FILE) and os.path.exists(LEGACY_DB_FILE):
    shutil.copy2(LEGACY_DB_FILE, DB_FILE)

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = os.environ.get("MAX_API_URL", "https://platform-api2.max.ru").rstrip("/")
MAX_WEBHOOK_URL = os.environ.get("MAX_WEBHOOK_URL", "").strip()
MAX_WEBHOOK_SECRET = os.environ.get("MAX_WEBHOOK_SECRET", "").strip()
CHANNEL_ID = os.environ.get("MAX_CHANNEL_ID", "").strip()
PAYMENT_URL = os.environ.get("PAYMENT_URL", "").strip()  # Legacy external checkout link
YOOKASSA_SHOP_ID = os.environ.get("YOOKASSA_SHOP_ID", "").strip()
YOOKASSA_SECRET_KEY = os.environ.get("YOOKASSA_SECRET_KEY", "").strip()
YOOKASSA_RETURN_URL = os.environ.get("YOOKASSA_RETURN_URL", "https://max.ru").strip()

# 👇 ТВОЙ ЛИЧНЫЙ CHAT_ID ДЛЯ УВЕДОМЛЕНИЙ (из логов)
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "")
OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "")
OWNER_MAX_USER_ID = os.environ.get("OWNER_MAX_USER_ID", "") 

GIGACHAT_AUTH_KEY = os.environ.get("GIGACHAT_AUTH_KEY")
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = os.environ.get("GIGACHAT_MODEL", "GigaChat-3-Ultra")

# OpenAI-compatible provider (OpenAI, compatible gateways, or self-hosted endpoint).
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
AI_TIMEOUT_SECONDS = float(os.environ.get("AI_TIMEOUT_SECONDS", "60"))
AI_MAX_OUTPUT_TOKENS = int(os.environ.get("AI_MAX_OUTPUT_TOKENS", "1800"))
AI_PROVIDER = os.environ.get("AI_PROVIDER", "auto").strip().lower()  # auto | openai_compatible | gigachat

# Optional S3-compatible object storage (Cloudflare R2, Backblaze B2, etc.) for DB backups.
ADMIN_API_TOKEN = os.environ.get("ADMIN_API_TOKEN", "").strip()
R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "").strip()
R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
R2_BUCKET = os.environ.get("R2_BUCKET", "").strip()
R2_ENDPOINT = os.environ.get("R2_ENDPOINT", "").strip()

DONATTY_TOKEN = os.environ.get("DONATTY_TOKEN")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")
VK_TOKEN = os.environ.get("VK_TOKEN")

# Legacy multi-platform connectors are placeholders, not active integrations.
YOUTUBE_TOKEN = os.environ.get("YOUTUBE_TOKEN", "")
INSTAGRAM_TOKEN = os.environ.get("INSTAGRAM_TOKEN", "")
DZEN_TOKEN = os.environ.get("DZEN_TOKEN", "")
PINTEREST_TOKEN = os.environ.get("PINTEREST_TOKEN", "")
LINKEDIN_TOKEN = os.environ.get("LINKEDIN_TOKEN", "")
TWITTER_BEARER_TOKEN = os.environ.get("TWITTER_BEARER_TOKEN", "")
OK_ACCESS_TOKEN = os.environ.get("OK_ACCESS_TOKEN", "")
OK_APP_KEY = os.environ.get("OK_APP_KEY", "")

STATS_FILE = os.path.join(DATA_DIR, "stats.json")
CHAT_HISTORY_FILE = os.path.join(DATA_DIR, "chat_history.json")
