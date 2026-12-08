import os
import httpx
import uuid
from fastapi import FastAPI
from py_http_mcp_server import McpServer

app = FastAPI()
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
CHANNEL_ID = "-77672041969890"
MAX_API_URL = "https://botapi.max.ru"

# --- НАСТРОЙКИ GIGACHAT ---
GIGACHAT_AUTH_KEY = os.environ.get("GIGACHAT_AUTH_KEY")
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = "GigaChat" # Можно использовать GigaChat-2-Max для более мощной генерации

async def get_gigachat_token():
    """Получает временный токен доступа GigaChat (действует 30 минут)."""
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": str(uuid.uuid4()),
        "Authorization": f"Bearer {GIGACHAT_AUTH_KEY}"
    }
    async with httpx.AsyncClient(verify=False) as client: # verify=False нужен для работы с сертификатами GigaChat
        response = await client.post(GIGACHAT_OAUTH_URL, headers=headers, data="scope=GIGACHAT_API_PERS")
        response.raise_for_status()
        return response.json()["access_token"]

@mcp.tool(name="read_channel_messages", description="Читает последние сообщения из канала MAX.")
async def read_channel_messages(count: int = 10) -> str:
    # ... (код чтения канала остается без изменений)
    pass

@mcp.tool(name="post_to_max", description="Публикует текстовый пост в канал MAX.")
async def post_to_max(text: str) -> str:
    # ... (код публикации остается без изменений)
    pass

mcp.mount(app)

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-mcp"}

# --- АВТОПОСТ ЧЕРЕЗ GIGACHAT ---
@app.get("/autopost")
async def autopost():
    if not GIGACHAT_AUTH_KEY:
        return {"error": "Не задан GIGACHAT_AUTH_KEY"}

    try:
        # 1. Получаем токен доступа
        access_token = await get_gigachat_token()
        
        prompt = "Ты — Максим Хмелев, IT-энтузиаст. Напиши короткий, энергичный пост для канала в MAX на тему технологий и ИИ. Используй эмодзи, хэштеги. В конце попроси поддержать автора донатом. Пиши сразу текст поста, без лишних слов."

        # 2. Запрашиваем генерацию у GigaChat
        async with httpx.AsyncClient(verify=False) as client:
            llm_resp = await client.post(
                GIGACHAT_API_URL,
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
                json={
                    "model": GIGACHAT_MODEL,
                    "messages": [{"role": "user", "content": prompt}]
                },
                timeout=60.0
            )
            llm_resp.raise_for_status()
            post_text = llm_resp.json()["choices"][0]["message"]["content"]

            # 3. Публикуем в MAX
            await client.post(
                f"{MAX_API_URL}/messages",
                headers={"Authorization": MAX_BOT_TOKEN},
                params={"chat_id": CHANNEL_ID},
                json={"text": post_text},
                timeout=15.0
            )
        return {"status": "success", "generated_text": post_text}
    except Exception as e:
        return {"status": "error", "message": str(e)}
