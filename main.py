import httpx, asyncio, logging, os, hashlib, json, hmac
import certifi
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from py_http_mcp_server import McpServer, Param
from config import MAX_BOT_TOKEN, MAX_API_URL, DONATTY_TOKEN, CHANNEL_ID, MAX_WEBHOOK_URL, MAX_WEBHOOK_SECRET
from config import YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY, ADMIN_API_TOKEN, AI_PROVIDER, OPENAI_API_KEY, GIGACHAT_AUTH_KEY
from services.payment_gateway import get_verified_payment
from services.backup_service import create_database_backup, r2_is_configured
from handlers.autopilot import generate_post_content, execute_publish
from handlers.chat_bot import handle_user_message
from services.ai_service import generate_assistant_response
from database import init_db, add_paid_time, record_payment, get_subscription_plans, get_all_active_users, get_user_data, claim_autopost_slot, finish_autopost_slot, check_subscription, record_donation, get_or_create_max_user, bind_max_channel_to_user, disable_channel_by_id, pause_channel_by_id, claim_webhook_event, finish_webhook_event, get_channel_objective, save_objective_strategy, get_all_active_objective_users, claim_objective_review, release_objective_review, get_autopilot_metrics, get_recent_published_posts, update_objective_current_followers, record_follower_snapshot, get_follower_growth
from services.max_service import send_message, get_bot_info, register_webhook, get_chat_info, MAX_SSL_CONTEXT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 👇 КАРТА ПАМЯТИ
USER_TO_CHAT = {}
MAX_BOT_ID = None

async def process_max_update(update):
    """Handle one MAX event in both webhook and development long-polling modes."""
    kind = update.get("update_type")
    if kind == "bot_admin_permissions_changed":
        bot_id = str(update.get("bot_id", ""))
        actor_id = str(update.get("user_id", ""))
        channel_id = update.get("chat_id")
        permissions = set(update.get("permissions") or [])
        if MAX_BOT_ID and bot_id != str(MAX_BOT_ID):
            return
        if not update.get("is_channel") or not channel_id or not actor_id:
            return
        # MAX requires read_all_messages + write for reliable channel bot operation.
        if update.get("is_admin") and {"read_all_messages", "write"}.issubset(permissions):
            try:
                channel_info = await get_chat_info(channel_id)
                owner_id = str(channel_info.get("owner_id") or "") if isinstance(channel_info, dict) else ""
            except Exception:
                logger.exception("Could not verify MAX channel owner for automatic binding")
                return
            if not owner_id:
                logger.warning("MAX did not return owner_id for channel %s; refusing unsafe automatic binding", channel_id)
                return
            username = get_or_create_max_user(owner_id)
            if username and bind_max_channel_to_user(owner_id, channel_id):
                try:
                    dialog_id = USER_TO_CHAT.get(owner_id)
                    if dialog_id:
                        await send_message(dialog_id, "✅ MAX-канал привязан владельцу канала. Я проверил права бота и владельца канала. Теперь настрой тему через /theme, цель через /goal и расписание через /time. Автопилот пока выключен — включи его командой /autopilot после проверки настроек.")
                except Exception:
                    logger.exception("Could not notify channel owner about binding")
        else:
            pause_channel_by_id(channel_id)
        return
    if kind == "bot_removed":
        if update.get("is_channel") and update.get("chat_id") is not None:
            disable_channel_by_id(update["chat_id"])
        return
    if kind == "message_created":
        msg = update.get("message", {})
        chat_id = str(msg.get("recipient", {}).get("chat_id"))
        user_id = str(msg.get("sender", {}).get("user_id"))
        text = msg.get("body", {}).get("text", "")
        message_id = str(msg.get("body", {}).get("mid", "0"))
        if chat_id and chat_id != "None" and user_id and user_id != "None":
            USER_TO_CHAT[user_id] = chat_id
        if text and chat_id and chat_id != "None":
            await handle_user_message(chat_id, message_id, text, sender_user_id=user_id)
        return
    if kind == "message_callback":
        cb = update.get("callback", {})
        user_id = str(cb.get("user", {}).get("user_id"))
        chat_id = None
        if update.get("message"):
            chat_id = str(update["message"].get("recipient", {}).get("chat_id"))
        if (not chat_id or chat_id == "None") and user_id in USER_TO_CHAT:
            chat_id = USER_TO_CHAT[user_id]
        if not chat_id or chat_id == "None":
            logger.warning("No chat_id for callback from MAX user %s", user_id)
            return
        payload = cb.get("payload", "")
        msg_id = str((update.get("message") or {}).get("body", {}).get("mid", "0"))
        await handle_user_message(chat_id, msg_id, callback_data=payload, sender_user_id=user_id)


