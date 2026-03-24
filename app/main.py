import re
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from .config import settings
from .db import get_conn, init_db
from .payment import create_payment_url
from .product_store import add_product, all_products, delete_product, get_product, update_discount, update_product

NICKNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,16}$")

app = FastAPI(
    title=settings.app_name,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/img", StaticFiles(directory="app/img"), name="img")
templates = Jinja2Templates(directory="app/templates")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' https: data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; "
        "frame-ancestors 'none';"
    )
    return response


class CreateOrderRequest(BaseModel):
    nickname: str = Field(min_length=3, max_length=16)
    email: str = Field(min_length=5, max_length=254)
    product_id: int


class CreateRillikOrderRequest(BaseModel):
    nickname: str = Field(min_length=3, max_length=16)
    email: str = Field(min_length=5, max_length=254)
    amount: int = Field(ge=50, le=30000)


class PaymentWebhookPayload(BaseModel):
    secret: str
    order_uid: str
    status: str


class PluginFetchPayload(BaseModel):
    token: str
    online_players: list[str] = Field(default_factory=list)
    limit: int = 50


class PluginAckPayload(BaseModel):
    token: str
    grant_id: int
    success: bool
    error: str | None = None


class AdminProductPayload(BaseModel):
    category: str = "Привилегии"
    title: str
    description: str
    price_rub: int
    command_template: str
    image_url: str | None = None
    discount_percent: int = 0
    requires_online: bool = True


class ForumAuthPayload(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=4, max_length=128)


class ForumCreateTicketPayload(BaseModel):
    section_slug: str
    title: str = Field(min_length=5, max_length=140)
    body: str = Field(min_length=10, max_length=6000)
    attachment_url: str | None = None


