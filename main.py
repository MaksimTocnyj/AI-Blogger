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
from database import init_db, load_stats, add_paid_time
from services.analytics import get_full_analytics
from services.max_service import send_message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PROCESSED_DONATIONS = set()

# --- ФОНОВЫЙ ЦИКЛ LONG POLLING (MAX) ---
async def poll_max_updates():
    marker = None
    logger.info("🔄 [POLL] Цикл опроса MAX запущен")
    
    while True:
        try:
            async with httpx.AsyncClient(verify=False, timeout=40.0) as client:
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
                    
                    if updates:
                        logger.info(f"📩 [POLL] Получено {len(updates)} новых событий")
                    
                    for update in updates:
                        if update.get("update_type") == "message_created":
                            msg = update.get("message", {})
                            recipient = msg.get("recipient", {})
                            body = msg.get("body", {})
                            
                            chat_id = str(recipient.get("chat_id"))
                            text = body.get("text", "")
                            message_id = str(body.get("mid"))
                            
                            if text and chat_id and chat_id != "None":
                                await handle_user_message(chat_id, message_id, text)
                                
                        elif update.get("update_type") == "bot_started":
                            chat_id = str(update.get("chat_id"))
                            if chat_id and chat_id != "None":
                                await send_message(chat_id, "Привет! Я ИИ-ассистент. Задай мне любой вопрос! 🤖")
                else:
                    logger.error(f"⚠️ [POLL] Ошибка сервера MAX: {resp.status_code}")
                    await asyncio.sleep(2)
                    
        except httpx.ReadTimeout:
            pass
        except Exception as e:
            logger.error(f"❌ [POLL] Исключение: {type(e).__name__}: {e}")
            await asyncio.sleep(5)

# --- ФОНОВЫЙ ЦИКЛ ОПРОСА DONATTY ---
async def poll_donatty_donations():
    logger.info("💰 [DONATTY] Цикл опроса донатов запущен...")
    url = "https://api.donatty.com/v1/donations?limit=10&moderation=PASSED,NONE"
    headers = {"Authorization": f"Bearer {DONATTY_TOKEN}"}
    
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                
                if resp.status_code == 200:
                    data = resp.json()
                    for donation in data.get("items", []):
                        donation_id = donation.get("id")
                        if donation_id in PROCESSED_DONATIONS:
                            continue
                            
                        amount = float(donation.get("amount", {}).get("value", "0"))
                        message = donation.get("message", "").strip()
                        
                        if message:
                            logger.info(f"💰 [DONATTY] Донат {amount}₽. Логин: '{message}'")
                            try:
                                add_paid_time(message, amount)
                                logger.info(f"✅ [DONATTY] Начислено {amount/10} дней пользователю {message}")
                            except Exception as e:
                                logger.error(f"❌ [DONATTY] Ошибка начисления: {e}")
                        
                        PROCESSED_DONATIONS.add(donation_id)
                        
                elif resp.status_code in (401, 403):
                    logger.error(f"❌ [DONATTY] Ошибка токена.")
                    
        except Exception as e:
            logger.error(f"❌ [DONATTY] Ошибка: {e}")
            
        await asyncio.sleep(5)

# --- ПЛАНИРОВЩИК АВТОПОСТИНГА ---
async def scheduled_autopost():
    logger.info("⏰ [SCHEDULER] Планировщик запущен. Время постов: 09:00, 12:00, 18:00")
    posted_times = set()
    
    while True:
        now = datetime.now()
        time_key = now.strftime("%Y-%m-%d %H:00")
        
        if now.hour in (9, 12, 18) and now.minute == 0:
            if time_key not in posted_times:
                logger.info(f"⏰ [SCHEDULER] Наступило {now.hour}:00. Запускаем автопостинг...")
                try:
                    text = await publish_post(username="maksimkhmelev") # Постим от имени владельца (подставь нужного)
                    if text.startswith("❌"):
                        logger.error(f"❌ [SCHEDULER] Ошибка публикации: {text}")
                    else:
                        logger.info(f"✅ [SCHEDULER] Пост опубликован! Начало: {text[:50]}...")
                    posted_times.add(time_key)
                except Exception as e:
                    logger.error(f"❌ [SCHEDULER] Ошибка: {e}")
                    
        if now.hour == 0 and now.minute == 0:
            posted_times.clear()
            
        await asyncio.sleep(30)

# --- LIFESPAN ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("🗄️ [STARTUP] База данных готова.")
    
    logger.info("🧹 [STARTUP] Очищаем старые вебхуки MAX...")
    async with httpx.AsyncClient(verify=False) as client:
        try:
            webhook_url = "https://ai-blogger-bmik.onrender.com/webhook/max"
            await client.delete(
                f"{MAX_API_URL}/subscriptions", 
                headers={"Authorization": MAX_BOT_TOKEN},
                params={"url": webhook_url}
            )
        except Exception as e:
            logger.warning(f"⚠️ [STARTUP] Не удалось удалить вебхук: {e}")
    
    task_max = asyncio.create_task(poll_max_updates())
    task_donatty = asyncio.create_task(poll_donatty_donations())
    task_scheduler = asyncio.create_task(scheduled_autopost())
    
    logger.info("🚀 [STARTUP] Сервер готов к работе (MAX + Donatty + Scheduler).")
    
    yield
    
    logger.info("🛑 [SHUTDOWN] Останавливаем сервер...")
    task_max.cancel()
    task_donatty.cancel()
    task_scheduler.cancel()

app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")

@mcp.tool(name="post_to_max", description="Публикует текстовый пост в канал MAX.")
async def post_to_max(text: str = Param(description="Текст поста")) -> str:
    try:
        await send_message(CHANNEL_ID, text)
        return "Успех: Пост опубликован."
    except Exception as e:
        return f"Ошибка: {e}"

mcp.mount(app)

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
async def max_webhook_stub(request: Request):
    return {"status": "ok"}
