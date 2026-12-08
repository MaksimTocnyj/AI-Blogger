from database import log_post
from services.gigachat_service import generate_text
from services.max_service import send_message
from config import CHANNEL_ID
from persona import MAXIM_PERSONA # Импортируем твое досье

async def publish_post(topic: str = None):
    # Если тема не задана, просим ИИ придумать её самому на основе твоей личности
    if not topic:
        prompt = "Придумай интересную тему и напиши пост о твоих текущих мыслях, проектах или инсайтах в IT."
    else:
        prompt = f"Напиши пост на тему: {topic}"

    system_prompt = (
        f"{MAXIM_PERSONA}\n\n"
        "Напиши короткий, энергичный пост для канала в MAX. "
        "Используй эмодзи, хэштеги. В конце попроси поддержать автора донатом."
    )
    
    text = await generate_text(prompt, system_prompt)
    result = await send_message(CHANNEL_ID, text)
    log_post(text, result.get("message_id"))
    return text