class ForumCreateMessagePayload(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    attachment_url: str | None = None


class ForumModeratePayload(BaseModel):
    action: str
    status_tag: str | None = None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def apply_discounts(price_rub: int, global_discount: int, product_discount: int) -> int:
    total_discount = max(0, min(95, global_discount + product_discount))
    discounted = int(round(price_rub * (100 - total_discount) / 100))
    return max(1, discounted)


RILLIK_MIN_AMOUNT = 50
RILLIK_MAX_AMOUNT = 30000
RILLIK_PRICE_TIERS = [
    {"min_amount": 50, "max_amount": 1000, "price_per_rillik": 0.20},
    {"min_amount": 1001, "max_amount": 10000, "price_per_rillik": 0.15},
    {"min_amount": 10001, "max_amount": 20000, "price_per_rillik": 0.10},
    {"min_amount": 20001, "max_amount": 30000, "price_per_rillik": 0.075},
]

FORUM_STATUS_TAGS = ["На рассмотрении", "Одобрено", "Отказано"]
FORUM_SECTIONS = [
    {"slug": "complaint-admin", "title": "Жалоба на администрацию", "group": "Жалобы"},
    {"slug": "complaint-player", "title": "Жалоба на игрока", "group": "Жалобы"},
    {"slug": "complaint-anticheat", "title": "Жалоба на античит", "group": "Жалобы"},
    {"slug": "support", "title": "Поддержка", "group": "Поддержка"},
    {"slug": "bugs", "title": "Баг", "group": "Поддержка"},
    {"slug": "apply-helper", "title": "Заявка на хелпера", "group": "Заявки"},
    {"slug": "apply-youtube", "title": "Заявка на ютубера", "group": "Заявки"},
    {"slug": "apply-tiktok", "title": "Заявка на тиктокера", "group": "Заявки"},
]


def get_allowed_rillik_amounts() -> list[int]:
    amounts: list[int] = []
    amounts.extend(range(50, 1000 + 1, 10))
    amounts.extend(range(1100, 10000 + 1, 100))
    amounts.extend(range(10200, 20000 + 1, 200))
    amounts.extend(range(20500, 30000 + 1, 500))
    amounts = sorted(set(amounts))
    return [a for a in amounts if RILLIK_MIN_AMOUNT <= a <= RILLIK_MAX_AMOUNT]


def get_rillik_base_product_id() -> int | None:
    items = [dict(row) for row in all_products() if row.get("category") == "Риллики"]
    if not items:
        return None
    items.sort(key=lambda x: int(x.get("id", 0)))
    return int(items[0]["id"])


def get_rillik_price_per_unit(amount: int) -> float:
    for tier in RILLIK_PRICE_TIERS:
        if tier["min_amount"] <= amount <= tier["max_amount"]:
            return float(tier["price_per_rillik"])
    raise HTTPException(status_code=400, detail="Некорректное количество рилликов")


def quote_rillik_price(amount: int) -> int:
    if amount < RILLIK_MIN_AMOUNT or amount > RILLIK_MAX_AMOUNT:
        raise HTTPException(
            status_code=400,
            detail=f"Количество рилликов должно быть в диапазоне {RILLIK_MIN_AMOUNT}-{RILLIK_MAX_AMOUNT}",
        )
    # Cumulative tier pricing:
    # 0-1000: 0.20, 1001-10000: 0.15, 10001-20000: 0.10, 20001-30000: 0.075
    total = 0.0
    first = min(amount, 1000)
    total += first * 0.20
    if amount > 1000:
        second = min(amount, 10000) - 1000
        total += second * 0.15
    if amount > 10000:
        third = min(amount, 20000) - 10000
        total += third * 0.10
    if amount > 20000:
        fourth = amount - 20000
        total += fourth * 0.075
    return int(round(total))


def require_admin(request: Request) -> None:
    if not request.session.get("admin_ok"):
        raise HTTPException(status_code=401, detail="Admin only")


def validate_email(email: str) -> str:
    value = email.strip()
    if not re.fullmatch(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
        raise HTTPException(status_code=400, detail="Некорректный email")
    return value


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def get_forum_user(request: Request) -> dict[str, Any] | None:
    user_id = request.session.get("forum_user_id")
    username = request.session.get("forum_username")
    role = request.session.get("forum_role", "user")
    if not user_id or not username:
        return None
    return {"id": int(user_id), "username": str(username), "role": str(role)}


def forum_is_moderator(request: Request) -> bool:
    if request.session.get("admin_ok"):
        return True
    user = get_forum_user(request)
    return bool(user and user.get("role") == "moderator")


def require_forum_user(request: Request) -> dict[str, Any]:
    user = get_forum_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Нужен вход в аккаунт форума")
    return user


def get_forum_cooldown_hours(conn) -> int:
    row = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'forum_ticket_cooldown_hours'"
    ).fetchone()
    if row is None:
        return 3
    return max(0, min(72, int(row["value"])))


def upsert_setting(conn, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO app_settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def queue_grant(conn, order_id: int | None, nickname: str, command_template: str, requires_online: bool, source: str) -> None:
    conn.execute(
        """
        INSERT INTO grants (order_id, nickname, command_template, requires_online, status, source)
        VALUES (?, ?, ?, ?, 'pending', ?)
        """,
        (order_id, nickname, command_template, 1 if requires_online else 0, source),
    )


def push_purchase_feed(
    conn,
    nickname: str,
    product_id: int | None,
    product_title: str,
    amount_rub: int,
    product_image_url: str | None,
    source: str,
) -> None:
    conn.execute(
        """
        INSERT INTO purchase_feed (nickname, product_id, product_title, amount_rub, product_image_url, source)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (nickname, product_id, product_title, int(amount_rub), product_image_url, source),
    )


@app.on_event("startup")
def startup_event() -> None:
    Path("app/img").mkdir(parents=True, exist_ok=True)
    Path("app/static/forum_uploads").mkdir(parents=True, exist_ok=True)
    init_db()


def get_hero_image() -> str | None:
    hero_image = None
    for file_name in ("website.png", "img.website.png"):
        if Path(f"app/img/{file_name}").exists():
            hero_image = f"/img/{file_name}"
            break
    return hero_image


@app.get("/", response_class=HTMLResponse)
def shop_home_page(request: Request):
    return templates.TemplateResponse(
        "shop.html",
        {"request": request, "app_name": settings.app_name, "hero_image": get_hero_image()},
    )


@app.get("/shop", response_class=HTMLResponse)
def shop_page(request: Request):
    return templates.TemplateResponse(
        "shop.html",
        {"request": request, "app_name": settings.app_name, "hero_image": get_hero_image()},
    )


@app.get("/rules", response_class=HTMLResponse)
def rules_page(request: Request):
    return templates.TemplateResponse("rules.html", {"request": request, "app_name": settings.app_name})


@app.get("/privileges", response_class=HTMLResponse)
def privileges_page(request: Request):
    return templates.TemplateResponse("privileges.html", {"request": request, "app_name": settings.app_name})


@app.get("/forum", response_class=HTMLResponse)
def forum_page(request: Request):
    return templates.TemplateResponse("forum.html", {"request": request, "app_name": settings.app_name})


@app.get("/terms", response_class=HTMLResponse)
def terms_page(request: Request):
    return templates.TemplateResponse("terms.html", {"request": request, "app_name": settings.app_name})


@app.get("/privacy", response_class=HTMLResponse)
def privacy_page(request: Request):
    return templates.TemplateResponse("privacy.html", {"request": request, "app_name": settings.app_name})


@app.get("/adminpanel", response_class=HTMLResponse)
def admin_page(request: Request):
    if not request.session.get("admin_ok"):
        return templates.TemplateResponse("admin_login.html", {"request": request, "app_name": settings.app_name})
    return templates.TemplateResponse("admin.html", {"request": request, "app_name": settings.app_name})


@app.post("/adminpanel/login")
def admin_login(request: Request, password: str = Form(...)):
    if password != settings.admin_password:
        return templates.TemplateResponse(
            "admin_login.html",
            {"request": request, "app_name": settings.app_name, "error": "Неверный пароль"},
            status_code=401,
        )
    request.session["admin_ok"] = True
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/adminpanel/logout")
def admin_logout(request: Request):
    request.session.clear()
    return RedirectResponse("/adminpanel", status_code=303)


@app.get("/api/server/status")
def server_status():
    return {"ip": settings.server_ip, "online": settings.server_online}


@app.get("/api/recent-purchases")
def recent_purchases():
    with get_conn() as conn:
        enabled = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'recent_purchases_enabled'"
            ).fetchone()["value"]
        )
        limit = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'recent_purchases_limit'"
            ).fetchone()["value"]
        )
        limit = max(1, min(24, limit))
        if not enabled:
            return {"enabled": False, "limit": limit, "items": []}
        rows = conn.execute(
            """
            SELECT id, nickname, product_id, product_title, amount_rub, product_image_url, source, created_at
            FROM purchase_feed
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"enabled": True, "limit": limit, "items": [dict(r) for r in rows]}


@app.get("/api/products")
def list_products():
    with get_conn() as conn:
        global_discount = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'global_discount_percent'"
            ).fetchone()["value"]
        )
    rows = all_products()
    items = []
    for row in rows:
        item = dict(row)
        item["final_price_rub"] = apply_discounts(item["price_rub"], global_discount, item["discount_percent"])
        items.append(item)
    return {"global_discount_percent": global_discount, "items": items}


