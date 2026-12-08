from database import log_post
from services.gigachat_service import generate_text
from services.max_service import send_message
from config import CHANNEL_ID

async def publish_post(topic: str = "Технологии, нейросети и будущее"):
    system_prompt = (
        "Ты — Максим Хмелев, IT-энтузиаст. Напиши короткий, энергичный пост "
        "для канала в MAX. Используй эмодзи, хэштеги. "
        "В конце попроси поддержать автора донатом."
    )
    # Передаем тему в запрос к GigaChat
    prompt = f"Напиши пост на тему: {topic}"
    
    text = await generate_text(prompt, system_prompt)
    result = await send_message(CHANNEL_ID, text)
    log_post(text, result.get("message_id"))
    return text
