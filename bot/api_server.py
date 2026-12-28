"""HTTP API сервер (aiohttp) для сайту ZARTY SHOP та Telegram Webhook на Render."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler

from config import Settings
from database import Database, load_catalog_products
from services import notify_manager_order

logger = logging.getLogger(__name__)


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
            }
        )

    async def handle_products(_request: web.Request) -> web.Response:
        products = load_catalog_products(settings.products_json_path)
        return web.json_response({"products": products})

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
