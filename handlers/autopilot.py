import os
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from services.telegram_service import send_telegram_message
from persona import MAXIM_PERSONA

async def publish_post(username: str, topic: str = None):
    # 1. Проверка подписки
    if not check_subscription(username):
        return "❌ Ваша подписка истекла или не оплачена. Пополните баланс за 10₽/день (команда /pay)."

    # 2. Получаем привязанные каналы пользователя
    user_data = get_user_data(username)
    channel_id = user_data.get("channel_id")
    tg_channel = user_data.get("tg_channel")
    
    if not channel_id and not tg_channel:
        return "❌ У вас не привязан ни один канал. Используйте `/bind <ID>` для MAX или `/bind_tg <ссылка>` для Telegram."

    # 3. Читаем рекламу из файла
    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f:
            ads_text = "\n\n---\n" + f.read()

    # 4. Генерируем пост
    prompt = f"Напиши пост на тему: {topic}" if topic else "Напиши пост о твоих мыслях и проектах."
    system_prompt = f"{MAXIM_PERSONA}\n\nНапиши короткий пост для канала. Используй эмодзи, хэштеги."
    
    text = await generate_text(prompt, system_prompt)
    final_post = text + ads_text # Склеиваем пост и рекламу

    # 5. Публикуем в MAX (если канал привязан)
    if channel_id:
        try:
            result = await send_message(channel_id, final_post)
            # Логируем пост (для статистики)
            msg_id = result.get("message_id") if isinstance(result, dict) else None
            log_post(final_post, msg_id)
        except Exception as e:
            print(f"❌ Ошибка публикации в MAX: {e}")

    # 6. Публикуем в Telegram (если канал привязан)
    if tg_channel:
        try:
            await send_telegram_message(tg_channel, final_post)
        except Exception as e:
            print(f"❌ Ошибка публикации в Telegram: {e}")

    return final_post
