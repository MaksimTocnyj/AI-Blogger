import os, urllib.parse
from database import log_post, get_user_data, check_subscription
from services.gigachat_service import generate_text
from services.max_service import send_message
from services.telegram_service import send_telegram_message
from services.vk_service import send_vk_post

# 👇 ИМПОРТ ЗАГЛУШЕК
from services.instagram_service import send_instagram_post
from services.twitter_service import send_twitter_post
from services.youtube_service import send_youtube_post
from services.dzen_service import send_dzen_post
from services.ok_service import send_ok_post
from services.pinterest_service import send_pinterest_post
from services.linkedin_service import send_linkedin_post

from persona import MAXIM_PERSONA

async def generate_post_content(username, topic=None):
    """Генерирует текст и ссылку на картинку, но НЕ публикует."""
    if not check_subscription(username): 
        return "❌ Подписка истекла.", ""
        
    data = get_user_data(username)
    goal = data.get("goal") or "набрать подписчиков"
    
    prompt = f"Цель: {goal}. Напиши вирусный пост." if topic and "ВИРУСНЫЙ" in topic else f"Напиши пост: {topic}"
    text = await generate_text(prompt, f"{MAXIM_PERSONA}\nТы SMM-гений.")
    
    img_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(str(topic) + ' technology')}?width=1024&nologo=true"
    
    return text, img_url

async def execute_publish(username, text, img_url):
    """Публикует уже готовый текст во все привязанные каналы (и вызывает заглушки)."""
    data = get_user_data(username)
    channel_id = data.get("channel_id")
    tg_channel = data.get("tg_channel")
    vk_channel = data.get("vk_channel")
    
    ads_text = ""
    if os.path.exists("ads.txt"):
        with open("ads.txt", "r", encoding="utf-8") as f: 
            ads_text = "\n\n---\n" + f.read()

    final_post = f"🖼️ [Картинка]({img_url})\n\n{text}{ads_text}"
    
    success = False
    
    # 1. MAX
    if channel_id: 
        try: 
            await send_message(channel_id, final_post)
            log_post(final_post)
            success = True
        except Exception as e: 
            print(f"MAX Err: {e}")
            
    # 2. Telegram
    if tg_channel: 
        try: 
            await send_telegram_message(tg_channel, final_post)
            success = True
        except Exception as e: 
            print(f"TG Err: {e}")
            
    # 3. VK
    if vk_channel: 
        try: 
            await send_vk_post(vk_channel, f"{text}{ads_text}")
            success = True
        except Exception as e: 
            print(f"VK Err: {e}")

    # 👇 4. ВЫЗОВ ЗАГЛУШЕК (Сработают только если в Environment добавлены токены)
    # Передаем пустой ID, так как колонок для них в БД пока нет
    try: await send_instagram_post("", final_post)
    except: pass
    try: await send_twitter_post("", final_post)
    except: pass
    try: await send_youtube_post("", final_post)
    except: pass
    try: await send_dzen_post("", final_post)
    except: pass
    try: await send_ok_post("", final_post)
    except: pass
    try: await send_pinterest_post("", final_post)
    except: pass
    try: await send_linkedin_post("", final_post)
    except: pass
        
    return success
