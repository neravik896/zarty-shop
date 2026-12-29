"""HTTP API сервер (aiohttp) для сайту ZARTY SHOP та Telegram Webhook на Render."""
from __future__ import annotations

import asyncio
import html
import re
import hashlib
from urllib.parse import quote, urljoin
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
from storefront import present_product, validate_order, due_now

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

    async def catalog():
        rows = await db.get_db_products(include_hidden=True)
        if not rows and not settings.hide_demo_products and not settings.use_supabase:
            rows = load_catalog_products(settings.products_json_path)
        return [present_product(row) for row in rows if not row.get("hidden")]

    async def handle_products(_request: web.Request) -> web.Response:
        return web.json_response({"products": await catalog()})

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

        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Некоректне замовлення."}, status=400)
        try:
            data = validate_order(body, await catalog())
        except ValueError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=422)

        order = await db.create_order(source="site", **data)
        # Замовлення вже записано. Збій Telegram не повинен провокувати повторну покупку.
        try:
            manager_notified = await asyncio.wait_for(notify_manager_order(
                bot=bot, db=db, settings=settings, order=order,
                event_title="🆕 НОВЕ ЗАМОВЛЕННЯ З САЙТУ ZARTY SHOP",
            ), timeout=6)
        except Exception:
            logger.exception("Збій сповіщення для %s", order["order_code"])
            manager_notified = False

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
                "due_now": due_now(order),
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

        async def product_page(request: web.Request) -> web.Response:
            slug = request.match_info["slug"]
            product = next((p for p in await catalog() if p["slug"] == slug), None)
            if product is None:
                return web.Response(status=404, text=index_file.read_text(encoding="utf-8"), content_type="text/html")
            url = settings.site_url.rstrip("/") + "/product/" + quote(slug, safe="")
            title = f'{product["name"]} · {product["sku"]} | ZARTY SHOP'
            desc = f'{product["name"]} — {product["price"]} грн. ' + " ".join(product["description"].split())[:135]
            images = product.get("images") or ["/images/brand/zarty-avatar.jpg"]
            doc = index_file.read_text(encoding="utf-8")
            values = {"title": title, "description": desc, "url": url,
                      "image": urljoin(settings.site_url.rstrip("/") + "/", images[0])}
            doc = re.sub(r"<title>.*?</title>", lambda _: "<title>" + html.escape(title) + "</title>", doc)
            doc = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*',
                         lambda m: m[1] + html.escape(desc), doc)
            for key, value in values.items():
                doc = re.sub(r'(<meta property="og:' + key + r'" content=")[^"]*',
                             lambda m: m[1] + html.escape(value), doc)
            doc = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + html.escape(url), doc)
            return web.Response(text=doc, content_type="text/html")

        app.router.add_get("/", handle_index)
        app.router.add_get("/product/{slug}", product_page)
        app.router.add_static("/", path=settings.frontend_dir, show_index=False)

    return app
