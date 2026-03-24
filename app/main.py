import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from .config import settings
from .db import get_conn, init_db
from .payment import create_payment_url

NICKNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,16}$")

app = FastAPI(title=settings.app_name)
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/img", StaticFiles(directory="app/img"), name="img")
templates = Jinja2Templates(directory="app/templates")


class CreateOrderRequest(BaseModel):
    nickname: str = Field(min_length=3, max_length=16)
    email: str | None = None
    product_id: int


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


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def apply_discounts(price_rub: int, global_discount: int, product_discount: int) -> int:
    total_discount = max(0, min(95, global_discount + product_discount))
    discounted = int(round(price_rub * (100 - total_discount) / 100))
    return max(1, discounted)


def require_admin(request: Request) -> None:
    if not request.session.get("admin_ok"):
        raise HTTPException(status_code=401, detail="Admin only")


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


@app.on_event("startup")
def startup_event() -> None:
    Path("app/img").mkdir(parents=True, exist_ok=True)
    init_db()


@app.get("/", response_class=HTMLResponse)
def storefront(request: Request):
    hero_image = None
    for file_name in ("website.png", "img.website.png"):
        if Path(f"app/img/{file_name}").exists():
            hero_image = f"/img/{file_name}"
            break
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "app_name": settings.app_name, "hero_image": hero_image},
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    if not request.session.get("admin_ok"):
        return templates.TemplateResponse("admin_login.html", {"request": request, "app_name": settings.app_name})
    return templates.TemplateResponse("admin.html", {"request": request, "app_name": settings.app_name})


@app.post("/admin/login")
def admin_login(request: Request, password: str = Form(...)):
    if password != settings.admin_password:
        return templates.TemplateResponse(
            "admin_login.html",
            {"request": request, "app_name": settings.app_name, "error": "Неверный пароль"},
            status_code=401,
        )
    request.session["admin_ok"] = True
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/logout")
def admin_logout(request: Request):
    request.session.clear()
    return RedirectResponse("/admin", status_code=303)


@app.get("/api/products")
def list_products():
    with get_conn() as conn:
        global_discount = int(
            conn.execute(
                "SELECT value FROM app_settings WHERE key = 'global_discount_percent'"
            ).fetchone()["value"]
        )
        rows = conn.execute(
            """
            SELECT id, category, title, description, price_rub, image_url, discount_percent, requires_online
            FROM products ORDER BY price_rub ASC
            """
        ).fetchall()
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

    with get_conn() as conn:
        product = conn.execute(
            """
            SELECT id, price_rub, discount_percent
            FROM products WHERE id = ?
            """,
            (payload.product_id,),
        ).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Товар не найден")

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
                payload.email.strip() if payload.email else None,
                product["id"],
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
            SELECT o.id, o.status, o.nickname, p.command_template, p.requires_online
            FROM orders o
            JOIN products p ON p.id = o.product_id
            WHERE o.order_uid = ?
            """,
            (payload.order_uid,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        if status == "paid" and order["status"] == "pending":
            conn.execute(
                "UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ?",
                (now_iso(), order["id"]),
            )
            queue_grant(
                conn,
                order_id=order["id"],
                nickname=order["nickname"],
                command_template=order["command_template"],
                requires_online=bool(order["requires_online"]),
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
        products = [dict(row) for row in conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()]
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
    return {"global_discount_percent": global_discount, "products": products, "grants": grants}


@app.post("/api/admin/settings/global-discount")
def admin_set_global_discount(request: Request, discount_percent: int = Form(...)):
    require_admin(request)
    value = str(max(0, min(95, discount_percent)))
    with get_conn() as conn:
        upsert_setting(conn, "global_discount_percent", value)
        conn.commit()
    return RedirectResponse("/admin", status_code=303)


@app.post("/api/admin/products")
def admin_create_product(request: Request, payload: AdminProductPayload):
    require_admin(request)
    discount = max(0, min(95, payload.discount_percent))
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO products (category, title, description, price_rub, command_template, image_url, discount_percent, requires_online)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.category.strip() or "Привилегии",
                payload.title.strip(),
                payload.description.strip(),
                payload.price_rub,
                payload.command_template.strip(),
                payload.image_url.strip() if payload.image_url else None,
                discount,
                1 if payload.requires_online else 0,
            ),
        )
        conn.commit()
    return JSONResponse({"ok": True})


@app.post("/api/admin/products/{product_id}/discount")
def admin_product_discount(request: Request, product_id: int, discount_percent: int = Form(...)):
    require_admin(request)
    value = max(0, min(95, discount_percent))
    with get_conn() as conn:
        conn.execute("UPDATE products SET discount_percent = ? WHERE id = ?", (value, product_id))
        conn.commit()
    return RedirectResponse("/admin", status_code=303)


@app.post("/api/admin/products/{product_id}/delete")
def admin_delete_product(request: Request, product_id: int):
    require_admin(request)
    with get_conn() as conn:
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        conn.commit()
    return RedirectResponse("/admin", status_code=303)


@app.post("/api/admin/test-grant")
def admin_test_grant(
    request: Request,
    nickname: str = Form(...),
    product_id: int = Form(...),
):
    require_admin(request)
    if not NICKNAME_PATTERN.fullmatch(nickname.strip()):
        raise HTTPException(status_code=400, detail="Invalid nickname")
    with get_conn() as conn:
        product = conn.execute(
            "SELECT command_template, requires_online FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        queue_grant(
            conn,
            order_id=None,
            nickname=nickname.strip(),
            command_template=product["command_template"],
            requires_online=bool(product["requires_online"]),
            source="admin_test",
        )
        conn.commit()
    return RedirectResponse("/admin", status_code=303)
