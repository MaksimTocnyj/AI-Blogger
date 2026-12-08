import os
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from persona import MAXIM_PERSONA

async def publish_post(username: str, topic: str = None):
    # 1. Проверка подписки
    if not check_subscription(username):
        return "❌ Ваша подписка истекла или не оплачена. Продлите подписку за 1500₽/мес."

    # 2. Получаем канал пользователя
    user_data = get_user_data(username)
    channel_id = user_data.get("channel_id")
    if not channel_id:
        return "❌ У вас не привязан канал. Используйте команду `/bind <ID_канала>`."

    # 3. Читаем рекламу из файла
    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f:
            ads_text = "\n\n---\n" + f.read()

    # 4. Генерируем пост
    prompt = f"Напиши пост на тему: {topic}" if topic else "Напиши пост о твоих мыслях и проектах."
    system_prompt = f"{MAXIM_PERSONA}\n\nНапиши короткий пост для канала в MAX. Используй эмодзи, хэштеги."
    
    text = await generate_text(prompt, system_prompt)
    final_post = text + ads_text # Склеиваем пост и рекламу

    # 5. Публикуем и логируем
    result = await send_message(channel_id, final_post)
    log_post(final_post, result.get("message_id"))
    
    return final_post
