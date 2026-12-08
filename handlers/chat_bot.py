from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from database import (
    create_user, check_user, load_chat_history, save_chat_message
)
from handlers.autopilot import publish_post
from services.analytics import get_channel_basic_stats
from persona import MAXIM_PERSONA

# Словарь для хранения того, кто сейчас авторизован в чате (chat_id -> username)
active_sessions = {}

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    text = user_text.strip()

    # --- 1. РЕГИСТРАЦИЯ ---
    if text.startswith("/newblogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if create_user(username, password):
                await reply_to_message(chat_id, message_id, f"✅ Пользователь **{username}** успешно зарегистрирован!\nТеперь войдите через `/blogger {username} {password}`.")
            else:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка: Логин **{username}** уже занят. Придумайте другой.")
        else:
            await reply_to_message(chat_id, message_id, "❌ Формат: `/newblogger логин пароль`")
        return

    # --- 2. АВТОРИЗАЦИЯ ---
    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if check_user(username, password):
                active_sessions[chat_id] = username
                await reply_to_message(chat_id, message_id, f"🔓 **Доступ разрешен!**\nДобро пожаловать, {username}.\n\nДоступные команды:\n1. `напиши пост` / `напиши пост про [тема]`\n2. `статистика`\n3. `выйти`")
            else:
                await reply_to_message(chat_id, message_id, "❌ Неверный логин или пароль.")
        else:
            await reply_to_message(chat_id, message_id, "❌ Формат: `/blogger логин пароль`")
        return

    # --- 3. ПРОВЕРКА, АВТОРИЗОВАН ЛИ ПОЛЬЗОВАТЕЛЬ ---
    current_user = active_sessions.get(chat_id)
    
    if current_user:
        if text.lower().startswith("напиши пост"):
            topic = text[11:].strip() or None
            await reply_to_message(chat_id, message_id, f"⏳ Генерирую пост от лица {current_user}...")
            try:
                # Пока используем заглушку из config.py для канала, но в будущем будем брать channel_id из БД для current_user
                post_text = await publish_post(topic)
                await reply_to_message(chat_id, message_id, f"✅ Опубликовано!\n\nНачало:\n{post_text[:150]}...")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка: {e}")
            return

        elif "статистика" in text.lower():
            stats = await get_channel_basic_stats()
            await reply_to_message(chat_id, message_id, f"👥 Подписчики: {stats.get('subscribers')}\n📝 Постов: {stats.get('total_posts')}")
            return

        elif text.lower() in ["выйти", "logout"]:
            del active_sessions[chat_id]
            await reply_to_message(chat_id, message_id, "🔒 Вы вышли из аккаунта. Доступ к управлению закрыт.")
            return

    # --- 4. ОБЫЧНЫЙ ДИАЛОГ (Если не админ или просто болтаем) ---
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = f"{MAXIM_PERSONA}\n\nТы общаешься с подписчиком в личке. Отвечай кратко, по делу, с эмодзи."
    prompt = f"Контекст диалога:\n{context}\n\nПользователь: {text}"
    
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
