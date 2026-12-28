"""Інлайн-клавіатури Telegram-бота ZARTY SHOP | ЗАМОВЛЕННЯ."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import Settings


def main_menu_keyboard(settings: Settings) -> InlineKeyboardMarkup:
    """Головне меню клієнта."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🛍 Оформити замовлення",
                    callback_data="menu:order",
                )
            ],
            [
                InlineKeyboardButton(
                    text="💳 Реквізити для оплати (ФОП)",
                    callback_data="menu:requisites",
                ),
                InlineKeyboardButton(
                    text="📦 Мої замовлення",
                    callback_data="menu:my_orders",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Зв'язатися з менеджером",
                    url=settings.manager_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text="Перейти в канал",
                    url=settings.channel_url,
                )
            ],
        ]
    )


def client_payment_keyboard(
    settings: Settings,
    order_code: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """Обов'язкові інлайн-кнопки після оформлення замовлення / показу реквізитів."""
    paid_cb = f"paid:{order_code}" if order_code else "paid:manual"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Оплатив ✅",
                    callback_data=paid_cb,
                )
            ],
            [
                InlineKeyboardButton(
                    text="Зв'язатися з менеджером",
                    url=settings.manager_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text="Перейти в канал",
                    url=settings.channel_url,
                )
            ],
        ]
    )


def manager_order_keyboard(
    order: Dict[str, Any],
    *,
    client_tg_id: Optional[int] = None,
    client_username: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """Клавіатура менеджера з кнопкою «Написати клієнту» та керуванням статусом."""
    username = (client_username or order.get("telegram_username") or "").strip().lstrip("@")
    uid = client_tg_id or order.get("client_tg_id")
    order_code = order["order_code"]

    rows: List[List[InlineKeyboardButton]] = []

    # Головна кнопка «Написати клієнту»
    if username:
        rows.append(
            [
                InlineKeyboardButton(
                    text="💬 Написати клієнту",
                    url=f"https://t.me/{username}",
                )
            ]
        )
    elif uid:
        rows.append(
            [
                InlineKeyboardButton(
                    text="💬 Написати клієнту",
                    url=f"tg://user?id={uid}",
                )
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📞 Написати клієнту (телефон)",
                    callback_data=f"mgr:contact:{order_code}",
                )
            ]
        )

    # Керування статусом замовлення
    rows.append(
        [
            InlineKeyboardButton(
                text="✅ Підтвердити оплату",
                callback_data=f"mgr:status:{order_code}:paid",
            ),
            InlineKeyboardButton(
                text="📦 Відправлено",
                callback_data=f"mgr:status:{order_code}:shipped",
            ),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Скасувати",
                callback_data=f"mgr:status:{order_code}:cancelled",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def catalog_products_keyboard(products: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
    """Вибір товару з каталогу при оформленні прямо в боті."""
    rows: List[List[InlineKeyboardButton]] = []
    for p in products[:15]:
        if p.get("in_stock") is False:
            continue
        title = f"{p.get('name', 'Товар')} — {p.get('price', 0)} ₴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=title[:60],
                    callback_data=f"pick_prod:{p.get('id')}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="✏️ Ввести назву товару вручну",
                callback_data="pick_prod:custom",
            )
        ]
    )
    rows.append([InlineKeyboardButton(text="↩️ Скасувати", callback_data="order:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def sizes_keyboard(sizes: List[str]) -> InlineKeyboardMarkup:
    """Клавіатура вибору розміру (XS/S/M/L/XL)."""
    available = sizes or ["XS", "S", "M", "L", "XL"]
    row = [
        InlineKeyboardButton(text=sz, callback_data=f"pick_size:{sz}")
        for sz in available
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            row,
            [InlineKeyboardButton(text="↩️ Скасувати", callback_data="order:cancel")],
        ]
    )


def quantity_keyboard() -> InlineKeyboardMarkup:
    """Клавіатура вибору кількості."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 шт.", callback_data="pick_qty:1"),
                InlineKeyboardButton(text="2 шт.", callback_data="pick_qty:2"),
                InlineKeyboardButton(text="3 шт.", callback_data="pick_qty:3"),
            ],
            [InlineKeyboardButton(text="↩️ Скасувати", callback_data="order:cancel")],
        ]
    )


def delivery_type_keyboard() -> InlineKeyboardMarkup:
    """Вибір типу доставки Новою Поштою."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏢 Відділення Нової Пошти",
                    callback_data="pick_del:Відділення Нової Пошти",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📮 Поштомат Нової Пошти",
                    callback_data="pick_del:Поштомат Нової Пошти",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🚚 Кур'єр Нової Пошти",
                    callback_data="pick_del:Кур'єр Нової Пошти",
                )
            ],
            [InlineKeyboardButton(text="↩️ Скасувати", callback_data="order:cancel")],
        ]
    )
