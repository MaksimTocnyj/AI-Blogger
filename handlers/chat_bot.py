from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from database import load_chat_history, save_chat_message
from handlers.autopilot import publish_post
from services.analytics import get_channel_basic_stats
from persona import MAXIM_PERSONA

is_admin_authenticated = False

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    global is_admin_authenticated

    if user_text.strip() == "/blogger maksimkhmelev Maks2708!":
        is_admin_authenticated = True
        await reply_to_message(chat_id, message_id, "🔓 **Доступ разрешен!**\nКоманды:\n1. `напиши пост` (я придумаю тему сам)\n2. `напиши пост про [тема]`\n3. `статистика`\n4. `выйти`")
        return

    if is_admin_authenticated:
        if user_text.lower().startswith("напиши пост"):
            # Проверяем, указал ли пользователь тему
            topic = user_text[11:].strip()
            if not topic:
                topic = None # Бот придумает сам
            
            await reply_to_message(chat_id, message_id, "⏳ Генерирую пост...")
            try:
                text = await publish_post(topic)
                await reply_to_message(chat_id, message_id, f"✅ Опубликовано!\n\nНачало:\n{text[:150]}...")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка: {e}")
            return

        elif "статистика" in user_text.lower():
            stats = await get_channel_basic_stats()
            await reply_to_message(chat_id, message_id, f"👥 Подписчики: {stats.get('subscribers')}\n📝 Постов: {stats.get('total_posts')}")
            return

        elif user_text.lower() in ["выйти", "logout"]:
            is_admin_authenticated = False
            await reply_to_message(chat_id, message_id, "🔒 Доступ закрыт.")
            return

    # Обычный диалог
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = f"{MAXIM_PERSONA}\n\nТы общаешься с подписчиком в личке. Отвечай кратко, по делу, с эмодзи."
    prompt = f"Контекст диалога:\n{context}\n\nПользователь: {user_text}"
    
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", user_text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
