"""Multi-mode AI gateway. Uses an OpenAI-compatible API when configured, GigaChat as fallback."""
import logging
import httpx
from config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL, AI_TIMEOUT_SECONDS, AI_MAX_OUTPUT_TOKENS, AI_PROVIDER, GIGACHAT_AUTH_KEY, GIGACHAT_MODEL
from database import get_user_data, log_ai_usage, consume_ai_quota
from services.gigachat_service import generate_text

log = logging.getLogger(__name__)

MODE_PROMPTS = {
    "math": "Ты математический и логический режим. Отвечай через формулы, вычисления и строгие шаги. Проверяй единицы измерения и арифметику. Если вопрос не математический, кратко объясни это и ответь структурно.",
    "normal": "Ты дружелюбный универсальный ИИ-помощник. Отвечай ясно, естественно, полезно и без лишней сложности. Уточняй только действительно недостающие данные.",
    "genius": "Ты экспертный аналитический режим. Глубоко разбирай задачу, выявляй скрытые допущения, предлагай сильное решение, проверяй риски и давай конкретный план. Не выдумывай факты и честно отмечай неопределённость. Не используй мат и обсценную лексику.",
    "swear": "Ты разговорный собеседник с разрешённой пользователем ненормативной лексикой. Пользователь явно согласился на мат. Можно естественно употреблять разговорные русские ругательства (например, «блин», «чёрт», «сука», «блять», «долбоёб») там, где это уместно, но не превращай каждую фразу в поток мата. Не используй мат для угроз, травли, унижения защищённых групп или сексуального давления. Сохраняй полезность и честность."
}

async def _openai_compatible(prompt, system_prompt, history=None):
    url = OPENAI_BASE_URL.rstrip("/") + "/chat/completions"
    payload = {
        "model": OPENAI_MODEL,
        "messages": ([{"role": "system", "content": system_prompt}] +
                     [{"role": m["role"], "content": m["content"]} for m in (history or [])[-12:] if m.get("role") in ("user", "assistant")] +
                     [{"role": "user", "content": prompt}]),
        "temperature": 0.6,
        "max_tokens": AI_MAX_OUTPUT_TOKENS,
    }
    async with httpx.AsyncClient(timeout=AI_TIMEOUT_SECONDS) as client:
        response = await client.post(url, headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}, json=payload)
        response.raise_for_status()
        body = response.json()
        return body["choices"][0]["message"]["content"]

async def generate_assistant_response(username, prompt, base_persona="", history=None, force_clean=False):
    data = get_user_data(username)
    mode = "normal" if force_clean else (data.get("ai_mode") or "normal").lower()
    if mode not in MODE_PROMPTS: mode = "normal"
    if mode == "swear" and not int(data.get("profanity_consent") or 0):
        mode = "normal"
    allowed, reason = consume_ai_quota(username, mode)
    if not allowed: return reason
    custom = data.get("ai_prompt") or ""
    system = "\n\n".join(x for x in [base_persona, MODE_PROMPTS[mode], f"Дополнительные правила пользователя:\n{custom}" if custom else ""] if x)
    if mode != "swear":
        system += "\n\nСТРОГОЕ ПРАВИЛО: не употребляй ненормативную лексику. Если она нужна для цитаты или примера, замени её звёздочками (например, «б***ь»)."
    selected = AI_PROVIDER
    if selected == "auto":
        selected = "openai_compatible" if OPENAI_API_KEY else "gigachat"
    if selected not in {"openai_compatible", "gigachat"}:
        return "Неизвестный AI_PROVIDER. Выберите auto, openai_compatible или gigachat."
    if selected == "openai_compatible" and not OPENAI_API_KEY:
        return "Для AI_PROVIDER=openai_compatible требуется OPENAI_API_KEY."
    if selected == "gigachat" and not GIGACHAT_AUTH_KEY:
        return "Для AI_PROVIDER=gigachat требуется GIGACHAT_AUTH_KEY."
    provider = "openai-compatible" if selected == "openai_compatible" else "gigachat"
    model = OPENAI_MODEL if selected == "openai_compatible" else GIGACHAT_MODEL
    try:
        if selected == "openai_compatible":
            answer = await _openai_compatible(prompt, system, history=history)
        else:
            context = "\n".join(("Пользователь: " if m.get("role") == "user" else "Ассистент: ") + str(m.get("content", "")) for m in (history or [])[-12:])
            answer = await generate_text(("Контекст предыдущего диалога:\n" + context + "\n\n" if context else "") + prompt, system)
        if mode != "swear":
            answer = _mask_profanity(answer or "")
        log_ai_usage(username, mode, provider, model, len(prompt), len(answer or ""))
        return answer
    except httpx.HTTPStatusError as exc:
        log.warning("AI provider returned HTTP %s", exc.response.status_code)
        if exc.response.status_code == 429:
            return "Сервис ИИ временно перегружен. Попробуйте через минуту."
        return "Не удалось получить ответ от ИИ. Проверьте настройки провайдера и попробуйте позже."
    except Exception:
        log.exception("AI provider request failed")
        return "Сейчас ИИ недоступен. Попробуйте позже."


# In every non-consensual mode, mask common Russian profanity even if the model ignores instructions.
import re
_PROFANITY = re.compile(r"(?iu)\b(?:бля(?:ть|дь|т|ха)?|сука|сучка|долбо[её]б\w*|хуй\w*|пизд\w*|еба(?:ть|л|н|ться|ный|ну\w*)|мудак\w*|гандон\w*|нахуй|охуеть|заеб\w*)\b")
def _mask_profanity(text):
    return _PROFANITY.sub(lambda m: (m.group(0)[:1] + "*" * max(2, len(m.group(0))-1)), text)
