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


# У публікаціях спочатку вказано колір на фото, наприкінці — доступні варіанти.
AVAILABLE = re.compile(r"^(?:наявність кольорів|кольори в наявності)\s*:\s*(.*)$", re.I)
COLOR_LINE = re.compile(r"^(?:колір|кольори|цвет|color)\s*:\s*(.*)$", re.I)
NOISE = re.compile(r"^(?:\d+Ч|UAH|Доп\.? фото в коментарях[.!]?)$", re.I)


def split_colors(text):
    colors = {}
    for label in re.split(r"[,;\n]", text or ""):
        label = label.strip(" ·•-")
        if label and not NOISE.fullmatch(label) and not re.search(
                r"бірки|етикетки|зберігає тепло|в упаковці|:", label, re.I):
            colors.setdefault(label.casefold(), label)
    return list(colors.values())


def color_fields(lines, fallback=""):
    """Зберегти не пов'язані з кольором рядки, зокрема характеристики."""
    rest, direct, available = [], [], []
    pending = None
    for line in lines:
        line = line.strip()
        if not line or NOISE.fullmatch(line):
            continue
        stock = AVAILABLE.match(line)
        label = stock or COLOR_LINE.match(line)
        if label:
            pending = available if stock else direct
            line = label[1]
            if not line:
                continue
        if pending is not None and len(line) < 65 and not re.search(
                r"[:@#\d]|бірки|етикетк|зігріва|тепло|комплект|оплат|замовлен|якісн|доставк|матеріал|розмір", line, re.I):
            pending.append(line)
            if pending is direct:
                pending = None
            continue
        pending = None
        rest.append(line)
    colors = split_colors("\n".join(available)) or split_colors(fallback) or split_colors("\n".join(direct))
    return colors, rest


# Перевірені повторні публікації з однаковими фото та умовами продажу.
# Залишаємо доступними старі URL, пошук за артикулом і збережені кошики.
REPOSTS = {"ZS-9760": "ZS-10433", "ZS-10004": "ZS-10448", "ZS-9801": "ZS-10178",
           "ZS-9645": "ZS-10145", "ZS-9782": "ZS-10094", "ZS-8011": "ZS-8717"}


def mark_reposts(products):
    by_sku = {p["sku"]: p for p in products}
    for old, new in REPOSTS.items():
        a, b = by_sku.get(old), by_sku.get(new)
        if a and b and all(a.get(k) == b.get(k) for k in
                          ("name", "description", "price", "old_price", "sizes", "colors", "in_stock", "category")):
            a["duplicate_of"] = new
    return products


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
    colors, details = color_fields((p.get("description") or "").splitlines(), p.get("color"))
    if details and ((name == "Годинник Audemars" and details[0].startswith("Piguet × Swatch Royal"))
                    or (name.startswith("Рюкзак") and details[0] == "Goyard")):
        name = re.sub(r"\s*\([^()]*\)$", "", name) + " " + details.pop(0)
    if p.get("sku") == "ZS-9889" and "Armani Exchange" in name:
        name = "Шапка Armani Exchange A|X"
        p.update(category="accessories", category_label="Аксесуари та прикраси")
    if "боксери" in name.lower() or "нижня білизна" in name.lower():
        p.update(category="underwear", category_label="Нижня білизна")
        if any("в упаковці 3 шт" in line.lower() for line in details):
            name, colors = "Боксери, набір із 3 шт.", []
            details = [line for line in details if not line.lower().startswith(("в упаковці", "комплект:"))]
            details.append("Комплект: чорні, сірі та білі боксери в коробці.")
    original = split_colors(p.get("color"))
    if original:
        suffix = re.compile(r"\s*\(" + re.escape(original[0]) + r"\)$", re.I)
        if suffix.search(name) and (len(colors) != 1 or len(original) > 1 or original[0].casefold() != colors[0].casefold()):
            name = suffix.sub("", name)
        if len(colors) == 1 and (len(original) > 1 or original[0].casefold() != colors[0].casefold()):
            name += f" ({colors[0]})"
    p.update(name=name, color=", ".join(colors), colors=colors)
    desc = "\n".join(details)
    if p.get("sku") == "ZS-10407":
        desc = re.sub(r"нержавіюча\s+Комплектація", "нержавіюча сталь\nКомплектація", desc)
        p["material"] = "нержавіюча сталь"
    desc = (desc.replace("Коплект:", "Комплект:").replace("Годиник", "Годинник")
            .replace(",,", ",").replace("And 7.0", "Android 7.0").replace("інсктруція", "інструкція"))
    desc = re.sub(r",(?=[а-яієґї])", ", ", desc, flags=re.I)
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
    if len(colors) > 1:
        lines.append("Кольори в наявності: " + ", ".join(colors))
    p["description"] = "\n".join(lines)
    material = (p.get("material") or "").replace("Вязана", "В’язана")
    p["material"] = "" if re.match(r"^(?:Размер|Розмір|Колір)", material, re.I) else material.split("Комплектація:")[0].strip()
    return p


def validate_order(body, products):
    """Зіставляємо кошик з актуальним каталогом перед записом."""
    def field(key):
        val = body.get(key)
        return val.strip() if isinstance(val, str) else ""

    name = re.sub(r"\s+[-–—]\s+", " ", field("customer_name"))
    if len(name.split()) < 2 or not all(any(c.isalpha() for c in part) for part in name.split()):
        raise ValueError("Вкажіть ім’я та прізвище отримувача.")
    phone = re.sub(r"[\s().–—\-]", "", field("phone"))
    if not re.fullmatch(r"(?:\+?38)?0(?!0{9}$)[0-9]{9}", phone):
        raise ValueError("Вкажіть український номер телефону у форматі +380 XX XXX XX XX.")
    user = field("telegram_username")
    link = re.fullmatch(r"(?:https?://)?t\.me/([a-z0-9_]+)/?", user, re.I)
    user = link[1] if link else user.removeprefix("@")
    if field("telegram_username") and not re.fullmatch(r"(?!.*__)[A-Za-z][A-Za-z0-9_]{3,30}[A-Za-z0-9]", user):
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
