import httpx
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from py_http_mcp_server import McpServer, Param

# Импорт наших модулей
from config import MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import load_stats
from services.analytics import get_full_analytics
from services.max_service import send_message

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- ФОНОВЫЙ ЦИКЛ LONG POLLING ---
async def poll_max_updates():
    marker = None
    logger.info("🔄 [POLL] Цикл опроса запущен")
    
    while True:
        try:
            # Таймаут 40 секунд. Long Polling держит соединение открытым, ожидая сообщения.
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
                            chat_id = str(msg.get("chat_id"))
                            text = msg.get("body", {}).get("text", "")
                            message_id = str(msg.get("message_id"))
                            
                            if text and chat_id:
                                logger.info(f"📩 [POLL] Сообщение от {chat_id}: {text[:20]}...")
                                await handle_user_message(chat_id, message_id, text)
                                
                        elif update.get("update_type") == "bot_started":
                            chat_id = str(update.get("chat_id"))
                            if chat_id:
                                logger.info(f"🤖 [POLL] Бот запущен пользователем {chat_id}")
                                await send_message(chat_id, "Привет! Я ИИ-ассистент Максима. Задай мне любой вопрос! 🤖")
                else:
                    logger.error(f"⚠️ [POLL] Ошибка сервера MAX: {resp.status_code} - {resp.text}")
                    await asyncio.sleep(2)
                    
        except httpx.ReadTimeout:
            # Это нормально! Таймаут означает, что 30 секунд не было сообщений. Продолжаем цикл.
            pass
        except Exception as e:
            logger.error(f"❌ [POLL] Исключение: {type(e).__name__}: {e}")
            await asyncio.sleep(5) # Пауза перед следующей попыткой при ошибке сети

# --- УПРАВЛЕНИЕ ЖИЗНЕННЫМ ЦИКЛОМ (LIFESPAN) ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Старт: Удаляем вебхуки (передаем URL, чтобы MAX понял, что удалять)
    logger.info("🧹 [STARTUP] Очищаем старые вебхуки...")
    async with httpx.AsyncClient(verify=False) as client:
        try:
            webhook_url = "https://ai-blogger-bmik.onrender.com/webhook/max"
            resp = await client.delete(
                f"{MAX_API_URL}/subscriptions", 
                headers={"Authorization": MAX_BOT_TOKEN},
                params={"url": webhook_url}
            )
            logger.info(f"✅ [STARTUP] Запрос на удаление вебхука отправлен. Ответ: {resp.status_code}")
        except Exception as e:
            logger.warning(f"⚠️ [STARTUP] Не удалось удалить вебхук: {e}")
    
    # 2. Старт: Запускаем фоновую задачу опроса
    task = asyncio.create_task(poll_max_updates())
    logger.info("🚀 [STARTUP] Сервер готов к работе.")
    
    yield # Здесь сервер работает и принимает запросы
    
    # 3. Остановка сервера: Отменяем задачу
    logger.info("🛑 [SHUTDOWN] Останавливаем сервер...")
    task.cancel()

# --- ИНИЦИАЛИЗАЦИЯ ПРИЛОЖЕНИЙ ---
app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")

# --- MCP ИНСТРУМЕНТЫ (Чтобы плагин в ИИ видел функции) ---
@mcp.tool(name="post_to_max", description="Публикует текстовый пост в канал MAX.")
async def post_to_max(text: str = Param(description="Текст поста")) -> str:
    try:
        await send_message(CHANNEL_ID, text)
        return "Успех: Пост опубликован."
    except Exception as e:
        return f"Ошибка: {e}"

mcp.mount(app)

# --- HTTP ЭНДПОИНТЫ ---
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

# Заглушка, чтобы MAX не выдавал ошибку 404, если он все еще долбится в старый вебхук
@app.post("/webhook/max")
async def max_webhook_stub(request: Request):
    return {"status": "ok"}
