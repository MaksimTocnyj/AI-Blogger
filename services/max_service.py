import httpx, logging
from config import MAX_API_URL, MAX_BOT_TOKEN
logger = logging.getLogger(__name__)

def build_keyboard(buttons):
    if not buttons: return None
    kb = [[{"type": "callback", "text": b["text"], "payload": b["callback_data"]} for b in row] for row in buttons]
    return {"attachments": [{"type": "inline_keyboard", "payload": {"buttons": kb}}]}

async def send_message(chat_id, text, buttons=None):
    payload = {"text": text}
    if buttons: payload.update(build_keyboard(buttons))
    try:
        async with httpx.AsyncClient(verify=False) as client:
            await client.post(f"{MAX_API_URL}/messages?chat_id={chat_id}", headers={"Authorization": MAX_BOT_TOKEN}, json=payload)
    except Exception as e: logger.error(f"MAX Error: {e}")

async def reply_to_message(chat_id, message_id, text, buttons=None):
    return await send_message(chat_id, text, buttons)
