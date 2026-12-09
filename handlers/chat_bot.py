import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_ai import generate_max_ai_response
from services.max_service import reply_to_message, send_message
from handlers.autopilot import generate_post_content, execute_publish
from persona import MAXIM_PERSONA
from database import *
from config import OWNER_CHAT_ID # 👈 Импортируем ID

active_sessions = {}
pending_posts = {} 
OWNER_USERNAME = "maksimkhmelev"

def get_owner_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "🧠 Max AI", "callback_data": "/ai"}, {"text": "🤖 GigaChat", "callback_data": "/giga"}],
        [{"text": "⚙️ Обучить Max AI", "callback_data": "/train"}, {"text": "📈 SMM", "callback_data": "/smm"}],
        [{"text": "🎯 Цель", "callback_data": "/goal"}, {"text": "🕒 Время", "callback_data": "/time"}, {"text": "🌍 Часовой пояс", "callback_data": "/timezone"}],
        [{"text": "🔗 Привязать каналы", "callback_data": "/bind"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "👁 Посмотреть рекламу", "callback_data": "/viewads"}],
        [{"text": "📢 Купить рекламу", "callback_data": "/buyads"}, {"text": "💡 Сгенерировать рекламу", "callback_data": "/adstext"}],
        [{"text": "📣 Рассылка", "callback_data": "/broadcast"}, {"text": "🆘 Поддержка", "callback_data": "/support"}],
        [{"text": "🛡 Тикеты", "callback_data": "/tickets"}, {"text": "👑 Выдать админку", "callback_data": "/addmoder"}]
    ]

def get_user_menu():
    return [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "👁 Посмотреть рекламу", "callback_data": "/viewads"}],
        [{"text": "📢 Купить рекламу", "callback_data": "/buyads"}, {"text": "🆘 Поддержка", "callback_data": "/support"}],
        [{"text": "💳 Оплатить", "callback_data": "/pay"}]
    ]

BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]
BIND_MENU = [[{"text": "MAX", "callback_data": "/bind_max"}, {"text": "TG", "callback_data": "/bind_tg"}, {"text": "VK", "callback_data": "/bind_vk"}], BACK_BUTTON]
PREVIEW_BUTTONS = [[{"text": "✅ Опубликовать", "callback_data": "/approve_post"}, {"text": "🔄 Перегенерировать", "callback_data": "/regen_post"}], BACK_BUTTON]

