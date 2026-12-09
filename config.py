import os

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://platform-api2.max.ru"
CHANNEL_ID = os.environ.get("MAX_CHANNEL_ID", "-77672041969890")

GIGACHAT_AUTH_KEY = os.environ.get("GIGACHAT_AUTH_KEY")
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = "GigaChat-3-Ultra"

MAXSTAT_API_TOKEN = os.environ.get("MAXSTAT_API_TOKEN", "")
MAXSTAT_ENDPOINT = "https://maxstat.ru/api/mcp"

DONATTY_TOKEN = os.environ.get("DONATTY_TOKEN")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")

# 👇 НОВОЕ: Токен для VK
VK_TOKEN = os.environ.get("VK_TOKEN") 

STATS_FILE = "stats.json"
CHAT_HISTORY_FILE = "chat_history.json"
