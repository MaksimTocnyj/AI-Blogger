import httpx
import logging
from config import VK_TOKEN

logger = logging.getLogger(__name__)

async def send_vk_post(group_id: str, text: str) -> bool:
    if not VK_TOKEN:
        logger.error("❌ VK_TOKEN не задан в config.py или на Render!")
        return False
        
    # Очищаем ID от минуса, если пользователь его ввел
    group_id_clean = str(group_id).replace("-", "").strip()
    
    url = "https://api.vk.com/method/wall.post"
    params = {
        "owner_id": f"-{group_id_clean}", # Для стены сообщества нужен минус
        "message": text,
        "access_token": VK_TOKEN,
        "v": "5.131"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, data=params, timeout=15.0)
            data = resp.json()
            
            if "response" in data:
                logger.info(f"✅ [VK] Пост опубликован в группе {group_id_clean}")
                return True
            else:
                logger.error(f"❌ [VK] Ошибка API: {data}")
                return False
    except Exception as e:
        logger.error(f"❌ [VK] Исключение: {e}")
        return False
