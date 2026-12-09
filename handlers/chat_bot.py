import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_service import reply_to_message, send_message
from services.analytics import get_channel_basic_stats
from handlers.autopilot import publish_post
from persona import MAXIM_PERSONA
from database import *

active_sessions = {}
OWNER_USERNAME = "maksimkhmelev"

# --- МЕНЮ ВЛАДЕЛЬЦА (ВСЕ КОМАНДЫ В КНОПКАХ) ---
def get_owner_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "🧠 Своя ИИ", "callback_data": "/ai"}, {"text": "🤖 GigaChat", "callback_data": "/giga"}],
        [{"text": "⚙️ Обучение ИИ", "callback_data": "/aiowner"}, {"text": "📈 SMM-советы", "callback_data": "/smm"}],
        [{"text": "🎯 Цель", "callback_data": "/goal"}, {"text": "🕒 Время постов", "callback_data": "/time"}],
        [{"text": "🔗 MAX", "callback_data": "/max"}, {"text": "🔗 TG", "callback_data": "/telegram"}, {"text": "🔗 VK", "callback_data": "/vk"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "👑 Выдать админку", "callback_data": "/addmoder"}, {"text": "🛡 Модерация", "callback_data": "/moderate"}],
        [{"text": "💳 Оплатить", "callback_data": "/pay"}, {"text": "ℹ️ Инфо", "callback_data": "/info"}]
    ]

# --- МЕНЮ ОБЫЧНОГО ЮЗЕРА ---
def get_user_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "💳 Оплатить", "callback_data": "/pay"}, {"text": "ℹ️ Инфо", "callback_data": "/info"}]
    ]

BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]

