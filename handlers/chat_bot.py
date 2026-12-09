import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_ai import generate_max_ai_response
from services.max_service import reply_to_message, send_message
from handlers.autopilot import publish_post
from persona import MAXIM_PERSONA
from database import *

active_sessions = {}
OWNER_USERNAME = "maksimkhmelev"

def get_owner_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "🧠 Max AI", "callback_data": "/ai"}, {"text": "🤖 GigaChat", "callback_data": "/giga"}],
        [{"text": "⚙️ Обучить Max AI", "callback_data": "/train"}, {"text": "📈 SMM", "callback_data": "/smm"}],
        [{"text": "🎯 Цель", "callback_data": "/goal"}, {"text": "🕒 Время", "callback_data": "/time"}],
        [{"text": "🔗 Привязать каналы", "callback_data": "/bind"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "👑 Выдать админку", "callback_data": "/addmoder"}, {"text": "🛡 Модерация", "callback_data": "/moderate"}]
    ]

def get_user_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "💳 Оплатить", "callback_data": "/pay"}]
    ]

BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]
BIND_MENU = [[{"text": "MAX", "callback_data": "/bind_max"}, {"text": "TG", "callback_data": "/bind_tg"}, {"text": "VK", "callback_data": "/bind_vk"}], BACK_BUTTON]

