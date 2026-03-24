import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL DEFAULT 'Привилегии',
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    price_rub INTEGER NOT NULL,
    command_template TEXT NOT NULL,
    image_url TEXT,
    discount_percent INTEGER NOT NULL DEFAULT 0,
    requires_online INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_uid TEXT UNIQUE NOT NULL,
    nickname TEXT NOT NULL,
    email TEXT,
    product_id INTEGER NOT NULL,
    custom_command_template TEXT,
    amount_rub INTEGER NOT NULL,
    status TEXT NOT NULL,
    provider_order_id TEXT UNIQUE,
    payment_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    paid_at TEXT,
    delivered_at TEXT,
    delivery_error TEXT,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER,
    nickname TEXT NOT NULL,
    command_template TEXT NOT NULL,
    requires_online INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pending',
    source TEXT NOT NULL DEFAULT 'payment',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    picked_at TEXT,
    delivered_at TEXT,
    last_error TEXT,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_feed (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nickname TEXT NOT NULL,
    product_id INTEGER,
    product_title TEXT NOT NULL,
    amount_rub INTEGER NOT NULL DEFAULT 0,
    product_image_url TEXT,
    source TEXT NOT NULL DEFAULT 'payment',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS forum_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS forum_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_slug TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    status_tag TEXT NOT NULL DEFAULT 'На рассмотрении',
    author_user_id INTEGER NOT NULL,
    is_closed INTEGER NOT NULL DEFAULT 0,
    is_deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT,
    last_message_at TEXT,
    FOREIGN KEY (author_user_id) REFERENCES forum_users(id)
);

CREATE TABLE IF NOT EXISTS forum_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL,
    author_user_id INTEGER NOT NULL,
    author_role TEXT NOT NULL DEFAULT 'user',
    body TEXT NOT NULL,
    attachment_url TEXT,
    is_deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES forum_tickets(id),
    FOREIGN KEY (author_user_id) REFERENCES forum_users(id)
);
"""

SEED_SQL = """
INSERT INTO products (title, description, price_rub, command_template)
SELECT 'VIP на 30 дней',
       'Цветной ник, /kit vip, 2 дома, приоритет входа.',
       199,
       'lp user {nickname} parent addtemp vip 30d'
WHERE NOT EXISTS (SELECT 1 FROM products WHERE title = 'VIP на 30 дней');

UPDATE products SET category = 'Привилегии' WHERE title = 'VIP на 30 дней';

INSERT INTO products (title, description, price_rub, command_template)
SELECT 'PREMIUM на 30 дней',
       'Больше китов, 5 домов, доступ к /fly в лобби.',
       399,
       'lp user {nickname} parent addtemp premium 30d'
WHERE NOT EXISTS (SELECT 1 FROM products WHERE title = 'PREMIUM на 30 дней');

UPDATE products SET category = 'Привилегии' WHERE title = 'PREMIUM на 30 дней';

INSERT INTO products (title, description, price_rub, command_template)
SELECT 'Кейс: Легенда x10',
       '10 легендарных кейсов на аккаунт.',
       149,
       'crates give {nickname} legend 10'
WHERE NOT EXISTS (SELECT 1 FROM products WHERE title = 'Кейс: Легенда x10');

UPDATE products SET category = 'Кейсы' WHERE title = 'Кейс: Легенда x10';

INSERT INTO app_settings (key, value)
SELECT 'global_discount_percent', '0'
WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE key = 'global_discount_percent');

INSERT INTO app_settings (key, value)
SELECT 'recent_purchases_enabled', '1'
WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE key = 'recent_purchases_enabled');

INSERT INTO app_settings (key, value)
SELECT 'recent_purchases_limit', '8'
WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE key = 'recent_purchases_limit');

INSERT INTO app_settings (key, value)
SELECT 'forum_ticket_cooldown_hours', '3'
WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE key = 'forum_ticket_cooldown_hours');
"""


def init_db() -> None:
    db_file = Path(settings.db_path)
    if not db_file.exists():
        db_file.touch()
    with sqlite3.connect(settings.db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        migrate_schema(conn)
        conn.executescript(SEED_SQL)
        conn.commit()


@contextmanager
def get_conn():
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def migrate_schema(conn: sqlite3.Connection) -> None:
    existing_product_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()
    }
    if "image_url" not in existing_product_cols:
        conn.execute("ALTER TABLE products ADD COLUMN image_url TEXT")
    if "category" not in existing_product_cols:
        conn.execute("ALTER TABLE products ADD COLUMN category TEXT NOT NULL DEFAULT 'Привилегии'")
    if "discount_percent" not in existing_product_cols:
        conn.execute("ALTER TABLE products ADD COLUMN discount_percent INTEGER NOT NULL DEFAULT 0")
    if "requires_online" not in existing_product_cols:
        conn.execute("ALTER TABLE products ADD COLUMN requires_online INTEGER NOT NULL DEFAULT 1")

    existing_grant_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(grants)").fetchall()
    }
    if "picked_at" not in existing_grant_cols:
        conn.execute("ALTER TABLE grants ADD COLUMN picked_at TEXT")

    existing_order_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(orders)").fetchall()
    }
    if "custom_command_template" not in existing_order_cols:
        conn.execute("ALTER TABLE orders ADD COLUMN custom_command_template TEXT")

    existing_purchase_feed_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(purchase_feed)").fetchall()
    }
    if "amount_rub" not in existing_purchase_feed_cols:
        conn.execute("ALTER TABLE purchase_feed ADD COLUMN amount_rub INTEGER NOT NULL DEFAULT 0")

    existing_forum_message_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(forum_messages)").fetchall()
    }
    if "attachment_url" not in existing_forum_message_cols:
        conn.execute("ALTER TABLE forum_messages ADD COLUMN attachment_url TEXT")
