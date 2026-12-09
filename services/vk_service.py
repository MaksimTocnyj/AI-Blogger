import httpx
import logging
import re
from config import VK_TOKEN

logger = logging.getLogger(__name__)

async def send_vk_post(group_id: str, text: str) -> bool:
    if not VK_TOKEN:
        logger.error("❌ VK_TOKEN не задан!")
        return False
        
    match = re.search(r'\d+', str(group_id))
    if not match:
        logger.error(f"❌ Не удалось найти ID группы в: {group_id}")
        return False
        
    clean_id = match.group(0)
    
    url = "https://api.vk.com/method/wall.post"
    params = {
        "owner_id": f"-{clean_id}",
        "message": text,
        "access_token": VK_TOKEN,
        "v": "5.131"
    }
    
    try:
        # 👇 ГЛАВНОЕ ИСПРАВЛЕНИЕ: Добавлен verify=False
        async with httpx.AsyncClient(verify=False) as client:
            resp = await client.post(url, data=params, timeout=15.0)
            data = resp.json()
            
            if "response" in data:
                logger.info(f"✅ [VK] Пост опубликован в группе {clean_id}")
                return True
            else:
                logger.error(f"❌ [VK] Ошибка API: {data}")
                return False
    except Exception as e:
        logger.error(f"❌ [VK] Исключение: {e}")
        return False
