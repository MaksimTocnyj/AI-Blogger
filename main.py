import os
import httpx
from fastapi import FastAPI
from py_http_mcp_server import McpServer, Param

# Инициализация FastAPI и MCP-сервера
app = FastAPI()
mcp = McpServer(
    server_name="ai-blogger-mcp",
    instructions="Инструмент для публикации постов в канал MAX от имени Максима Хмелева.",
)

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://botapi.max.ru"

@mcp.tool(
    name="post_to_max",
    description="Публикует текстовый пост в канал MAX.",
)
async def post_to_max(text: str = Param(description="Текст поста для публикации")) -> str:
    """Отправляет сообщение в MAX и возвращает статус."""
    if not MAX_BOT_TOKEN:
        return "Ошибка: Токен MAX_BOT_TOKEN не найден в переменных окружения."
        
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{MAX_API_URL}/messages",
                headers={"Authorization": f"Bearer {MAX_BOT_TOKEN}"},
                json={"text": text},
                timeout=15.0
            )
            response.raise_for_status()
            return "Успех: Пост опубликован в MAX."
        except httpx.HTTPStatusError as e:
            return f"Ошибка API MAX: {e.response.status_code} - {e.response.text}"
        except httpx.RequestError as e:
            return f"Ошибка сети при отправке в MAX: {e}"

# Подключаем MCP к FastAPI (будет доступен по адресу /mcp)
mcp.mount(app)

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-mcp"}
