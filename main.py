import httpx
import asyncio
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from py_http_mcp_server import McpServer, Param

from config import MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID, DONATTY_TOKEN
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import init_db, load_stats, add_paid_time, get_all_active_users, get_user_data
from services.analytics import get_full_analytics
from services.max_service import send_message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PROCESSED_DONATIONS = set()

# --- 1. ВЕЧНЫЙ ЦИКЛ: СООБЩЕНИЯ MAX ---
async def poll_max_updates():
    marker = None
    logger.info("🔄 [POLL] Цикл опроса MAX запущен")
    while True:
        try:
            async with httpx.AsyncClient(verify=False, timeout=40.0) as client:
                params = {"timeout": 30}
                if marker: params["marker"] = marker
                
                resp = await client.get(f"{MAX_API_URL}/updates", headers={"Authorization": MAX_BOT_TOKEN}, params=params)
                
                if resp.status_code == 200:
                    data = resp.json()
                    updates = data.get("updates", [])
                    marker = data.get("marker", marker)
                    for update in updates:
                        if update.get("update_type") == "message_created":
                            msg = update.get("message", {})
                            chat_id = str(msg.get("recipient", {}).get("chat_id"))
                            text = msg.get("body", {}).get("text", "")
                            message_id = str(msg.get("body", {}).get("mid"))
                            if text and chat_id: 
                                await handle_user_message(chat_id, message_id, text)
        except httpx.ReadTimeout: 
            pass
        except Exception as e:
            logger.error(f"❌ [POLL] Ошибка: {e}")
            await asyncio.sleep(5)

# --- 2. ВЕЧНЫЙ ЦИКЛ: ДОНАТЫ ---
async def poll_donatty_donations():
    logger.info("💰 [DONATTY] Цикл опроса донатов запущен...")
    url = "https://api.donatty.com/v1/donations?limit=10&moderation=PASSED,NONE"
    headers = {"Authorization": f"Bearer {DONATTY_TOKEN}"}
    
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    for donation in resp.json().get("items", []):
                        if donation.get("id") in PROCESSED_DONATIONS: continue
                        
                        amount = float(donation.get("amount", {}).get("value", "0"))
                        message = donation.get("message", "").strip()
                        
                        if message:
                            logger.info(f"💰 [DONATTY] Донат {amount}₽. Логин: '{message}'")
                            try: 
                                add_paid_time(message, amount)
                                logger.info(f"✅ [DONATTY] Начислено {amount/10} дней пользователю {message}")
                            except Exception as e: 
                                logger.error(f"❌ [DONATTY]: {e}")
                                
                        PROCESSED_DONATIONS.add(donation.get("id"))
        except Exception as e: 
            logger.error(f"❌ [DONATTY] Ошибка: {e}")
        await asyncio.sleep(10)

# --- 3. ВЕЧНЫЙ ЦИКЛ: УМНЫЙ АВТОПОСТИНГ ---
async def scheduled_autopost():
    logger.info("⏰ [SCHEDULER] Умный планировщик запущен...")
    posted_times = {} # Память: {"maksimkhmelev_09:00": "2026-12-09"}
    
    while True:
        now = datetime.now()
        users = get_all_active_users()
        
        for username in users:
            data = get_user_data(username)
            posting_times_str = data.get("posting_time") or "09:00,12:00,18:00"
            posting_times = [t.strip() for t in posting_times_str.split(",")]
            
            for target_time_str in posting_times:
                try:
                    target_hour, target_minute = map(int, target_time_str.split(":"))
                    target_dt = now.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
                    
                    time_key = f"{username}_{target_time_str}"
                    today_key = now.strftime("%Y-%m-%d")
                    
                    # Если время уже наступило И мы сегодня еще не постили в этот слот
                    if now >= target_dt and posted_times.get(time_key) != today_key:
                        logger.info(f"⏰ [SCHEDULER] Время вышло для {username} (слот {target_time_str}). Постим!")
                        try:
                            await publish_post(username)
                            posted_times[time_key] = today_key
                        except Exception as e:
                            logger.error(f"❌ [SCHEDULER] Ошибка для {username}: {e}")
                except ValueError:
                    logger.error(f"⚠️ Неверный формат времени у {username}: {target_time_str}")
                    
        await asyncio.sleep(30)

# --- LIFESPAN (Запуск и остановка сервера) ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("🗄️ [STARTUP] БД готова.")
    
    async with httpx.AsyncClient(verify=False) as client:
        try: 
            await client.delete(f"{MAX_API_URL}/subscriptions", headers={"Authorization": MAX_BOT_TOKEN}, params={"url": "https://ai-blogger-bmik.onrender.com/webhook/max"})
        except: pass
    
    # Запускаем три вечных цикла
    task1 = asyncio.create_task(poll_max_updates())
    task2 = asyncio.create_task(poll_donatty_donations())
    task3 = asyncio.create_task(scheduled_autopost())
    
    logger.info("🚀 [STARTUP] Сервер готов к работе (3 цикла активны).")
    yield
    
    logger.info("🛑 [SHUTDOWN] Останавливаем сервер...")
    task1.cancel(); task2.cancel(); task3.cancel()

app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для MAX.")

@mcp.tool(name="post_to_max", description="Публикует текст в канал MAX.")
async def post_to_max(text: str = Param(description="Текст поста")) -> str:
    try:
        await send_message(CHANNEL_ID, text)
        return "Успех."
    except Exception as e:
        return f"Ошибка: {e}"

mcp.mount(app)

@app.get("/")
async def health_check(): return {"status": "ok"}

@app.get("/stats")
async def stats(): return load_stats()

@app.post("/webhook/max")
async def max_webhook_stub(request: Request): return {"status": "ok"}

# Для локального запуска (если будешь тестировать на компьютере)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