@app.post("/api/order")
def create_order(payload: CreateOrderRequest):
    nickname = payload.nickname.strip()
    if not NICKNAME_PATTERN.fullmatch(nickname):
        raise HTTPException(status_code=400, detail="Ник должен быть 3-16 символов: A-Z, a-z, 0-9, _")

    product = get_product(payload.product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Товар не найден")

    email = validate_email(payload.email)

    with get_conn() as conn:
        global_discount = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'global_discount_percent'"
            ).fetchone()["value"]
        )
        final_amount = apply_discounts(product["price_rub"], global_discount, product["discount_percent"])
        order_uid = str(uuid4())
        provider_order_id, payment_url = create_payment_url(order_uid, final_amount)

        conn.execute(
            """
            INSERT INTO orders (order_uid, nickname, email, product_id, amount_rub, status, provider_order_id, payment_url)
            VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                order_uid,
                nickname,
                email,
                int(product["id"]),
                final_amount,
                provider_order_id,
                payment_url,
            ),
        )
        conn.commit()

    return {
        "order_uid": order_uid,
        "status": "pending",
        "payment_url": payment_url,
        "message": "Заказ создан. Перейдите к оплате.",
    }


@app.get("/api/rilliks/config")
def rilliks_config():
    base_product_id = get_rillik_base_product_id()
    if base_product_id is None:
        return {"enabled": False}
    allowed_amounts = get_allowed_rillik_amounts()
    return {
        "enabled": True,
        "min_amount": RILLIK_MIN_AMOUNT,
        "max_amount": RILLIK_MAX_AMOUNT,
        "default_amount": RILLIK_MIN_AMOUNT,
        "default_index": 0,
        "allowed_amounts": allowed_amounts,
        "pricing_tiers": RILLIK_PRICE_TIERS,
    }


@app.post("/api/order/rilliks")
def create_rillik_order(payload: CreateRillikOrderRequest):
    nickname = payload.nickname.strip()
    if not NICKNAME_PATTERN.fullmatch(nickname):
        raise HTTPException(status_code=400, detail="Ник должен быть 3-16 символов: A-Z, a-z, 0-9, _")

    email = validate_email(payload.email)

    amount = int(payload.amount)
    allowed_amounts = set(get_allowed_rillik_amounts())
    if amount not in allowed_amounts:
        raise HTTPException(status_code=400, detail="Недопустимое количество рилликов для выбранного шага")

    with get_conn() as conn:
        base_product_id = get_rillik_base_product_id()
        if base_product_id is None:
            raise HTTPException(status_code=400, detail="Риллики недоступны")

        final_amount = quote_rillik_price(amount)
        order_uid = str(uuid4())
        provider_order_id, payment_url = create_payment_url(order_uid, final_amount)
        custom_command = settings.rillik_grant_command.replace("{amount}", str(amount))

        conn.execute(
            """
            INSERT INTO orders (order_uid, nickname, email, product_id, custom_command_template, amount_rub, status, provider_order_id, payment_url)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                order_uid,
                nickname,
                email,
                base_product_id,
                custom_command,
                final_amount,
                provider_order_id,
                payment_url,
            ),
        )
        conn.commit()

    return {
        "order_uid": order_uid,
        "status": "pending",
        "payment_url": payment_url,
        "amount": amount,
        "message": "Заказ на риллики создан. Перейдите к оплате.",
    }


