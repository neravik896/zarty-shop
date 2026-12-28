"""Обробник /start: автопідключення менеджера @Nazar_tyt, deep-link замовлень, головне меню."""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from config import Settings
from database import Database
from keyboards import client_payment_keyboard, main_menu_keyboard
from texts import format_client_order_summary

logger = logging.getLogger(__name__)
router = Router(name="start_handler")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    await state.clear()
    user = message.from_user
    if not user:
        return

    payload = (command.args or "").strip()
    user_username = (user.username or "").strip().lstrip("@")

    # 1. Автопідключення менеджера (@Nazar_tyt без урахування регістру)
    if user_username and user_username.lower() == settings.manager_username.lower():
        await db.save_manager_chat_id(
            chat_id=message.chat.id,
            user_id=user.id,
            username=user_username,
        )
        logger.info(
            "Менеджер @%s підключений: chat_id=%s, user_id=%s",
            user_username,
            message.chat.id,
            user.id,
        )
        await message.answer(
            "Вы подключены как менеджер ZARTY SHOP. Сюда будут приходить новые заказы ✅"
        )
        # Якщо менеджер прийшов без deep-link конкретного замовлення — на цьому завершуємо
        if not payload:
            await message.answer(
                "📋 Команди менеджера:\n"
                "• /orders — останні 10 замовлень\n"
                "• /stats — статистика замовлень\n"
                "• /manager — статус підключення",
                reply_markup=main_menu_keyboard(settings),
            )
            return

    # 2. Deep-link після оформлення замовлення на сайті: /start order_ZS-1001
    if payload.startswith("order_"):
        order_code = payload[len("order_") :].strip().upper()
        order = await db.attach_client_to_order(
            order_code=order_code,
            client_tg_id=user.id,
            client_username=user_username,
        )
        if order:
            await message.answer(
                format_client_order_summary(order, settings),
                reply_markup=client_payment_keyboard(settings, order_code=order["order_code"]),
                disable_web_page_preview=True,
            )
            return
        await message.answer(
            f"Замовлення <b>{order_code}</b> не знайдено у базі. "
            "Ви можете оформити замовлення тут або написати менеджеру.",
            reply_markup=main_menu_keyboard(settings),
        )
        return

    # 3. Стандартне вітання клієнта
    await message.answer(
        f"Вітаємо у <b>{settings.bot_display_name}</b> 🔵\n\n"
        "Тут ви можете швидко оформити замовлення, отримати офіційні реквізити ФОП "
        "для оплати, підтвердити переказ кнопкою <b>«Оплатив ✅»</b> або зв'язатися "
        f"з нашим менеджером @{settings.manager_username}.\n\n"
        "Оберіть потрібний розділ нижче:",
        reply_markup=main_menu_keyboard(settings),
        disable_web_page_preview=True,
    )
