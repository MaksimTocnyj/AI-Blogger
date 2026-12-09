import re
import json
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from services.analytics import get_channel_basic_stats
from handlers.autopilot import publish_post
from persona import MAXIM_PERSONA
from database import (
    create_user, check_user, load_chat_history, save_chat_message,
    check_subscription, get_user_data, add_paid_time, update_user_field
)

active_sessions = {}

def extract_username(url_or_id: str) -> str:
    text = url_or_id.strip()
    if "t.me/" in text or "max.ru/" in text:
        username = text.split("/")[-1].split("?")[0].strip()
        return "@" + username if not username.startswith("@") else username
    if text.startswith("@"): return text
    if text.startswith("-"): return text
    return "@" + text

async def ai_router(text: str) -> dict:
    prompt = f"""Ты — AI-менеджер. Ответь СТРОГО JSON:
- Если просят пост: {{"action": "post", "topic": "тема или пусто"}}
- Иначе: {{"action": "chat"}}
Текст: "{text}"
"""
    try:
        resp = await generate_text(prompt, "Отвечай только JSON.")
        match = re.search(r'\{.*\}', resp, re.DOTALL)
        return json.loads(match.group(0)) if match else {"action": "chat"}
    except:
        return {"action": "chat"}

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    text = user_text.strip()
    current_user = active_sessions.get(chat_id)

    # --- ДОСТУПНО ВСЕМ ---
    if text.lower() == "/info":
        await reply_to_message(chat_id, message_id, "🤖 **AI-Blogger** — авто-ведение каналов.\n10₽/день.\nЦель: Миллион подписчиков!")
        return

    if text.startswith("/newblogger "):
        parts = text.split()
        if len(parts) == 3 and create_user(parts[1], parts[2]):
            await reply_to_message(chat_id, message_id, "✅ Вы зарегистрированы! 7 дней бесплатно.")
        else:
            await reply_to_message(chat_id, message_id, "❌ Ошибка (логин занят или неверный формат).")
        return

    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3 and check_user(parts[1], parts[2]):
            active_sessions[chat_id] = parts[1]
            await reply_to_message(chat_id, message_id, f"🔓 Добро пожаловать, **{parts[1]}**!\nВведите /admin.")
        else:
            await reply_to_message(chat_id, message_id, "❌ Неверный логин или пароль.")
        return

    if not current_user:
        if text.lower() in ["/pay", "/admin", "/promt", "/goal"]:
            await reply_to_message(chat_id, message_id, "⚠️ Вы не авторизованы! Войдите: `/blogger логин пароль`")
            return
        ans = await generate_text(text, MAXIM_PERSONA)
        await reply_to_message(chat_id, message_id, ans)
        return

    # --- АВТОРИЗОВАННЫЕ ---
    data = get_user_data(current_user)
    role = data.get("role", "user")
    has_pro = check_subscription(current_user)

    # 1. ПРИВЯЗКА КАНАЛОВ
    if text.startswith("/max "):
        update_user_field(current_user, "channel_id", extract_username(text.replace("/max ", "")))
        await reply_to_message(chat_id, message_id, "✅ MAX привязан.")
        return
    if text.startswith("/telegram "):
        update_user_field(current_user, "tg_channel", extract_username(text.replace("/telegram ", "")))
        await reply_to_message(chat_id, message_id, "✅ TG привязан.")
        return
    if text.startswith("/vk "):
        update_user_field(current_user, "vk_channel", text.replace("/vk ", "").strip())
        await reply_to_message(chat_id, message_id, "✅ VK привязан.")
        return

    # 2. РОЛИ (Владелец)
    if role == "owner" and text.startswith("/addmoder "):
        update_user_field(text.split()[1], "role", "admin")
        await reply_to_message(chat_id, message_id, f"👑 Модератор добавлен.")
        return

    # 3. НАСТРОЙКИ PRO
    if text.startswith("/theme "):
        if not has_pro: return await reply_to_message(chat_id, message_id, "❌ Требуется PRO.")
        update_user_field(current_user, "theme", text.replace("/theme ", "").strip())
        await reply_to_message(chat_id, message_id, "✅ Тема установлена.")
        return

    if text.startswith("/time "):
        if not has_pro: return await reply_to_message(chat_id, message_id, "❌ Требуется PRO.")
        update_user_field(current_user, "posting_time", text.replace("/time ", "").strip())
        await reply_to_message(chat_id, message_id, "✅ Время постинга обновлено.")
        return

    # 3.1 УСТАНОВКА ГЛОБАЛЬНОЙ ЦЕЛИ (PRO)
    if text.startswith("/goal "):
        if not has_pro and role not in ["owner", "admin"]:
            await reply_to_message(chat_id, message_id, "❌ Требуется PRO.")
            return
        goal_text = text.replace("/goal ", "").strip()
        update_user_field(current_user, "goal", goal_text)
        await reply_to_message(chat_id, message_id, f"🎯 **Глобальная цель установлена:**\n{goal_text}\n\nТеперь команда `/promt` будет генерировать посты для её достижения!")
        return

    # 4. ОПЛАТА
    if text.lower() == "/pay":
        await reply_to_message(chat_id, message_id, 
            "💳 **Оплата AI-Blogger**\n\n"
            "Тариф: **10₽ = 1 день** подписки.\n\n"
            "**Как оплатить:**\n"
            "1. Перейдите по ссылке: https://donatty.com/cannon_wot\n"
            f"2. В поле **«Сообщение»** обязательно напишите ваш логин: **{current_user}**\n"
            "3. Оплатите нужную сумму (минимум 10₽).\n\n"
            "Подписка активируется автоматически в течение 1-2 минут!"
        )
        return

    # 5. СТАТИСТИКА
    if text.lower() in ["/stat", "статистика"]:
        channel_id = data.get("channel_id")
        if not channel_id:
            await reply_to_message(chat_id, message_id, "❌ Канал MAX не привязан.")
            return
        stats = await get_channel_basic_stats(channel_id)
        await reply_to_message(chat_id, message_id, f"📊 Подписчики: {stats.get('subscribers')}\nПостов: {stats.get('total_posts')}")
        return

    # 6. АДМИНКА
    if text.lower() == "/admin":
        await reply_to_message(chat_id, message_id, 
            f"⚙️ **Панель (Роль: {role})**\n"
            "`/max ссылка` - привязать MAX\n"
            "`/telegram ссылка` - привязать TG\n"
            "`/theme [тема]` - тема по умолчанию\n"
            "`/time 09:00,18:00` - время постов\n"
            "`/goal 1000000` - 🎯 **твоя цель**\n"
            "`/post` - сделать пост\n"
            "`/promt` - 🚀 **ВИРУСНЫЙ ПОСТ**\n"
            "`/stat` - статистика\n"
            "`/pay` - оплата"
        )
        return

    # 7. ВИРУСНЫЙ ПОСТ /promt
    if text.lower() == "/promt":
        if role not in ["owner", "admin"] and not has_pro:
            await reply_to_message(chat_id, message_id, "❌ Требуется PRO или права администратора.")
            return
            
        await reply_to_message(chat_id, message_id, "🚀 **Запускаю вирусную генерацию!**\nИИ пишет пост, нацеленный на привлечение подписчиков...")
        
        res = await publish_post(current_user, "ВИРУСНЫЙ ПОСТ ДЛЯ ПРИВЛЕЧЕНИЯ ПОДПИСЧИКОВ")
        
        if res.startswith("❌"):
            await reply_to_message(chat_id, message_id, res)
        else:
            await reply_to_message(chat_id, message_id, f"✅ Пост-магнит опубликован!\n\nНачало:\n{res[:150]}...")
        return

    # 8. ПОСТ ВРУЧНУЮ /post
    if text.startswith("/post"):
        topic = text.replace("/post", "").strip() or None
        if not has_pro: return await reply_to_message(chat_id, message_id, "❌ Требуется PRO.")
        
        await reply_to_message(chat_id, message_id, "⏳ Генерирую...")
        res = await publish_post(current_user, topic)
        await reply_to_message(chat_id, message_id, res if res.startswith("❌") else f"✅ Опубликовано!\n{res[:100]}...")
        return

    # 9. GigaChat РОУТЕР
    if has_pro:
        intent = await ai_router(text)
        if intent["action"] == "post":
            await reply_to_message(chat_id, message_id, "⏳ Понял! Генерирую...")
            res = await publish_post(current_user, intent.get("topic"))
            await reply_to_message(chat_id, message_id, res if res.startswith("❌") else f"✅ Опубликовано!\n{res[:100]}...")
            return

    # 10. ОБЫЧНЫЙ ДИАЛОГ
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    ans = await generate_text(f"Контекст:\n{context}\n\nПользователь: {text}", f"{MAXIM_PERSONA}\nОтвечай дружелюбно.")
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", ans)
    await reply_to_message(chat_id, message_id, ans)
