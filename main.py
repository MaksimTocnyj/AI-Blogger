import httpx, asyncio, logging
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from fastapi import FastAPI
from py_http_mcp_server import McpServer, Param
from config import MAX_BOT_TOKEN, MAX_API_URL, DONATTY_TOKEN, CHANNEL_ID
from handlers.autopilot import generate_post_content, execute_publish
from handlers.chat_bot import handle_user_message
from database import init_db, add_paid_time, get_all_active_users, get_user_data
from services.max_service import send_message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
PROCESSED_DONATIONS = set()

# 👇 КАРТА ПАМЯТИ: user_id -> chat_id
USER_TO_CHAT = {}

async def poll_max_updates():
    marker = None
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
                        # 1. Обычные сообщения
                        if update.get("update_type") == "message_created":
                            msg = update.get("message", {})
                            chat_id = str(msg.get("recipient", {}).get("chat_id"))
                            user_id = str(msg.get("sender", {}).get("user_id"))
                            text = msg.get("body", {}).get("text", "")
                            message_id = str(msg.get("body", {}).get("mid"))
                            
                            # Запоминаем связку
                            if chat_id and chat_id != "None" and user_id and user_id != "None":
                                USER_TO_CHAT[user_id] = chat_id
                                
                            if text and chat_id and chat_id != "None": 
                                await handle_user_message(chat_id, message_id, text)
                                
                        # 2. Нажатия на кнопки
                        elif update.get("update_type") == "message_callback":
                            cb = update.get("callback", {})
                            user_id = str(cb.get("user", {}).get("user_id"))
                            
                            # Пытаемся достать chat_id из сообщения
                            chat_id = None
                            if "message" in cb and cb["message"]:
                                chat_id = str(cb["message"].get("recipient", {}).get("chat_id"))
                            
                            # Если chat_id не пришел, берем его из нашей карты памяти
                            if (not chat_id or chat_id == "None") and user_id in USER_TO_CHAT:
                                chat_id = USER_TO_CHAT[user_id]
                                
                            # Если вообще ничего не нашли, используем user_id (может выдать 404, но попытка не пытка)
                            if not chat_id or chat_id == "None":
                                chat_id = user_id

                            payload = cb.get("payload", "")
                            msg_id = "0"
                            if "message" in cb and cb["message"]:
                                msg_id = str(cb["message"].get("body", {}).get("mid", "0"))
                            
                            if payload and chat_id and chat_id != "None": 
                                await handle_user_message(chat_id, msg_id, callback_data=payload)
                                
        except httpx.ReadTimeout: pass
        except Exception as e:
            logger.error(f"❌ POLL Error: {e}")
            await asyncio.sleep(5)

async def poll_donatty_donations():
    url = "https://api.donatty.com/v1/donations?limit=10&moderation=PASSED,NONE"
    headers = {"Authorization": f"Bearer {DONATTY_TOKEN}"}
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    for d in resp.json().get("items", []):
                        if d.get("id") in PROCESSED_DONATIONS: continue
                        if msg := d.get("message", "").strip(): add_paid_time(msg, float(d.get("amount", {}).get("value", "0")))
                        PROCESSED_DONATIONS.add(d.get("id"))
        except Exception as e: logger.error(f"❌ DONATTY Error: {e}")
        await asyncio.sleep(10)

async def scheduled_autopost():
    posted = {}
    while True:
        now = datetime.now()
        for user in get_all_active_users():
            data = get_user_data(user)
            times = (data.get("posting_time") or "09:00,12:00,18:00").split(",")
            tz_offset = int(data.get("timezone") or 3)
            user_local_time = now + timedelta(hours=tz_offset)
            
            for t in times:
                try:
                    h, m = map(int, t.strip().split(":"))
                    key = f"{user}_{t.strip()}"
                    today = user_local_time.strftime("%Y-%m-%d")
                    
                    if user_local_time >= user_local_time.replace(hour=h, minute=m, second=0, microsecond=0) and posted.get(key) != today:
                        text, img_url = await generate_post_content(user)
                        if not text.startswith("❌"):
                            await execute_publish(user, text, img_url)
                        posted[key] = today
                except: pass
        await asyncio.sleep(30)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with httpx.AsyncClient(verify=False) as client:
        try: await client.delete(f"{MAX_API_URL}/subscriptions", headers={"Authorization": MAX_BOT_TOKEN}, params={"url": "https://ai-blogger-bmik.onrender.com/webhook/max"})
        except: pass
    t1 = asyncio.create_task(poll_max_updates())
    t2 = asyncio.create_task(poll_donatty_donations())
    t3 = asyncio.create_task(scheduled_autopost())
    yield
    t1.cancel(); t2.cancel(); t3.cancel()

app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger", instructions="AI Bot")

@mcp.tool(name="post_to_max")
async def post_to_max(text: str = Param(description="Текст")) -> str:
    await send_message(CHANNEL_ID, text)
    return "OK"

mcp.mount(app)

@app.get("/")
async def health(): return {"status": "ok"}
