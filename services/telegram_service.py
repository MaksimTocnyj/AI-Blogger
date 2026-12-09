import httpx
import logging
from config import TG_BOT_TOKEN

logger = logging.getLogger(__name__)

async def send_telegram_message(chat_id: str, text: str) -> bool:
    if not TG_BOT_TOKEN: return False
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, timeout=15.0)
            return resp.status_code == 200
    except Exception as e:
        logger.error(f"❌ [TG] Ошибка: {e}")
        return False