@app.post("/api/webhook/payment")
def payment_webhook(payload: PaymentWebhookPayload):
    if payload.secret != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid secret")

    status = payload.status.lower().strip()
    if status not in {"paid", "cancelled"}:
        raise HTTPException(status_code=400, detail="Unknown status")

    with get_conn() as conn:
        order = conn.execute(
            """
            SELECT id, status, nickname, product_id, custom_command_template
                   , amount_rub
            FROM orders
            WHERE order_uid = ?
            """,
            (payload.order_uid,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        product = get_product(order["product_id"]) if order["product_id"] is not None else None

        if status == "paid" and order["status"] == "pending":
            command_template = order["custom_command_template"] or (product["command_template"] if product else None)
            if not command_template:
                raise HTTPException(status_code=404, detail="Command template not found")
            requires_online = bool(product["requires_online"]) if product else True
            conn.execute(
                "UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ?",
                (now_iso(), order["id"]),
            )
            queue_grant(
                conn,
                order_id=order["id"],
                nickname=order["nickname"],
                command_template=command_template,
                requires_online=requires_online,
                source="payment",
            )
            if order["custom_command_template"]:
                amount_match = re.search(r"(\d+)\s*$", str(order["custom_command_template"]))
                rillik_title = f"{amount_match.group(1)} РИЛЛИКОВ" if amount_match else "Риллики"
                push_purchase_feed(
                    conn,
                    nickname=order["nickname"],
                    product_id=int(order["product_id"]) if order["product_id"] is not None else None,
                    product_title=rillik_title,
                    amount_rub=int(order["amount_rub"]),
                    product_image_url="/img/rilliks.png",
                    source="payment",
                )
            elif product is not None:
                push_purchase_feed(
                    conn,
                    nickname=order["nickname"],
                    product_id=int(product["id"]),
                    product_title=str(product["title"]),
                    amount_rub=int(order["amount_rub"]),
                    product_image_url=product.get("image_url"),
                    source="payment",
                )
            conn.commit()
            return {"ok": True, "status": "paid_queued"}

        if status == "cancelled" and order["status"] == "pending":
            conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order["id"],))
            conn.commit()
            return {"ok": True, "status": "cancelled"}

    return {"ok": True, "status": "ignored"}


@app.get("/api/order/{order_uid}")
def order_status(order_uid: str):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT order_uid, nickname, amount_rub, status, created_at, paid_at, delivered_at, delivery_error
            FROM orders
            WHERE order_uid = ?
            """,
            (order_uid,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    return dict(row)


@app.post("/api/plugin/fetch")
def plugin_fetch(payload: PluginFetchPayload):
    if payload.token != settings.plugin_token:
        raise HTTPException(status_code=403, detail="Invalid plugin token")

    online_set = {name.strip() for name in payload.online_players if NICKNAME_PATTERN.fullmatch(name.strip())}
    limit = max(1, min(200, payload.limit))

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, nickname, command_template, requires_online, source, created_at
            FROM grants
            WHERE status = 'pending'
               OR (status = 'processing' AND (picked_at IS NULL OR picked_at <= datetime('now', '-2 minutes')))
            ORDER BY id ASC
            LIMIT ?
            """,
            (limit * 3,),
        ).fetchall()

        deliverable: list[dict[str, Any]] = []
        for row in rows:
            requires_online = bool(row["requires_online"])
            if requires_online and row["nickname"] not in online_set:
                continue
            item = dict(row)
            item["resolved_command"] = item["command_template"].replace("{nickname}", item["nickname"])
            deliverable.append(item)
            if len(deliverable) >= limit:
                break

        if deliverable:
            conn.executemany(
                "UPDATE grants SET status = 'processing', picked_at = datetime('now') WHERE id = ?",
                [(item["id"],) for item in deliverable],
            )
            conn.commit()

    return {"items": deliverable}


@app.post("/api/plugin/ack")
def plugin_ack(payload: PluginAckPayload):
    if payload.token != settings.plugin_token:
        raise HTTPException(status_code=403, detail="Invalid plugin token")

    with get_conn() as conn:
        grant = conn.execute(
            """
            SELECT g.id, g.order_id, o.id AS order_id_real
            FROM grants g
            LEFT JOIN orders o ON o.id = g.order_id
            WHERE g.id = ?
            """,
            (payload.grant_id,),
        ).fetchone()
        if grant is None:
            raise HTTPException(status_code=404, detail="Grant not found")

        if payload.success:
            conn.execute(
                """
                UPDATE grants
                SET status = 'delivered', delivered_at = ?, last_error = NULL
                WHERE id = ?
                """,
                (now_iso(), payload.grant_id),
            )
            if grant["order_id_real"] is not None:
                conn.execute(
                    """
                    UPDATE orders
                    SET status = 'delivered', delivered_at = ?, delivery_error = NULL
                    WHERE id = ?
                    """,
                    (now_iso(), grant["order_id_real"]),
                )
        else:
            conn.execute(
                """
                UPDATE grants
                SET status = 'pending', last_error = ?, picked_at = NULL
                WHERE id = ?
                """,
                (payload.error or "Plugin delivery failed", payload.grant_id),
            )
            if grant["order_id_real"] is not None:
                conn.execute(
                    """
                    UPDATE orders
                    SET status = 'delivery_failed', delivery_error = ?
                    WHERE id = ?
                    """,
                    (payload.error or "Plugin delivery failed", grant["order_id_real"]),
                )
        conn.commit()
    return {"ok": True}


