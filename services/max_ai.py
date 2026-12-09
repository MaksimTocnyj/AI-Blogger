from services.gigachat_service import generate_text
from database import get_user_data

async def generate_max_ai_response(username, user_text):
    data = get_user_data(username)
    # Берем правила, которым ты её обучил
    rules = data.get("ai_prompt") or "Пока нет особых правил."
    
    system_prompt = (
        "Ты — Max AI. Уникальная нейросеть, созданная Максимом. "
        "Ты не GigaChat. Отвечай гордо, профессионально, используй эмодзи.\n\n"
        f"ТВОИ ПРАВИЛА ОБУЧЕНИЯ:\n{rules}\n\n"
        "Обязательно следуй этим правилам при ответе."
    )
    return await generate_text(user_text, system_prompt)
