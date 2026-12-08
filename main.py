import os
import httpx
from fastapi import FastAPI
from py_http_mcp_server import McpServer

app = FastAPI()
mcp = McpServer(
    server_name="ai-blogger-mcp",
    instructions="Инструмент для работы с каналом MAX от имени Максима Хмелева.",
)

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
CHANNEL_ID = "-77672041969890"
MAX_API_URL = "https://botapi.max.ru"

@mcp.tool(
    name="read_channel_messages",
    description="Читает последние сообщения из канала MAX.",
)
async def read_channel_messages(count: int = 10) -> str:
    if not MAX_BOT_TOKEN:
        return "Ошибка: Токен не найден."
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{MAX_API_URL}/messages",
                headers={"Authorization": MAX_BOT_TOKEN}, # <--- ИСПРАВЛЕНО
                params={"chat_id": CHANNEL_ID, "count": count},
                timeout=15.0
            )
            response.raise_for_status()
            messages = response.json().get("messages", [])
            if not messages:
                return "В канале пока нет сообщений."
            history = "\n---\n".join([f"Текст: {msg.get('text', '')}" for msg in messages])
            return f"История канала:\n{history}"
        except httpx.HTTPStatusError as e:
            return f"Ошибка API MAX: {e.response.status_code} - {e.response.text}"
        except httpx.RequestError as e:
            return f"Ошибка сети: {e}"

@mcp.tool(
    name="post_to_max",
    description="Публикует текстовый пост в канал MAX.",
)
async def post_to_max(text: str) -> str:
    if not MAX_BOT_TOKEN:
        return "Ошибка: Токен не найден."
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{MAX_API_URL}/messages",
                headers={"Authorization": MAX_BOT_TOKEN}, # <--- ИСПРАВЛЕНО
                params={"chat_id": CHANNEL_ID},
                json={"text": text},
                timeout=15.0
            )
            response.raise_for_status()
            return "Успех: Пост опубликован в MAX."
        except httpx.HTTPStatusError as e:
            return f"Ошибка API MAX: {e.response.status_code} - {e.response.text}"
        except httpx.RequestError as e:
            return f"Ошибка сети при отправке в MAX: {e}"

mcp.mount(app)

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-mcp"}
