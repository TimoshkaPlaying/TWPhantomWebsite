import json
from pathlib import Path
from threading import Lock
from typing import Any

PRODUCTS_PATH = Path("app/data/products.json")
_LOCK = Lock()


def _read() -> list[dict[str, Any]]:
    if not PRODUCTS_PATH.exists():
        PRODUCTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        PRODUCTS_PATH.write_text("[]", encoding="utf-8")
    return json.loads(PRODUCTS_PATH.read_text(encoding="utf-8-sig"))


def _write(items: list[dict[str, Any]]) -> None:
    PRODUCTS_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def all_products() -> list[dict[str, Any]]:
    with _LOCK:
        return sorted(
            _read(),
            key=lambda x: (int(x.get("position", 10_000_000)), int(x["id"])),
        )


def get_product(product_id: int) -> dict[str, Any] | None:
    with _LOCK:
        for item in _read():
            if int(item["id"]) == int(product_id):
                return item
    return None


def add_product(payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        items = _read()
        next_id = max([int(x["id"]) for x in items], default=0) + 1
        item = {
            "id": next_id,
            "category": payload.get("category", "Привилегии"),
            "title": payload["title"],
            "description": payload["description"],
            "price_rub": int(payload["price_rub"]),
            "command_template": payload["command_template"],
            "image_url": payload.get("image_url"),
            "discount_percent": int(payload.get("discount_percent", 0)),
            "requires_online": bool(payload.get("requires_online", True)),
        }
        items.append(item)
        _write(items)
        return item


def update_discount(product_id: int, discount_percent: int) -> bool:
    with _LOCK:
        items = _read()
        found = False
        for item in items:
            if int(item["id"]) == int(product_id):
                item["discount_percent"] = int(discount_percent)
                found = True
                break
        if found:
            _write(items)
        return found


def delete_product(product_id: int) -> bool:
    with _LOCK:
        items = _read()
        new_items = [x for x in items if int(x["id"]) != int(product_id)]
        if len(new_items) == len(items):
            return False
        _write(new_items)
        return True


def update_product(product_id: int, payload: dict[str, Any]) -> bool:
    with _LOCK:
        items = _read()
        found = False
        for item in items:
            if int(item["id"]) != int(product_id):
                continue
            item["category"] = payload.get("category", item.get("category", "Привилегии"))
            item["title"] = payload.get("title", item.get("title", ""))
            item["description"] = payload.get("description", item.get("description", ""))
            if "price_rub" in payload:
                item["price_rub"] = int(payload["price_rub"])
            item["command_template"] = payload.get("command_template", item.get("command_template", ""))
            item["image_url"] = payload.get("image_url")
            if "discount_percent" in payload:
                item["discount_percent"] = int(payload["discount_percent"])
            if "requires_online" in payload:
                item["requires_online"] = bool(payload["requires_online"])
            found = True
            break
        if found:
            _write(items)
        return found
