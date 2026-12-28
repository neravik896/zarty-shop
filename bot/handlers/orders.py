"""Оформлення замовлень у боті, кнопка «Оплатив ✅», пересилання чеків, перегляд замовлень."""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import Settings
from database import Database, load_catalog_products
from keyboards import (
    catalog_products_keyboard,
    client_payment_keyboard,
    delivery_type_keyboard,
    main_menu_keyboard,
    quantity_keyboard,
    sizes_keyboard,
)
from services import notify_manager_order
from texts import (
    STATUS_LABELS,
    format_client_order_summary,
    format_payment_requisites,
    format_price,
)

logger = logging.getLogger(__name__)
router = Router(name="orders_handler")


class OrderFSM(StatesGroup):
    choosing_product = State()
    entering_custom_product = State()
    choosing_size = State()
    choosing_quantity = State()
    entering_name = State()
    entering_phone = State()
    entering_city = State()
    choosing_delivery_type = State()
    entering_branch = State()
    waiting_receipt = State()


# ------------------------------------------------------------------
# Кнопки головного меню
# ------------------------------------------------------------------
@router.callback_query(F.data == "menu:requisites")
async def cb_show_requisites(callback: CallbackQuery, settings: Settings) -> None:
    await callback.answer()
    await callback.message.answer(
        format_payment_requisites(settings),
        reply_markup=client_payment_keyboard(settings, order_code=None),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "menu:my_orders")
