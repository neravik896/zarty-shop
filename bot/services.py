"""Сервіс сповіщень менеджера ZARTY SHOP."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from aiogram import Bot

from config import Settings
from database import Database
from keyboards import manager_order_keyboard
from texts import format_manager_order_notification

logger = logging.getLogger(__name__)


async def notify_manager_order(
    bot: Bot,
    db: Database,
    settings: Settings,
    order: Dict[str, Any],
    *,
    event_title: str = "🆕 НОВЕ ЗАМОВЛЕННЯ",
    client_tg_id: Optional[int] = None,
    client_username: Optional[str] = None,
) -> bool:
    """Надсилає повне повідомлення про замовлення менеджеру (@Nazar_tyt або ADMIN_CHAT_ID)."""
    manager_chat_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
    if not manager_chat_id:
        logger.warning(
            "Менеджер ще не підключений (попросіть @%s натиснути /start або задайте ADMIN_CHAT_ID у .env).",
            settings.manager_username,
        )
        return False

    tg_override = None
    if client_tg_id or client_username:
        tg_override = {"id": client_tg_id, "username": client_username}

    text = format_manager_order_notification(
        order,
        event_title=event_title,
        tg_user_override=tg_override,
    )
    keyboard = manager_order_keyboard(
        order,
        client_tg_id=client_tg_id,
        client_username=client_username,
    )

    try:
        await bot.send_message(
            chat_id=manager_chat_id,
            text=text,
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
        return True
    except Exception as exc:
        logger.exception("Не вдалося надіслати сповіщення менеджеру %s: %s", manager_chat_id, exc)
        return False
