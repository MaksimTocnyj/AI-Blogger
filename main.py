from fastapi import FastAPI, Request
from py_http_mcp_server import McpServer
from handlers.autopilot import publish_post
from handlers.chat_bot import handle_user_message
from database import load_stats
from services.analytics import get_full_analytics
from config import MAX_WEBHOOK_SECRET

app = FastAPI()
mcp = McpServer(server_name="ai-blogger-mcp", instructions="Инструмент для работы с каналом MAX.")
mcp.mount(app)

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-mcp"}

@app.get("/stats")
async def stats():
    return load_stats()

@app.get("/analytics")
async def analytics():
    return await get_full_analytics()

@app.get("/autopost")
async def autopost():
    text = await publish_post()
    return {"status": "success", "generated_text": text}

@app.post("/webhook/max")
async def max_webhook(request: Request):
    secret = request.headers.get("X-Max-Bot-Api-Secret")
    if secret != MAX_WEBHOOK_SECRET:
        return {"status": "forbidden"}
    data = await request.json()
    if data.get("update_type") == "message_created":
        msg = data.get("message", {})
        chat_id = str(msg.get("chat_id"))
        text = msg.get("body", {}).get("text", "")
        message_id = str(msg.get("message_id"))
        if text and chat_id:
            await handle_user_message(chat_id, message_id, text)
    return {"status": "ok"}
