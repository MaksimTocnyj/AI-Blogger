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
        return

    # --- ВХОД ---
    if text.startswith("/blogger "):
        parts = text.split()
        if len(parts) == 3:
            _, username, password = parts
            if check_user(username, password):
                active_sessions[chat_id] = username
                user_data = get_user_data(username)
                channel_msg = f"MAX: `{user_data.get('channel_id')}`" if user_data.get('channel_id') else "MAX: ❌ не привязан"
                tg_msg = f"TG: `{user_data.get('tg_channel')}`" if user_data.get('tg_channel') else "TG: ❌ не привязан"
                
                await reply_to_message(chat_id, message_id, 
                    f"🔓 **Добро пожаловать, {username}!**\n"
                    f"{channel_msg}\n{tg_msg}\n\n"
                    "1. `напиши пост [тема]`\n"
                    "2. `/bind ID_канала` (MAX)\n"
                    "3. `/bind_tg @username_или_ссылка` (Telegram)\n"
                    "4. `статистика`\n"
                    "5. `/pay` (оплата)\n"
                    "6. `/ads` (реклама)\n"
                    "7. `выйти`"
                )
            else:
                await reply_to_message(chat_id, message_id, "❌ Неверный логин или пароль.")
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
                await reply_to_message(chat_id, message_id, "⚠️ Использование: `/give_pro username 50` (где 50 - сумма в рублях)")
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
        if text.startswith("/bind "):
            channel_id = text.split()[1]
            if channel_id.startswith("-"):
                bind_channel(current_user, channel_id)
                await reply_to_message(chat_id, message_id, f"✅ Канал MAX `{channel_id}` успешно привязан!")
            else:
                await reply_to_message(chat_id, message_id, "❌ ID канала MAX должен начинаться с минуса.")
            return

        # --- ПРИВЯЗКА КАНАЛА TELEGRAM ---
        if text.startswith("/bind_tg "):
            raw_arg = text.split(maxsplit=1)[1].strip()
            # Извлекаем username из ссылки, если она передана
            if "t.me/" in raw_arg:
                tg_username = raw_arg.split("t.me/")[-1].split("/")[0]
            else:
                tg_username = raw_arg.replace("@", "")
                
            tg_username = "@" + tg_username
            
            bind_tg_channel(current_user, tg_username)
            await reply_to_message(chat_id, message_id, 
                f"✅ Telegram-канал `{tg_username}` успешно привязан!\n"
                f"⚠️ Убедитесь, что ваш бот добавлен в этот канал как **администратор** с правом публикации."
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
                await reply_to_message(chat_id, message_id, "❌ Сначала привяжите канал MAX!")
                return
            stats = await get_channel_basic_stats(channel_id)
            await reply_to_message(chat_id, message_id, f"👥 Подписчики MAX: {stats.get('subscribers')}\n📝 Постов: {stats.get('total_posts')}")
            return

        # --- ВЫХОД ---
        elif text.lower() in ["выйти", "logout"]:
            del active_sessions[chat_id]
            await reply_to_message(chat_id, message_id, "🔒 Вы вышли.")
            return

    # --- ОБЫЧНЫЙ ДИАЛОГ (если не залогинен) ---
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = f"{MAXIM_PERSONA}\n\nОтвечай дружелюбно, используй эмодзи для выражения эмоций, но по делу."
    prompt = f"Контекст:\n{context}\n\nПользователь: {text}"
    
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
