"""Асинхронний клієнт Supabase (PostgREST over HTTPS) для ZARTY SHOP.

Повністю сумісний за інтерфейсом із локальним SQLite Database, але зберігає
manager_chat_id, усі замовлення та автосинхронізовані товари з Telegram-каналу
постійно у хмарній БД Supabase (переживає будь-які перезапуски Render Free).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiohttp

logger = logging.getLogger(__name__)


class SupabaseDatabase:
    """Хмарне сховище ZARTY SHOP у Supabase через PostgREST API."""

    storage_backend = "supabase"

    def __init__(self, supabase_url: str, supabase_key: str, config_json_path: Path) -> None:
        cleaned = supabase_url.strip().rstrip("/")
        if cleaned.endswith("/rest/v1"):
            cleaned = cleaned[: -len("/rest/v1")]
        self.base_url = cleaned + "/rest/v1"
        self.api_key = supabase_key.strip()
        self.config_json_path = config_json_path
        self.config_json_path.parent.mkdir(parents=True, exist_ok=True)
        self._session: Optional[aiohttp.ClientSession] = None

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        hdrs = {
            "apikey": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        # Нові ключі Supabase (sb_secret_...) не є JWT і передаються тільки через apikey;
        # старі JWT-ключі (eyJ...) додатково потребують Authorization: Bearer.
        if self.api_key.startswith("eyJ"):
            hdrs["Authorization"] = f"Bearer {self.api_key}"
        if extra:
            hdrs.update(extra)
        return hdrs

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15),
            )
        return self._session

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, str]] = None,
        json_body: Any = None,
        prefer: Optional[str] = None,
    ) -> Any:
        session = await self._get_session()
        headers = self._headers({"Prefer": prefer} if prefer else None)
        url = f"{self.base_url}/{path.lstrip('/')}"
        async with session.request(method, url, params=params, json=json_body, headers=headers) as resp:
            raw_text = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(
                    f"Supabase {method} {path} failed ({resp.status}): {raw_text[:300]}"
                )
            if not raw_text.strip():
                return None
            return json.loads(raw_text)

    async def init(self) -> None:
        # Перевіряємо з'єднання та наявність таблиць
        await self._request("GET", "settings", params={"select": "key", "limit": "1"})
        logger.info("Підключено до Supabase: %s", self.base_url)

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # Налаштування та автопідключення менеджера
    # ------------------------------------------------------------------
    def _write_config_json(self, data: Dict[str, Any]) -> None:
        try:
            self.config_json_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    async def get_setting(self, key: str) -> Optional[str]:
        rows = await self._request(
            "GET",
            "settings",
            params={"key": f"eq.{key}", "select": "value", "limit": "1"},
        )
        if rows and isinstance(rows, list):
            return str(rows[0].get("value"))
        return None

    async def set_setting(self, key: str, value: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._request(
            "POST",
            "settings",
            params={"on_conflict": "key"},
            json_body={"key": key, "value": value, "updated_at": now},
            prefer="resolution=merge-duplicates,return=minimal",
        )

    async def save_manager_chat_id(self, chat_id: int, user_id: int, username: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self.set_setting("manager_chat_id", str(chat_id))
        await self.set_setting("manager_user_id", str(user_id))
        await self.set_setting("manager_username", username)
        self._write_config_json(
            {
                "manager_chat_id": chat_id,
                "manager_user_id": user_id,
                "manager_username": username,
                "connected_at": now,
            }
        )

    async def get_manager_chat_id(self, fallback_admin_chat_id: Optional[int] = None) -> Optional[int]:
        try:
            raw = await self.get_setting("manager_chat_id")
            if raw:
                return int(raw)
        except Exception as exc:
            logger.warning("Не вдалося прочитати manager_chat_id із Supabase: %s", exc)
        return fallback_admin_chat_id

    # ------------------------------------------------------------------
    # Замовлення
    # ------------------------------------------------------------------
    def _normalize_order(self, row: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(row)
        items = out.get("items")
        if isinstance(items, str):
            try:
                out["items"] = json.loads(items)
            except json.JSONDecodeError:
                out["items"] = []
        elif not isinstance(items, list):
            out["items"] = []
        return out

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

        inserted = await self._request(
            "POST",
            "orders",
            json_body={
                "order_code": f"TEMP-{now}",
                "source": source,
                "status": "new",
                "customer_name": customer_name.strip(),
                "phone": phone.strip(),
                "telegram_username": clean_username,
                "client_tg_id": client_tg_id,
                "city": city.strip(),
                "delivery_type": delivery_type.strip(),
                "delivery_branch": delivery_branch.strip(),
                "payment_method": payment_method.strip(),
                "comment": (comment or "").strip(),
                "total_amount": total_amount,
                "items": items,
                "created_at": now,
                "updated_at": now,
            },
            prefer="return=representation",
        )
        row = inserted[0]
        row_id = int(row["id"])
        order_code = f"ZS-{1000 + row_id}"

        updated = await self._request(
            "PATCH",
            "orders",
            params={"id": f"eq.{row_id}"},
            json_body={"order_code": order_code, "updated_at": now},
            prefer="return=representation",
        )
        return self._normalize_order(updated[0])

    async def get_order_by_code(self, order_code: str) -> Optional[Dict[str, Any]]:
        code = order_code.strip().upper()
        rows = await self._request(
            "GET",
            "orders",
            params={"order_code": f"eq.{code}", "limit": "1"},
        )
        if rows and isinstance(rows, list):
            return self._normalize_order(rows[0])
        return None

    async def attach_client_to_order(
        self,
        order_code: str,
        client_tg_id: int,
        client_username: str = "",
    ) -> Optional[Dict[str, Any]]:
        existing = await self.get_order_by_code(order_code)
        if not existing:
            return None
        now = datetime.now(timezone.utc).isoformat()
        clean_username = (client_username or "").strip().lstrip("@")
        patch: Dict[str, Any] = {"client_tg_id": client_tg_id, "updated_at": now}
        if clean_username and not existing.get("telegram_username"):
            patch["telegram_username"] = clean_username

        rows = await self._request(
            "PATCH",
            "orders",
            params={"order_code": f"eq.{existing['order_code']}"},
            json_body=patch,
            prefer="return=representation",
        )
        return self._normalize_order(rows[0]) if rows else existing

    async def update_order_status(self, order_code: str, status: str) -> Optional[Dict[str, Any]]:
        code = order_code.strip().upper()
        now = datetime.now(timezone.utc).isoformat()
        rows = await self._request(
            "PATCH",
            "orders",
            params={"order_code": f"eq.{code}"},
            json_body={"status": status, "updated_at": now},
            prefer="return=representation",
        )
        return self._normalize_order(rows[0]) if rows else None

    async def get_recent_orders(self, limit: int = 10) -> List[Dict[str, Any]]:
        rows = await self._request(
            "GET",
            "orders",
            params={"order": "id.desc", "limit": str(limit)},
        )
        return [self._normalize_order(r) for r in (rows or [])]

    async def get_client_orders(self, client_tg_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        rows = await self._request(
            "GET",
            "orders",
            params={"client_tg_id": f"eq.{client_tg_id}", "order": "id.desc", "limit": str(limit)},
        )
        return [self._normalize_order(r) for r in (rows or [])]

    async def get_latest_client_order(self, client_tg_id: int) -> Optional[Dict[str, Any]]:
        orders = await self.get_client_orders(client_tg_id, limit=1)
        return orders[0] if orders else None

    async def get_stats(self) -> Dict[str, Any]:
        rows = await self._request(
            "GET",
            "orders",
            params={"select": "status,total_amount", "limit": "1000"},
        ) or []
        total_orders = len(rows)
        total_sum = sum(int(r.get("total_amount") or 0) for r in rows)
        paid_rows = [r for r in rows if r.get("status") in ("paid", "shipped")]
        return {
            "total_orders": total_orders,
            "total_sum": total_sum,
            "paid_orders": len(paid_rows),
            "paid_sum": sum(int(r.get("total_amount") or 0) for r in paid_rows),
        }

    # ------------------------------------------------------------------
    # Товари (автосинхронізація з Telegram-каналу)
    # ------------------------------------------------------------------
    def _normalize_product(self, row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        if not isinstance(d.get("sizes"), list):
            d["sizes"] = ["S", "M", "L", "XL"]
        if not isinstance(d.get("images"), list):
            d["images"] = []
        d["in_stock"] = bool(d.get("in_stock", True))
        d["featured"] = bool(d.get("featured", False))
        d["hidden"] = bool(d.get("hidden", False))
        return d

    async def upsert_product(self, product: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "id": str(product["id"]),
            "slug": str(product["slug"]),
            "sku": str(product["sku"]),
            "name": str(product["name"]),
            "category": str(product.get("category", "other")),
            "category_label": str(product.get("category_label", "Одяг")),
            "price": int(product.get("price", 0)),
            "old_price": int(product["old_price"]) if product.get("old_price") else None,
            "in_stock": bool(product.get("in_stock", True)),
            "badge": str(product.get("badge", "")),
            "sizes": product.get("sizes", ["S", "M", "L", "XL"]),
            "images": product.get("images", []),
            "description": str(product.get("description", "")),
            "material": str(product.get("material", "")),
            "fit": str(product.get("fit", "")),
            "color": str(product.get("color", "")),
            "featured": bool(product.get("featured", False)),
            "hidden": bool(product.get("hidden", False)),
            "created_at": str(product.get("created_at", "")),
            "updated_at": now,
        }
        await self._request(
            "POST",
            "products",
            params={"on_conflict": "id"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=minimal",
        )

    async def get_product_by_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        rows = await self._request(
            "GET",
            "products",
            params={"id": f"eq.{product_id}", "limit": "1"},
        )
        if rows and isinstance(rows, list):
            return self._normalize_product(rows[0])
        return None

    async def get_db_products(self, include_hidden: bool = False) -> List[Dict[str, Any]]:
        params: Dict[str, str] = {"order": "updated_at.desc", "limit": "1000"}
        if not include_hidden:
            params["hidden"] = "eq.false"
        rows = await self._request("GET", "products", params=params)
        return [self._normalize_product(r) for r in (rows or [])]

    async def set_product_hidden(self, product_id: str, hidden: bool) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._request(
            "PATCH",
            "products",
            params={"id": f"eq.{product_id}"},
            json_body={"hidden": hidden, "updated_at": now},
            prefer="return=minimal",
        )
