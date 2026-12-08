import os
import httpx
from fastapi import FastAPI, Request

app = FastAPI()

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://botapi.max.ru"

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-bot"}

@app.post("/mcp")
async def handle_mcp(request: Request):
    data = await request.json()
    text_to_post = data.get("text", "Привет! Это тестовый пост от AI-Блогера.")
    
    async with httpx.AsyncClient() as client:
        await client.post(
            f"{MAX_API_URL}/messages",
            headers={"Authorization": f"Bearer {MAX_BOT_TOKEN}"},
            json={"text": text_to_post}
        )
    return {"status": "success", "message": "Post published!"}
