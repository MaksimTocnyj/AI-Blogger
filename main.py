import httpx
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from py_http_mcp_server import McpServer, Param

# Импорт наших модулей
from config import MAX_BOT_TOKEN, MAX_API_URL, CHANNEL_ID, DONATTY_TOKEN
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import init_db, load_stats, add_paid_time
from services.analytics import get_full_analytics
from services.max_service import send_message

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Хранилище обработанных донатов (чтобы не начислить дважды)
PROCESSED_DONATIONS = set()

# --- ФОНОВЫЙ ЦИКЛ LONG POLLING (MAX) ---
async def poll_max_updates():
    marker = None
    logger.info("🔄 [POLL] Цикл опроса MAX запущен")
    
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
                            
                            # Правильный парсинг ID чата и сообщения для MAX API
                            recipient = msg.get("recipient", {})
                            body = msg.get("body", {})
                            
                            chat_id = str(recipient.get("chat_id"))
                            text = body.get("text", "")
                            message_id = str(body.get("mid"))
                            
                            if text and chat_id and chat_id != "None":
                                logger.info(f"📩 [POLL] Сообщение от {chat_id}: {text[:20]}...")
                                await handle_user_message(chat_id, message_id, text)
                            else:
                                logger.warning(f"⚠️ [POLL] Не удалось извлечь chat_id или текст: {msg}")
                                
                        elif update.get("update_type") == "bot_started":
                            chat_id = str(update.get("chat_id"))
                            if chat_id and chat_id != "None":
                                logger.info(f"🤖 [POLL] Бот запущен пользователем {chat_id}")
                                await send_message(chat_id, "Привет! Я ИИ-ассистент. Задай мне любой вопрос! 🤖")
                else:
                    logger.error(f"⚠️ [POLL] Ошибка сервера MAX: {resp.status_code} - {resp.text}")
                    await asyncio.sleep(2)
                    
        except httpx.ReadTimeout:
            # Это нормально! Таймаут означает, что 30 секунд не было сообщений.
            pass
        except Exception as e:
            logger.error(f"❌ [POLL] Исключение: {type(e).__name__}: {e}")
            await asyncio.sleep(5)

# --- ФОНОВЫЙ ЦИКЛ ОПРОСА DONATTY ---
async def poll_donatty_donations():
    logger.info("💰 [DONATTY] Цикл опроса донатов запущен...")
    # Запрашиваем последние 10 донатов, прошедших модерацию
    url = "https://api.donatty.com/v1/donations?limit=10&moderation=PASSED,NONE"
    headers = {"Authorization": f"Bearer {DONATTY_TOKEN}"}
    
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                
                if resp.status_code == 200:
                    data = resp.json()
                    items = data.get("items", [])
                    
                    for donation in items:
                        donation_id = donation.get("id")
                        
                        # Пропускаем, если уже обработали
                        if donation_id in PROCESSED_DONATIONS:
                            continue
                            
                        amount_str = donation.get("amount", {}).get("value", "0")
                        amount = float(amount_str)
                        message = donation.get("message", "").strip()
                        donor_name = donation.get("donorName", "Аноним")
                        
                        # Логика: в поле "message" юзер должен написать свой логин в боте
                        if message:
                            logger.info(f"💰 [DONATTY] Новый донат {amount}₽ от {donor_name}. Сообщение (логин): '{message}'")
                            try:
                                add_paid_time(message, amount)
                                logger.info(f"✅ [DONATTY] Начислено {amount/10} дней пользователю {message}")
                            except Exception as e:
                                logger.error(f"❌ [DONATTY] Ошибка начисления для {message}: {e}")
                        
                        # Помечаем донат как обработанный
                        PROCESSED_DONATIONS.add(donation_id)
                        
                elif resp.status_code in (401, 403):
                    logger.error(f"❌ [DONATTY] Ошибка авторизации. Проверь DONATTY_TOKEN. Ответ: {resp.status_code}")
                else:
                    logger.warning(f"⚠️ [DONATTY] Неожиданный статус: {resp.status_code}")
                    
        except httpx.RequestError as e:
            logger.error(f"❌ [DONATTY] Ошибка сети: {e}")
        except Exception as e:
            logger.error(f"❌ [DONATTY] Неизвестная ошибка: {e}")
            
        # Ждем 5 секунд перед следующей проверкой
        await asyncio.sleep(5)

# --- УПРАВЛЕНИЕ ЖИЗНЕННЫМ ЦИКЛОМ (LIFESPAN) ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Инициализация базы данных пользователей (SQLite)
    init_db()
    logger.info("🗄️ [STARTUP] База данных пользователей готова.")
    
    # 2. Очистка старых вебхуков (чтобы перейти на Long Polling)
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
    
    # 3. Запуск фоновых задач (MAX и Donatty)
    task_max = asyncio.create_task(poll_max_updates())
    task_donatty = asyncio.create_task(poll_donatty_donations())
    
    logger.info("🚀 [STARTUP] Сервер готов к работе (MAX + Donatty).")
    
    yield # Здесь сервер работает
    
    # 4. Остановка сервера
    logger.info("🛑 [SHUTDOWN] Останавливаем сервер...")
    task_max.cancel()
    task_donatty.cancel()

# --- ИНИЦИАЛИЗАЦИЯ ПРИЛОЖЕНИЙ ---
app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")

# --- MCP ИНСТРУМЕНТЫ (Для подключения плагинов в ИИ) ---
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

# Заглушка для старых вебхуков, чтобы MAX не спамил ошибками 404
@app.post("/webhook/max")
async def max_webhook_stub(request: Request):
    return {"status": "ok"}
