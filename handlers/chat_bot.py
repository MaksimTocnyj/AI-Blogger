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

# --- ДИНАМИЧЕСКИЕ КНОПКИ ---
def get_menu_buttons(role: str):
    """Показывает кнопку Админки только владельцу и админам"""
    buttons = [
        [{"text": "✍️ Создать пост", "callback_data": "/post"}],
        [{"text": "📊 Статистика", "callback_data": "/stat"}]
    ]
    
    # Если роль позволяет - добавляем кнопку Админки
    if role in ["owner", "admin"]:
        buttons[1].append({"text": "⚙️ Админка", "callback_data": "/admin"})
        
    buttons.append([
        {"text": "💳 Оплатить", "callback_data": "/pay"},
        {"text": "📢 Купить рекламу", "callback_data": "/buyads"}
    ])
    return buttons

BACK_BUTTON = [[{"text": "⬅️ В меню", "callback_data": "/menu"}]]

def extract_username(url: str) -> str:
    if "t.me/" in url or "max.ru/" in url: 
        return "@" + url.split("/")[-1].split("?")[0].strip().replace("@", "")
    return url if url.startswith(("@", "-")) else "@" + url

async def handle_user_message(chat_id: str, message_id: str, user_text: str, callback_data: str = None):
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
            role = get_user_data(parts[1]).get("role", "user")
            await reply_to_message(chat_id, message_id, f"🔓 Привет, **{parts[1]}**! Выбери действие:", buttons=get_menu_buttons(role))
        return

    if text == "/menu":
        role = get_user_data(current_user).get("role", "user") if current_user else "user"
        await reply_to_message(chat_id, message_id, "Главное меню:", buttons=get_menu_buttons(role))
        return

    if not current_user:
        if text in ["/pay", "/admin", "/post", "/buyads", "/vk", "/max", "/telegram"]:
            await reply_to_message(chat_id, message_id, "⚠️ Сначала войдите: `/blogger логин пароль`")
            return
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
        await reply_to_message(chat_id, message_id, res if res.startswith("❌") else f"✅ Опубликовано!\n\n{res[:100]}...", buttons=get_menu_buttons(role))
        return
        
    if state == "waiting_for_ad":
        update_user_field(current_user, "state", "")
        create_ad_request(current_user, text)
        await reply_to_message(chat_id, message_id, "✅ Заявка отправлена админу!", buttons=get_menu_buttons(role))
        try: 
            await send_message(OWNER_USERNAME, f"🔔 Заявка на рекламу от @{current_user}:\n\n{text}\n\nПроверить: /moderate")
        except: pass
        return

    # --- КОМАНДЫ ---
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

    if text == "/pay":
        await reply_to_message(chat_id, message_id, f"💳 Оплата: https://donatty.com/cannon_wot\nВ сообщении укажите: **{current_user}**\n10₽ = 1 день.", buttons=BACK_BUTTON)
        return

    if text == "/stat":
        stats = await get_channel_basic_stats(data.get("channel_id", ""))
        await reply_to_message(chat_id, message_id, f"📊 Подписчики: {stats.get('subscribers')}\nПостов: {stats.get('total_posts')}", buttons=BACK_BUTTON)
        return

    # ==========================================
    # КОМАНДЫ ТОЛЬКО ДЛЯ АДМИНОВ И ВЛАДЕЛЬЦА (ЗАЩИТА)
    # ==========================================
    if text == "/admin":
        if role not in ["owner", "admin"]:
            await reply_to_message(chat_id, message_id, "❌ У вас нет прав для этой команды.", buttons=BACK_BUTTON)
            return
            
        await reply_to_message(chat_id, message_id, 
            f"⚙️ **Админка** (Роль: {role})\n\n"
            "**Привязка каналов:**\n"
            "`/max ссылка_или_ID`\n"
            "`/telegram @username`\n"
            "`/vk ID_группы`\n\n"
            "**Инструменты:**\n"
            "`/smm` - советы от ИИ\n"
            "`/stat` - статистика\n"
            "`/myads` - мои заявки на рекламу\n\n"
            "👑 **Для админов:**\n"
            "`/moderate` - проверить рекламу\n"
            "`/addmoder логин` - выдать админку", buttons=BACK_BUTTON)
        return

    if text == "/smm":
        ans = await generate_text("Дай 3 гениальных SMM-совета для продвижения Telegram/VK канала.", "Ты топовый маркетолог.")
        await reply_to_message(chat_id, message_id, f"📈 {ans}", buttons=BACK_BUTTON)
        return

    if text == "/moderate":
        if role not in ["owner", "admin"]: return
        ads = get_pending_ads()
        if not ads: 
            return await reply_to_message(chat_id, message_id, "📭 Нет заявок.", buttons=BACK_BUTTON)
        for ad_id, user, ad_text in ads:
            btns = [[{"text": "✅ Одобрить", "callback_data": f"/approve_{ad_id}"}, {"text": "❌ Отклонить", "callback_data": f"/reject_{ad_id}"}]]
            await reply_to_message(chat_id, message_id, f"📢 Заявка #{ad_id} от @{user}:\n\n{ad_text}", buttons=btns)
        return
        
    if text.startswith("/approve_"):
        if role not in ["owner", "admin"]: return
        approve_ad(int(text.split("_")[1]))
        await reply_to_message(chat_id, message_id, "✅ Реклама одобрена и добавлена в ads.txt!", buttons=get_menu_buttons(role))
        return

    if text.startswith("/addmoder "):
        if role != "owner": 
            await reply_to_message(chat_id, message_id, "❌ Только владелец может выдавать админку.", buttons=BACK_BUTTON)
            return
        target_user = text.replace("/addmoder ", "").strip()
        update_user_field(target_user, "role", "admin")
        await reply_to_message(chat_id, message_id, f"👑 Пользователь {target_user} теперь админ!", buttons=BACK_BUTTON)
        return

    # ==========================================
    # ПРИВЯЗКА КАНАЛОВ
    # ==========================================
    if text.startswith("/max "):
        update_user_field(current_user, "channel_id", extract_username(text.replace("/max ", "")))
        await reply_to_message(chat_id, message_id, "✅ MAX привязан.", buttons=get_menu_buttons(role))
        return
        
    if text.startswith("/telegram "):
        update_user_field(current_user, "tg_channel", extract_username(text.replace("/telegram ", "")))
        await reply_to_message(chat_id, message_id, "✅ TG привязан.", buttons=get_menu_buttons(role))
        return
        
    if text.startswith("/vk "):
        raw_vk = text.replace("/vk ", "").strip()
        vk_digits = ''.join(filter(str.isdigit, raw_vk))
        if not vk_digits:
            await reply_to_message(chat_id, message_id, "❌ Неверный формат. Отправь `/vk 240076206` или ссылку.", buttons=BACK_BUTTON)
            return
        update_user_field(current_user, "vk_channel", vk_digits)
        await reply_to_message(chat_id, message_id, f"✅ VK привязан! (ID: {vk_digits})", buttons=get_menu_buttons(role))
        return

    # --- ДИАЛОГ ---
    system_prompt = data.get("ai_prompt") if data.get("ai_mode") == "ai" else f"{MAXIM_PERSONA}\nОтвечай кратко."
    ans = await generate_text(text, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans, buttons=get_menu_buttons(role))
