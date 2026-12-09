import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_ai import generate_max_ai_response
from services.max_service import reply_to_message, send_message
from handlers.autopilot import generate_post_content, execute_publish
from persona import MAXIM_PERSONA
from database import *

active_sessions = {}
pending_posts = {} # Временное хранилище сгенерированных постов {chat_id: (text, img_url)}
OWNER_USERNAME = "maksimkhmelev"

def get_owner_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "🧠 Max AI", "callback_data": "/ai"}, {"text": "🤖 GigaChat", "callback_data": "/giga"}],
        [{"text": "⚙️ Обучить Max AI", "callback_data": "/train"}, {"text": "📈 SMM", "callback_data": "/smm"}],
        [{"text": "🎯 Цель", "callback_data": "/goal"}, {"text": "🕒 Время", "callback_data": "/time"}],
        [{"text": "🔗 Привязать каналы", "callback_data": "/bind"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "🆘 Поддержка", "callback_data": "/support"}, {"text": "📣 Рассылка", "callback_data": "/broadcast"}],
        [{"text": "👑 Выдать админку", "callback_data": "/addmoder"}, {"text": "🛡 Тикеты", "callback_data": "/tickets"}]
    ]

def get_user_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "📢 Реклама", "callback_data": "/buyads"}],
        [{"text": "💳 Оплатить", "callback_data": "/pay"}, {"text": "🆘 Поддержка", "callback_data": "/support"}]
    ]

BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]
BIND_MENU = [[{"text": "MAX", "callback_data": "/bind_max"}, {"text": "TG", "callback_data": "/bind_tg"}, {"text": "VK", "callback_data": "/bind_vk"}], BACK_BUTTON]
PREVIEW_BUTTONS = [
    [{"text": "✅ Опубликовать", "callback_data": "/approve_post"}, {"text": "🔄 Перегенерировать", "callback_data": "/regen_post"}],
    BACK_BUTTON
]

