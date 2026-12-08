import httpx
from config import MAX_BOT_TOKEN, MAX_API_URL

async def send_message(chat_id: int | str, text: str) -> dict:
    # ДОБАВЛЕНО verify=False
    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.post(
            f"{MAX_API_URL}/messages",
            headers={"Authorization": MAX_BOT_TOKEN},
            params={"chat_id": chat_id},
            json={"text": text},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()

async def reply_to_message(chat_id: int | str, message_id: str, text: str) -> dict:
    # ДОБАВЛЕНО verify=False
    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.post(
            f"{MAX_API_URL}/messages",
            headers={"Authorization": MAX_BOT_TOKEN},
            params={"chat_id": chat_id},
            json={"text": text, "link": {"type": "reply", "mid": message_id}},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()
