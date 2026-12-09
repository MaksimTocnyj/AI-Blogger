import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_service import reply_to_message, send_message
from services.analytics import get_channel_basic_stats
from handlers.autopilot import publish_post
from persona import MAXIM_PERSONA
from database import (
    create_user, check_user, get_user_data, update_user_field,
    check_subscription, create_ad_request, get_pending_ads, approve_ad,
    load_chat_history, save_chat_message
)

active_sessions = {}
OWNER_USERNAME = "maksimkhmelev"

# --- КНОПКИ ГЛАВНОГО МЕНЮ ---
MENU_BUTTONS = [
    [{"text": "✍️ Создать пост", "callback_data": "/post"}],
    [{"text": "📊 Статистика", "callback_data": "/stat"}, {"text": "⚙️ Админка", "callback_data": "/admin"}],
    [{"text": "💳 Оплатить", "callback_data": "/pay"}, {"text": "📢 Купить рекламу", "callback_data": "/buyads"}]
]
BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]

def extract_username(url: str) -> str:
    """Извлекает @username из ссылки"""
    if "t.me/" in url or "max.ru/" in url: 
        return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id: str, message_id: str, user_text: str, callback_data: str = None):
    # Если нажата кнопка, используем callback_data вместо текста
    text = callback_data if callback_data else user_text.strip()
    current_user = active_sessions.get(chat_id)

    # --- ДОСТУПНО ВСЕМ ---
    if text.lower() == "/info":
        await reply_to_message(chat_id, message_id, "🤖 **AI-Blogger Genius**\n10₽/день. AI-контент, картинки, автопостинг в MAX, TG и VK.", buttons=BACK_BUTTON)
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
            await reply_to_message(chat_id, message_id, f"🔓 Привет, **{parts[1]}**! Выбери действие:", buttons=MENU_BUTTONS)
        return

    if text == "/menu":
        await reply_to_message(chat_id, message_id, "Главное меню:", buttons=MENU_BUTTONS)
        return

    if not current_user:
        if text in ["/pay", "/admin", "/post", "/buyads", "/vk", "/max", "/telegram"]:
            await reply_to_message(chat_id, message_id, "⚠️ Сначала войдите: `/blogger логин пароль`")
            return
        # Если это не команда, общаемся как с ИИ
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    # --- АВТОРИЗОВАННЫЕ ---
    data = get_user_data(current_user)
    role, state = data.get("role", "user"), data.get("state")

    # --- МАШИНА СОСТОЯНИЙ ---
    if state == "waiting_for_topic":
        update_user_field(current_user, "state", "")
        await reply_to_message(chat_id, message_id, "⏳ Генерирую шедевр... (10-15 сек)")
        res = await publish_post(current_user, text)
        await reply_to_message(chat_id, message_id, res if res.startswith("❌") else f"✅ Опубликовано!\n\n{res[:100]}...", buttons=MENU_BUTTONS)
        return
        
    if state == "waiting_for_ad":
        update_user_field(current_user, "state", "")
        create_ad_request(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Заявка отправлена админу!", buttons=MENU_BUTTONS)
        try: 
            await send_message(OWNER_USERNAME, f"🔔 Заявка на рекламу от @{current_user}:\n\n{text}\n\nПроверить: /moderate")
        except: 
            pass
        return

    # --- ОБРАБОТКА КНОПОК И КОМАНД ---
    if text == "/post":
        update_user_field(current_user, "state", "waiting_for_topic")
        await reply_to_message(chat_id, message_id, "✍️ Напиши тему поста следующим сообщением:", buttons=BACK_BUTTON)
        return
        
    if text == "/buyads":
        update_user_field(current_user, "state", "waiting_for_ad")
        await reply_to_message(chat_id, message_id, "📢 Отправь текст твоей рекламы (он добавится в конец всех постов):", buttons=BACK_BUTTON)
        return

    if text == "/myads":
        await reply_to_message(chat_id, message_id, "📂 Твои заявки находятся на модерации. Как только владелец одобрит, они появятся в постах.", buttons=BACK_BUTTON)
        return

    if text == "/moderate" and role in ["owner", "admin"]:
        ads = get_pending_ads()
        if not ads: 
            return await reply_to_message(chat_id, message_id, "📭 Нет заявок.", buttons=BACK_BUTTON)
        for ad_id, user, ad_text in ads:
            btns = [[{"text": "✅ Одобрить", "callback_data": f"/approve_{ad_id}"}, {"text": "❌ Отклонить", "callback_data": f"/reject_{ad_id}"}]]
            await reply_to_message(chat_id, message_id, f"📢 Заявка #{ad_id} от @{user}:\n\n{ad_text}", buttons=btns)
        return
        
    if text.startswith("/approve_") and role in ["owner", "admin"]:
        approve_ad(int(text.split("_")[1]))
        await reply_to_message(chat_id, message_id, "✅ Реклама одобрена и добавлена в ads.txt!", buttons=MENU_BUTTONS)
        return

    if text == "/admin":
        await reply_to_message(chat_id, message_id, 
            f"⚙️ **Админка** (Роль: {role})\n\n"
            "**Привязка каналов:**\n"
            "`/max ссылка_или_ID`\n"
            "`/telegram @username`\n"
            "`/vk ID_группы`\n\n"
            "**Инструменты:**\n"
            "`/smm` - советы от ИИ\n"
            "`/stat` - статистика\n"
            "`/myads` - мои заявки на рекламу", buttons=BACK_BUTTON)
        return

    if text == "/smm":
        ans = await generate_text("Дай 3 гениальных SMM-совета для продвижения Telegram/VK канала.", "Ты топовый маркетолог.")
        await reply_to_message(chat_id, message_id, f"📈 {ans}", buttons=BACK_BUTTON)
        return

    if text == "/stat":
        stats = await get_channel_basic_stats(data.get("channel_id", ""))
        await reply_to_message(chat_id, message_id, f"📊 Подписчики: {stats.get('subscribers')}\nПостов: {stats.get('total_posts')}", buttons=BACK_BUTTON)
        return

    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 Оплата: https://donatty.com/cannon_wot\nВ сообщении укажите: **{current_user}**\n10₽ = 1 день.", buttons=BACK_BUTTON)
        return

    # ==========================================
    # ПРИВЯЗКА КАНАЛОВ
    # ==========================================
    if text.startswith("/max "):
        update_user_field(current_user, "channel_id", extract_username(text.replace("/max ", "")))
        await reply_to_message(chat_id, message_id, "✅ MAX привязан.", buttons=BACK_BUTTON)
        return
        
    if text.startswith("/telegram "):
        update_user_field(current_user, "tg_channel", extract_username(text.replace("/telegram ", "")))
        await reply_to_message(chat_id, message_id, "✅ TG привязан.", buttons=BACK_BUTTON)
        return
        
    if text.startswith("/vk "):
        # Для ВК мы сохраняем ID группы (например, 12345678)
        vk_id = text.replace("/vk ", "").strip()
        update_user_field(current_user, "vk_channel", vk_id)
        await reply_to_message(chat_id, message_id, "✅ VK привязан!", buttons=BACK_BUTTON)
        return
    # ==========================================

    # --- ДИАЛОГ (Если это не команда) ---
    # Используем личную ИИ, если она включена, иначе стандартную
    system_prompt = data.get("ai_prompt") if data.get("ai_mode") == "ai" else f"{MAXIM_PERSONA}\nОтвечай кратко."
    ans = await generate_text(text, system_prompt)
    
    # Сохраняем историю
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    
    await reply_to_message(chat_id, message_id, ans, buttons=BACK_BUTTON)
