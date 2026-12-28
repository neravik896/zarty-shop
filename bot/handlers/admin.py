"""Команди та інлайн-дії менеджера ZARTY SHOP (@Nazar_tyt / ADMIN_CHAT_ID)."""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards import manager_order_keyboard
from texts import STATUS_LABELS, format_manager_order_notification, format_price

logger = logging.getLogger(__name__)
router = Router(name="admin_handler")


async def _is_manager(user_id: int, username: str, db: Database, settings: Settings) -> bool:
    clean_username = (username or "").strip().lstrip("@").lower()
    if clean_username and clean_username == settings.manager_username.lower():
        return True
    if settings.admin_chat_id and user_id == settings.admin_chat_id:
        return True
    saved_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
    return bool(saved_id and user_id == saved_id)


@router.message(Command("manager"))
async def cmd_manager_status(message: Message, db: Database, settings: Settings) -> None:
    user = message.from_user
    if not user or not await _is_manager(user.id, user.username or "", db, settings):
        await message.answer("Ця команда доступна лише менеджеру ZARTY SHOP.")
        return

    saved_chat_id = await db.get_manager_chat_id(fallback_admin_chat_id=None)
    lines = [
        "<b>⚙️ Статус підключення менеджера ZARTY SHOP</b>",
        f"• Очікуваний username: <b>@{settings.manager_username}</b>",
        f"• Збережений manager_chat_id: <code>{saved_chat_id or 'не підключено'}</code>",
        f"• Резервний ADMIN_CHAT_ID (.env): <code>{settings.admin_chat_id or 'не задано'}</code>",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("orders"))
async def cmd_recent_orders(message: Message, db: Database, settings: Settings) -> None:
    user = message.from_user
    if not user or not await _is_manager(user.id, user.username or "", db, settings):
        await message.answer("Ця команда доступна лише менеджеру ZARTY SHOP.")
        return

    orders = await db.get_recent_orders(limit=10)
    if not orders:
        await message.answer("Замовлень ще немає.")
        return

    lines = ["<b>📋 Останні 10 замовлень ZARTY SHOP:</b>", ""]
    for o in orders:
        st = STATUS_LABELS.get(o["status"], o["status"])
        tg = f"@{o['telegram_username']}" if o.get("telegram_username") else o.get("phone", "")
        lines.append(
            f"• <b>{o['order_code']}</b> | {format_price(o['total_amount'])} | {st}\n"
            f"  {o['customer_name']} ({tg}) — {o['city']}"
        )
    await message.answer("\n".join(lines))


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, settings: Settings) -> None:
    user = message.from_user
    if not user or not await _is_manager(user.id, user.username or "", db, settings):
        await message.answer("Ця команда доступна лише менеджеру ZARTY SHOP.")
        return

    st = await db.get_stats()
    await message.answer(
        "<b>📊 Статистика ZARTY SHOP</b>\n\n"
        f"• Усього замовлень: <b>{st['total_orders']}</b>\n"
        f"• Загальна сума: <b>{format_price(st['total_sum'])}</b>\n"
        f"• Оплачено / відправлено: <b>{st['paid_orders']}</b> ({format_price(st['paid_sum'])})"
    )


@router.callback_query(F.data.startswith("mgr:contact:"))
async def cb_manager_contact(callback: CallbackQuery, db: Database) -> None:
    order_code = callback.data.split(":", 2)[2]
    order = await db.get_order_by_code(order_code)
    if not order:
        await callback.answer("Замовлення не знайдено", show_alert=True)
        return
    await callback.answer(
        f"Клієнт не вказав @username. Телефон: {order['phone']}",
        show_alert=True,
    )


@router.callback_query(F.data.startswith("mgr:status:"))
async def cb_manager_update_status(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    user = callback.from_user
    if not await _is_manager(user.id, user.username or "", db, settings):
        await callback.answer("Недостатньо прав.", show_alert=True)
        return

    _, _, order_code, new_status = callback.data.split(":", 3)
    order = await db.update_order_status(order_code, new_status)
    if not order:
        await callback.answer("Замовлення не знайдено.", show_alert=True)
        return

    status_label = STATUS_LABELS.get(new_status, new_status)
    await callback.answer(f"Статус оновлено: {status_label}")

    try:
        await callback.message.edit_text(
            format_manager_order_notification(
                order,
                event_title=f"📌 ОНОВЛЕНО СТАТУС: {order['order_code']}",
            ),
            reply_markup=manager_order_keyboard(order),
            disable_web_page_preview=True,
        )
    except Exception:
        pass

    # Сповіщаємо клієнта у Telegram, якщо він підключений до бота
    if order.get("client_tg_id"):
        client_messages = {
            "paid": (
                f"✅ Оплату по замовленню <b>{order_code}</b> підтверджено!\n"
                "Готуємо посилку до відправки Новою Поштою."
            ),
            "shipped": (
                f"📦 Ваше замовлення <b>{order_code}</b> передано на відправку Новою Поштою!\n"
                f"Якщо є питання — пишіть менеджеру @{settings.manager_username}."
            ),
            "cancelled": (
                f"❌ Замовлення <b>{order_code}</b> скасовано.\n"
                f"За деталями зверніться до менеджера @{settings.manager_username}."
            ),
        }
        client_text = client_messages.get(new_status)
        if client_text:
            try:
                await bot.send_message(chat_id=order["client_tg_id"], text=client_text)
            except Exception as exc:
                logger.warning("Не вдалося сповістити клієнта %s: %s", order["client_tg_id"], exc)