async def poll_max_updates():
    marker = None
    while True:
        try:
            async with httpx.AsyncClient(verify=MAX_SSL_CONTEXT, timeout=40.0) as client:
                params = {"timeout": 30}
                if marker: params["marker"] = marker
                resp = await client.get(f"{MAX_API_URL}/updates", headers={"Authorization": MAX_BOT_TOKEN}, params=params)
                
                if resp.status_code != 200:
                    logger.error("MAX updates returned HTTP %s: %s", resp.status_code, resp.text[:500])
                    await asyncio.sleep(10)
                    continue
                if resp.status_code == 200:
                    data = resp.json()
                    updates = data.get("updates", [])
                    marker = data.get("marker", marker)
                    
                    for update in updates:
                        try:
                            await process_max_update(update)
                        except Exception:
                            logger.exception("Failed to process MAX update")

        except httpx.ReadTimeout: pass
        except Exception as e:
            logger.error(f"❌ POLL Error: {e}")
            await asyncio.sleep(5)

async def poll_donatty_donations():
    if not DONATTY_TOKEN:
        logger.info("Donatty integration disabled: DONATTY_TOKEN is not configured")
        return
    url = "https://api.donatty.com/v1/donations?limit=10&moderation=PASSED,NONE"
    headers = {"Authorization": f"Bearer {DONATTY_TOKEN}"}
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    for d in resp.json().get("items", []):
                        donation_id = d.get("id")
                        donor_note = (d.get("message") or "").strip()
                        amount = float(d.get("amount", {}).get("value", "0") or 0)
                        if donation_id and amount > 0:
                            # Donations are revenue, not subscription purchases; free-text notes are not identity proof.
                            record_donation("donatty", donation_id, amount, donor_note)
        except Exception as e: logger.error(f"❌ DONATTY Error: {e}")
        await asyncio.sleep(10)

async def scheduled_autopost():
    """Publish only for opted-in, subscribed users; persist each slot to prevent duplicate posts."""
    while True:
        for user in get_all_active_users():
            try:
                data = get_user_data(user)
                if not data.get("autopilot_enabled") or not check_subscription(user):
                    continue
                if not data.get("channel_id"):
                    continue
                times = (data.get("posting_time") or "09:00,18:00").split(",")
                # Railway containers commonly run in UTC, but never rely on the
                # machine timezone: interpret the saved offset relative to UTC.
                tz_offset = max(-12, min(14, int(data.get("timezone") or 3)))
                utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
                user_local_time = utc_now + timedelta(hours=tz_offset)
                for raw_slot in times:
                    slot = raw_slot.strip()
                    try:
                        h, m = map(int, slot.split(":"))
                        if not (0 <= h <= 23 and 0 <= m <= 59):
                            continue
                        scheduled = user_local_time.replace(hour=h, minute=m, second=0, microsecond=0)
                        if user_local_time < scheduled or user_local_time > scheduled + timedelta(minutes=5):
                            continue
                        local_date = user_local_time.strftime("%Y-%m-%d")
                        if not claim_autopost_slot(user, local_date, slot):
                            continue
                        success = False
                        try:
                            topic = "автоматически выбранная тема"
                            post_text, image_url = await generate_post_content(user, None)
                            if not post_text.startswith(("❌", "Подписка закончилась", "Лимит тарифа", "Режим «Гениальный»", "Сервис ИИ", "Не удалось", "Сейчас ИИ")):
                                success = await execute_publish(user, post_text, image_url, topic=topic)
                        finally:
                            finish_autopost_slot(user, local_date, slot, success)
                    except (ValueError, TypeError):
                        logger.warning("Invalid posting time %r for user %s", slot, user)
            except Exception:
                logger.exception("Autopost scheduler failed for user %s", user)
        await asyncio.sleep(30)

