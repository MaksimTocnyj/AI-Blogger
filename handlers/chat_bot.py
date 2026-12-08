import re
from datetime import datetime
from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from services.analytics import get_channel_basic_stats
from handlers.autopilot import publish_post
from persona import MAXIM_PERSONA

from database import (
    create_user, check_user, load_chat_history, save_chat_message,
    bind_channel, bind_tg_channel, check_subscription, get_user_data, add_paid_time
)

active_sessions = {}

def extract_username(url_or_id: str) -> str:
    """Умный парсер: вытаскивает @username или числовой ID из любой ссылки."""
    text = url_or_id.strip()
    
    # Если ссылка типа https://t.me/username или https://max.ru/username
    if "t.me/" in text or "max.ru/" in text:
        # Отрезаем всё лишнее (параметры, слеши)
        username = text.split("/")[-1].split("?")[0].strip()
        return "@" + username if not username.startswith("@") else username
        
    # Если юзер уже написал с собакой
    if text.startswith("@"):
        return text
        
    # Если это числовой ID (начинается с минуса, как в MAX)
    if text.startswith("-"):
        return text
        
    # Если ввели просто имя без ссылок и собаки
    return "@" + text

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    text = user_text.strip()

    # --- ПРОСМОТР РЕКЛАМЫ (Доступно всем) ---
    if text.lower() == "/ads":
        try:
            with open("ads.txt", "r", encoding="utf-8") as f:
                ad_text = f.read()
            await reply_to_message(chat_id, message_id, f"📢 **Актуальная реклама:**\n\n{ad_text}")
        except FileNotFoundError:
            await reply_to_message(chat_id, message_id, "❌ Файл с рекламой (ads.txt) не найден на сервере.")
        return

    # --- РЕГИСТРАЦИЯ ---
    if text.startswith("/newblogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if create_user(username, password):
                await reply_to_message(chat_id, message_id, f"✅ Пользователь **{username}** зарегистрирован!\nВам доступно 7 дней бесплатного периода.")
            else:
                await reply_to_message(chat_id, message_id, f"❌ Логин **{username}** уже занят.")
        else:
            await reply_to_message(chat_id, message_id, "⚠️ Использование: `/newblogger логин пароль`")
        return

    # --- ВХОД ---
    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if check_user(username, password):
                active_sessions[chat_id] = username
                user_data = get_user_data(username)
                
                max_status = f"`{user_data.get('channel_id')}`" if user_data.get('channel_id') else "❌ не привязан"
                tg_status = f"`{user_data.get('tg_channel')}`" if user_data.get('tg_channel') else "❌ не привязан"
                
                await reply_to_message(chat_id, message_id, 
                    f"🔓 **Добро пожаловать, {username}!**\n\n"
                    f"Ваши каналы:\n"
                    f"🔵 MAX: {max_status}\n"
                    f"✈️ TG: {tg_status}\n\n"
                    "**Доступные команды:**\n"
                    "1. `напиши пост [тема]` - сгенерировать пост\n"
                    "2. `/addchannelmax ссылка` - привязать MAX\n"
                    "3. `/addchanneltg ссылка` - привязать Telegram\n"
                    "4. `статистика` - посмотреть охваты\n"
                    "5. `/status` - проверить подписку\n"
                    "6. `/pay` - инструкция по оплате\n"
                    "7. `/ads` - посмотреть рекламу\n"
                    "8. `выйти` - завершить сессию"
                )
            else:
                await reply_to_message(chat_id, message_id, "❌ Неверный логин или пароль.")
        else:
            await reply_to_message(chat_id, message_id, "⚠️ Использование: `/blogger логин пароль`")
        return

    current_user = active_sessions.get(chat_id)
    
    if current_user:
        # --- СТАТУС ПОДПИСКИ ---
        if text.lower() == "/status":
            user_data = get_user_data(current_user)
            if user_data.get("is_owner") == 1:
                await reply_to_message(chat_id, message_id, "👑 У вас статус **Владелец**. Доступ навсегда бесплатно.")
                return
            
            now = datetime.now()
            status_msg = "❌ **Подписка неактивна.**\nПополните баланс за 10₽/день (команда /pay)."
            
            if user_data.get("paid_until"):
                paid_date = datetime.fromisoformat(user_data["paid_until"])
                if paid_date > now:
                    status_msg = f"💎 **Подписка активна** до {paid_date.strftime('%d.%m.%Y %H:%M')}"
            
            if "неактивна" in status_msg and user_data.get("trial_end"):
                trial_date = datetime.fromisoformat(user_data["trial_end"])
                if trial_date > now:
                    days_left = (trial_date - now).days
                    status_msg = f"⏳ У вас активен **пробный период**. Осталось дней: {days_left}."
                    
            await reply_to_message(chat_id, message_id, status_msg)
            return

        # --- ОПЛАТА ---
        if text.lower() == "/pay":
            await reply_to_message(chat_id, message_id, 
                "💳 **Оплата AI-Blogger**\n"
                "Тариф: **10₽ = 1 день** подписки.\n\n"
                "**Как оплатить:**\n"
                "1. Перейдите по ссылке: [ССЫЛКА_НА_ТВОЮ_СТРАНИЦУ_DONATTY]\n"
                "2. В поле **«Сообщение»** обязательно напишите ваш логин: **" + current_user + "**\n"
                "3. Оплатите нужную сумму (минимум 10₽).\n\n"
                "Подписка активируется автоматически в течение 1 минуты!"
            )
            return

        # --- АДМИН КОМАНДА (Выдать дни вручную) ---
        if current_user == "maksimkhmelev" and text.startswith("/give_pro "):
            parts = text.split()
            if len(parts) == 3:
                target_user = parts[1]
                try:
                    amount = float(parts[2])
                    add_paid_time(target_user, amount)
                    await reply_to_message(chat_id, message_id, f"✅ Начислено {amount/10} дней пользователю **{target_user}**.")
                except ValueError:
                    await reply_to_message(chat_id, message_id, "⚠️ Сумма должна быть числом.")
            else:
                await reply_to_message(chat_id, message_id, "⚠️ Использование: `/give_pro username 50`")
            return

        # --- ПРОВЕРКА ПОДПИСКИ ПЕРЕД ГЕНЕРАЦИЕЙ ---
        if not check_subscription(current_user) and text.lower().startswith("напиши пост"):
            await reply_to_message(chat_id, message_id, 
                "❌ **Пробный период закончился!**\n\n"
                "Чтобы продолжить генерацию постов, пополните баланс.\n"
                "Введите `/pay` для инструкции."
            )
            return

        # --- ПРИВЯЗКА КАНАЛА MAX ---
        if text.startswith("/addchannelmax"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2:
                await reply_to_message(chat_id, message_id, 
                    "⚠️ **Использование:** `/addchannelmax ссылка_или_ID`\n"
                    "Пример: `/addchannelmax https://max.ru/your_channel`\n"
                    "Пример с ID: `/addchannelmax -100123456789`"
                )
                return
                
            raw_link = parts[1].strip()
            parsed_id = extract_username(raw_link)
            bind_channel(current_user, parsed_id)
            await reply_to_message(chat_id, message_id, 
                f"✅ Канал MAX `{parsed_id}` привязан!\n\n"
                f"⚠️ **Важно:** Убедитесь, что ваш бот добавлен в этот канал как администратор. "
                f"Если MAX выдает ошибку при публикации по ссылке, вам нужен числовой ID (начинается с `-100...`)."
            )
            return

        # --- ПРИВЯЗКА КАНАЛА TELEGRAM ---
        if text.startswith("/addchanneltg"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2:
                await reply_to_message(chat_id, message_id, 
                    "⚠️ **Использование:** `/addchanneltg ссылка_или_юзернейм`\n"
                    "Пример: `/addchanneltg https://t.me/your_channel`\n"
                    "Пример: `/addchanneltg @your_channel`"
                )
                return
                
            raw_link = parts[1].strip()
            parsed_id = extract_username(raw_link)
            bind_tg_channel(current_user, parsed_id)
            await reply_to_message(chat_id, message_id, 
                f"✅ Telegram-канал `{parsed_id}` успешно привязан!\n"
                f"⚠️ Убедитесь, что ваш бот добавлен в этот канал как **администратор** с правом публикации сообщений."
            )
            return

        # --- ГЕНЕРАЦИЯ ПОСТА ---
        if text.lower().startswith("напиши пост"):
            topic = text[11:].strip() or None
            await reply_to_message(chat_id, message_id, "⏳ Генерирую пост (проверяю подписку и добавляю рекламу)...")
            try:
                result_text = await publish_post(current_user, topic)
                if result_text.startswith("❌"):
                    await reply_to_message(chat_id, message_id, result_text)
                else:
                    await reply_to_message(chat_id, message_id, f"✅ Опубликовано!\n\nНачало:\n{result_text[:150]}...")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"❌ Ошибка: {e}")
            return

        # --- СТАТИСТИКА ---
        if "статистика" in text.lower():
            user_data = get_user_data(current_user)
            channel_id = user_data.get("channel_id")
            if not channel_id:
                await reply_to_message(chat_id, message_id, "❌ Сначала привяжите канал MAX через `/addchannelmax`!")
                return
            try:
                stats = await get_channel_basic_stats(channel_id)
                await reply_to_message(chat_id, message_id, f"👥 Подписчики MAX: {stats.get('subscribers')}\n📝 Постов: {stats.get('total_posts')}")
            except Exception as e:
                await reply_to_message(chat_id, message_id, f"⚠️ Не удалось получить статистику: {e}")
            return

        # --- ВЫХОД ---
        elif text.lower() in ["выйти", "logout"]:
            del active_sessions[chat_id]
            await reply_to_message(chat_id, message_id, "🔒 Вы вышли.")
            return

    # --- ОБЫЧНЫЙ ДИАЛОГ (если не залогинен или не распознана команда) ---
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = f"{MAXIM_PERSONA}\n\nОтвечай дружелюбно, используй эмодзи для выражения эмоций, но по делу."
    prompt = f"Контекст:\n{context}\n\nПользователь: {text}"
    
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