def extract_username(url):
    if "t.me/" in url or "max.ru/" in url: return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id: str, message_id: str, user_text: str = None, callback_data: str = None):
    if not chat_id or str(chat_id) == "None": return
    text = callback_data if callback_data else (user_text or "").strip()
    if not text: return

    current_user = active_sessions.get(str(chat_id))

    # --- ДОСТУПНО ВСЕМ ---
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
            active_sessions[str(chat_id)] = parts[1]
            role = get_user_data(parts[1]).get("role", "user")
            await reply_to_message(chat_id, message_id, f"🔓 Привет, **{parts[1]}**!", buttons=get_owner_menu() if role=="owner" else get_user_menu())
        return

    if text == "/menu" and current_user:
        role = get_user_data(current_user).get("role", "user")
        await reply_to_message(chat_id, message_id, "Главное меню:", buttons=get_owner_menu() if role=="owner" else get_user_menu())
        return

    # --- ЗАЩИТА ОТ НЕАВТОРИЗОВАННЫХ ---
    if not current_user:
        if text.startswith("/"):
            await reply_to_message(chat_id, message_id, "⚠️ Вы не авторизованы или сессия сброшена.\nВойдите снова: `/blogger логин пароль`")
            return
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    # --- АВТОРИЗОВАННЫЕ ---
    data = get_user_data(current_user)
    role = data.get("role", "user")
    state = data.get("state") or ""
    is_owner = (role == "owner")

    if text.startswith("/"):
        update_user_field(current_user, "state", "")
        state = ""

    # --- МАШИНА СОСТОЯНИЙ ---
    if state == "waiting_for_topic":
        update_user_field(current_user, "state", "")
        await reply_to_message(chat_id, message_id, "⏳ Генерирую предпросмотр...")
        gen_text, img_url = await generate_post_content(current_user, text)
        if gen_text.startswith("❌"):
            await reply_to_message(chat_id, message_id, gen_text, buttons=get_owner_menu() if is_owner else get_user_menu())
            return
        pending_posts[str(chat_id)] = {"text": gen_text, "img": img_url, "topic": text}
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
        create_support_ticket(current_user, chat_id, text)
        await reply_to_message(chat_id, message_id, "✅ Обращение отправлено! Мы скоро ответим.", buttons=get_owner_menu() if is_owner else get_user_menu())
        try: 
            # 👇 ОТПРАВЛЯЕМ НА OWNER_CHAT_ID (числовой ID) вместо логина
            await send_message(OWNER_CHAT_ID, f"🆘 Новый тикет от @{current_user}:\n\n{text}\n\nЗайди в /tickets, чтобы ответить.")
        except Exception as e: 
            print(f"Ошибка уведомления: {e}")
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
        
    if state == "waiting_for_timezone":
        update_user_field(current_user, "state", "")
        update_user_field(current_user, "timezone", text)
        await reply_to_message(chat_id, message_id, f"🌍 Часовой пояс обновлен (UTC+{text})", buttons=get_owner_menu())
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

    if state == "waiting_for_ad":
        update_user_field(current_user, "state", "")
        create_ad_request(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Заявка на рекламу отправлена!", buttons=get_owner_menu() if is_owner else get_user_menu())
        try: 
            await send_message(OWNER_CHAT_ID, f"🔔 Заявка на рекламу от @{current_user}:\n\n{text}\n\nЗайди в /moderate")
        except: pass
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

    if state.startswith("waiting_for_ticket_reply_"):
        t_id = int(state.split("_")[-1])
        update_user_field(current_user, "state", "")
        tickets = get_open_support_tickets()
        target_chat_id = None
        for t in tickets:
            if t[0] == t_id: target_chat_id = t[2]
        if target_chat_id:
            await send_message(target_chat_id, f"📩 **Ответ от поддержки (тикет #{t_id}):**\n\n{text}")
            close_support_ticket(t_id)
            await reply_to_message(chat_id, message_id, "✅ Ответ отправлен, тикет закрыт!", buttons=get_owner_menu())
        else:
            await reply_to_message(chat_id, message_id, "❌ Ошибка: тикет не найден.", buttons=get_owner_menu())
        return

    # --- КНОПКИ ПОСТОВ ---
    if text == "/approve_post" and str(chat_id) in pending_posts:
        post_data = pending_posts[str(chat_id)]
        await reply_to_message(chat_id, message_id, "⏳ Публикую...")
        success = await execute_publish(current_user, post_data["text"], post_data["img"])
        msg = "✅ Пост успешно опубликован!" if success else "❌ Ошибка (каналы не привязаны или бот не админ)."
        await reply_to_message(chat_id, message_id, msg, buttons=get_owner_menu() if is_owner else get_user_menu())
        del pending_posts[str(chat_id)]
        return
        
    if text == "/regen_post" and str(chat_id) in pending_posts:
        topic = pending_posts[str(chat_id)]["topic"]
        await reply_to_message(chat_id, message_id, "🔄 Перегенерирую...")
        gen_text, img_url = await generate_post_content(current_user, topic)
        pending_posts[str(chat_id)] = {"text": gen_text, "img": img_url, "topic": topic}
        await reply_to_message(chat_id, message_id, f"🖼️ [Картинка]({img_url})\n\n{gen_text}\n\n---\n**Публикуем?**", buttons=PREVIEW_BUTTONS)
        return

    # --- КОМАНДЫ ---
    if text == "/post":
        update_user_field(current_user, "state", "waiting_for_topic")
        await reply_to_message(chat_id, message_id, "✍️ Напиши тему поста:", buttons=BACK_BUTTON)
        return
        
    if text == "/viewads":
        ads_text = "Реклама пока не добавлена. Купите рекламу, чтобы она появилась в постах!"
        if os.path.exists("ads.txt"):
            with open("ads.txt", "r", encoding="utf-8") as f: 
                ads_text = f.read()
        await reply_to_message(chat_id, message_id, f"👁 **Текущая реклама в постах:**\n\n{ads_text}", buttons=BACK_BUTTON)
        return

    if text == "/buyads":
        update_user_field(current_user, "state", "waiting_for_ad")
        await reply_to_message(chat_id, message_id, "📢 Отправь текст твоей рекламы (он будет добавлен в конец всех твоих постов):", buttons=BACK_BUTTON)
        return
        
    if text == "/adstext":
        await reply_to_message(chat_id, message_id, "⏳ Генерирую продающий рекламный текст...")
        ans = await generate_text("Напиши короткий, продающий и вирусный рекламный текст для продвижения канала.", "Ты топовый копирайтер.")
        await reply_to_message(chat_id, message_id, f"💡 **Твой рекламный текст:**\n\n{ans}", buttons=BACK_BUTTON)
        return

    if text == "/support":
        update_user_field(current_user, "state", "waiting_for_support")
        await reply_to_message(chat_id, message_id, "🆘 Опиши проблему одним сообщением:", buttons=BACK_BUTTON)
        return
    if text == "/broadcast" and is_owner:
        update_user_field(current_user, "state", "waiting_for_broadcast")
        await reply_to_message(chat_id, message_id, "📣 Напиши текст для рассылки ВСЕМ:", buttons=BACK_BUTTON)
        return
    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 https://donatty.com/cannon_wot\nСообщение: **{current_user}**", buttons=BACK_BUTTON)
        return
    if text == "/stat":
        stats = load_stats()
        await reply_to_message(chat_id, message_id, f"📊 Постов: {stats.get('total_posts', 0)}", buttons=BACK_BUTTON)
        return
        
    if is_owner:
        if text == "/ai":
            update_user_field(current_user, "ai_mode", "ai")
            await reply_to_message(chat_id, message_id, "🧠 Max AI включена.", buttons=get_owner_menu())
            return
        if text == "/giga":
            update_user_field(current_user, "ai_mode", "giga")
            await reply_to_message(chat_id, message_id, "🤖 GigaChat включен.", buttons=get_owner_menu())
            return
        if text == "/train":
            update_user_field(current_user, "state", "waiting_for_ai_rule")
            await reply_to_message(chat_id, message_id, "📝 Отправь правило для обучения:", buttons=BACK_BUTTON)
            return
        if text == "/tickets":
            tickets = get_open_support_tickets()
            if not tickets: return await reply_to_message(chat_id, message_id, "📭 Тикетов нет.", buttons=get_owner_menu())
            for t_id, user, u_chat, msg in tickets:
                btns = [[{"text": "💬 Ответить", "callback_data": f"/reply_ticket_{t_id}"}, {"text": "❌ Закрыть", "callback_data": f"/close_ticket_{t_id}"}]]
                await reply_to_message(chat_id, message_id, f"🆘 Тикет #{t_id} от @{user}:\n\n{msg}", buttons=btns)
            return
        if text.startswith("/reply_ticket_"):
            t_id = text.split("_")[-1]
            update_user_field(current_user, "state", f"waiting_for_ticket_reply_{t_id}")
            await reply_to_message(chat_id, message_id, f"✍️ Напиши ответ для тикета #{t_id}:", buttons=BACK_BUTTON)
            return
        if text.startswith("/close_ticket_"):
            close_support_ticket(int(text.split("_")[-1]))
            await reply_to_message(chat_id, message_id, "✅ Тикет закрыт.", buttons=get_owner_menu())
            return
        if text == "/timezone":
            update_user_field(current_user, "state", "waiting_for_timezone")
            await reply_to_message(chat_id, message_id, "🌍 Напиши свой часовой пояс (например: `3`):", buttons=BACK_BUTTON)
            return
        if text == "/goal":
            update_user_field(current_user, "state", "waiting_for_goal")
            await reply_to_message(chat_id, message_id, "🎯 Напиши цель:", buttons=BACK_BUTTON)
            return
        if text == "/time":
            update_user_field(current_user, "state", "waiting_for_time")
            await reply_to_message(chat_id, message_id, "🕒 Напиши время (например: `09:00,18:00`):", buttons=BACK_BUTTON)
            return
        if text == "/bind":
            await reply_to_message(chat_id, message_id, "Выбери канал:", buttons=BIND_MENU)
            return
        if text == "/bind_max":
            update_user_field(current_user, "state", "waiting_for_bind_max"); await reply_to_message(chat_id, message_id, "Ссылка/ID MAX:", buttons=BACK_BUTTON); return
        if text == "/bind_tg":
            update_user_field(current_user, "state", "waiting_for_bind_tg"); await reply_to_message(chat_id, message_id, "@username TG:", buttons=BACK_BUTTON); return
        if text == "/bind_vk":
            update_user_field(current_user, "state", "waiting_for_bind_vk"); await reply_to_message(chat_id, message_id, "ID группы VK:", buttons=BACK_BUTTON); return

    # --- ДИАЛОГ ---
    if data.get("ai_mode") == "ai":
        ans = await generate_max_ai_response(current_user, text)
    else:
        ans = await generate_text(text, f"{MAXIM_PERSONA}\nОтвечай кратко.")
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans, buttons=get_owner_menu() if is_owner else get_user_menu())
