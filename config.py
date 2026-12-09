import os

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://platform-api2.max.ru"
CHANNEL_ID = os.environ.get("MAX_CHANNEL_ID", "-77672041969890")

GIGACHAT_AUTH_KEY = os.environ.get("GIGACHAT_AUTH_KEY")
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = "GigaChat-3-Ultra"

DONATTY_TOKEN = os.environ.get("DONATTY_TOKEN")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")
VK_TOKEN = os.environ.get("VK_TOKEN")

# --- Заглушки для других соцсетей ---
INSTAGRAM_TOKEN = os.environ.get("INSTAGRAM_TOKEN")
YOUTUBE_TOKEN = os.environ.get("YOUTUBE_TOKEN")
TWITTER_BEARER_TOKEN = os.environ.get("TWITTER_BEARER_TOKEN")
DZEN_TOKEN = os.environ.get("DZEN_TOKEN")
OK_ACCESS_TOKEN = os.environ.get("OK_ACCESS_TOKEN")
OK_APP_KEY = os.environ.get("OK_APP_KEY")
PINTEREST_TOKEN = os.environ.get("PINTEREST_TOKEN")
LINKEDIN_TOKEN = os.environ.get("LINKEDIN_TOKEN")

STATS_FILE = "stats.json"
CHAT_HISTORY_FILE = "chat_history.json"
