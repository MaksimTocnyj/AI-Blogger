"""MAX-first channel autopilot: editorial generation, scheduled publishing and audit trail."""
import os
import urllib.parse
import logging
import re
import difflib
import httpx
from database import (
    log_post, get_user_data, check_subscription, get_recent_published_posts,
    save_published_post, get_channel_objective,
)
from services.ai_service import generate_assistant_response
from services.max_service import send_message, upload_image_url
from services.telegram_service import send_telegram_message
from services.vk_service import send_vk_post
from persona import MAXIM_PERSONA

log = logging.getLogger(__name__)


def is_duplicate_post(candidate, recent_posts, threshold=0.88):
    """Detect near-identical full posts without treating shared short phrases as duplicates."""
    def normalize(value):
        return re.sub(r"\W+", " ", str(value or "").lower(), flags=re.UNICODE).strip()

    current = normalize(candidate)
    if len(current) < 180:
        return False
    for post in recent_posts or []:
        previous = normalize(post.get("content", ""))
        if len(previous) < 180:
            continue
        if current == previous or difflib.SequenceMatcher(None, current, previous, autojunk=True).ratio() >= threshold:
            return True
    return False


async def generate_post_content(username, topic=None):
    if not check_subscription(username):
        return "❌ Подписка истекла.", ""

    data = get_user_data(username)
    goal = data.get("goal") or "устойчивый рост аудитории и доверие подписчиков"
    objective = get_channel_objective(username)
    if objective:
        goal += f"\nДолгосрочная цель: {objective.get('goal_text')}"
        if objective.get("target_followers"):
            goal += f"\nЦель по аудитории: {objective['target_followers']} подписчиков"
        if objective.get("strategy_note"):
            goal += f"\nПоследняя стратегия и рекомендации на текущий цикл:\n{objective['strategy_note'][:2500]}"
    channel_theme = data.get("channel_theme") or data.get("theme") or "тематика пока не задана"
    pillars = data.get("content_pillars") or "не заданы; чередуй уместные форматы без выдумывания рубрик канала"
    avoid_topics = data.get("avoid_topics") or "не заданы"
    preferred_tone = data.get("preferred_tone") or "естественный экспертный тон, соответствующий тематике"
    recent = get_recent_published_posts(username, 12)
    recent_context = "\n".join(
        f"- {(p.get('content','').splitlines()[0][:140] if p.get('topic') == 'автоматически выбранная тема' else (p.get('topic') or p.get('content','')[:100]))} ({p.get('created_at','')})"
        for p in recent
    ) or "Пока нет опубликованных постов."

    if topic and str(topic).strip().lower() not in ("none", "null", "пусто"):
        assignment = f"Тема/инфоповод публикации: {str(topic).strip()[:500]}."
    else:
        assignment = (
            "Сам выбери свежую, конкретную и полезную тему для следующего поста в рамках тематики канала. "
            "Не повторяй темы и углы подачи из списка прошлых публикаций. Не выдумывай, что новость свежая, если не можешь это проверить."
        )

    prompt = f"""Ты — редактор и автор канала, который работает вместо занятого владельца.
Тематика: {channel_theme}
Рубрики и контент-направления: {pillars}
Запрещённые темы/форматы: {avoid_topics}
Желаемый тон: {preferred_tone}
Аудитория и цель: {goal}
{assignment}

Последние публикации — избегай повторов:
{recent_context}

Подготовь одну готовую публикацию на русском языке:
- сильный, но честный первый абзац;
- одна главная мысль, конкретная польза и ясная структура;
- естественный вопрос аудитории только если он уместен;
- ориентир 700–1400 знаков, без воды;
- никаких выдуманных цифр, цитат, фактов, источников, личного опыта или обещаний результата;
- не упоминай, что ты ИИ или бот;
- не добавляй хэштеги россыпью и не используй кликбейт;
- для публичного канала никаких мата и оскорблений.
Верни только текст поста, без объяснений и без служебных заголовков."""
    text = await generate_assistant_response(
        username, prompt,
        f"{MAXIM_PERSONA}\nТы профессиональный редактор и SMM-стратег. Пиши в едином стиле канала.",
        force_clean=True,
    )
    if not text or text.startswith(("❌", "Подписка закончилась", "Лимит тарифа", "Режим «Гениальный»", "Сервис ИИ", "Не удалось", "Сейчас ИИ")):
        return text or "❌ ИИ не вернул публикацию.", ""
    text = text.strip()
    if len(text) < 180:
        return "❌ Черновик получился слишком коротким. Попробуй другую тему или перегенерируй пост.", ""
    if is_duplicate_post(text, recent):
        return "❌ Черновик слишком похож на одну из недавних публикаций. Я не буду выпускать повтор; попробуй перегенерировать или выбрать другой угол темы.", ""
    text = text[:3900]
    image_prompt = f"editorial illustration for a Russian-language channel about {channel_theme}; visual concept: {topic or channel_theme}; no text, no letters, clean modern composition"
    img_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(image_prompt)}?width=1024&height=1024&nologo=true"
    return text, img_url


async def execute_publish(username, text, img_url, topic=None):
    data = get_user_data(username)
    channel_id = data.get("channel_id")
    if not channel_id:
        log.warning("No MAX channel is bound for %s", username)
        return False

    donation_url = (data.get("donation_url") or "").strip()
    donation_cta = f"\n\n☕ Поддержать канал: {donation_url}" if donation_url else ""
    final_post = (str(text).strip() + donation_cta).strip()[:3900]
    attachments = []
    if img_url:
        uploaded_attachment = await upload_image_url(img_url)
        attachments.append(uploaded_attachment or {"type": "image", "payload": {"url": img_url}})

    try:
        try:
            result = await send_message(channel_id, final_post, attachments=attachments, text_format="markdown")
        except httpx.HTTPStatusError as exc:
            # A rejected image attachment is safe to retry as text; do not retry timeouts/5xx,
            # because MAX may already have accepted the original post.
            if attachments and exc.response.status_code in (400, 413, 415, 422):
                log.warning("MAX rejected image attachment for %s; retrying the post without media", username)
                result = await send_message(channel_id, final_post, text_format="markdown")
            else:
                raise
        if not isinstance(result, dict) or result.get("success") is False or not isinstance(result.get("message"), dict):
            log.error("MAX returned an unsuccessful publish response for %s: %r", username, result)
            return False
        stored_topic = topic if topic and topic != "автоматически выбранная тема" else (final_post.splitlines()[0][:160] if final_post else data.get("channel_theme"))
        save_published_post(username, channel_id, stored_topic, final_post, img_url, result)
        log_post(final_post)
        return True
    except Exception:
        log.exception("MAX channel publishing failed for %s", username)
        return False
