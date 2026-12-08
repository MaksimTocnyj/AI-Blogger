import os
import httpx
from openai import OpenAI
from datetime import datetime

# Настройки
MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
CHANNEL_ID = "-77672041969890"
MAX_API_URL = "https://botapi.max.ru"

# Ключ от нейросети (например, DeepSeek или OpenRouter)
LLM_API_KEY = os.environ.get("LLM_API_KEY") 
LLM_BASE_URL = "https://api.deepseek.com/v1" # Или https://openrouter.ai/api/v1

client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)

# Тема дня (можно менять по дням недели)
topics = {
    0: "Новости технологий и ИИ за последние сутки",
    1: "Лайфхаки по автоматизации жизни с помощью нейросетей",
    2: "Личная история Максима о пути в IT и бизнесе",
    3: "Обзор нового ИИ-инструмента",
    4: "Размышления о будущем человечества и технологий",
    5: "Итоги недели и планы на выходные",
    6: "Мотивационный пост о саморазвитии"
}
day_of_week = datetime.now().weekday()
topic = topics.get(day_of_week, "Свободная тема про ИИ")

# 1. Генерируем пост
prompt = f"""
Ты — Максим Хмелев, IT-энтузиаст и экспериментатор. 
Напиши пост для канала в MAX на тему: "{topic}".
Пиши от первого лица, живым языком, с эмодзи. Добавь хэштеги. 
В конце обязательно попроси поддержать автора донатом.
"""

response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": prompt}]
)
post_text = response.choices[0].message.content

# 2. Публикуем в MAX
with httpx.Client() as http:
    http.post(
        f"{MAX_API_URL}/messages",
        headers={"Authorization": MAX_BOT_TOKEN},
        params={"chat_id": CHANNEL_ID},
        json={"text": post_text}
    )
print("Пост опубликован автоматически!")
