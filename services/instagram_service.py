import logging
from config import INSTAGRAM_TOKEN # Добавим в конфиг

logger = logging.getLogger(__name__)

async def send_instagram_post(channel_id: str, text: str) -> bool:
    if not INSTAGRAM_TOKEN:
        logger.warning(f"⚠️ [Instagram] Заглушка: токен не задан. Пост не отправлен.")
        return False
    
    # TODO: Реализовать отправку через Facebook Graph API
    # URL: https://graph.facebook.com/v18.0/{ig-user-id}/media
    logger.info(f"ℹ️ [Instagram] Заглушка: отправка в {channel_id}...")
    return False
