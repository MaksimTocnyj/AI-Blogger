"""Provider-neutral payment gateway. Add adapters here without changing bot handlers."""
import os
from config import YOOKASSA_SHOP_ID, YOOKASSA_SECRET_KEY
from services import yookassa_service

def selected_provider():
    requested = os.getenv("PAYMENT_PROVIDER", "auto").strip().lower()
    if requested == "auto":
        return "yookassa" if YOOKASSA_SHOP_ID and YOOKASSA_SECRET_KEY else "none"
    return requested

def available_providers():
    return {"none": True, "yookassa": yookassa_service.is_configured()}

def is_configured():
    provider = selected_provider()
    return provider == "yookassa" and yookassa_service.is_configured()

async def create_checkout(**kwargs):
    provider = selected_provider()
    if provider == "yookassa":
        return await yookassa_service.create_checkout(**kwargs)
    if provider == "none":
        raise RuntimeError("Онлайн-оплата не подключена")
    raise RuntimeError(f"Неизвестный PAYMENT_PROVIDER: {provider}")

async def get_verified_payment(payment_id: str):
    provider = selected_provider()
    if provider == "yookassa":
        return await yookassa_service.get_verified_payment(payment_id)
    raise RuntimeError("Для выбранного платёжного провайдера нет адаптера проверки платежей")