@app.get("/api/admin/dashboard")
def admin_dashboard(request: Request):
    require_admin(request)
    with get_conn() as conn:
        global_discount = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'global_discount_percent'"
            ).fetchone()["value"]
        )
        recent_enabled = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'recent_purchases_enabled'"
            ).fetchone()["value"]
        )
        recent_limit = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'recent_purchases_limit'"
            ).fetchone()["value"]
        )
        forum_cooldown_hours = get_forum_cooldown_hours(conn)
        products = list(reversed(all_products()))
        grants = [
            dict(row)
            for row in conn.execute(
                """
                SELECT id, nickname, status, source, created_at, delivered_at, last_error
                FROM grants
                ORDER BY id DESC
                LIMIT 25
                """
            ).fetchall()
        ]
        recent_purchases = [
            dict(row)
            for row in conn.execute(
                """
                SELECT id, nickname, product_title, amount_rub, product_image_url, source, created_at
                FROM purchase_feed
                ORDER BY id DESC
                LIMIT 25
                """
            ).fetchall()
        ]
        total_earned_row = conn.execute(
            """
            SELECT COALESCE(SUM(amount_rub), 0) AS total_earned_rub
            FROM purchase_feed
            WHERE source = 'payment'
            """
        ).fetchone()
        total_earned_rub = int(total_earned_row["total_earned_rub"]) if total_earned_row is not None else 0
        forum_users = [
            dict(row)
            for row in conn.execute(
                """
                SELECT id, username, role, created_at
                FROM forum_users
                ORDER BY id DESC
                LIMIT 200
                """
            ).fetchall()
        ]
    return {
        "global_discount_percent": global_discount,
        "recent_purchases_enabled": bool(recent_enabled),
        "recent_purchases_limit": recent_limit,
        "forum_ticket_cooldown_hours": forum_cooldown_hours,
        "products": products,
        "grants": grants,
        "recent_purchases": recent_purchases,
        "total_earned_rub": total_earned_rub,
        "forum_users": forum_users,
    }


@app.post("/api/admin/settings/global-discount")
def admin_set_global_discount(request: Request, discount_percent: int = Form(...)):
    require_admin(request)
    value = str(max(0, min(95, discount_percent)))
    with get_conn() as conn:
        upsert_setting(conn, "global_discount_percent", value)
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/settings/recent-purchases")
def admin_set_recent_purchases(
    request: Request,
    enabled: int = Form(0),
    limit: int = Form(8),
):
    require_admin(request)
    limit_clamped = max(1, min(24, int(limit)))
    enabled_value = "1" if int(enabled) == 1 else "0"
    with get_conn() as conn:
        upsert_setting(conn, "recent_purchases_enabled", enabled_value)
        upsert_setting(conn, "recent_purchases_limit", str(limit_clamped))
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/settings/forum-cooldown")
def admin_set_forum_cooldown(request: Request, cooldown_hours: int = Form(...)):
    require_admin(request)
    value = str(max(0, min(72, int(cooldown_hours))))
    with get_conn() as conn:
        upsert_setting(conn, "forum_ticket_cooldown_hours", value)
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/recent-purchases/{purchase_id}/delete")
def admin_delete_recent_purchase(request: Request, purchase_id: int):
    require_admin(request)
    with get_conn() as conn:
        conn.execute("DELETE FROM purchase_feed WHERE id = ?", (purchase_id,))
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/grants/{grant_id}/cancel")
def admin_cancel_grant(request: Request, grant_id: int):
    require_admin(request)
    with get_conn() as conn:
        grant = conn.execute(
            """
            SELECT id, order_id, status
            FROM grants
            WHERE id = ?
            """,
            (grant_id,),
        ).fetchone()
        if grant is None:
            raise HTTPException(status_code=404, detail="Выдача не найдена")

        current_status = str(grant["status"] or "")
        if current_status in {"delivered", "cancelled"}:
            return RedirectResponse("/adminpanel", status_code=303)

        conn.execute(
            """
            UPDATE grants
            SET status = 'cancelled', last_error = 'Остановлено администратором', picked_at = NULL
            WHERE id = ?
            """,
            (grant_id,),
        )
        if grant["order_id"] is not None:
            conn.execute(
                """
                UPDATE orders
                SET status = 'cancelled', delivery_error = 'Выдача отменена администратором'
                WHERE id = ? AND status IN ('pending', 'paid', 'delivery_failed')
                """,
                (grant["order_id"],),
            )
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/forum-users/{user_id}/set-role")
def admin_set_forum_user_role(request: Request, user_id: int, role: str = Form(...)):
    require_admin(request)
    value = role.strip().lower()
    if value not in ("user", "moderator"):
        raise HTTPException(status_code=400, detail="Некорректная роль")
    with get_conn() as conn:
        conn.execute("UPDATE forum_users SET role = ? WHERE id = ?", (value, user_id))
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/products")
def admin_create_product(request: Request, payload: AdminProductPayload):
    require_admin(request)
    discount = max(0, min(95, payload.discount_percent))
    add_product(
        {
            "category": payload.category.strip() or "Привилегии",
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "price_rub": payload.price_rub,
            "command_template": payload.command_template.strip(),
            "image_url": payload.image_url.strip() if payload.image_url else None,
            "discount_percent": discount,
            "requires_online": bool(payload.requires_online),
        }
    )
    return JSONResponse({"ok": True})


