import httpx
import logging
from config import MAX_API_URL, MAX_BOT_TOKEN

logger = logging.getLogger(__name__)

def build_keyboard(buttons: list):
    if not buttons: return None
    formatted_buttons = []
    for row in buttons:
        formatted_row = []
        for btn in row:
            formatted_row.append({
                "type": "callback",
                "text": btn["text"],
                "payload": btn["callback_data"]
            })
        formatted_buttons.append(formatted_row)
    return {
        "attachments": [{
            "type": "inline_keyboard",
            "payload": {"buttons": formatted_buttons}
        }]
    }

async def send_message(chat_id: str, text: str, buttons: list = None):
    # 👇 ИСПРАВЛЕНИЕ: chat_id теперь передается в URL (query parameter)
    url = f"{MAX_API_URL}/messages?chat_id={chat_id}"
    headers = {"Authorization": MAX_BOT_TOKEN}
    
    # В теле передаем только текст и вложения (кнопки)
    payload = {"text": text}
    
    kb = build_keyboard(buttons)
    if kb: 
        payload.update(kb)

    try:
        async with httpx.AsyncClient(verify=False) as client:
            resp = await client.post(url, headers=headers, json=payload, timeout=15.0)
            
            if resp.status_code == 200:
                return resp.json()
            else:
                logger.error(f"❌ MAX API Ошибка {resp.status_code}: {resp.text}")
                return {}
    except Exception as e:
        logger.error(f"❌ MAX API Исключение: {e}")
        return {}

async def reply_to_message(chat_id: str, message_id: str, text: str, buttons: list = None):
    return await send_message(chat_id, text, buttons)
