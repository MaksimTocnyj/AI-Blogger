import httpx
import logging
import re
from config import VK_TOKEN

logger = logging.getLogger(__name__)

async def send_vk_post(group_id: str, text: str) -> bool:
    """Публикует запись на стене сообщества ВКонтакте."""
    if not VK_TOKEN:
        logger.error("❌ [VK] VK_TOKEN не задан в переменных окружения!")
        return False
        
    # Умная очистка ID: вытаскиваем только цифры из ссылки, ID или club...
    match = re.search(r'\d+', str(group_id))
    if not match:
        logger.error(f"❌ [VK] Не удалось найти числовой ID в: {group_id}")
        return False
        
    clean_id = match.group(0)
    
    url = "https://api.vk.com/method/wall.post"
    payload = {
        "owner_id": f"-{clean_id}", # Для сообщества ВК всегда нужен минус
        "message": text,
        "access_token": VK_TOKEN,
        "v": "5.131"
    }
    
    try:
        async with httpx.AsyncClient(verify=False, timeout=15.0) as client:
            resp = await client.post(url, data=payload)
            data = resp.json()
            
            # Проверяем, есть ли ответ от ВК (успех) или ошибка
            if "response" in data:
                post_id = data["response"].get("post_id")
                logger.info(f"✅ [VK] Пост успешно опубликован в группе {clean_id} (ID поста: {post_id})")
                return True
            elif "error" in data:
                error_msg = data["error"].get("error_msg")
                error_code = data["error"].get("error_code")
                logger.error(f"❌ [VK] Ошибка API ВК ({error_code}): {error_msg}")
                return False
            else:
                logger.error(f"❌ [VK] Неизвестный ответ от ВК: {data}")
                return False
                
    except Exception as e:
        logger.error(f"❌ [VK] Исключение при отправке: {e}")
        return False
