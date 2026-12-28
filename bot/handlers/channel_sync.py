"""Автоматична синхронізація нових постів із Telegram-каналу @Zartyyshop1 прямо на сайт."""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List
from urllib.parse import urlparse

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from channel_parser import parse_channel_post_to_product
from config import Settings
from database import Database
from texts import format_price

logger = logging.getLogger(__name__)
router = Router(name="channel_sync_handler")

# Буфер для об'єднання фото-альбомів (media_group_id) з каналу
_album_buffers: Dict[str, Dict[str, Any]] = {}
_album_tasks: Dict[str, asyncio.Task[None]] = {}


def _expected_channel_username(settings: Settings) -> str:
    parsed = urlparse(settings.channel_url)
    path = (parsed.path or "").strip("/")
    return path.split("/")[0].lstrip("@").lower() if path else ""


def _is_target_channel(message: Message, settings: Settings) -> bool:
    expected = _expected_channel_username(settings)
    if not expected:
        return True
    chat_username = (message.chat.username or "").strip().lstrip("@").lower()
    # Якщо у каналу немає публічного username (приватний канал), теж дозволяємо адмін-боту синхронізувати
    if not chat_username:
        return True
    return chat_username == expected


async def _save_and_notify(
    *,
    message_id: int,
    text: str,
    photo_file_ids: List[str],
    date_iso: str,
    bot: Bot,
    db: Database,
    settings: Settings,
    is_edit: bool = False,
) -> None:
    product = parse_channel_post_to_product(
        message_id=message_id,
        text=text,
        photo_file_ids=photo_file_ids,
        date_iso=date_iso,
    )
    if not product:
        logger.info("Пост каналу #%s пропущено (не розпізнано ціну товару).", message_id)
        return

    # Якщо редагування тексту не містило фото, зберігаємо раніше збережені фото
    existing = await db.get_product_by_id(product["id"])
    if existing and not product["images"]:
        product["images"] = existing.get("images", [])

    await db.upsert_product(product)
    logger.info(
        "Товар %s (%s, %s грн) %s на сайт із Telegram-каналу!",
        product["id"],
        product["name"],
        product["price"],
        "оновлено" if is_edit else "додано",
    )

    manager_chat_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
    if not manager_chat_id:
        return

    site_base = settings.site_url.rstrip("/")
    product_url = f"{site_base}/#/product/{product['slug']}"
    action_title = "✏️ Товар на сайті оновлено з каналу" if is_edit else "🆕 Новий товар автоматично додано на сайт!"
    stock_str = "В наявності" if product["in_stock"] else "Немає в наявності"

    msg_text = (
        f"<b>{action_title}</b>\n\n"
        f"👕 <b>{product['name']}</b>\n"
        f"💰 Ціна: <b>{format_price(product['price'])}</b>\n"
        f"📏 Розміри: {', '.join(product['sizes'])}\n"
        f"📂 Категорія: {product['category_label']}\n"
        f"📸 Фото: {len(product['images'])} шт. | {stock_str}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🌐 Відкрити на сайті", url=product_url)],
            [
                InlineKeyboardButton(
                    text="🗑 Приховати з сайту",
                    callback_data=f"ch:hide:{product['id']}",
                )
            ],
        ]
    )
    try:
        await bot.send_message(
            chat_id=manager_chat_id,
            text=msg_text,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Не вдалося сповістити менеджера про автопублікацію товару: %s", exc)


async def _flush_album(
    group_id: str,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    await asyncio.sleep(2.5)
    entry = _album_buffers.pop(group_id, None)
    _album_tasks.pop(group_id, None)
    if not entry:
        return

    await _save_and_notify(
        message_id=entry["message_id"],
        text=entry["text"],
        photo_file_ids=entry["photos"],
        date_iso=entry["date_iso"],
        bot=bot,
        db=db,
        settings=settings,
        is_edit=False,
    )


@router.channel_post()
async def on_channel_post(
    message: Message,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    if not _is_target_channel(message, settings):
        return

    text = (message.caption or message.text or "").strip()
    photo_id = message.photo[-1].file_id if message.photo else None
    date_iso = message.date.isoformat() if message.date else ""

    if message.media_group_id:
        gid = str(message.media_group_id)
        entry = _album_buffers.get(gid)
        if not entry:
            entry = {
                "message_id": message.message_id,
                "text": text,
                "photos": [],
                "date_iso": date_iso,
            }
            _album_buffers[gid] = entry
        else:
            if text and not entry["text"]:
                entry["text"] = text
                entry["message_id"] = message.message_id
        if photo_id:
            entry["photos"].append(photo_id)

        old_task = _album_tasks.get(gid)
        if old_task and not old_task.done():
            old_task.cancel()
        _album_tasks[gid] = asyncio.create_task(_flush_album(gid, bot, db, settings))
        return

    await _save_and_notify(
        message_id=message.message_id,
        text=text,
        photo_file_ids=[photo_id] if photo_id else [],
        date_iso=date_iso,
        bot=bot,
        db=db,
        settings=settings,
        is_edit=False,
    )


@router.edited_channel_post()
async def on_edited_channel_post(
    message: Message,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    if not _is_target_channel(message, settings):
        return

    text = (message.caption or message.text or "").strip()
    photo_id = message.photo[-1].file_id if message.photo else None
    date_iso = message.date.isoformat() if message.date else ""

    await _save_and_notify(
        message_id=message.message_id,
        text=text,
        photo_file_ids=[photo_id] if photo_id else [],
        date_iso=date_iso,
        bot=bot,
        db=db,
        settings=settings,
        is_edit=True,
    )


@router.callback_query(F.data.startswith("ch:hide:"))
async def cb_hide_channel_product(callback: CallbackQuery, db: Database) -> None:
    product_id = callback.data.split(":", 2)[2]
    await db.set_product_hidden(product_id, hidden=True)
    await callback.answer("Товар приховано з сайту")
    try:
        await callback.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="👁 Повернути на сайт",
                            callback_data=f"ch:show:{product_id}",
                        )
                    ]
                ]
            )
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("ch:show:"))
async def cb_show_channel_product(callback: CallbackQuery, db: Database) -> None:
    product_id = callback.data.split(":", 2)[2]
    await db.set_product_hidden(product_id, hidden=False)
    await callback.answer("Товар знову відображається на сайті ✅")
    try:
        await callback.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🗑 Приховати з сайту",
                            callback_data=f"ch:hide:{product_id}",
                        )
                    ]
                ]
            )
        )
    except Exception:
        pass
