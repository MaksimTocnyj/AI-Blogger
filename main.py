import httpx
from fastapi import FastAPI, Request
from py_http_mcp_server import McpServer
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import load_stats
from services.analytics import get_full_analytics
from config import MAX_BOT_TOKEN, MAX_API_URL, MAX_WEBHOOK_SECRET

app = FastAPI()
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")
mcp.mount(app)

@app.on_event("startup")
async def register_max_webhook():
    if not MAX_BOT_TOKEN:
        print("❌ Ошибка: MAX_BOT_TOKEN не задан в переменных окружения!")
        return
        
    webhook_url = "https://ai-blogger-bmik.onrender.com/webhook/max"
    payload = {
        "url": webhook_url,
        "update_types": ["message_created", "bot_started"],
        "secret": MAX_WEBHOOK_SECRET
    }
    headers = {
        "Authorization": MAX_BOT_TOKEN,
        "Content-Type": "application/json"
    }
    
    # ДОБАВЛЕНО verify=False
    async with httpx.AsyncClient(verify=False) as client:
        try:
            await client.delete(f"{MAX_API_URL}/subscriptions", headers=headers)
            resp = await client.post(f"{MAX_API_URL}/subscriptions", headers=headers, json=payload)
            if resp.status_code in [200, 201]:
                print("✅ Вебхук успешно зарегистрирован! Бот готов принимать сообщения.")
            else:
                print(f"⚠️ Ответ сервера MAX при регистрации: {resp.status_code} - {resp.text}")
        except Exception as e:
            print(f"❌ Ошибка сети при регистрации вебхука: {e}")

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-mcp"}

@app.get("/stats")
async def stats():
    return load_stats()

@app.get("/analytics")
async def analytics():
    return await get_full_analytics()

@app.get("/autopost")
async def autopost():
    try:
        text = await publish_post()
        return {"status": "success", "generated_text": text}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/webhook/max")
async def max_webhook(request: Request):
    secret = request.headers.get("X-Max-Bot-Api-Secret")
    if secret != MAX_WEBHOOK_SECRET:
        return {"status": "forbidden"}
        
    data = await request.json()
    if data.get("update_type") == "message_created":
        msg = data.get("message", {})
        chat_id = str(msg.get("chat_id"))
        text = msg.get("body", {}).get("text", "")
        message_id = str(msg.get("message_id"))
        if text and chat_id:
            await handle_user_message(chat_id, message_id, text)
    elif data.get("update_type") == "bot_started":
        chat_id = str(data.get("chat_id"))
        if chat_id:
            from services.max_service import send_message
            await send_message(chat_id, "Привет! Я ИИ-ассистент Максима. Задай мне любой вопрос, и я отвечу! 🤖")
    return {"status": "ok"}