async def scheduled_objective_reviews():
    """Run an ongoing weekly strategy loop for every active long-term channel objective."""
    while True:
        for username in get_all_active_objective_users():
            try:
                objective = get_channel_objective(username)
                if not objective or objective.get("status") != "active":
                    continue
                user = get_user_data(username)
                if not user.get("max_user_id") or not claim_objective_review(username, interval_days=7):
                    continue
                channel_id = user.get("channel_id")
                if objective.get("target_followers") and channel_id:
                    try:
                        channel_info = await get_chat_info(channel_id)
                        live_count = channel_info.get("participants_count") if isinstance(channel_info, dict) else None
                        if isinstance(live_count, int) and live_count >= 0:
                            update_objective_current_followers(username, live_count)
                            record_follower_snapshot(username, live_count)
                            objective = get_channel_objective(username) or objective
                    except Exception:
                        logger.info("Could not refresh MAX participant count for %s", username, exc_info=True)
                growth = get_follower_growth(username)
                metrics = get_autopilot_metrics(username)
                recent = get_recent_published_posts(username, 10)
                recent_text = "\n".join(f"- {p.get('topic') or p.get('content','')[:100]} ({p.get('created_at')})" for p in recent) or "Публикаций пока нет."
                views_total_text = str(metrics.get("views_total", 0)) if metrics.get("posts_with_views", 0) else "нет подтверждённых данных"
                prompt = f"""Подготовь еженедельный стратегический разбор долгосрочной цели канала.
Цель владельца: {objective.get('goal_text')}
Целевое число подписчиков: {objective.get('target_followers') or 'не задано'}
Текущее число подписчиков: {objective.get('current_followers') if objective.get('current_followers') is not None else 'нет подтверждённых данных'}
Изменение аудитории между последними снимками: {growth.get('delta') if growth else 'недостаточно истории'}; период в днях: {growth.get('days') if growth else 'неизвестен'}.
Тематика: {user.get('channel_theme') or user.get('theme') or 'не задана'}
Рубрики: {user.get('content_pillars') or 'не заданы'}
Запрещённые темы: {user.get('avoid_topics') or 'не заданы'}
Желаемый тон: {user.get('preferred_tone') or 'не задан'}
Опубликовано всего: {metrics.get('published',0)}; ошибок автопубликации: {metrics.get('failed',0)}.
Просмотры по ответам MAX: всего {views_total_text}; среднее {round(metrics['views_average'],1) if metrics.get('views_average') is not None else 'нет данных'}; постов с известными просмотрами {metrics.get('posts_with_views',0)}.
Не делай выводы о просмотрах постов без доступной статистики и не подменяй отсутствующие данные нулями.
Последние публикации:
{recent_text}

Составь короткий план на следующие 7 дней: что продолжать, что изменить, 3 конкретные темы/формата, один эксперимент и какие метрики владельцу нужно сообщить. Не выдумывай охваты, прирост и конверсию: статистика подписчиков и просмотров может быть недоступна. Это постоянный цикл улучшения, не обещай гарантированный результат. Пиши понятно и по делу."""
                review = await generate_assistant_response(username, prompt, "Ты опытный редактор, growth-стратег и аналитик Telegram/MAX-каналов. Будь честен с данными.", force_clean=True)
                max_user_id = user.get("max_user_id")
                if review and not review.startswith(("❌", "Лимит тарифа", "Сервис ИИ", "Не удалось", "Сейчас ИИ")):
                    save_objective_strategy(username, review)
                    await send_message(max_user_id, "📈 **Еженедельный разбор цели канала**\n\n" + review + "\n\nНовый стратегический ориентир сохранён и будет учитываться в следующих публикациях.")
                else:
                    release_objective_review(username)
            except Exception:
                release_objective_review(username)
                logger.exception("Objective review failed for %s", username)
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global MAX_BOT_ID
    if not MAX_BOT_TOKEN:
        raise RuntimeError("MAX_BOT_TOKEN is required. Add it in Railway Variables.")
    init_db()
    try:
        me = await get_bot_info()
        MAX_BOT_ID = me.get("user_id")
        logger.info("MAX bot authenticated: id=%s username=%s", MAX_BOT_ID, me.get("username"))
    except Exception:
        logger.exception("Could not verify MAX bot token with GET /me")
        raise

    webhook_url = MAX_WEBHOOK_URL
    if not webhook_url and os.getenv("RAILWAY_PUBLIC_DOMAIN"):
        webhook_url = "https://" + os.getenv("RAILWAY_PUBLIC_DOMAIN").strip("/") + "/webhook/max"
    tasks = []
    if webhook_url:
        if not MAX_WEBHOOK_SECRET:
            raise RuntimeError("MAX_WEBHOOK_SECRET is required when MAX_WEBHOOK_URL/RAILWAY_PUBLIC_DOMAIN is configured.")
        result = await register_webhook(webhook_url, MAX_WEBHOOK_SECRET)
        if isinstance(result, dict) and result.get("success") is False:
            raise RuntimeError(f"MAX webhook registration failed: {result}")
        logger.info("MAX webhook registered at %s", webhook_url)
    else:
        logger.warning("MAX webhook is not configured; using Long Polling for development only. Production should use HTTPS webhook.")
        tasks.append(asyncio.create_task(poll_max_updates()))
    tasks.append(asyncio.create_task(poll_donatty_donations()))
    tasks.append(asyncio.create_task(scheduled_autopost()))
    tasks.append(asyncio.create_task(scheduled_objective_reviews()))
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

