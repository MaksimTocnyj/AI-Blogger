import os, urllib.parse, re
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from services.telegram_service import send_telegram_message
from services.vk_service import send_vk_post
from persona import MAXIM_PERSONA

async def publish_post(username, topic=None):
    if not check_subscription(username): return "❌ Подписка истекла."
    data = get_user_data(username)
    channel_id, tg_channel, vk_channel = data.get("channel_id"), data.get("tg_channel"), data.get("vk_channel")
    goal = data.get("goal") or "набрать подписчиков"
    
    if not channel_id and not tg_channel and not vk_channel: return "❌ Каналы не привязаны."

    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f: ads_text = "\n\n---\n" + f.read()

    prompt = f"Цель: {goal}. Напиши вирусный пост." if topic and "ВИРУСНЫЙ" in topic else f"Напиши пост: {topic}"
    text = await generate_text(prompt, f"{MAXIM_PERSONA}\nТы SMM-гений.")
    
    # Генерация картинки
    img_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(str(topic) + ' technology')}?width=1024&nologo=true"
    final_post = f"🖼️ [Картинка]({img_url})\n\n{text}{ads_text}"
    
    if channel_id: 
        try: await send_message(channel_id, final_post); log_post(final_post)
        except: pass
    if tg_channel: 
        try: await send_telegram_message(tg_channel, final_post)
        except: pass
    if vk_channel: 
        try: await send_vk_post(vk_channel, f"{text}{ads_text}")
        except: pass
    return text
