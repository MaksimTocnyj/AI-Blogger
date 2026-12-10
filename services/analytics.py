"""Analytics adapter. Never returns fabricated/demo metrics as real channel data."""

async def get_channel_basic_stats(channel_id: str) -> dict:
    """Return an explicit unavailable state until a verified analytics API is configured."""
    return {
        "available": False,
        "channel_id": str(channel_id),
        "subscribers": None,
        "total_posts": None,
        "views": None,
        "message": "Подтверждённый источник статистики канала не подключён.",
    }


async def get_full_analytics() -> dict:
    return {
        "available": False,
        "total_users": None,
        "total_posts": None,
        "active_channels": None,
        "message": "Полная аналитика недоступна: источник статистики не подключён.",
    }
