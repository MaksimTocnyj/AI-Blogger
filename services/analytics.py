import httpx
from config import MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID

# ============================================================
# 1. БАЗОВЫЕ МЕТРИКИ (Официальный MAX Bot API)
# ============================================================

async def get_channel_basic_stats() -> dict:
    """
    Возвращает количество подписчиков и общее число постов в канале.
    Эндпоинт: GET /chats/{chatId}
    """
    async with httpx.AsyncClient() as client:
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
            "status": data.get("status"),
        }

# ============================================================
# 2. ПРОСМОТРЫ И РЕАКЦИИ (MaxStat MCP)
# ============================================================

MAXSTAT_ENDPOINT = "https://maxstat.ru/api/mcp"
MAXSTAT_TOKEN = os.environ.get("MAXSTAT_API_TOKEN")  # Получите в личном кабинете MaxStat

async def call_maxstat_tool(tool_name: str, arguments: dict) -> dict:
    """
    Универсальный вызов инструментов MaxStat MCP.
    Транспорт: Streamable HTTP[reference:5].
    """
    if not MAXSTAT_TOKEN:
        return {"error": "MAXSTAT_API_TOKEN не задан в переменных окружения"}

    payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments
        },
        "id": 1
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            MAXSTAT_ENDPOINT,
            headers={
                "X-API-Token": MAXSTAT_TOKEN,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30.0
        )
        resp.raise_for_status()
        return resp.json()

async def get_post_views(limit: int = 10) -> dict:
    """Возвращает просмотры последних постов и дневную историю[reference:6]."""
    return await call_maxstat_tool("get_post_views", {
        "channel_id": CHANNEL_ID,
        "limit": limit
    })

async def get_post_likes(limit: int = 10) -> dict:
    """Возвращает лайки/реакции последних постов с разбивкой по типам[reference:7]."""
    return await call_maxstat_tool("get_post_likes", {
        "channel_id": CHANNEL_ID,
        "limit": limit
    })

# ============================================================
# 3. ДОНАТЫ (VK Донат — ручной сбор через бота)
# ============================================================

async def get_donations_note() -> str:
    """
    Официального API для донатов MAX пока нет.
    Статистика доступна в мини-приложении @donut_bot.
    Возвращаем инструкцию для ручной проверки.
    """
    return (
        "📊 Статистика донатов доступна в мини-приложении VK Донат:\n"
        "1. Откройте бота @donut_bot в MAX.\n"
        "2. Выберите ваш канал из списка.\n"
        "3. Перейдите в раздел «Статистика» или «Выплаты».\n"
        "Там отображаются сумма донатов, количество транзакций и история выплат."
    )

# ============================================================
# 4. СВОДНАЯ АНАЛИТИКА (все метрики в одном ответе)
# ============================================================

async def get_full_analytics() -> dict:
    """
    Собирает все доступные метрики в один словарь.
    Используется в эндпоинте /analytics.
    """
    basic = await get_channel_basic_stats()

    # Просмотры и лайки берём из MaxStat (если токен задан)
    views_data = {}
    likes_data = {}
    if MAXSTAT_TOKEN:
        try:
            views_data = await get_post_views(limit=5)
            likes_data = await get_post_likes(limit=5)
        except Exception as e:
            views_data = {"error": str(e)}
            likes_data = {"error": str(e)}
    else:
        views_data = {"note": "MaxStat не подключён (нет MAXSTAT_API_TOKEN)"}
        likes_data = {"note": "MaxStat не подключён"}

    return {
        "subscribers": basic["subscribers"],
        "total_posts": basic["total_posts"],
        "channel_title": basic["title"],
        "views": views_data,
        "likes": likes_data,
        "donations_note": await get_donations_note(),
    }