def extract_username(url):
    if "t.me/" in url or "max.ru/" in url: return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id, message_id, user_text, callback_data=None):
    text = callback_data if callback_data else user_text.strip()
    current_user = active_sessions.get(chat_id)

    if text == "/start" or text.lower() == "привет":
        if not current_user:
            await reply_to_message(chat_id, message_id, "👋 Привет! Я AI-Blogger.\nВойди: `/blogger логин пароль`\nИли зарегистрируйся: `/newblogger логин пароль`")
            return

    if text.startswith("/newblogger "):
        parts = text.split()
        if len(parts) >= 3 and create_user(parts[1], parts[2], parts[3] if len(parts)>3 else None):
            await reply_to_message(chat_id, message_id, "✅ Зарегистрирован! Войди: `/blogger логин пароль`")
        return

    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3 and check_user(parts[1], parts[2]):
            active_sessions[chat_id] = parts[1]
            role = get_user_data(parts[1]).get("role", "user")
            await reply_to_message(chat_id, message_id, f"🔓 Привет, **{parts[1]}**!", buttons=get_owner_menu() if role=="owner" else get_user_menu())
        return

    if text == "/menu":
        role = get_user_data(current_user).get("role", "user") if current_user else "user"
        await reply_to_message(chat_id, message_id, "Меню:", buttons=get_owner_menu() if role=="owner" else get_user_menu())
        return

    if not current_user:
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    data = get_user_data(current_user)
    role, state = data.get("role", "user"), data.get("state")
    is_owner = (role == "owner")

    # --- МАШИНА СОСТОЯНИЙ ---
    if state == "waiting_for_topic":
        update_user_field(current_user, "state", "")
        await reply_to_message(chat_id, message_id, "⏳ Генерирую...")
        res = await publish_post(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Опубликовано!" if not res.startswith("❌") else res, buttons=get_owner_menu() if is_owner else get_user_menu())
        return
    if state == "waiting_for_ai_rule":
        update_user_field(current_user, "state", "")
        old_prompt = data.get("ai_prompt") or ""
        new_prompt = f"{old_prompt}\n- {text}".strip()
        update_user_field(current_user, "ai_prompt", new_prompt)
        await reply_to_message(chat_id, message_id, f"🧠 Max AI обучилась новому правилу:\n_{text}_", buttons=get_owner_menu())
        return
    if state == "waiting_for_ad":
        update_user_field(current_user, "state", "")
        create_ad_request(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Заявка отправлена!", buttons=get_owner_menu() if is_owner else get_user_menu())
        try: await send_message(OWNER_USERNAME, f"🔔 Реклама от @{current_user}:\n\n{text}")
        except: pass
        return
    if state == "waiting_for_moder":
        update_user_field(current_user, "state", "")
        update_user_field(text, "role", "admin")
        await reply_to_message(chat_id, message_id, f"👑 {text} теперь админ!", buttons=get_owner_menu())
        return
    if state == "waiting_for_goal":
        update_user_field(current_user, "state", "")
        update_user_field(current_user, "goal", text)
        await reply_to_message(chat_id, message_id, f"🎯 Цель: {text}", buttons=get_owner_menu())
        return
    if state == "waiting_for_time":
        update_user_field(current_user, "state", "")
        update_user_field(current_user, "posting_time", text)
        await reply_to_message(chat_id, message_id, f"🕒 Время: {text}", buttons=get_owner_menu())
        return
    if state.startswith("waiting_for_bind_"):
        platform = state.split("_")[-1]
        update_user_field(current_user, "state", "")
        if platform == "vk":
            clean_id = ''.join(filter(str.isdigit, text))
            update_user_field(current_user, "vk_channel", clean_id)
            await reply_to_message(chat_id, message_id, f"✅ VK привязан! ID: {clean_id}", buttons=get_owner_menu())
        else:
            channel = extract_username(text)
            update_user_field(current_user, "channel_id" if platform=="max" else "tg_channel", channel)
            await reply_to_message(chat_id, message_id, f"✅ {platform.upper()} привязан!", buttons=get_owner_menu())
        return

    # --- ОБУЧЕНИЕ MAX AI ---
    if is_owner and text == "/train":
        update_user_field(current_user, "state", "waiting_for_ai_rule")
        await reply_to_message(chat_id, message_id, "📝 Отправь правило для обучения.\nПример:\n_Когда говорят 'Привет', отвечай 'Здравствуй, создатель!'_", buttons=BACK_BUTTON)
        return

    if is_owner and text == "/ai":
        update_user_field(current_user, "ai_mode", "ai")
        await reply_to_message(chat_id, message_id, "🧠 Max AI включена.", buttons=get_owner_menu())
        return
        
    if is_owner and text == "/giga":
        update_user_field(current_user, "ai_mode", "giga")
        await reply_to_message(chat_id, message_id, "🤖 GigaChat включен.", buttons=get_owner_menu())
        return

    # --- ОСТАЛЬНЫЕ КОМАНДЫ ---
    if text == "/post":
        update_user_field(current_user, "state", "waiting_for_topic")
        await reply_to_message(chat_id, message_id, "✍️ Напиши тему поста:", buttons=BACK_BUTTON)
        return
    if text == "/buyads":
        update_user_field(current_user, "state", "waiting_for_ad")
        await reply_to_message(chat_id, message_id, "📢 Отправь текст рекламы:", buttons=BACK_BUTTON)
        return
    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 https://donatty.com/cannon_wot\nСообщение: **{current_user}**", buttons=BACK_BUTTON)
        return
    if text == "/stat":
        stats = load_stats()
        await reply_to_message(chat_id, message_id, f"📊 Постов: {stats.get('total_posts', 0)}", buttons=BACK_BUTTON)
        return

    if is_owner:
        if text == "/smm": await reply_to_message(chat_id, message_id, "📈 " + await generate_text("3 SMM-совета", "Ты маркетолог."), buttons=get_owner_menu())
        elif text == "/goal": update_user_field(current_user, "state", "waiting_for_goal"); await reply_to_message(chat_id, message_id, "🎯 Напиши цель:", buttons=BACK_BUTTON)
        elif text == "/time": update_user_field(current_user, "state", "waiting_for_time"); await reply_to_message(chat_id, message_id, "🕒 Напиши время (09:00, 18:00):", buttons=BACK_BUTTON)
        elif text == "/addmoder": update_user_field(current_user, "state", "waiting_for_moder"); await reply_to_message(chat_id, message_id, "👑 Логин для админки:", buttons=BACK_BUTTON)
        elif text == "/moderate":
            ads = get_pending_ads()
            if not ads: await reply_to_message(chat_id, message_id, "📭 Нет заявок.", buttons=get_owner_menu())
            for ad_id, user, ad_text in ads:
                await reply_to_message(chat_id, message_id, f"📢 Заявка #{ad_id} от @{user}:\n{ad_text}", buttons=[[{"text": "✅ Одобрить", "callback_data": f"/approve_{ad_id}"}]] )
        elif text.startswith("/approve_"):
            approve_ad(int(text.split("_")[1])); await reply_to_message(chat_id, message_id, "✅ Одобрено!", buttons=get_owner_menu())

    if text == "/bind":
        await reply_to_message(chat_id, message_id, "Выбери канал для привязки:", buttons=BIND_MENU)
        return
    if text == "/bind_max":
        update_user_field(current_user, "state", "waiting_for_bind_max"); await reply_to_message(chat_id, message_id, "Отправь ссылку или ID MAX:", buttons=BACK_BUTTON)
        return
    if text == "/bind_tg":
        update_user_field(current_user, "state", "waiting_for_bind_tg"); await reply_to_message(chat_id, message_id, "Отправь @username Telegram:", buttons=BACK_BUTTON)
        return
    if text == "/bind_vk":
        update_user_field(current_user, "state", "waiting_for_bind_vk"); await reply_to_message(chat_id, message_id, "Отправь ID группы VK (например 240076206):", buttons=BACK_BUTTON)
        return

    # --- ДИАЛОГ С УЧЕТОМ РЕЖИМА ---
    if data.get("ai_mode") == "ai":
        ans = await generate_max_ai_response(current_user, text)
    else:
        ans = await generate_text(text, f"{MAXIM_PERSONA}\nОтвечай кратко.")
    
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans, buttons=get_owner_menu() if is_owner else get_user_menu())
