from uuid import uuid4

from .config import settings


def create_payment_url(order_uid: str, amount_rub: int) -> tuple[str, str]:
    provider_order_id = str(uuid4())
    payment_url = f"{settings.payment_base_url}?invoice={provider_order_id}&amount={amount_rub}&order_uid={order_uid}"
    return provider_order_id, payment_url
