"""Реєстрація всіх роутерів Telegram-бота ZARTY SHOP | ЗАМОВЛЕННЯ."""
from __future__ import annotations

from aiogram import Router

from .admin import router as admin_router
from .channel_sync import router as channel_sync_router
from .orders import router as orders_router
from .start import router as start_router


def setup_routers() -> Router:
    root = Router(name="zarty_root")
    root.include_router(start_router)
    root.include_router(admin_router)
    root.include_router(orders_router)
    root.include_router(channel_sync_router)
    return root