app = FastAPI(lifespan=lifespan)
mcp = McpServer(server_name="ai-blogger", instructions="AI Bot")

@mcp.tool(name="post_to_max")
async def post_to_max(text: str = Param(description="Текст")) -> str:
    await send_message(CHANNEL_ID, text)
    return "OK"

mcp.mount(app)

@app.get("/")
async def health():
    ai_selected = AI_PROVIDER if AI_PROVIDER != "auto" else ("openai_compatible" if OPENAI_API_KEY else "gigachat" if GIGACHAT_AUTH_KEY else "not_configured")
    return {"status": "ok", "service": "AI-Blogger", "ai_provider": ai_selected,
            "ai_configured": bool(OPENAI_API_KEY if ai_selected == "openai_compatible" else GIGACHAT_AUTH_KEY if ai_selected == "gigachat" else False),
            "payment_provider": os.getenv("PAYMENT_PROVIDER", "auto"),
            "remote_backup_configured": r2_is_configured()}

@app.post("/admin/backup")
async def admin_backup(request: Request):
    """Create a consistent DB backup. Optional upload to S3-compatible object storage."""
    if not ADMIN_API_TOKEN:
        raise HTTPException(status_code=503, detail="Admin backup token is not configured")
    supplied = request.headers.get("Authorization", "")
    expected = f"Bearer {ADMIN_API_TOKEN}"
    if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        result = create_database_backup()
        # Never expose local filesystem paths in the response.
        result.pop("local_path", None)
        return {"ok": True, **result}
    except Exception:
        logger.exception("Database backup failed")
        raise HTTPException(status_code=500, detail="Database backup failed")


@app.post("/webhook/max")
async def max_webhook(request: Request):
    if not MAX_WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="Webhook secret is not configured")
    supplied = request.headers.get("X-Max-Bot-Api-Secret", "")
    if not hmac.compare_digest(supplied.encode("utf-8"), MAX_WEBHOOK_SECRET.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")
    update = await request.json()
    event_key = hashlib.sha256(json.dumps(update, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    if not claim_webhook_event(event_key):
        return {"ok": True, "duplicate": True}
    try:
        await process_max_update(update)
        finish_webhook_event(event_key, True)
        return {"ok": True}
    except Exception:
        finish_webhook_event(event_key, False)
        logger.exception("MAX webhook event processing failed")
        raise HTTPException(status_code=500, detail="Event processing failed")


@app.post("/webhook/yookassa")
async def yookassa_webhook(request: Request):
    """YooKassa notifications are hints only: payment is fetched and verified server-to-server."""
    if not (YOOKASSA_SHOP_ID and YOOKASSA_SECRET_KEY):
        raise HTTPException(status_code=503, detail="Payment provider is not configured")
    try:
        notification = await request.json()
        obj = notification.get("object") or {}
        payment_id = str(obj.get("id") or "")
        if notification.get("event") != "payment.succeeded" or not payment_id:
            return {"ok": True, "ignored": True}
        payment = await get_verified_payment(payment_id)
        if payment.get("status") != "succeeded" or payment.get("paid") is not True:
            return {"ok": True, "ignored": True}
        metadata = payment.get("metadata") or {}
        username = str(metadata.get("username") or "")
        plan_code = str(metadata.get("plan_code") or "")
        amount = (payment.get("amount") or {}).get("value")
        currency = (payment.get("amount") or {}).get("currency")
        if not username or not plan_code or currency != "RUB":
            logger.warning("YooKassa payment %s has invalid metadata/currency", payment_id)
            return {"ok": True, "applied": False}
        plan = next((p for p in get_subscription_plans() if p["code"] == plan_code), None)
        if not plan or abs(float(amount or 0) - float(plan["price_rub"])) > 0.01:
            logger.warning("YooKassa payment %s amount does not match active plan", payment_id)
            return {"ok": True, "applied": False}
        applied = record_payment("yookassa", payment_id, username, float(amount), plan_code)
        return {"ok": True, "applied": bool(applied), "duplicate": not bool(applied)}
    except HTTPException:
        raise
    except Exception:
        logger.exception("YooKassa webhook processing failed")
        raise HTTPException(status_code=500, detail="Payment notification processing failed")
