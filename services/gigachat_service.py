import httpx, logging, uuid, time
from config import GIGACHAT_AUTH_KEY, GIGACHAT_OAUTH_URL, GIGACHAT_API_URL, GIGACHAT_MODEL

logger = logging.getLogger(__name__)
_access_token = None
_token_expires_at = 0

async def get_access_token():
    global _access_token, _token_expires_at
    if _access_token and time.time() < _token_expires_at - 60: return _access_token
    if not GIGACHAT_AUTH_KEY: return ""
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", "RqUID": str(uuid.uuid4()), "Authorization": f"Basic {GIGACHAT_AUTH_KEY}"}
    try:
        async with httpx.AsyncClient(verify=True, timeout=30.0) as client:
            resp = await client.post(GIGACHAT_OAUTH_URL, headers=headers, data={"scope": "GIGACHAT_API_PERS"})
            if resp.status_code == 200:
                _access_token = resp.json()["access_token"]
                _token_expires_at = time.time() + int(resp.json().get("expires_in", 1800))
                return _access_token
    except Exception as exc:
        logger.warning("GigaChat token request failed: %s", exc)
        return ""

async def generate_text(prompt, system_prompt=""):
    token = await get_access_token()
    if not token: return "❌ Ошибка авторизации GigaChat."
    
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    messages.append({"role": "user", "content": prompt})
    
    try:
        async with httpx.AsyncClient(verify=True, timeout=60.0) as client:
            resp = await client.post(GIGACHAT_API_URL, headers={"Authorization": f"Bearer {token}"}, json={"model": GIGACHAT_MODEL, "messages": messages, "temperature": 0.7})
            
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
            elif resp.status_code == 429:
                logger.warning("⚠️ GigaChat 429: Слишком много запросов.")
                return "⚠️ Слишком много запросов к ИИ. Подождите 1-2 минуты и попробуйте снова."
            else:
                logger.error(f"❌ GigaChat Error {resp.status_code}: {resp.text}")
                return "❌ Ошибка нейросети. Попробуйте позже."
    except Exception as e:
        logger.error(f"❌ GigaChat Exception: {e}")
        return "❌ Ошибка сети при обращении к ИИ."