def extract_username(url: str) -> str:
    if "t.me/" in url or "max.ru/" in url: 
        return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id: str, message_id: str, user_text: str, callback_data: str = None):
    # Если нажата кнопка, берем текст из callback_data, иначе из сообщения
    text = callback_data if callback_data else user_text.strip()
    current_user = active_sessions.get(chat_id)

    # --- ДОСТУПНО ВСЕМ ---
    if text.lower() == "/info":
        await reply_to_message(chat_id, message_id, "🤖 **AI-Blogger Genius**\nУправляй своими каналами с помощью ИИ.\n10₽/день.", buttons=BACK_BUTTON)
        return

    if text.startswith("/newblogger "):
        parts = text.split()
        ref_code = parts[3] if len(parts) > 3 else None
        if len(parts) >= 3 and create_user(parts[1], parts[2], ref_code):
            await reply_to_message(chat_id, message_id, "✅ Вы зарегистрированы! Введите `/blogger логин пароль`.")
        return

    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3 and check_user(parts[1], parts[2]):
            active_sessions[chat_id] = parts[1]
            role = get_user_data(parts[1]).get("role", "user")
            menu = get_owner_menu() if role == "owner" else get_user_menu()
            await reply_to_message(chat_id, message_id, f"🔓 Привет, **{parts[1]}**! Выбери действие:", buttons=menu)
        return

    if text == "/menu":
        role = get_user_data(current_user).get("role", "user") if current_user else "user"
        menu = get_owner_menu() if role == "owner" else get_user_menu()
        await reply_to_message(chat_id, message_id, "Главное меню:", buttons=menu)
        return

    if not current_user:
        # Если не авторизован и пишет не команду — просто болтаем
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    # --- АВТОРИЗОВАННЫЕ ---
    data = get_user_data(current_user)
    role, state = data.get("role", "user"), data.get("state")
    is_owner = (role == "owner")

    # --- МАШИНА СОСТОЯНИЙ (Ожидание текста) ---
    if state == "waiting_for_topic":
        update_user_field(current_user, "state", "")
        await reply_to_message(chat_id, message_id, "⏳ Генерирую шедевр... (10-15 сек)")
        res = await publish_post(current_user, text)
        await reply_to_message(chat_id, message_id, res if res.startswith("❌") else f"✅ Опубликовано!\n\n{res[:100]}...", buttons=get_owner_menu() if is_owner else get_user_menu())
        return
        
    if state == "waiting_for_ad":
        update_user_field(current_user, "state", "")
        create_ad_request(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Заявка отправлена админу!", buttons=get_owner_menu() if is_owner else get_user_menu())
        try: await send_message(OWNER_USERNAME, f"🔔 Заявка на рекламу от @{current_user}:\n\n{text}")
        except: pass
        return
        
    if state == "waiting_for_moder":
        update_user_field(current_user, "state", "")
        update_user_field(text, "role", "admin")
        await reply_to_message(chat_id, message_id, f"👑 Пользователь {text} теперь админ!", buttons=get_owner_menu())
        return
        
    if state == "waiting_for_goal":
        update_user_field(current_user, "state", "")
        update_user_field(current_user, "goal", text)
        await reply_to_message(chat_id, message_id, f"🎯 Цель установлена: {text}", buttons=get_owner_menu())
        return
        
    if state == "waiting_for_time":
        update_user_field(current_user, "state", "")
        update_user_field(current_user, "posting_time", text)
        await reply_to_message(chat_id, message_id, f"🕒 Время обновлено: {text}", buttons=get_owner_menu())
        return

    # --- ОБРАБОТКА ВСЕХ КОМАНД И КНОПОК ---
    if text == "/post":
        update_user_field(current_user, "state", "waiting_for_topic")
        await reply_to_message(chat_id, message_id, "✍️ Напиши тему поста следующим сообщением:", buttons=BACK_BUTTON)
        return
    if text == "/buyads":
        update_user_field(current_user, "state", "waiting_for_ad")
        await reply_to_message(chat_id, message_id, "📢 Отправь текст твоей рекламы:", buttons=BACK_BUTTON)
        return
    if text == "/stat":
        stats = await get_channel_basic_stats(data.get("channel_id", ""))
        await reply_to_message(chat_id, message_id, f"📊 Подписчики: {stats.get('subscribers')}\nПостов: {stats.get('total_posts')}", buttons=BACK_BUTTON)
        return
    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 Оплата: https://donatty.com/cannon_wot\nВ сообщении укажите: **{current_user}**\n10₽ = 1 день.", buttons=BACK_BUTTON)
        return

    # --- КОМАНДЫ ТОЛЬКО ДЛЯ ВЛАДЕЛЬЦА ---
    if is_owner:
        if text == "/ai":
            update_user_field(current_user, "ai_mode", "ai")
            await reply_to_message(chat_id, message_id, "🧠 Твоя личная ИИ включена.", buttons=get_owner_menu())
            return
        if text == "/giga":
            update_user_field(current_user, "ai_mode", "giga")
            await reply_to_message(chat_id, message_id, "🤖 GigaChat включен.", buttons=get_owner_menu())
            return
        if text == "/aiowner":
            prompt = data.get("ai_prompt") or "Пока пусто."
            await reply_to_message(chat_id, message_id, f"⚙️ Твой промпт:\n`{prompt}`\nНапиши `/train [правило]` чтобы обучить.", buttons=BACK_BUTTON)
            return
        if text == "/smm":
            ans = await generate_text("Дай 3 SMM-совета для моего канала.", "Ты маркетолог.")
            await reply_to_message(chat_id, message_id, f"📈 {ans}", buttons=get_owner_menu())
            return
        if text == "/goal":
            update_user_field(current_user, "state", "waiting_for_goal")
            await reply_to_message(chat_id, message_id, "🎯 Напиши свою глобальную цель (например: 1 миллион подписчиков):", buttons=BACK_BUTTON)
            return
        if text == "/time":
            update_user_field(current_user, "state", "waiting_for_time")
            await reply_to_message(chat_id, message_id, "🕒 Напиши время постов через запятую (например: `09:00,15:00,20:00`):", buttons=BACK_BUTTON)
            return
        if text == "/addmoder":
            update_user_field(current_user, "state", "waiting_for_moder")
            await reply_to_message(chat_id, message_id, "👑 Напиши логин пользователя, которому хочешь выдать админку:", buttons=BACK_BUTTON)
            return
        if text == "/moderate":
            ads = get_pending_ads()
            if not ads: return await reply_to_message(chat_id, message_id, "📭 Нет заявок.", buttons=get_owner_menu())
            for ad_id, user, ad_text in ads:
                btns = [[{"text": "✅ Одобрить", "callback_data": f"/approve_{ad_id}"}, {"text": "❌ Отклонить", "callback_data": f"/reject_{ad_id}"}]]
                await reply_to_message(chat_id, message_id, f"📢 Заявка #{ad_id} от @{user}:\n\n{ad_text}", buttons=btns)
            return
        if text.startswith("/approve_"):
            approve_ad(int(text.split("_")[1]))
            await reply_to_message(chat_id, message_id, "✅ Реклама одобрена!", buttons=get_owner_menu())
            return
        if text.startswith("/train "):
            new_rule = text.replace("/train ", "").strip()
            current_prompt = data.get("ai_prompt") or ""
            update_user_field(current_user, "ai_prompt", f"{current_prompt} {new_rule}".strip())
            await reply_to_message(chat_id, message_id, "🧠 ИИ обучена новому правилу!", buttons=get_owner_menu())
            return

    # --- ПРИВЯЗКА КАНАЛОВ (ДЛЯ ВСЕХ) ---
    if text.startswith("/max "):
        update_user_field(current_user, "channel_id", extract_username(text.replace("/max ", "")))
        await reply_to_message(chat_id, message_id, "✅ MAX привязан.", buttons=get_owner_menu() if is_owner else get_user_menu())
        return
    if text.startswith("/telegram "):
        update_user_field(current_user, "tg_channel", extract_username(text.replace("/telegram ", "")))
        await reply_to_message(chat_id, message_id, "✅ TG привязан.", buttons=get_owner_menu() if is_owner else get_user_menu())
        return
    if text.startswith("/vk "):
        vk_digits = ''.join(filter(str.isdigit, text.replace("/vk ", "")))
        update_user_field(current_user, "vk_channel", vk_digits)
        await reply_to_message(chat_id, message_id, f"✅ VK привязан! (ID: {vk_digits})", buttons=get_owner_menu() if is_owner else get_user_menu())
        return
        
    # Если бот ждет ссылку после нажатия кнопки привязки (без текста /max)
    if text == "/max": 
        await reply_to_message(chat_id, message_id, "Отправь: `/max ссылка_на_канал`", buttons=BACK_BUTTON)
        return
    if text == "/telegram": 
        await reply_to_message(chat_id, message_id, "Отправь: `/telegram @username`", buttons=BACK_BUTTON)
        return
    if text == "/vk": 
        await reply_to_message(chat_id, message_id, "Отправь: `/vk 240076206`", buttons=BACK_BUTTON)
        return

    # --- ДИАЛОГ (Если ничего не подошло) ---
    system_prompt = data.get("ai_prompt") if data.get("ai_mode") == "ai" else f"{MAXIM_PERSONA}\nОтвечай кратко."
    ans = await generate_text(text, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans, buttons=get_owner_menu() if is_owner else get_user_menu())
