import httpx
import json
from config import (
    MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID,
    MAXSTAT_API_TOKEN, MAXSTAT_ENDPOINT
)

async def get_channel_basic_stats(channel_id: str = CHANNEL_ID) -> dict:
    """
    Получает базовую статистику (подписчики, посты) для конкретного канала.
    Если channel_id не передан, используется тот, что в config.py.
    """
    async with httpx.AsyncClient(verify=False) as client:
        try:
            resp = await client.get(
                f"{MAX_API_URL}/chats/{channel_id}",
                headers={"Authorization": MAX_BOT_TOKEN},
                timeout=15.0
            )
            resp.raise_for_status()
            data = resp.json()
            return {
                "subscribers": data.get("participants_count", 0),
                "total_posts": data.get("messages_count", 0),
                "title": data.get("title", "Без названия"),
            }
        except Exception as e:
            return {"error": f"Не удалось получить данные канала: {str(e)}"}

async def call_maxstat_tool(tool_name: str, arguments: dict) -> dict:
    """
    Универсальный вызов инструментов MaxStat MCP.
    """
    if not MAXSTAT_API_TOKEN:
        return {"error": "MAXSTAT_API_TOKEN не задан в переменных окружения"}
        
    payload = {
        "jsonrpc": "2.0", 
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments}, 
        "id": 1
    }
    headers = {
        "X-API-Token": MAXSTAT_API_TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream" # Обязательно для Streamable HTTP
    }
    
    async with httpx.AsyncClient(verify=False) as client:
        try:
            resp = await client.post(
                MAXSTAT_ENDPOINT,
                headers=headers,
                json=payload, 
                timeout=30.0
            )
            resp.raise_for_status()
            data = resp.json()
            
            # Распаковываем вложенный ответ MaxStat
            try:
                raw_text = data["result"]["content"][0]["text"]
                return json.loads(raw_text)
            except (KeyError, IndexError, json.JSONDecodeError):
                return data # Возвращаем как есть, если структура неожиданно изменилась
                
        except Exception as e:
            return {"error": f"Ошибка сети MaxStat: {str(e)}"}

async def get_post_views(channel_id: str = CHANNEL_ID, limit: int = 10) -> dict:
    return await call_maxstat_tool("get_channel_views", {"channel_id": channel_id, "limit": limit})

async def get_post_likes(channel_id: str = CHANNEL_ID, limit: int = 10) -> dict:
    return await call_maxstat_tool("get_channel_likes", {"channel_id": channel_id, "limit": limit})

async def get_full_analytics(channel_id: str = CHANNEL_ID) -> dict:
    """
    Собирает все доступные метрики для указанного канала.
    """
    basic = await get_channel_basic_stats(channel_id)
    
    if "error" in basic:
        return basic

    views_data, likes_data = {}, {}
    
    if MAXSTAT_API_TOKEN:
        views_data = await get_post_views(channel_id, limit=5)
        likes_data = await get_post_likes(channel_id, limit=5)
    else:
        views_data = {"note": "MaxStat не подключён (нет MAXSTAT_API_TOKEN)"}
        likes_data = {"note": "MaxStat не подключён"}

    return {
        "subscribers": basic.get("subscribers", 0),
        "total_posts": basic.get("total_posts", 0),
        "channel_title": basic.get("title"),
        "views": views_data,
        "likes": likes_data,
        "donations_note": "Статистика донатов доступна в @donut_bot.",
    }
