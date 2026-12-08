import os
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

app = FastAPI()

MAX_BOT_TOKEN = os.environ.get("MAX_BOT_TOKEN")
MAX_API_URL = "https://botapi.max.ru"

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "ai-blogger-bot"}

@app.post("/mcp")
async def handle_mcp(request: Request):
    protocol_version = request.headers.get("MCP-Protocol-Version")
    if not protocol_version:
        return JSONResponse(status_code=400, content={"error": "Missing MCP-Protocol-Version header"})
        
    data = await request.json()
    
    if "method" in data and data["method"] == "notifications/initialized":
        return Response(status_code=202)
        
    text_to_post = data.get("text", "Привет! Это тестовый пост от AI-Блогера.")
    
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{MAX_API_URL}/messages",
                headers={"Authorization": f"Bearer {MAX_BOT_TOKEN}"},
                json={"text": text_to_post},
                timeout=10.0
            )
        except httpx.RequestError as e:
            print(f"Ошибка при отправке в MAX: {e}")
            return JSONResponse(status_code=500, content={"error": "Failed to send message to MAX"})
            
    return {"status": "success", "message": "Post published!"}
