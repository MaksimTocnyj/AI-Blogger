import uuid
import httpx
from config import (
    GIGACHAT_AUTH_KEY, GIGACHAT_OAUTH_URL,
    GIGACHAT_API_URL, GIGACHAT_MODEL
)

async def get_gigachat_token() -> str:
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": str(uuid.uuid4()),
        "Authorization": f"Bearer {GIGACHAT_AUTH_KEY}",
    }
    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.post(
            GIGACHAT_OAUTH_URL, headers=headers, data="scope=GIGACHAT_API_PERS"
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

async def generate_text(prompt: str, system_prompt: str = None) -> str:
    token = await get_gigachat_token()
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.post(
            GIGACHAT_API_URL,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"model": GIGACHAT_MODEL, "messages": messages},
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
