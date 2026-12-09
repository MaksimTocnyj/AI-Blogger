import httpx
import logging
import uuid
from config import (
    GIGACHAT_AUTH_KEY, GIGACHAT_OAUTH_URL, 
    GIGACHAT_API_URL, GIGACHAT_MODEL
)

logger = logging.getLogger(__name__)

# Кэш для токена доступа (чтобы не запрашивать его каждый раз)
_access_token = None

async def get_access_token() -> str:
    """Получает access_token у Сбера (действует 30 минут)"""
    global _access_token
    if _access_token:
        return _access_token

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": str(uuid.uuid4()),
        "Authorization": f"Basic {GIGACHAT_AUTH_KEY}"
    }
    data = {"scope": "GIGACHAT_API_PERS"} # Или B2B/CORP в зависимости от ключа

    try:
        async with httpx.AsyncClient(verify=False) as client:
            resp = await client.post(GIGACHAT_OAUTH_URL, headers=headers, data=data)
            if resp.status_code == 200:
                _access_token = resp.json()["access_token"]
                return _access_token
            else:
                logger.error(f"❌ GigaChat OAuth Error: {resp.status_code} - {resp.text}")
                return ""
    except Exception as e:
        logger.error(f"❌ GigaChat OAuth Exception: {e}")
        return ""

async def generate_text(prompt: str, system_prompt: str = "") -> str:
    """Отправляет запрос в GigaChat и возвращает ответ"""
    token = await get_access_token()
    if not token:
        return "❌ Ошибка: не удалось авторизоваться в GigaChat. Проверь GIGACHAT_AUTH_KEY."

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": GIGACHAT_MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 1000
    }

    try:
        async with httpx.AsyncClient(verify=False, timeout=60.0) as client:
            resp = await client.post(GIGACHAT_API_URL, headers=headers, json=payload)
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
            else:
                logger.error(f"❌ GigaChat API Error: {resp.status_code} - {resp.text}")
                return f"❌ Ошибка ИИ: {resp.status_code}"
    except Exception as e:
        logger.error(f"❌ GigaChat Request Exception: {e}")
        return f"❌ Ошибка запроса к ИИ: {e}"