@app.put("/api/admin/products/{product_id}")
def admin_update_product(request: Request, product_id: int, payload: AdminProductPayload):
    require_admin(request)
    discount = max(0, min(95, payload.discount_percent))
    ok = update_product(
        product_id,
        {
            "category": payload.category.strip() or "Привилегии",
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "price_rub": payload.price_rub,
            "command_template": payload.command_template.strip(),
            "image_url": payload.image_url.strip() if payload.image_url else None,
            "discount_percent": discount,
            "requires_online": bool(payload.requires_online),
        },
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Product not found")
    return JSONResponse({"ok": True})


@app.post("/api/admin/products/{product_id}/discount")
def admin_product_discount(request: Request, product_id: int, discount_percent: int = Form(...)):
    require_admin(request)
    value = max(0, min(95, discount_percent))
    update_discount(product_id, value)
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/products/{product_id}/delete")
def admin_delete_product(request: Request, product_id: int):
    require_admin(request)
    delete_product(product_id)
    return RedirectResponse("/adminpanel", status_code=303)


@app.post("/api/admin/test-grant")
def admin_test_grant(
    request: Request,
    nickname: str = Form(...),
    product_id: int = Form(...),
):
    require_admin(request)
    if not NICKNAME_PATTERN.fullmatch(nickname.strip()):
        raise HTTPException(status_code=400, detail="Invalid nickname")
    product = get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    with get_conn() as conn:
        global_discount = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'global_discount_percent'"
            ).fetchone()["value"]
        )
        final_amount = apply_discounts(product["price_rub"], global_discount, product["discount_percent"])
        queue_grant(
            conn,
            order_id=None,
            nickname=nickname.strip(),
            command_template=product["command_template"],
            requires_online=bool(product["requires_online"]),
            source="admin_test",
        )
        push_purchase_feed(
            conn,
            nickname=nickname.strip(),
            product_id=int(product["id"]),
            product_title=str(product["title"]),
            amount_rub=final_amount,
            product_image_url=product.get("image_url"),
            source="admin_test",
        )
        conn.commit()
    return RedirectResponse("/adminpanel", status_code=303)


@app.get("/api/forum/bootstrap")
def forum_bootstrap(request: Request):
    user = get_forum_user(request)
    with get_conn() as conn:
        cooldown_hours = get_forum_cooldown_hours(conn)
    return {
        "sections": FORUM_SECTIONS,
        "status_tags": FORUM_STATUS_TAGS,
        "cooldown_hours": cooldown_hours,
        "current_user": user,
        "is_moderator": forum_is_moderator(request),
    }


@app.post("/api/forum/upload-image")
async def forum_upload_image(request: Request, image: UploadFile = File(...)):
    require_forum_user(request)
    content_type = (image.content_type or "").lower()
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Можно загружать только изображения")

    ext = Path(image.filename or "upload.png").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        ext = ".png"

    content = await image.read()
    if len(content) > 7 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Максимальный размер файла: 7MB")

    file_name = f"{uuid4().hex}{ext}"
    file_path = Path("app/static/forum_uploads") / file_name
    file_path.write_bytes(content)
    return {"ok": True, "url": f"/static/forum_uploads/{file_name}"}


