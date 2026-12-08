from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from database import (
    create_user, check_user, load_chat_history, save_chat_message,
    bind_channel, check_subscription, get_user_data
)
from handlers.autopilot import publish_post
from services.analytics import get_channel_basic_stats
from persona import MAXIM_PERSONA

active_sessions = {}

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    text = user_text.strip()

    if text.startswith("/newblogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if create_user(username, password):
                await reply_to_message(chat_id, message_id, f"✅ Пользователь **{username}** зарегистрирован!\nВам доступно 7 дней бесплатного периода.")
            else:
                await reply_to_message(chat_id, message_id, f"❌ Логин **{username}** уже занят.")
        return

    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if check_user(username, password):
                active_sessions[chat_id] = username
                # Проверяем канал
                user_data = get_user_data(username)
                channel_msg = f"Ваш канал: `{user_data.get('channel_id')}`" if user_data.get('channel_id') else "⚠️ Канал не привязан. Введите `/bind ID_вашего_канала`"
                
                await reply_to_message(chat_id, message_id, f"🔓 **Добро пожаловать, {username}!**\n{channel_msg}\n\n1. `напиши пост [тема]`\n2. `/bind ID_канала`\n3. `статистика`\n4. `выйти`")
            else:
                await reply_to_message(chat_id, message_id, "❌ Неверный логин или пароль.")
        return

    current_user = active_sessions.get(chat_id)
    
    if current_user:
        if text.startswith("/bind "):
            channel_id = text.split()[1]
            if channel_id.startswith("-"):
                bind_channel(current_user, channel_id)
                await reply_to_message(chat_id, message_id, f"✅ Канал `{channel_id}` успешно привязан!")
            else:
                await reply_to_message(chat_id, message_id, "❌ ID канала должен начинаться с минуса.")
            return

        if text.lower().startswith("напиши пост"):
            topic = text[11:].strip() or None
            await reply_to_message(chat_id, message_id, "⏳ Генерирую пост (проверяю подписку и добавляю рекламу)...")
            try:
                result_text = await publish_post(current_user, topic)
                if result_text.startswith("❌"):
                    await reply_to_message(chat_id, message_id, result_text)
                else:
                    await reply_to_message(chat_id, message_id, f"✅ Опубликовано!\n\nНачало:\n{result_text[:150]}...")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка: {e}")
            return

        if "статистика" in text.lower():
            # Берем ID канала из базы, а не из конфига
            user_data = get_user_data(current_user)
            channel_id = user_data.get("channel_id")
            if not channel_id:
                await reply_to_message(chat_id, message_id, "❌ Сначала привяжите канал!")
                return
            stats = await get_channel_basic_stats(channel_id) # Передаем ID
            await reply_to_message(chat_id, message_id, f"👥 Подписчики: {stats.get('subscribers')}\n📝 Постов: {stats.get('total_posts')}")
            return

        elif text.lower() in ["выйти", "logout"]:
            del active_sessions[chat_id]
            await reply_to_message(chat_id, message_id, "🔒 Вы вышли.")
            return

    # Обычный диалог
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = f"{MAXIM_PERSONA}\n\nОтвечай кратко, по делу."
    prompt = f"Контекст:\n{context}\n\nПользователь: {text}"
    
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
