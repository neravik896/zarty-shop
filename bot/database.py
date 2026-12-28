"""Асинхронна база даних SQLite + синхронізація manager_chat_id у config.json."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite


class Database:
    """Сховище замовлень, налаштувань менеджера та каталогу ZARTY SHOP."""

    storage_backend = "sqlite"

    def __init__(self, db_path: Path, config_json_path: Path) -> None:
        self.db_path = db_path
        self.config_json_path = config_json_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_json_path.parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_code TEXT UNIQUE NOT NULL,
                    source TEXT NOT NULL DEFAULT 'site',
                    status TEXT NOT NULL DEFAULT 'new',
                    customer_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    telegram_username TEXT DEFAULT '',
                    client_tg_id INTEGER,
                    city TEXT NOT NULL,
                    delivery_type TEXT NOT NULL DEFAULT 'Відділення Нової Пошти',
                    delivery_branch TEXT NOT NULL,
                    payment_method TEXT NOT NULL DEFAULT 'Оплата за реквізитами ФОП (IBAN)',
                    comment TEXT DEFAULT '',
                    total_amount INTEGER NOT NULL DEFAULT 0,
                    items_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS products (
                    id TEXT PRIMARY KEY,
                    slug TEXT UNIQUE NOT NULL,
                    sku TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    category_label TEXT NOT NULL,
                    price INTEGER NOT NULL,
                    old_price INTEGER,
                    in_stock INTEGER NOT NULL DEFAULT 1,
                    badge TEXT DEFAULT '',
                    sizes_json TEXT NOT NULL,
                    images_json TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    material TEXT DEFAULT '',
                    fit TEXT DEFAULT '',
                    color TEXT DEFAULT '',
                    featured INTEGER NOT NULL DEFAULT 0,
                    hidden INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Міграція для існуючої БД, якщо колонки hidden ще немає
            try:
                await db.execute("ALTER TABLE products ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
            except Exception:
                pass
            await db.commit()

        # Якщо у config.json вже збережений manager_chat_id — синхронізуємо у settings
        file_cfg = self._read_config_json()
        if file_cfg.get("manager_chat_id") and not await self.get_setting("manager_chat_id"):
            await self.set_setting("manager_chat_id", str(file_cfg["manager_chat_id"]))

    # ------------------------------------------------------------------
    # Налаштування та автопідключення менеджера
    # ------------------------------------------------------------------
    def _read_config_json(self) -> Dict[str, Any]:
        if not self.config_json_path.exists():
            return {}
        try:
            return json.loads(self.config_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _write_config_json(self, data: Dict[str, Any]) -> None:
        self.config_json_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    async def get_setting(self, key: str) -> Optional[str]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cur:
                row = await cur.fetchone()
                return row[0] if row else None

    async def set_setting(self, key: str, value: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )
            await db.commit()

    async def save_manager_chat_id(
        self,
        chat_id: int,
        user_id: int,
        username: str,
    ) -> None:
        """Зберігає chat_id/user_id менеджера одночасно у SQLite settings та bot/data/config.json."""
        now = datetime.now(timezone.utc).isoformat()
        await self.set_setting("manager_chat_id", str(chat_id))
        await self.set_setting("manager_user_id", str(user_id))
        await self.set_setting("manager_username", username)

        cfg = self._read_config_json()
        cfg.update(
            {
                "manager_chat_id": chat_id,
                "manager_user_id": user_id,
                "manager_username": username,
                "connected_at": now,
            }
        )
        self._write_config_json(cfg)

    async def get_manager_chat_id(self, fallback_admin_chat_id: Optional[int] = None) -> Optional[int]:
        """Повертає збережений manager_chat_id з БД/config.json або резервний ADMIN_CHAT_ID."""
        raw = await self.get_setting("manager_chat_id")
        if raw:
            try:
                return int(raw)
            except ValueError:
                pass

        cfg = self._read_config_json()
        if cfg.get("manager_chat_id"):
            try:
                return int(cfg["manager_chat_id"])
            except (TypeError, ValueError):
                pass

        return fallback_admin_chat_id

    # ------------------------------------------------------------------
    # Замовлення
    # ------------------------------------------------------------------
    async def create_order(
        self,
        *,
        source: str,
        customer_name: str,
        phone: str,
        telegram_username: str,
        city: str,
        delivery_type: str,
        delivery_branch: str,
        payment_method: str,
        comment: str,
        items: List[Dict[str, Any]],
        client_tg_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        total_amount = sum(
            int(item.get("price", 0)) * int(item.get("quantity", 1))
            for item in items
        )
        clean_username = (telegram_username or "").strip().lstrip("@")
        items_json = json.dumps(items, ensure_ascii=False)

        async with aiosqlite.connect(self.db_path) as db:
            # Вставляємо тимчасовий код і оновлюємо до ZS-1001+
            cursor = await db.execute(
                """
                INSERT INTO orders (
                    order_code, source, status, customer_name, phone,
                    telegram_username, client_tg_id, city, delivery_type,
                    delivery_branch, payment_method, comment, total_amount,
                    items_json, created_at, updated_at
                )
                VALUES (?, ?, 'new', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"TEMP-{now}",
                    source,
                    customer_name.strip(),
                    phone.strip(),
                    clean_username,
                    client_tg_id,
                    city.strip(),
                    delivery_type.strip(),
                    delivery_branch.strip(),
                    payment_method.strip(),
                    (comment or "").strip(),
                    total_amount,
                    items_json,
                    now,
                    now,
                ),
            )
            row_id = cursor.lastrowid
            order_code = f"ZS-{1000 + int(row_id)}"
            await db.execute(
                "UPDATE orders SET order_code = ? WHERE id = ?",
                (order_code, row_id),
            )
            await db.commit()

        order = await self.get_order_by_code(order_code)
        assert order is not None
        return order

    def _row_to_order(self, row: sqlite3.Row) -> Dict[str, Any]:
        data = dict(row)
        try:
            data["items"] = json.loads(data.pop("items_json", "[]"))
        except json.JSONDecodeError:
            data["items"] = []
        return data

    async def get_order_by_code(self, order_code: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM orders WHERE order_code = ?",
                (order_code.strip().upper(),),
            ) as cur:
                row = await cur.fetchone()
                return self._row_to_order(row) if row else None

    async def attach_client_to_order(
        self,
        order_code: str,
        client_tg_id: int,
        client_username: str = "",
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        clean_username = (client_username or "").strip().lstrip("@")
        async with aiosqlite.connect(self.db_path) as db:
            if clean_username:
                await db.execute(
                    """
                    UPDATE orders
                    SET client_tg_id = ?,
                        telegram_username = CASE WHEN telegram_username = '' THEN ? ELSE telegram_username END,
                        updated_at = ?
                    WHERE order_code = ?
                    """,
                    (client_tg_id, clean_username, now, order_code.strip().upper()),
                )
            else:
                await db.execute(
                    "UPDATE orders SET client_tg_id = ?, updated_at = ? WHERE order_code = ?",
                    (client_tg_id, now, order_code.strip().upper()),
                )
            await db.commit()
        return await self.get_order_by_code(order_code)

    async def update_order_status(self, order_code: str, status: str) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE orders SET status = ?, updated_at = ? WHERE order_code = ?",
                (status, now, order_code.strip().upper()),
            )
            await db.commit()
        return await self.get_order_by_code(order_code)

    async def get_recent_orders(self, limit: int = 10) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM orders ORDER BY id DESC LIMIT ?",
                (limit,),
            ) as cur:
                rows = await cur.fetchall()
                return [self._row_to_order(r) for r in rows]

    async def get_client_orders(self, client_tg_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM orders WHERE client_tg_id = ? ORDER BY id DESC LIMIT ?",
                (client_tg_id, limit),
            ) as cur:
                rows = await cur.fetchall()
                return [self._row_to_order(r) for r in rows]

    async def get_latest_client_order(self, client_tg_id: int) -> Optional[Dict[str, Any]]:
        orders = await self.get_client_orders(client_tg_id, limit=1)
        return orders[0] if orders else None

    async def get_stats(self) -> Dict[str, Any]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                """
                SELECT
                    COUNT(*) AS total_orders,
                    COALESCE(SUM(total_amount), 0) AS total_sum,
                    SUM(CASE WHEN status IN ('paid', 'shipped') THEN 1 ELSE 0 END) AS paid_orders,
                    COALESCE(SUM(CASE WHEN status IN ('paid', 'shipped') THEN total_amount ELSE 0 END), 0) AS paid_sum
                FROM orders
                """
            ) as cur:
                row = await cur.fetchone()
                return {
                    "total_orders": row[0] or 0,
                    "total_sum": row[1] or 0,
                    "paid_orders": row[2] or 0,
                    "paid_sum": row[3] or 0,
                }

    # ------------------------------------------------------------------
    # Товари, автоматично синхронізовані з Telegram-каналу
    # ------------------------------------------------------------------
    def _row_to_product(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["sizes"] = json.loads(d.pop("sizes_json", "[]"))
        except json.JSONDecodeError:
            d["sizes"] = ["S", "M", "L", "XL"]
        try:
            d["images"] = json.loads(d.pop("images_json", "[]"))
        except json.JSONDecodeError:
            d["images"] = []
        d["in_stock"] = bool(d.get("in_stock", 1))
        d["featured"] = bool(d.get("featured", 0))
        d["hidden"] = bool(d.get("hidden", 0))
        return d

    async def upsert_product(self, product: Dict[str, Any]) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO products (
                    id, slug, sku, name, category, category_label, price, old_price,
                    in_stock, badge, sizes_json, images_json, description, material,
                    fit, color, featured, hidden, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(id) DO UPDATE SET
                    slug=excluded.slug,
                    sku=excluded.sku,
                    name=excluded.name,
                    category=excluded.category,
                    category_label=excluded.category_label,
                    price=excluded.price,
                    old_price=excluded.old_price,
                    in_stock=excluded.in_stock,
                    badge=excluded.badge,
                    sizes_json=excluded.sizes_json,
                    images_json=excluded.images_json,
                    description=excluded.description,
                    material=excluded.material,
                    fit=excluded.fit,
                    color=excluded.color,
                    featured=excluded.featured,
                    created_at=excluded.created_at
                """,
                (
                    str(product["id"]),
                    str(product["slug"]),
                    str(product["sku"]),
                    str(product["name"]),
                    str(product.get("category", "other")),
                    str(product.get("category_label", "Одяг")),
                    int(product.get("price", 0)),
                    int(product["old_price"]) if product.get("old_price") else None,
                    1 if product.get("in_stock", True) else 0,
                    str(product.get("badge", "")),
                    json.dumps(product.get("sizes", ["S", "M", "L", "XL"]), ensure_ascii=False),
                    json.dumps(product.get("images", []), ensure_ascii=False),
                    str(product.get("description", "")),
                    str(product.get("material", "")),
                    str(product.get("fit", "")),
                    str(product.get("color", "")),
                    1 if product.get("featured") else 0,
                    str(product.get("created_at", "")),
                ),
            )
            await db.commit()

    async def get_product_by_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM products WHERE id = ?", (str(product_id),)) as cur:
                row = await cur.fetchone()
                return self._row_to_product(row) if row else None

    async def get_db_products(self, include_hidden: bool = False) -> List[Dict[str, Any]]:
        query = "SELECT * FROM products ORDER BY rowid DESC"
        if not include_hidden:
            query = "SELECT * FROM products WHERE hidden = 0 ORDER BY rowid DESC"
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(query) as cur:
                rows = await cur.fetchall()
                return [self._row_to_product(r) for r in rows]

    async def set_product_hidden(self, product_id: str, hidden: bool) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE products SET hidden = ? WHERE id = ?",
                (1 if hidden else 0, str(product_id)),
            )
            await db.commit()


def load_catalog_products(products_json_path: Path) -> List[Dict[str, Any]]:
    """Зчитує актуальний каталог товарів із frontend/data/products.json."""
    if not products_json_path.exists():
        return []
    try:
        raw = json.loads(products_json_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and isinstance(raw.get("products"), list):
            return raw["products"]
    except (OSError, json.JSONDecodeError):
        return []
    return []
