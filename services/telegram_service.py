import httpx
import logging
from config import TG_BOT_TOKEN

logger = logging.getLogger(__name__)

async def send_telegram_message(chat_id: str, text: str) -> bool:
    """Отправляет текстовое сообщение в Telegram-канал."""
    if not TG_BOT_TOKEN:
        logger.error("❌ [TG] TG_BOT_TOKEN не задан в config.py!")
        return False
        
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, timeout=15.0)
            if resp.status_code == 200:
                logger.info(f"✅ [TG] Сообщение успешно отправлено в {chat_id}")
                return True
            else:
                logger.error(f"❌ [TG] Ошибка API Telegram: {resp.status_code} - {resp.text}")
                return False
    except Exception as e:
        logger.error(f"❌ [TG] Исключение при отправке: {e}")
        return False
