import os
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from services.telegram_service import send_telegram_message
from persona import MAXIM_PERSONA

async def publish_post(username: str, topic: str = None):
    if not check_subscription(username):
        return "❌ Ваша подписка истекла или не оплачена."

    user_data = get_user_data(username)
    channel_id = user_data.get("channel_id")
    tg_channel = user_data.get("tg_channel")
    vk_channel = user_data.get("vk_channel")
    
    if not channel_id and not tg_channel and not vk_channel:
        return "❌ У вас не привязан ни один канал."

    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f:
            ads_text = "\n\n---\n" + f.read()

    # Если это команда /promt (вирусный пост для привлечения подписчиков)
    if topic and "ВИРУСНЫЙ" in topic:
        prompt = (
            "Напиши максимально вирусный, цепляющий пост. "
            "Используй интригующий заголовок, неожиданные факты или провокационный вопрос. "
            "В конце ОБЯЗАТЕЛЬНО добавь мощный призыв подписаться на этот канал (например: 'Подписывайся, тут будет жарко! 🔥'). "
            "Используй эмодзи и хэштеги для охватов."
        )
    else:
        # Обычный пост или пост по заданной теме
        prompt = f"Напиши пост на тему: {topic}" if topic else "Напиши пост о твоих мыслях и проектах."
        
    system_prompt = f"{MAXIM_PERSONA}\n\nТы — гениальный SMM-менеджер, твоя цель — чтобы пост собрал много лайков и репостов."
    
    text = await generate_text(prompt, system_prompt)
    final_post = text + ads_text 

    errors = []
    success = False

    if channel_id:
        try:
            await send_message(channel_id, final_post)
            log_post(final_post)
            success = True
        except Exception as e: errors.append(f"MAX: {e}")

    if tg_channel:
        try:
            await send_telegram_message(tg_channel, final_post)
            success = True
        except Exception as e: errors.append(f"TG: {e}")

    if not success:
        return "❌ Ошибка публикации:\n" + "\n".join(errors)

    return final_post
