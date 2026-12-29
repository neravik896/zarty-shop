"""HTTP API сервер (aiohttp) для сайту ZARTY SHOP та Telegram Webhook на Render."""
from __future__ import annotations

import asyncio
import html
import json
import re
import hashlib
from urllib.parse import quote, urljoin
import io
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from aiohttp import web
from previews import CardPreviews
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler

from config import Settings
from database import Database, load_catalog_products
from services import notify_manager_order
from storefront import mark_reposts, present_product, validate_order, due_now

logger = logging.getLogger(__name__)

PUBLIC_PAGES = {
    "delivery": "Доставка та оплата",
    "returns": "Обмін і повернення",
    "payment": "Реквізити для оплати",
}
PRIVATE_PAGES = {"checkout": "Оформлення замовлення", "order-success": "Статус замовлення"}
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' https: data:"
    ),
}


def missing_page():
    return web.Response(status=404, content_type="text/html", text=(
        '<!doctype html><html lang="uk"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex"><title>Сторінку не знайдено | ZARTY SHOP</title>'
        '<link rel="stylesheet" href="/css/styles.css"><main class="container section">'
        '<p>ZARTY SHOP · 404</p><h1>Сторінку не знайдено</h1>'
        '<p>Можливо, товар уже знято з продажу або посилання застаріло.</p>'
        '<a class="btn btn--primary mt-24" href="/">Повернутися до каталогу</a></main></html>'
    ))


def create_web_app(
    *,
    bot: Bot,
    dp: Optional[Dispatcher],
    db: Database,
    settings: Settings,
    bot_info: Dict[str, str],
) -> web.Application:
    base = settings.site_url.rstrip("/")
    allowed = {base} | {x.strip().rstrip("/") for x in settings.cors_origins.split(",")
                        if x.strip().startswith(("https://", "http://"))}

    @web.middleware
    async def http_policy(request: web.Request, handler: Any) -> web.StreamResponse:
        api = request.path.startswith("/api/")
        origin = request.headers.get("Origin")
        try:
            if api and request.method in ("POST", "OPTIONS") and origin and origin not in allowed:
                response = web.json_response({"ok": False, "error": "Цей сайт не підключений."}, status=403)
            elif api and request.method == "OPTIONS":
                response = web.Response(status=204)
            else:
                response = await handler(request)
        except web.HTTPNotFound:
            response = web.json_response({"ok": False, "error": "Не знайдено."}, status=404) if api else missing_page()
        except web.HTTPException as exc:
            response = web.Response(status=exc.status, headers=exc.headers, body=exc.body)
        if response.prepared:
            return response
        response.headers.update(HEADERS)
        if api:
            response.headers.add("Vary", "Origin")
            if origin and origin in allowed:
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type, Accept"
        if response.status >= 400 or api or request.path == "/healthz":
            response.headers.setdefault("Cache-Control", "no-store")
        elif request.path.startswith("/images/"):
            response.headers.setdefault("Cache-Control", "public, max-age=86400")
        else:
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    app = web.Application(middlewares=[http_policy])
    previews = CardPreviews(getattr(settings, "supabase_url", ""))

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
        return mark_reposts([present_product(row) for row in rows if not row.get("hidden")])

    async def handle_products(request: web.Request) -> web.Response:
        products = await catalog()
        previews.register(products)
        payload = json.dumps({"products": products}, ensure_ascii=False, separators=(",", ":")).encode()
        tag = 'W/"' + hashlib.sha256(payload).hexdigest() + '"'
        headers = {"ETag": tag, "Cache-Control": "public, no-cache", "Vary": "Accept-Encoding"}
        if request.headers.get("If-None-Match") == tag:
            return web.Response(status=304, headers=headers)
        response = web.Response(body=payload, headers=headers, content_type="application/json")
        response.enable_compression()
        return response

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
        if request.content_type != "application/json":
            return web.json_response({"ok": False, "error": "Потрібен формат JSON."}, status=415)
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

        template = index_file.read_text(encoding="utf-8")

        def page(path, title, desc, image="/images/brand/zarty-avatar.jpg", kind="website", private=False):
            url = base + path
            doc = template
            values = {"title": title, "description": desc, "url": url, "type": kind,
                      "image": urljoin(base + "/", image)}
            doc = re.sub(r"<title>.*?</title>", lambda _: "<title>" + html.escape(title) + "</title>", doc)
            doc = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*',
                         lambda m: m[1] + html.escape(desc), doc)
            for key, value in values.items():
                doc = re.sub(r'(<meta property="og:' + key + r'" content=")[^"]*',
                             lambda m: m[1] + html.escape(value), doc)
            doc = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + html.escape(url), doc)
            headers = {"X-Robots-Tag": "noindex", "Cache-Control": "no-store"} if private else {}
            return web.Response(text=doc, content_type="text/html", headers=headers)

        async def handle_index(request: web.Request):
            if request.path == "/":
                return web.FileResponse(index_file)
            name = request.path.strip("/")
            title = (PUBLIC_PAGES | PRIVATE_PAGES)[name] + " | ZARTY SHOP"
            return page("/" + name, title, title, private=name in PRIVATE_PAGES)

        async def product_page(request: web.Request):
            slug = request.match_info["slug"]
            product = next((p for p in await catalog() if slug in (p["slug"], str(p["id"]))), None)
            if product is None:
                return missing_page()
            path = "/product/" + quote(product["slug"], safe="")
            title = f'{product["name"]} · {product["sku"]} | ZARTY SHOP'
            price = f'{int(product["price"]):,}'.replace(",", "\u00a0")
            desc = f'{product["name"]} — {price} ₴. ' + " ".join(product["description"].split())[:115]
            images = product.get("images") or ["/images/brand/zarty-avatar.jpg"]
            return page(path, title, desc, images[0], "product")

        async def robots(_request):
            return web.Response(text=f"User-agent: *\nDisallow: /api/\nSitemap: {base}/sitemap.xml\n")

        async def sitemap(_request):
            paths = ["/", *("/" + key for key in PUBLIC_PAGES)]
            paths.extend("/product/" + quote(p["slug"], safe="") for p in await catalog() if not p.get("duplicate_of"))
            doc = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
            doc += "".join(f"<url><loc>{html.escape(base + path)}</loc></url>\n" for path in dict.fromkeys(paths))
            return web.Response(text=doc + "</urlset>", content_type="application/xml")

        app.router.add_get("/", handle_index)
        app.router.add_get("/robots.txt", robots)
        app.router.add_get("/sitemap.xml", sitemap)
        app.router.add_get("/images/previews/{key}.webp", previews.serve)
        for suffix in ("", "/"):
            for name in PUBLIC_PAGES | PRIVATE_PAGES:
                app.router.add_get("/" + name + suffix, handle_index)
            app.router.add_get("/product/{slug}" + suffix, product_page)
        for folder in ("css", "js", "images"):
            app.router.add_static("/" + folder, path=settings.frontend_dir / folder, show_index=False)

    return app