@app.post("/api/forum/auth/register")
def forum_register(payload: ForumAuthPayload, request: Request):
    username = payload.username.strip()
    if not re.fullmatch(r"^[A-Za-z0-9_]{3,32}$", username):
        raise HTTPException(status_code=400, detail="Ник должен быть 3-32 символа: A-Z, a-z, 0-9, _")
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT id FROM forum_users WHERE lower(username) = lower(?)",
            (username,),
        ).fetchone()
        if exists is not None:
            raise HTTPException(status_code=400, detail="Такой аккаунт уже существует")
        conn.execute(
            """
            INSERT INTO forum_users (username, password_hash, role)
            VALUES (?, ?, 'user')
            """,
            (username, hash_password(payload.password)),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, username, role FROM forum_users WHERE lower(username) = lower(?)",
            (username,),
        ).fetchone()
    request.session["forum_user_id"] = int(row["id"])
    request.session["forum_username"] = str(row["username"])
    request.session["forum_role"] = str(row["role"])
    return {"ok": True, "user": {"id": int(row["id"]), "username": str(row["username"]), "role": str(row["role"])}}


@app.post("/api/forum/auth/login")
def forum_login(payload: ForumAuthPayload, request: Request):
    username = payload.username.strip()
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, username, role, password_hash
            FROM forum_users
            WHERE lower(username) = lower(?)
            """,
            (username,),
        ).fetchone()
    if row is None or str(row["password_hash"]) != hash_password(payload.password):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    request.session["forum_user_id"] = int(row["id"])
    request.session["forum_username"] = str(row["username"])
    request.session["forum_role"] = str(row["role"])
    return {"ok": True, "user": {"id": int(row["id"]), "username": str(row["username"]), "role": str(row["role"])}}


@app.post("/api/forum/auth/logout")
def forum_logout(request: Request):
    for key in ("forum_user_id", "forum_username", "forum_role"):
        request.session.pop(key, None)
    return {"ok": True}


@app.get("/api/forum/tickets")
def forum_list_tickets(request: Request, section: str = "all", status: str = "all"):
    is_moderator = forum_is_moderator(request)
    current_user = get_forum_user(request)
    with get_conn() as conn:
        sql = """
            SELECT
              t.id, t.section_slug, t.title, t.body, t.status_tag, t.author_user_id,
              t.is_closed, t.created_at, t.updated_at, t.last_message_at,
              u.username AS author_username,
              (
                SELECT COUNT(1) FROM forum_messages m
                WHERE m.ticket_id = t.id AND m.is_deleted = 0
              ) AS messages_count
            FROM forum_tickets t
            JOIN forum_users u ON u.id = t.author_user_id
            WHERE t.is_deleted = 0
        """
        params: list[Any] = []
        if section != "all":
            sql += " AND t.section_slug = ?"
            params.append(section)
        if status != "all":
            sql += " AND t.status_tag = ?"
            params.append(status)
        if not is_moderator:
            # Pending moderation tickets are visible only to author and moderators.
            sql += " AND (t.status_tag <> 'На рассмотрении'"
            if current_user:
                sql += " OR t.author_user_id = ?)"
                params.append(int(current_user["id"]))
            else:
                sql += ")"
        sql += " ORDER BY t.id DESC LIMIT 200"
        rows = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    for item in rows:
        if item.get("status_tag") == "Закрыто":
            item["status_tag"] = "Отказано"
    if not is_moderator:
        for item in rows:
            if item["status_tag"] == "На рассмотрении":
                item["status_tag"] = "На проверке"
    return {"items": rows}


@app.get("/api/forum/tickets/{ticket_id}")
def forum_ticket_detail(ticket_id: int, request: Request):
    is_moderator = forum_is_moderator(request)
    current_user = get_forum_user(request)
    with get_conn() as conn:
        ticket = conn.execute(
            """
            SELECT t.*, u.username AS author_username
            FROM forum_tickets t
            JOIN forum_users u ON u.id = t.author_user_id
            WHERE t.id = ? AND t.is_deleted = 0
            """,
            (ticket_id,),
        ).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Тикет не найден")
        ticket = dict(ticket)
        if ticket.get("status_tag") == "Закрыто":
            ticket["status_tag"] = "Отказано"
        if (
            not is_moderator
            and str(ticket.get("status_tag")) == "На рассмотрении"
            and (not current_user or int(ticket.get("author_user_id")) != int(current_user["id"]))
        ):
            raise HTTPException(status_code=403, detail="Этот тикет пока на проверке модератором")
        messages = [
            dict(r)
            for r in conn.execute(
                """
                SELECT m.id, m.ticket_id, m.author_user_id, m.author_role, m.body, m.created_at,
                       m.attachment_url,
                       u.username AS author_username
                FROM forum_messages m
                JOIN forum_users u ON u.id = m.author_user_id
                WHERE m.ticket_id = ? AND m.is_deleted = 0
                ORDER BY m.id ASC
                """,
                (ticket_id,),
            ).fetchall()
        ]
    return {"ticket": ticket, "messages": messages}


@app.post("/api/forum/tickets")
def forum_create_ticket(payload: ForumCreateTicketPayload, request: Request):
    user = require_forum_user(request)
    section_slugs = {x["slug"] for x in FORUM_SECTIONS}
    if payload.section_slug not in section_slugs:
        raise HTTPException(status_code=400, detail="Неизвестный раздел")

    title = payload.title.strip()
    body = payload.body.strip()
    attachment_url = (payload.attachment_url or "").strip() or None
    if attachment_url and not attachment_url.startswith("/static/forum_uploads/"):
        raise HTTPException(status_code=400, detail="Некорректное вложение")
    if len(title) < 5 or len(body) < 10:
        raise HTTPException(status_code=400, detail="Заполни заголовок и описание")

    with get_conn() as conn:
        cooldown_hours = get_forum_cooldown_hours(conn)
        last_ticket = conn.execute(
            """
            SELECT created_at
            FROM forum_tickets
            WHERE author_user_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (user["id"],),
        ).fetchone()
        if cooldown_hours > 0 and last_ticket is not None:
            row = conn.execute(
                "SELECT datetime(?, printf('+%s hours', ?)) AS unlock_at",  # sqlite datetime helper
                (last_ticket["created_at"], cooldown_hours),
            ).fetchone()
            unlock_at = str(row["unlock_at"])
            now_row = conn.execute("SELECT datetime('now') AS now_utc").fetchone()
            if str(now_row["now_utc"]) < unlock_at:
                raise HTTPException(status_code=429, detail=f"Новый тикет можно создать после {unlock_at} UTC")

        conn.execute(
            """
            INSERT INTO forum_tickets (section_slug, title, body, status_tag, author_user_id, is_closed, updated_at, last_message_at)
            VALUES (?, ?, ?, 'На рассмотрении', ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (payload.section_slug, title, body, user["id"]),
        )
        ticket_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
        conn.execute(
            """
            INSERT INTO forum_messages (ticket_id, author_user_id, author_role, body, attachment_url)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticket_id, user["id"], user.get("role", "user"), body, attachment_url),
        )
        conn.commit()
    return {"ok": True, "ticket_id": ticket_id}


