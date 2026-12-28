"""HTTP API сервер (aiohttp) для сайту ZARTY SHOP та Telegram Webhook на Render."""
from __future__ import annotations

import hashlib
import io
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler

from config import Settings
from database import Database, load_catalog_products
from services import notify_manager_order

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def _format_white_card_photo(raw_bytes: bytes) -> bytes:
    """Акуратно центрує фото з Telegram-каналу на чистому білому фоні #FFFFFF (4:5)."""
    if not HAS_PIL:
        return raw_bytes
    try:
        with Image.open(io.BytesIO(raw_bytes)) as src:
            img = ImageOps.exif_transpose(src).convert("RGBA")
            canvas_w, canvas_h = 1000, 1250
            pad_x, pad_y = 60, 75
            max_w, max_h = canvas_w - pad_x * 2, canvas_h - pad_y * 2
            scale = min(max_w / img.width, max_h / img.height)
            new_w = max(1, int(round(img.width * scale)))
            new_h = max(1, int(round(img.height * scale)))
            resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
            canvas.paste(resized, ((canvas_w - new_w) // 2, (canvas_h - new_h) // 2), mask=resized.getchannel("A"))
            out = io.BytesIO()
            canvas.save(out, format="JPEG", quality=90, optimize=True)
            return out.getvalue()
    except Exception:
        return raw_bytes


def _cors_headers(settings: Settings) -> Dict[str, str]:
    return {
        "Access-Control-Allow-Origin": settings.cors_origins,
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Accept",
    }


def create_web_app(
    *,
    bot: Bot,
    dp: Optional[Dispatcher],
    db: Database,
    settings: Settings,
    bot_info: Dict[str, str],
) -> web.Application:
    @web.middleware
    async def cors_middleware(request: web.Request, handler: Any) -> web.StreamResponse:
        if request.method == "OPTIONS":
            return web.Response(status=204, headers=_cors_headers(settings))
        response = await handler(request)
        if request.path.startswith("/api/"):
            for k, v in _cors_headers(settings).items():
                response.headers[k] = v
        return response

    app = web.Application(middlewares=[cors_middleware])

    async def handle_health(_request: web.Request) -> web.Response:
        manager_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
        return web.json_response(
            {
                "ok": True,
                "shop": settings.shop_name,
                "bot_display_name": settings.bot_display_name,
                "bot_username": bot_info.get("username", ""),
                "manager_username": settings.manager_username,
                "manager_connected": bool(manager_id),
                "mode": "webhook" if settings.use_webhook else "polling",
                "storage": getattr(db, "storage_backend", "sqlite"),
            }
        )

    async def handle_products(_request: web.Request) -> web.Response:
        # Товари з БД (імпортований каталог + нові пости з Telegram-каналу)
        db_products = await db.get_db_products(include_hidden=False)
        hidden_ids = {
            p["id"] for p in await db.get_db_products(include_hidden=True) if p.get("hidden")
        }

        merged = []
        seen_ids = set()
        for p in db_products:
            pid = str(p.get("id"))
            if pid not in seen_ids:
                seen_ids.add(pid)
                merged.append(p)

        # Якщо увімкнено HIDE_DEMO_PRODUCTS або у БД вже є реальний каталог (10+ товарів), демо не домішуємо
        include_static = not settings.hide_demo_products and len(merged) == 0
        if include_static:
            static_products = load_catalog_products(settings.products_json_path)
            for p in static_products:
                pid = str(p.get("id"))
                if pid not in seen_ids and pid not in hidden_ids:
                    seen_ids.add(pid)
                    merged.append(p)

        return web.json_response({"products": merged})

    photo_cache_dir = settings.db_path.parent / "tg_photo_cache"
    photo_cache_dir.mkdir(parents=True, exist_ok=True)

    async def handle_tg_photo(request: web.Request) -> web.StreamResponse:
        file_id = request.match_info.get("file_id", "").strip()
        if not file_id or len(file_id) > 256:
            return web.Response(status=404)

        cache_name = hashlib.sha256(file_id.encode("utf-8")).hexdigest()[:32] + ".jpg"
        cache_path = photo_cache_dir / cache_name
        if cache_path.exists():
            return web.FileResponse(
                cache_path,
                headers={"Cache-Control": "public, max-age=86400"},
            )

        try:
            tg_file = await bot.get_file(file_id)
            buf = io.BytesIO()
            await bot.download_file(tg_file.file_path, destination=buf)
            raw_bytes = buf.getvalue()
            cache_path.write_bytes(raw_bytes)
            return web.Response(
                body=raw_bytes,
                content_type="image/jpeg",
                headers={"Cache-Control": "public, max-age=86400"},
            )
        except Exception as exc:
            logger.warning("Не вдалося завантажити фото з Telegram (%s): %s", file_id[:16], exc)
            return web.Response(status=404)

    async def handle_create_order(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Некоректний JSON запит."}, status=400)

        customer_name = str(body.get("customer_name", "")).strip()
        phone = str(body.get("phone", "")).strip()
        city = str(body.get("city", "")).strip()
        delivery_branch = str(body.get("delivery_branch", "")).strip()
        items = body.get("items") or []

        if len(customer_name) < 2 or len(phone) < 7 or not city or not delivery_branch:
            return web.json_response(
                {"ok": False, "error": "Заповніть обов'язкові поля: ім'я, телефон, місто та відділення."},
                status=400,
            )

        if not isinstance(items, list) or not items:
            return web.json_response(
                {"ok": False, "error": "Кошик замовлення не може бути порожнім."},
                status=400,
            )

        sanitized_items = []
        for item in items:
            sanitized_items.append(
                {
                    "product_id": str(item.get("product_id", "")),
                    "sku": str(item.get("sku", "")),
                    "name": str(item.get("name", "Товар ZARTY SHOP")).strip(),
                    "size": str(item.get("size", "-")).strip(),
                    "quantity": max(1, min(50, int(item.get("quantity", 1)))),
                    "price": max(0, int(item.get("price", 0))),
                }
            )

        order = await db.create_order(
            source="site",
            customer_name=customer_name,
            phone=phone,
            telegram_username=str(body.get("telegram_username", "")).strip().lstrip("@"),
            city=city,
            delivery_type=str(body.get("delivery_type", "Відділення Нової Пошти")).strip(),
            delivery_branch=delivery_branch,
            payment_method=str(
                body.get("payment_method", "Повна оплата за реквізитами ФОП (IBAN)")
            ).strip(),
            comment=str(body.get("comment", "")).strip(),
            items=sanitized_items,
        )

        manager_notified = await notify_manager_order(
            bot=bot,
            db=db,
            settings=settings,
            order=order,
            event_title="🆕 НОВЕ ЗАМОВЛЕННЯ З САЙТУ ZARTY SHOP",
        )

        bot_username = bot_info.get("username", "")
        bot_order_url = (
            f"https://t.me/{bot_username}?start=order_{order['order_code']}"
            if bot_username
            else ""
        )

        return web.json_response(
            {
                "ok": True,
                "order_code": order["order_code"],
                "total_amount": order["total_amount"],
                "bot_username": bot_username,
                "bot_order_url": bot_order_url,
                "manager_notified": manager_notified,
            },
            status=201,
        )

    app.router.add_get("/api/health", handle_health)
    app.router.add_get("/healthz", handle_health)
    app.router.add_get("/api/products", handle_products)
    app.router.add_get("/api/tg-photo/{file_id}", handle_tg_photo)
    app.router.add_post("/api/orders", handle_create_order)

    # Автоматичний Telegram Webhook для Render (прокидається миттєво без конфліктів polling)
    if settings.use_webhook and dp is not None:
        webhook_handler = SimpleRequestHandler(
            dispatcher=dp,
            bot=bot,
            secret_token=settings.webhook_secret,
        )
        webhook_handler.register(app, path=settings.webhook_path)
        logger.info("Зареєстровано Telegram Webhook endpoint: %s", settings.webhook_path)

    # Опціональна роздача статичного фронтенду з тієї ж адреси (Render Web Service / localhost)
    if settings.serve_frontend and settings.frontend_dir.exists():
        index_file = settings.frontend_dir / "index.html"

        async def handle_index(_request: web.Request) -> web.FileResponse:
            return web.FileResponse(index_file)

        app.router.add_get("/", handle_index)
        app.router.add_static("/", path=settings.frontend_dir, show_index=False)

    return app
