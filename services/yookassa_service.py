"""Minimal YooKassa checkout adapter. Merchant credentials belong in environment variables."""
import os
import uuid
from decimal import Decimal, InvalidOperation

import httpx

from config import YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY, YOOKASSA_RETURN_URL

API_URL = "https://api.yookassa.ru/v3"


def is_configured():
    return bool(YOOKASSA_SHOP_ID and YOOKASSA_SECRET_KEY)


async def create_checkout(*, username: str, max_user_id: str, plan: dict):
    if not is_configured():
        raise RuntimeError("YooKassa is not configured")
    try:
        amount = Decimal(str(plan["price_rub"])).quantize(Decimal("0.01"))
    except (InvalidOperation, KeyError):
        raise ValueError("Invalid plan amount")
    if amount <= 0 or not username or not max_user_id or not plan.get("code"):
        raise ValueError("Invalid checkout data")

    payload = {
        "amount": {"value": format(amount, ".2f"), "currency": "RUB"},
        "capture": True,
        "confirmation": {"type": "redirect", "return_url": YOOKASSA_RETURN_URL},
        "description": f"AI-Blogger: {str(plan.get('title') or plan['code'])[:80]}",
        "metadata": {
            "username": str(username)[:64],
            "max_user_id": str(max_user_id)[:64],
            "plan_code": str(plan["code"])[:32],
        },
    }
    headers = {"Idempotence-Key": str(uuid.uuid4())}
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            f"{API_URL}/payments", json=payload, headers=headers,
            auth=(YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY),
        )
        response.raise_for_status()
        data = response.json()
    confirmation_url = (data.get("confirmation") or {}).get("confirmation_url")
    if not data.get("id") or not confirmation_url or data.get("status") not in {"pending", "waiting_for_capture", "succeeded"}:
        raise RuntimeError("YooKassa returned an incomplete payment response")
    return data


async def get_verified_payment(payment_id: str):
    """Fetch payment directly from YooKassa; never trust webhook body as proof of payment."""
    if not is_configured() or not payment_id:
        raise RuntimeError("YooKassa is not configured or payment ID is missing")
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{API_URL}/payments/{payment_id}",
            auth=(YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY),
        )
        response.raise_for_status()
        return response.json()
