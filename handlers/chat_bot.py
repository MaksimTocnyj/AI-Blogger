from services.gigachat_service import generate_text
from services.max_service import reply_to_message
from database import load_chat_history, save_chat_message

async def handle_user_message(chat_id: str, message_id: str, user_text: str):
    history = load_chat_history(chat_id)
    context = "\n".join([f"{m['role']}: {m['content']}" for m in history[-10:]])
    system_prompt = (
        "Ты — дружелюбный ИИ-ассистент Максима Хмелева. Отвечай кратко, "
        "по делу, с эмодзи."
    )
    prompt = f"Контекст диалога:\n{context}\n\nПользователь: {user_text}"
    answer = await generate_text(prompt, system_prompt)
    save_chat_message(chat_id, "user", user_text)
    save_chat_message(chat_id, "assistant", answer)
    await reply_to_message(chat_id, message_id, answer)
