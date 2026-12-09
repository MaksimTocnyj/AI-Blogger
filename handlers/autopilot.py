import os, urllib.parse, re
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from services.telegram_service import send_telegram_message
from services.vk_service import send_vk_post # 👈 Импортируем ВК
from persona import MAXIM_PERSONA

async def publish_post(username: str, topic: str = None):
    if not check_subscription(username): return "❌ Подписка истекла."
    
    data = get_user_data(username)
    channel_id = data.get("channel_id")
    tg_channel = data.get("tg_channel")
    vk_channel = data.get("vk_channel") # 👈 Получаем ID группы ВК
    goal = data.get("goal") or "набрать подписчиков"
    
    if not channel_id and not tg_channel and not vk_channel: 
        return "❌ Каналы не привязаны."

    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f: ads_text = "\n\n---\n" + f.read()

    # 1. Генерация
    prompt = f"Цель: {goal}. Напиши вирусный пост." if topic and "ВИРУСНЫЙ" in topic else f"Напиши пост: {topic}"
    text = await generate_text(prompt, f"{MAXIM_PERSONA}\nТы SMM-гений.")

    # 2. AI-Критик
    score_str = await generate_text(f"Оцени от 1 до 10 вирусность: {text}", "Только число.")
    try:
        if int(re.search(r'\d+', score_str).group()) < 8:
            text = await generate_text(f"Перепиши более вирусно: {text}", f"{MAXIM_PERSONA}")
    except: pass

    # 3. Картинка
    img_prompt = await generate_text(f"Короткий промпт на англ для картинки к посту: {topic}", "Только промпт.")
    img_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(img_prompt.strip())}?width=1024&nologo=true"
    
    final_post = f"🖼️ [Картинка]({img_url})\n\n{text}{ads_text}"
    
    # 4. Публикация во все привязанные каналы
    if channel_id:
        try: 
            await send_message(channel_id, final_post)
            log_post(final_post)
        except Exception as e: print(f"MAX error: {e}")
        
    if tg_channel:
        try: await send_telegram_message(tg_channel, final_post)
        except Exception as e: print(f"TG error: {e}")
        
    if vk_channel:
        try: 
            # ВК не всегда хорошо понимает markdown-ссылки в тексте, 
            # поэтому отправляем без ссылки на картинку, но с текстом.
            vk_text = f"{text}{ads_text}"
            await send_vk_post(vk_channel, vk_text)
        except Exception as e: print(f"VK error: {e}")
        
    return text
