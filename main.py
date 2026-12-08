import httpx
import asyncio
from fastapi import FastAPI
from py_http_mcp_server import McpServer
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import load_stats
from services.analytics import get_full_analytics
from config import MAX_BOT_TOKEN, MAX_API_URL

app = FastAPI()
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")
mcp.mount(app)

# --- ФОНОВЫЙ ЦИКЛ LONG POLLING ---
async def poll_max_updates():
    marker = None
    print("🔄 Запущен Long Polling для MAX...")
    async with httpx.AsyncClient(verify=False, timeout=60.0) as client:
        while True:
            try:
                params = {"timeout": 30}
                if marker:
                    params["marker"] = marker
                    
                resp = await client.get(
                    f"{MAX_API_URL}/updates",
                    headers={"Authorization": MAX_BOT_TOKEN},
                    params=params
                )
                if resp.status_code == 200:
                    data = resp.json()
                    updates = data.get("updates", [])
                    marker = data.get("marker", marker)
                    
                    for update in updates:
                        if update.get("update_type") == "message_created":
                            msg = update.get("message", {})
                            chat_id = str(msg.get("chat_id"))
                            text = msg.get("body", {}).get("text", "")
                            message_id = str(msg.get("message_id"))
                            
                            if text and chat_id:
                                print(f"📩 Получено сообщение от {chat_id}: {text[:20]}...")
                                await handle_user_message(chat_id, message_id, text)
                else:
                    # Если MAX возвращает ошибку (например, 400), делаем паузу
                    await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ Ошибка Long Polling: {e}")
                await asyncio.sleep(5) 

@app.on_event("startup")
async def startup_event():
    # 1. УДАЛЯЕМ ВЕБХУК, ЧТОБЫ ПЕРЕЙТИ НА LONG POLLING
    print("🧹 Очищаем старые вебхуки...")
    async with httpx.AsyncClient(verify=False) as client:
        try:
            await client.delete(
                f"{MAX_API_URL}/subscriptions",
                headers={"Authorization": MAX_BOT_TOKEN}
            )
            print("✅ Вебхуки удалены. Теперь работает Long Polling.")
        except Exception as e:
            print(f"⚠️ Не удалось удалить вебхук: {e}")

    # 2. ЗАПУСКАЕМ ЦИКЛ ОПРОСА
    asyncio.create_task(poll_max_updates())

# --- ЭНДПОИНТЫ ---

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
