from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from database import load_chat_history, save_chat_message
from handlers.autopilot import publish_post
from services.analytics import get_channel_basic_stats

# Глобальная переменная для хранения статуса авторизации (в рамках сессии)
is_admin_authenticated = False

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    global is_admin_authenticated

    # 1. КОМАНДА АВТОРИЗАЦИИ
    if user_text.strip() == "/blogger maksimkhmelev Maks2708!":
        is_admin_authenticated = True
        await reply_to_message(
            chat_id, message_id, 
            "🔓 **Доступ к управлению каналом разрешен!**\n\n"
            "Теперь ты можешь отдавать мне команды:\n"
            "1. `напиши пост про [тема]` — я сгенерирую и опубликую пост.\n"
            "2. `статистика` — покажу подписчиков и посты.\n"
            "3. `выйти` — закрыть доступ."
        )
        return

    # 2. КОМАНДЫ УПРАВЛЕНИЯ (только если админ)
    if is_admin_authenticated:
        # Команда: Написать пост
        if user_text.lower().startswith("напиши пост"):
            # Извлекаем тему из сообщения (все, что после "напиши пост про")
            topic = user_text[11:].strip()
            if not topic:
                topic = "Свободная тема про ИИ и технологии"
            
            await reply_to_message(chat_id, message_id, f"⏳ Генерирую пост на тему: *{topic}*...")
            
            try:
                text = await publish_post(topic)
                await reply_to_message(chat_id, message_id, f"✅ Пост опубликован в канале!\n\nВот начало:\n{text[:150]}...")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка публикации: {e}")
            return

        # Команда: Статистика
        elif "статистика" in user_text.lower():
            await reply_to_message(chat_id, message_id, "📊 Собираю данные...")
            try:
                stats = await get_channel_basic_stats()
                await reply_to_message(chat_id, message_id, f"👥 Подписчики: {stats.get('subscribers', 0)}\n📝 Всего постов: {stats.get('total_posts', 0)}")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка получения статистики: {e}")
            return

        # Команда: Выйти
        elif user_text.lower() in ["выйти", "logout", "закрыть"]:
            is_admin_authenticated = False
            await reply_to_message(chat_id, message_id, "🔒 Доступ к управлению каналом закрыт. Теперь я просто обычный ассистент.")
            return

    # 3. ОБЫЧНЫЙ ДИАЛОГ (если не админ или просто болтаем)
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    
    system_prompt = (
        "Ты — дружелюбный ИИ-ассистент Максима Хмелева. Отвечай кратко, по делу, с эмодзи. "
        "Если пользователь просит тебя опубликовать пост, вежливо скажи, что для этого нужно "
        "ввести секретную команду /blogger."
    )
    
    prompt = f"Контекст диалога:\n{context}\n\nПользователь: {user_text}"
    answer = await generate_text(prompt, system_prompt)
    
    save_chat_message(chat_id, "user", user_text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