def extract_username(url):
    if "t.me/" in url or "max.ru/" in url: return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id, message_id, user_text, callback_data=None):
    text = callback_data if callback_data else user_text.strip()
    current_user = active_sessions.get(chat_id)

    if text.lower() == "/start" and not current_user:
        await reply_to_message(chat_id, message_id, "👋 Привет! Я AI-Blogger.\nВойди: `/blogger логин пароль`\nИли: `/newblogger логин пароль`")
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

    if not current_user:
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    data = get_user_data(current_user)
    role, state = data.get("role", "user"), data.get("state")
    is_owner = (role == "owner")

    # --- ОБРАБОТКА СОСТОЯНИЙ (ОЖИДАНИЕ ВВОДА) ---
    if state == "waiting_for_topic":
        update_user_field(current_user, "state", "")
        await reply_to_message(chat_id, message_id, "⏳ Генерирую предпросмотр...")
        
        # Генерируем, но не публикуем
        gen_text, img_url = await generate_post_content(current_user, text)
        if gen_text.startswith("❌"):
            await reply_to_message(chat_id, message_id, gen_text, buttons=get_owner_menu() if is_owner else get_user_menu())
            return
            
        pending_posts[chat_id] = {"text": gen_text, "img": img_url, "topic": text}
        
        # Показываем предпросмотр
        preview_msg = f"🖼️ [Картинка]({img_url})\n\n{gen_text}\n\n---\n**Это предпросмотр. Публикуем?**"
        await reply_to_message(chat_id, message_id, preview_msg, buttons=PREVIEW_BUTTONS)
        return

    if state == "waiting_for_ai_rule":
        update_user_field(current_user, "state", "")
        old_prompt = data.get("ai_prompt") or ""
        update_user_field(current_user, "ai_prompt", f"{old_prompt}\n- {text}".strip())
        await reply_to_message(chat_id, message_id, f"🧠 Max AI обучилась правилу:\n_{text}_", buttons=get_owner_menu())
        return
        
    if state == "waiting_for_support":
        update_user_field(current_user, "state", "")
        create_support_ticket(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Твое обращение отправлено в поддержку! Мы скоро ответим.", buttons=get_owner_menu() if is_owner else get_user_menu())
        try: await send_message(OWNER_USERNAME, f"🆘 Новый тикет от @{current_user}:\n\n{text}\n\nОтветить: /tickets")
        except: pass
        return

    if state == "waiting_for_broadcast" and is_owner:
        update_user_field(current_user, "state", "")
        users = get_all_active_users()
        count = 0
        for u in users:
            try: await send_message(u, f"📣 **Сообщение от администрации:**\n\n{text}"); count += 1
            except: pass
        await reply_to_message(chat_id, message_id, f"✅ Рассылка завершена. Отправлено {count} юзерам.", buttons=get_owner_menu())
        return

    # --- ДЕЙСТВИЯ С ПОСТОМ ---
    if text == "/approve_post":
        if chat_id in pending_posts:
            post_data = pending_posts[chat_id]
            await reply_to_message(chat_id, message_id, "⏳ Публикую во все каналы...")
            success = await execute_publish(current_user, post_data["text"], post_data["img"])
            if success:
                await reply_to_message(chat_id, message_id, "✅ Пост успешно опубликован!", buttons=get_owner_menu() if is_owner else get_user_menu())
            else:
                await reply_to_message(chat_id, message_id, "❌ Ошибка публикации (каналы не привязаны или бот не админ).", buttons=get_owner_menu() if is_owner else get_user_menu())
            del pending_posts[chat_id]
        return
        
    if text == "/regen_post":
        if chat_id in pending_posts:
            topic = pending_posts[chat_id]["topic"]
            await reply_to_message(chat_id, message_id, "🔄 Перегенерирую...")
            gen_text, img_url = await generate_post_content(current_user, topic)
            pending_posts[chat_id] = {"text": gen_text, "img": img_url, "topic": topic}
            await reply_to_message(chat_id, message_id, f"🖼️ [Картинка]({img_url})\n\n{gen_text}\n\n---\n**Это предпросмотр. Публикуем?**", buttons=PREVIEW_BUTTONS)
        return

    # --- ВЫЗОВ КОМАНД ---
    if text == "/post":
        update_user_field(current_user, "state", "waiting_for_topic")
        await reply_to_message(chat_id, message_id, "✍️ Напиши тему поста:", buttons=BACK_BUTTON)
        return
    if text == "/support":
        update_user_field(current_user, "state", "waiting_for_support")
        await reply_to_message(chat_id, message_id, "🆘 Опиши свою проблему или вопрос одним сообщением:", buttons=BACK_BUTTON)
        return
    if text == "/broadcast" and is_owner:
        update_user_field(current_user, "state", "waiting_for_broadcast")
        await reply_to_message(chat_id, message_id, "📣 Напиши текст для рассылки ВСЕМ пользователям бота:", buttons=BACK_BUTTON)
        return
    if text == "/tickets" and is_owner:
        tickets = get_open_support_tickets()
        if not tickets: return await reply_to_message(chat_id, message_id, "📭 Открытых тикетов нет.", buttons=get_owner_menu())
        for t_id, user, msg in tickets:
            btns = [[{"text": "✅ Закрыть тикет", "callback_data": f"/close_ticket_{t_id}"}]]
            await reply_to_message(chat_id, message_id, f"🆘 Тикет #{t_id} от @{user}:\n\n{msg}", buttons=btns)
        return
    if text.startswith("/close_ticket_") and is_owner:
        close_support_ticket(int(text.split("_")[-1]))
        await reply_to_message(chat_id, message_id, "✅ Тикет закрыт.", buttons=get_owner_menu())
        return

    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 https://donatty.com/cannon_wot\nСообщение: **{current_user}**", buttons=BACK_BUTTON)
        return
    if text == "/stat":
        stats = load_stats()
        await reply_to_message(chat_id, message_id, f"📊 Постов сгенерировано: {stats.get('total_posts', 0)}", buttons=BACK_BUTTON)
        return

    # --- ДИАЛОГ ---
    if data.get("ai_mode") == "ai":
        ans = await generate_max_ai_response(current_user, text)
    else:
        ans = await generate_text(text, f"{MAXIM_PERSONA}\nОтвечай кратко.")
    
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans, buttons=get_owner_menu() if is_owner else get_user_menu())