async def cb_my_orders(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    await callback.answer()
    orders = await db.get_client_orders(callback.from_user.id, limit=7)
    if not orders:
        await callback.message.answer(
            "У вас ще немає замовлень у боті.\n"
            "Натисніть <b>«🛍 Оформити замовлення»</b>, щоб створити перше замовлення!",
            reply_markup=main_menu_keyboard(settings),
        )
        return

    lines = ["<b>📦 Ваші останні замовлення у ZARTY SHOP:</b>", ""]
    for o in orders:
        status = STATUS_LABELS.get(o["status"], o["status"])
        items_str = ", ".join(
            f"{i.get('name')} ({i.get('size')}) ×{i.get('quantity')}"
            for i in o.get("items", [])
        )
        lines.append(
            f"• <b>{o['order_code']}</b> — {format_price(o['total_amount'])}\n"
            f"  {items_str}\n"
            f"  Статус: {status}"
        )

    await callback.message.answer(
        "\n".join(lines),
        reply_markup=main_menu_keyboard(settings),
    )


@router.callback_query(F.data == "order:cancel")
async def cb_order_cancel(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await callback.answer("Скасовано")
    await callback.message.answer(
        "Оформлення замовлення скасовано. Ви повернулися до головного меню.",
        reply_markup=main_menu_keyboard(settings),
    )


# ------------------------------------------------------------------
# Покрокове оформлення замовлення прямо в боті (FSM)
# ------------------------------------------------------------------
@router.callback_query(F.data == "menu:order")
async def cb_start_order(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await callback.answer()
    products = load_catalog_products(settings.products_json_path)
    await state.set_state(OrderFSM.choosing_product)
    await callback.message.answer(
        "<b>🛍 Оформлення замовлення ZARTY SHOP</b>\n\n"
        "Оберіть товар із каталогу або введіть назву вручну:",
        reply_markup=catalog_products_keyboard(products),
    )


@router.callback_query(OrderFSM.choosing_product, F.data.startswith("pick_prod:"))
async def cb_pick_product(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await callback.answer()
    prod_id = callback.data.split(":", 1)[1]

    if prod_id == "custom":
        await state.set_state(OrderFSM.entering_custom_product)
        await callback.message.answer(
            "Напишіть назву товару (та за бажанням ціну з каналу), який хочете замовити:"
        )
        return

    products = load_catalog_products(settings.products_json_path)
    selected = next((p for p in products if str(p.get("id")) == prod_id), None)
    if not selected:
        await callback.message.answer("Товар не знайдено. Спробуйте обрати ще раз.")
        return

    await state.update_data(
        product_id=str(selected.get("id")),
        sku=selected.get("sku", ""),
        product_name=selected.get("name", "Товар ZARTY SHOP"),
        price=int(selected.get("price", 0)),
        available_sizes=selected.get("sizes") or ["XS", "S", "M", "L", "XL"],
    )
    await state.set_state(OrderFSM.choosing_size)
    await callback.message.answer(
        f"Обрано: <b>{selected.get('name')}</b> ({format_price(selected.get('price', 0))})\n\n"
        "Оберіть розмір:",
        reply_markup=sizes_keyboard(selected.get("sizes") or ["XS", "S", "M", "L", "XL"]),
    )


@router.message(OrderFSM.entering_custom_product)
async def msg_custom_product(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if len(text) < 2:
        await message.answer("Вкажіть, будь ласка, назву товару.")
        return
    await state.update_data(
        product_id="custom",
        sku="",
        product_name=text,
        price=0,
        available_sizes=["XS", "S", "M", "L", "XL"],
    )
    await state.set_state(OrderFSM.choosing_size)
    await message.answer(
        f"Товар: <b>{text}</b>\n\nОберіть розмір:",
        reply_markup=sizes_keyboard(["XS", "S", "M", "L", "XL"]),
    )


@router.callback_query(OrderFSM.choosing_size, F.data.startswith("pick_size:"))
async def cb_pick_size(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    size = callback.data.split(":", 1)[1]
    await state.update_data(size=size)
    await state.set_state(OrderFSM.choosing_quantity)
    await callback.message.answer(
        f"Розмір: <b>{size}</b>\n\nОберіть кількість (або надішліть число повідомленням):",
        reply_markup=quantity_keyboard(),
    )


@router.callback_query(OrderFSM.choosing_quantity, F.data.startswith("pick_qty:"))
async def cb_pick_qty(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    qty = int(callback.data.split(":", 1)[1])
    await state.update_data(quantity=qty)
    await state.set_state(OrderFSM.entering_name)
    await callback.message.answer("Введіть ваше <b>ім'я та прізвище</b> (для Нової Пошти):")


@router.message(OrderFSM.choosing_quantity)
async def msg_pick_qty(message: Message, state: FSMContext) -> None:
    try:
        qty = int((message.text or "").strip())
        if not 1 <= qty <= 20:
            raise ValueError
    except ValueError:
        await message.answer("Введіть коректну кількість від 1 до 20.")
        return
    await state.update_data(quantity=qty)
    await state.set_state(OrderFSM.entering_name)
    await message.answer("Введіть ваше <b>ім'я та прізвище</b> (для Нової Пошти):")


@router.message(OrderFSM.entering_name)
async def msg_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Введіть, будь ласка, коректне ім'я та прізвище.")
        return
    await state.update_data(customer_name=name)
    await state.set_state(OrderFSM.entering_phone)
    await message.answer("Введіть ваш <b>номер телефону</b> (наприклад, +380991234567):")


@router.message(OrderFSM.entering_phone)
async def msg_phone(message: Message, state: FSMContext) -> None:
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 9:
        await message.answer("Схоже, номер телефону неповний. Введіть у форматі +380XXXXXXXXX:")
        return
    await state.update_data(phone=phone)
    await state.set_state(OrderFSM.entering_city)
    await message.answer("Вкажіть <b>місто / населений пункт</b> доставки Новою Поштою:")


@router.message(OrderFSM.entering_city)
async def msg_city(message: Message, state: FSMContext) -> None:
    city = (message.text or "").strip()
    if len(city) < 2:
        await message.answer("Вкажіть, будь ласка, назву міста.")
        return
    await state.update_data(city=city)
    await state.set_state(OrderFSM.choosing_delivery_type)
    await message.answer(
        "Оберіть тип доставки Новою Поштою:",
        reply_markup=delivery_type_keyboard(),
    )


@router.callback_query(OrderFSM.choosing_delivery_type, F.data.startswith("pick_del:"))
async def cb_delivery_type(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    delivery_type = callback.data.split(":", 1)[1]
    await state.update_data(delivery_type=delivery_type)
    await state.set_state(OrderFSM.entering_branch)
    await callback.message.answer(
        f"Обрано: <b>{delivery_type}</b>.\n"
        "Напишіть номер відділення, номер поштомату або адресу доставки:"
    )


@router.message(OrderFSM.entering_branch)
async def msg_branch(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    branch = (message.text or "").strip()
    if not branch:
        await message.answer("Вкажіть номер відділення, поштомату або адресу.")
        return

    data = await state.get_data()
    user = message.from_user
    username = (user.username or "").lstrip("@") if user else ""

    item = {
        "product_id": data.get("product_id", "custom"),
        "sku": data.get("sku", ""),
        "name": data.get("product_name", "Товар ZARTY SHOP"),
        "size": data.get("size", "M"),
        "quantity": int(data.get("quantity", 1)),
        "price": int(data.get("price", 0)),
    }

    order = await db.create_order(
        source="bot",
        customer_name=data["customer_name"],
        phone=data["phone"],
        telegram_username=username,
        city=data["city"],
        delivery_type=data.get("delivery_type", "Відділення Нової Пошти"),
        delivery_branch=branch,
        payment_method="Оплата за реквізитами ФОП (IBAN)",
        comment="",
        items=[item],
        client_tg_id=user.id if user else None,
    )
    await state.clear()

    # 1. Надсилаємо повне сповіщення менеджеру
    await notify_manager_order(
        bot=bot,
        db=db,
        settings=settings,
        order=order,
        event_title="🆕 НОВЕ ЗАМОВЛЕННЯ (З TELEGRAM-БОТА)",
        client_tg_id=user.id if user else None,
        client_username=username,
    )

    # 2. Надсилаємо клієнту реквізити + 3 інлайн-кнопки
    await message.answer(
        format_client_order_summary(order, settings),
        reply_markup=client_payment_keyboard(settings, order_code=order["order_code"]),
        disable_web_page_preview=True,
    )


# ------------------------------------------------------------------
# Натискання клієнтом кнопки «Оплатив ✅»
# ------------------------------------------------------------------
@router.callback_query(F.data.startswith("paid:"))
async def cb_paid(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    await callback.answer("Повідомлення надіслано менеджеру ✅")
    order_ref = callback.data.split(":", 1)[1]
    user = callback.from_user
    username = (user.username or "").lstrip("@")

    order = None
    if order_ref != "manual":
        order = await db.attach_client_to_order(order_ref, user.id, username)
        if order:
            order = await db.update_order_status(order["order_code"], "payment_reported")
    else:
        # Шукаємо останнє замовлення цього клієнта, якщо натиснув із меню реквізитів
        latest = await db.get_latest_client_order(user.id)
        if latest:
            order = await db.update_order_status(latest["order_code"], "payment_reported")

    if order:
        await notify_manager_order(
            bot=bot,
            db=db,
            settings=settings,
            order=order,
            event_title="💰 КЛІЄНТ НАТИСНУВ «ОПЛАТИВ ✅»",
            client_tg_id=user.id,
            client_username=username,
        )
        await state.set_state(OrderFSM.waiting_receipt)
        await state.update_data(receipt_order_code=order["order_code"])
        await callback.message.answer(
            f"✅ Дякуємо! Ми повідомили менеджера про оплату замовлення <b>{order['order_code']}</b>.\n\n"
            "📸 За бажанням надішліть сюди <b>скріншот або PDF квитанції</b> — бот миттєво перешле його менеджеру для швидшого підтвердження.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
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
            ),
        )
    else:
        # Клієнт оплатив без попередньо прив'язаного замовлення в БД — все одно сповіщаємо менеджера
        manager_chat_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
        if manager_chat_id:
            contact_btn = (
                InlineKeyboardButton(text="💬 Написати клієнту", url=f"https://t.me/{username}")
                if username
                else InlineKeyboardButton(text="💬 Написати клієнту", url=f"tg://user?id={user.id}")
            )
            tg_label = f"@{username}" if username else f"ID: {user.id}"
            try:
                await bot.send_message(
                    chat_id=manager_chat_id,
                    text=(
                        "<b>💰 КЛІЄНТ НАТИСНУВ «ОПЛАТИВ ✅»</b>\n\n"
                        f"👤 Клієнт: <b>{user.full_name}</b> ({tg_label})\n"
                        "Замовлення не прив'язане до коду — уточніть деталі або дочекайтеся скріншоту квитанції."
                    ),
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[contact_btn]]),
                )
            except Exception as exc:
                logger.exception("Помилка відправки сповіщення про оплату: %s", exc)

        await state.set_state(OrderFSM.waiting_receipt)
        await state.update_data(receipt_order_code="")
        await callback.message.answer(
            "✅ Дякуємо! Менеджер отримав повідомлення про вашу оплату.\n"
            "📸 Надішліть сюди скріншот квитанції, щоб ми швидше перевірили платіж та відправили посилку."
        )


@router.message(OrderFSM.waiting_receipt, F.photo | F.document)
async def msg_receipt(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    settings: Settings,
) -> None:
    data = await state.get_data()
    order_code = data.get("receipt_order_code") or "без номера"
    user = message.from_user
    username = (user.username or "").lstrip("@") if user else ""

    manager_chat_id = await db.get_manager_chat_id(fallback_admin_chat_id=settings.admin_chat_id)
    if manager_chat_id:
        contact_btn = (
            InlineKeyboardButton(text="💬 Написати клієнту", url=f"https://t.me/{username}")
            if username
            else InlineKeyboardButton(text="💬 Написати клієнту", url=f"tg://user?id={user.id}")
        )
        caption = (
            f"🧾 <b>Квитанція про оплату</b>\n"
            f"Замовлення: <b>{order_code}</b>\n"
            f"Клієнт: <b>{user.full_name}</b> ({'@' + username if username else f'ID: {user.id}'})"
        )
        try:
            if message.photo:
                await bot.send_photo(
                    chat_id=manager_chat_id,
                    photo=message.photo[-1].file_id,
                    caption=caption,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[contact_btn]]),
                )
            elif message.document:
                await bot.send_document(
                    chat_id=manager_chat_id,
                    document=message.document.file_id,
                    caption=caption,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[contact_btn]]),
                )
        except Exception as exc:
            logger.exception("Не вдалося переслати квитанцію менеджеру: %s", exc)

    await state.clear()
    await message.answer(
        "✅ Квитанцію передано менеджеру! Після перевірки оплати ми повідомимо вам номер ТТН Нової Пошти.",
        reply_markup=main_menu_keyboard(settings),
    )
