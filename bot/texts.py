"""Шаблони повідомлень для клієнтів та менеджера ZARTY SHOP | ЗАМОВЛЕННЯ."""
from __future__ import annotations

import html
from typing import Any, Dict, Optional

from config import Settings
from storefront import due_now

STATUS_LABELS = {
    "new": "🆕 Нове замовлення",
    "payment_reported": "💳 Клієнт натиснув «Оплатив ✅»",
    "paid": "✅ Оплату підтверджено",
    "shipped": "📦 Відправлено Новою Поштою",
    "cancelled": "❌ Скасовано",
}


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def format_price(amount: Any) -> str:
    try:
        num = int(amount)
    except (TypeError, ValueError):
        num = 0
    return f"{num:,}".replace(",", " ") + " грн"


def format_payment_requisites(
    settings: Settings,
    order: Optional[Dict[str, Any]] = None,
) -> str:
    """Формує повідомлення з реквізитами ФОП для клієнта (з копіюванням по тапу)."""
    lines = [
        f"<b>{_esc(settings.bot_display_name)}</b>",
        "",
    ]
    if order:
        lines.append(f"🧾 Замовлення: <b>{_esc(order['order_code'])}</b>")
        amount = due_now(order)
        balance = int(order["total_amount"]) - amount
        if balance:
            lines.append(f"Загальна сума: {format_price(order['total_amount'])}")
            lines.append(f"До сплати при отриманні за товар: {format_price(balance)}")
        lines.append(f"💵 До сплати зараз: <b>{format_price(amount)}</b>")
        lines.append("")

    lines.extend(
        [
            f"IBAN: <code>{_esc(settings.payment_iban)}</code>",
            f"Отримувач: <b>{_esc(settings.payment_recipient)}</b>",
            f"ЄДРПОУ отримувача: <code>{_esc(settings.payment_edrpou)}</code>",
            f"<b>Обов'язково! Призначення платежу:</b> <code>{_esc(settings.payment_purpose)}</code>",
            "",
            "<i>Натисніть на IBAN, ЄДРПОУ або призначення, щоб миттєво скопіювати.</i>",
            "Після оплати натисніть кнопку <b>«Оплатив ✅»</b> нижче.",
        ]
    )
    return "\n".join(lines)


def format_client_order_summary(order: Dict[str, Any], settings: Settings) -> str:
    """Повідомлення клієнту з деталями замовлення + реквізитами."""
    items_lines = []
    for idx, item in enumerate(order.get("items", []), start=1):
        qty = int(item.get("quantity", 1))
        price = int(item.get("price", 0))
        variant = f" · {_esc(item['color'])}" if item.get("color") else ""
        if item.get("sku"):
            variant += f" · {_esc(item['sku'])}"
        items_lines.append(
            f"{idx}. <b>{_esc(item.get('name'))}{variant}</b>\n"
            f"   Розмір: <b>{_esc(item.get('size', '-'))}</b> | "
            f"{qty} шт. × {format_price(price)} = <b>{format_price(qty * price)}</b>"
        )

    header = "\n".join(
        [
            f"🛍 <b>Ваше замовлення {_esc(order['order_code'])} прийнято!</b>",
            "",
            *items_lines,
            "",
            f"🚚 Доставка: {_esc(order.get('city'))}, {_esc(order.get('delivery_type'))} — {_esc(order.get('delivery_branch'))}",
            f"💳 Спосіб оплати: {_esc(order.get('payment_method'))}",
            "",
            "━━━━━━━━━━━━━━━━━━━━",
            "",
        ]
    )
    return header + format_payment_requisites(settings, order=order)


def format_manager_order_notification(
    order: Dict[str, Any],
    *,
    event_title: str = "🆕 НОВЕ ЗАМОВЛЕННЯ",
    tg_user_override: Optional[Dict[str, Any]] = None,
) -> str:
    """Повне повідомлення про замовлення для менеджера @Nazar_tyt."""
    items_lines = []
    for idx, item in enumerate(order.get("items", []), start=1):
        qty = int(item.get("quantity", 1))
        price = int(item.get("price", 0))
        sku = item.get("sku")
        sku_part = f" [{_esc(sku)}]" if sku else ""
        variant = f" · {_esc(item['color'])}" if item.get("color") else ""
        items_lines.append(
            f"{idx}. <b>{_esc(item.get('name'))}{variant}</b>{sku_part}\n"
            f"   • Розмір: <b>{_esc(item.get('size', '-'))}</b>\n"
            f"   • Кількість: <b>{qty} шт.</b> × {format_price(price)} = <b>{format_price(qty * price)}</b>"
        )

    username = (order.get("telegram_username") or "").strip().lstrip("@")
    if not username and tg_user_override and tg_user_override.get("username"):
        username = str(tg_user_override["username"]).lstrip("@")

    tg_display = f"@{_esc(username)}" if username else "не вказано"
    if not username and (order.get("client_tg_id") or (tg_user_override and tg_user_override.get("id"))):
        uid = order.get("client_tg_id") or tg_user_override.get("id")
        tg_display = f"<a href='tg://user?id={uid}'>Профіль клієнта (ID: {uid})</a>"

    source_label = "🌐 Сайт ZARTY SHOP" if order.get("source") == "site" else "🤖 Telegram-бот"
    status_text = STATUS_LABELS.get(order.get("status", "new"), order.get("status", "new"))

    lines = [
        f"<b>{event_title}</b>",
        f"Замовлення: <b>{_esc(order['order_code'])}</b> | {source_label}",
        f"Статус: {status_text}",
        "",
        "<b>📦 Склад замовлення:</b>",
        *items_lines,
        "",
        f"💰 <b>Загальна сума: {format_price(order.get('total_amount', 0))}</b>",
        "",
        "<b>👤 Дані клієнта:</b>",
        f"• Ім'я: <b>{_esc(order.get('customer_name'))}</b>",
        f"• Телефон: <code>{_esc(order.get('phone'))}</code>",
        f"• Telegram: {tg_display}",
        "",
        "<b>🚚 Доставка Новою Поштою:</b>",
        f"• Місто: {_esc(order.get('city'))}",
        f"• Тип: {_esc(order.get('delivery_type'))}",
        f"• Відділення / адреса: <b>{_esc(order.get('delivery_branch'))}</b>",
        f"• Оплата: {_esc(order.get('payment_method'))}",
    ]

    if order.get("comment"):
        lines.append(f"• Коментар: <i>{_esc(order['comment'])}</i>")

    return "\n".join(lines)
