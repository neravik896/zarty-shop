"""Спільні правила вітрини, оформлення і повідомлень у Telegram."""
from __future__ import annotations

import re

FULL = "Повна оплата за реквізитами ФОП (IBAN)"
DEPOSIT = 200
COD = f"Передплата {DEPOSIT} грн на ФОП + накладений платіж"
DELIVERY = ("Відділення Нової Пошти", "Поштомат Нової Пошти", "Кур'єр Нової Пошти")


def due_now(order):
    total = int(order["total_amount"])
    return min(total, DEPOSIT) if order.get("payment_method") == COD else total


def present_product(row):
    """Виправляємо розмітку старого імпорту лише на читанні, без перезапису залишків."""
    p = dict(row)
    name = re.sub(r"^Зіпка\s+Зіпка\s+", "Зіпка ", p["name"]).replace("пакувані", "пакуванні")
    if p.get("category") == "other":
        if name.startswith("Месенджер через плече"):
            p.update(category="bags", category_label="Сумки та гаманці", sizes=["One Size"])
        elif name.startswith(("Баф ", "Подарунковий набір")):
            p.update(category="accessories", category_label="Аксесуари та прикраси")
        elif name.startswith(("Світер ", "Полузамок ")):
            p.update(category="hoodies", category_label="Худі, зіпки та кофти")
    fit = (p.get("fit") or "").strip(", ")
    if re.search("весна|літо|осінь|зима|демісезон", fit, re.I):
        p.update(fit="", season=", ".join(x.strip().lower() for x in re.split("[,/]", fit) if x.strip()).capitalize())
    colors = []
    for part in (p.get("color") or "").split(","):
        label = part.strip()
        if label and not re.search(r"бірки|етикетки|зберігає тепло", label, re.I) and label.lower() not in [x.lower() for x in colors]:
            colors.append(label)
    if len(colors) > 1:
        name = re.sub(r"\s*\(" + re.escape(colors[0]) + r"\)$", "", name, flags=re.I)
    p.update(name=name, color=", ".join(colors), colors=colors)
    desc = p.get("description") or ""
    numeric = re.search(r"(?:розмір[аи]?|размер)\s*:\s*(\d{2}\s*[-–]\s*\d{2})", desc, re.I)
    if numeric and not any(str(s).isdigit() for s in p.get("sizes", [])):
        p["size_note"] = f"В описі вказано діапазон {numeric[1]}. Уточніть відповідність літерного розміру в менеджера."
    lines = []
    for line in desc.splitlines():
        line = line.strip().replace("Вязана", "В’язана").replace("Материал:", "Матеріал:")
        # Для вибору розміру джерелом є структурований перелік, а не старий рекламний текст.
        if re.match(r"^(?:розмір[аи]?|размер|sizes?)(?: в наявності)?\s*:", line, re.I) and not re.search(r"\d\s*(?:см|[xх×]\s*\d)", line, re.I):
            continue
        if line in ("Матеріал:", "Характеристики:", "Характеристики :"):
            continue
        if p.get("season") and re.match(r"^сезон\s*:", line, re.I):
            continue
        lines.append(re.sub(r"\s*:\s*(?=\S)", ": ", line))
    p["description"] = "\n".join(lines)
    material = (p.get("material") or "").replace("Вязана", "В’язана")
    p["material"] = "" if re.match(r"^(?:Размер|Розмір|Колір)", material, re.I) else material.split("Комплектація:")[0].strip()
    return p


def validate_order(body, products):
    """Зіставляємо кошик з актуальним каталогом перед записом."""
    def field(key):
        val = body.get(key)
        return val.strip() if isinstance(val, str) else ""

    name = field("customer_name")
    if len(name.split()) < 2 or not all(any(c.isalpha() for c in part) for part in name.split()):
        raise ValueError("Вкажіть ім’я та прізвище отримувача.")
    phone = re.sub(r"[\s()\-]", "", field("phone"))
    if not re.fullmatch(r"(?:\+?38)?0[0-9]{9}", phone):
        raise ValueError("Вкажіть український номер телефону у форматі +380 XX XXX XX XX.")
    user = field("telegram_username").removeprefix("@")
    if user and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", user):
        raise ValueError("Перевірте ім’я користувача Telegram.")
    city, delivery, branch = field("city"), field("delivery_type"), field("delivery_branch")
    if not any(c.isalpha() for c in city) or delivery not in DELIVERY or not branch:
        raise ValueError("Вкажіть місто, спосіб і місце доставки.")
    if delivery == DELIVERY[2] and not any(c.isalpha() for c in branch):
        raise ValueError("Вкажіть повну адресу доставки кур’єром.")
    payment = field("payment_method")
    if payment not in (FULL, COD):
        raise ValueError("Оберіть спосіб оплати.")
    lines = body.get("items")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Кошик порожній.")
    catalog = {str(p["id"]): p for p in products}
    items, quantities = [], {}
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("Перевірте склад кошика.")
        pid = str(line.get("product_id"))
        p = catalog.get(pid)
        size = str(line.get("size", ""))
        if not p or not p.get("in_stock", True) or size not in p.get("sizes", []):
            raise ValueError("Товар або розмір недоступний. Оновіть сторінку та перевірте кошик.")
        color = str(line.get("color") or "")
        colors = p["colors"]
        if (len(colors) > 1 or color) and color not in colors:
            raise ValueError("Оновіть сторінку та оберіть колір товару.")
        price = int(p["price"])
        if price <= 0 or line.get("price") != price:
            raise ValueError("Ціна змінилась. Оновіть сторінку та перевірте суму.")
        key = (pid, size, color)
        qty = line.get("quantity")
        if type(qty) is not int or qty < 1 or quantities.get(key, 0) + qty > 20:
            raise ValueError("Оберіть від 1 до 20 одиниць одного варіанта.")
        quantities[key] = quantities.get(key, 0) + qty
        items.append(dict(product_id=pid, sku=p["sku"], name=p["name"], color=color,
                          size=size, quantity=qty, price=price))
    total = sum(i["price"] * i["quantity"] for i in items)
    if total != body.get("total_amount"):
        raise ValueError("Перевірте загальну суму та оновіть кошик.")
    return dict(customer_name=name, phone="+38" + phone[-10:], telegram_username=user, city=city,
                delivery_type=delivery, delivery_branch=branch, items=items,
                payment_method=payment, comment=field("comment"))