@app.post("/api/forum/tickets/{ticket_id}/messages")
def forum_add_message(ticket_id: int, payload: ForumCreateMessagePayload, request: Request):
    user = require_forum_user(request)
    body = payload.body.strip()
    attachment_url = (payload.attachment_url or "").strip() or None
    if attachment_url and not attachment_url.startswith("/static/forum_uploads/"):
        raise HTTPException(status_code=400, detail="Некорректное вложение")
    if not body:
        raise HTTPException(status_code=400, detail="Пустое сообщение")

    with get_conn() as conn:
        ticket = conn.execute(
            """
            SELECT id, author_user_id, is_closed
            FROM forum_tickets
            WHERE id = ? AND is_deleted = 0
            """,
            (ticket_id,),
        ).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Тикет не найден")
        is_mod = forum_is_moderator(request)
        if not is_mod and int(ticket["author_user_id"]) != int(user["id"]):
            raise HTTPException(status_code=403, detail="Нельзя писать в чужой тикет")
        if int(ticket["is_closed"]) == 1 and not is_mod:
            raise HTTPException(status_code=400, detail="Тикет закрыт")
        conn.execute(
            """
            INSERT INTO forum_messages (ticket_id, author_user_id, author_role, body, attachment_url)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticket_id, user["id"], "moderator" if is_mod else user.get("role", "user"), body, attachment_url),
        )
        conn.execute(
            """
            UPDATE forum_tickets
            SET updated_at = CURRENT_TIMESTAMP, last_message_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (ticket_id,),
        )
        conn.commit()
    return {"ok": True}


@app.post("/api/forum/tickets/{ticket_id}/moderate")
def forum_moderate_ticket(ticket_id: int, payload: ForumModeratePayload, request: Request):
    if not forum_is_moderator(request):
        raise HTTPException(status_code=403, detail="Нужны права модератора")

    action = payload.action.strip().lower()
    with get_conn() as conn:
        ticket = conn.execute(
            "SELECT id FROM forum_tickets WHERE id = ? AND is_deleted = 0",
            (ticket_id,),
        ).fetchone()
        if ticket is None:
            raise HTTPException(status_code=404, detail="Тикет не найден")

        if action == "delete":
            conn.execute(
                "UPDATE forum_tickets SET is_deleted = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (ticket_id,),
            )
        elif action == "close":
            conn.execute(
                "UPDATE forum_tickets SET is_closed = 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (ticket_id,),
            )
        elif action == "set_tag":
            tag = (payload.status_tag or "").strip()
            if tag not in FORUM_STATUS_TAGS:
                raise HTTPException(status_code=400, detail="Некорректный тег")
            conn.execute(
                "UPDATE forum_tickets SET status_tag = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (tag, ticket_id),
            )
        else:
            raise HTTPException(status_code=400, detail="Неизвестное действие модерации")
        conn.commit()
    return {"ok": True}
