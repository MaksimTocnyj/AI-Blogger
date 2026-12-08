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

    # 2. Получаем привязанные каналы
    user_data = get_user_data(username)
    channel_id = user_data.get("channel_id")
    tg_channel = user_data.get("tg_channel")
    
    if not channel_id and not tg_channel:
        return "❌ У вас не привязан ни один канал. Используйте `/addchannelmax` или `/addchanneltg`."

    # 3. Реклама
    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f:
            ads_text = "\n\n---\n" + f.read()

    # 4. Генерация текста
    prompt = f"Напиши пост на тему: {topic}" if topic else "Напиши пост о твоих мыслях и проектах."
    system_prompt = f"{MAXIM_PERSONA}\n\nНапиши короткий пост для канала. Используй эмодзи, хэштеги."
    
    text = await generate_text(prompt, system_prompt)
    final_post = text + ads_text 

    # 5. Публикация и сбор ошибок
    errors = []
    success = False

    if channel_id:
        try:
            await send_message(channel_id, final_post)
            log_post(final_post)
            success = True
        except Exception as e:
            errors.append(f"MAX: {str(e)}")

    if tg_channel:
        try:
            await send_telegram_message(tg_channel, final_post)
            success = True
        except Exception as e:
            errors.append(f"Telegram: {str(e)}")

    # Если вообще никуда не отправилось — возвращаем ошибку, чтобы бот её показал
    if not success:
        error_details = "\n".join(errors)
        return f"❌ Ошибка публикации!\n\nПричина:\n{error_details}"

    return final_post
