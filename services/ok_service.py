import logging
from config import OK_ACCESS_TOKEN, OK_APP_KEY

logger = logging.getLogger(__name__)

async def send_ok_post(channel_id: str, text: str) -> bool:
    if not OK_ACCESS_TOKEN:
        logger.warning(f"⚠️ [OK] Заглушка: токен не задан.")
        return False
        
    # TODO: Реализовать через OK API (mediatopic.post)
    logger.info(f"ℹ️ [OK] Заглушка: отправка в {channel_id}...")
    return False
