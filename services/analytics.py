import httpx
import json
from config import (
    MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID,
    MAXSTAT_API_TOKEN, MAXSTAT_ENDPOINT
)

async def get_channel_basic_stats() -> dict:
    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.get(
            f"{MAX_API_URL}/chats/{CHANNEL_ID}",
            headers={"Authorization": MAX_BOT_TOKEN},
            timeout=15.0
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "subscribers": data.get("participants_count", 0),
            "total_posts": data.get("messages_count", 0),
            "title": data.get("title"),
        }

async def call_maxstat_tool(tool_name: str, arguments: dict) -> dict:
    if not MAXSTAT_API_TOKEN:
        return {"error": "MAXSTAT_API_TOKEN не задан"}
    payload = {
        "jsonrpc": "2.0", 
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments}, 
        "id": 1
    }
    headers = {
        "X-API-Token": MAXSTAT_API_TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"
    }
    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.post(
            MAXSTAT_ENDPOINT,
            headers=headers,
            json=payload, timeout=30.0
        )
        resp.raise_for_status()
        data = resp.json()
        
        # РАСПАКОВЫВАЕМ ОТВЕТ MAXSTAT
        try:
            raw_text = data["result"]["content"][0]["text"]
            return json.loads(raw_text)
        except (KeyError, IndexError, json.JSONDecodeError):
            return data # Возвращаем как есть, если структура не совпала

async def get_post_views(limit: int = 10) -> dict:
    return await call_maxstat_tool("get_channel_views", {"channel_id": CHANNEL_ID, "limit": limit})

async def get_post_likes(limit: int = 10) -> dict:
    return await call_maxstat_tool("get_channel_likes", {"channel_id": CHANNEL_ID, "limit": limit})

async def get_full_analytics() -> dict:
    basic = {}
    try:
        basic = await get_channel_basic_stats()
    except Exception as e:
        basic = {"error": f"Ошибка базовой статистики: {str(e)}"}

    views_data, likes_data = {}, {}
    if MAXSTAT_API_TOKEN:
        try:
            views_data = await get_post_views(limit=5)
            likes_data = await get_post_likes(limit=5)
        except Exception as e:
            views_data = {"error": str(e)}
            likes_data = {"error": str(e)}
    else:
        views_data = {"note": "MAXSTAT_API_TOKEN не задан"}
        likes_data = {"note": "MAXSTAT_API_TOKEN не задан"}

    return {
        "subscribers": basic.get("subscribers", 0),
        "total_posts": basic.get("total_posts", 0),
        "channel_title": basic.get("title"),
        "views": views_data,
        "likes": likes_data,
        "donations_note": "Статистика донатов доступна в @donut_bot.",
    }
