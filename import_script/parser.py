"""Парсер експорту Telegram Desktop (result.json) у структуровані товари ZARTY SHOP."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

STANDARD_SIZES = ["XS", "S", "M", "L", "XL"]

CATEGORY_RULES: List[Tuple[str, str, Sequence[str]]] = [
    (
        "hoodies",
        "Худі та світшоти",
        ("худі", "худи", "світшот", "свитшот", "зіп", "зип", "толстовк", "кофт", "фліс", "hoodie", "sweatshirt"),
    ),
    (
        "tshirts",
        "Футболки",
        ("футболк", "лонгслів", "лонгслив", "поло", "майк", "t-shirt", "tshirt", "tee", "longsleeve"),
    ),
    (
        "outerwear",
        "Верхній одяг",
        ("куртк", "бомбер", "вітровк", "ветровк", "пуховик", "жилет", "пальт", "плащ", "анорак", "jacket", "windbreaker"),
    ),
    (
        "bottoms",
        "Штани та джогери",
        ("штан", "джогер", "карго", "джинс", "шорт", "костюм", "брюк", "pants", "cargo", "joggers", "jeans"),
    ),
    (
        "accessories",
        "Аксесуари",
        ("кепк", "бейсболк", "шапк", "сумк", "бананк", "рюкзак", "шкарпет", "носк", "панам", "ремін", "cap", "bag", "beanie"),
    ),
]

TRANSLIT_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ye",
    "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "yi", "й": "y", "к": "k", "л": "l",
    "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "yu",
    "я": "ya", "ы": "y", "э": "e", "ё": "yo", "ъ": "",
}

OUT_OF_STOCK_PATTERNS = (
    "немає в наявності",
    "нет в наличии",
    "продано",
    "sold out",
    "розпродано",
    "распродано",
)

FOOTER_NOISE_PATTERNS = (
    "для замовлення",
    "для заказа",
    "замовити",
    "заказать",
    "пишіть менеджеру",
    "пишите менеджеру",
    "@nazar_tyt",
    "t.me/",
)


@dataclass
class ParsedProduct:
    tg_message_id: int
    name: str
    slug: str
    sku: str
    category: str
    category_label: str
    price: int
    old_price: Optional[int]
    in_stock: bool
    badge: str
    sizes: List[str]
    raw_photos: List[str] = field(default_factory=list)
    description: str = ""
    material: str = ""
    fit: str = ""
    color: str = ""
    created_at: str = ""


def extract_plain_text(text_field: Any) -> str:
    """Конвертує поле text із result.json (рядок або масив сутностей) у чистий текст."""
    if isinstance(text_field, str):
        return text_field
    if isinstance(text_field, list):
        parts: List[str] = []
        for item in text_field:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return ""


def slugify(text: str) -> str:
    lowered = text.lower()
    out = []
    for ch in lowered:
        if ch in TRANSLIT_MAP:
            out.append(TRANSLIT_MAP[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
        else:
            out.append("-")
    slug = re.sub(r"-{2,}", "-", "".join(out)).strip("-")
    return slug[:64] or "item"


def _clean_line(line: str) -> str:
    # Прибираємо типові початкові декоративні емодзі / маркери списку
    cleaned = re.sub(r"^[\s•▪▫▪️🔹🔷🔥⚡✨🆕✅❌💸🏷👕🧥🧢📦👉👇\-–—]+", "", line).strip()
    return cleaned


def extract_prices(text: str) -> Tuple[Optional[int], Optional[int]]:
    """Повертає (price, old_price) з тексту поста."""
    # Варіант 1: явна стара і нова ціна (напр. "2250 -> 1890 грн" або "Стара ціна: 2250 / Нова: 1890")
    arrow_match = re.search(
        r"(\d[\d\s]{2,6})\s*(?:грн|₴|uah)?\s*(?:->|→|=>)\s*(\d[\d\s]{2,6})\s*(?:грн|₴|uah)?",
        text,
        flags=re.IGNORECASE,
    )
    if arrow_match:
        old_p = int(re.sub(r"\s+", "", arrow_match.group(1)))
        new_p = int(re.sub(r"\s+", "", arrow_match.group(2)))
        if old_p > new_p:
            return new_p, old_p
        return new_p, None

    # Знаходимо всі згадки сум із валютою або після слова "ціна/цена/price"
    found: List[int] = []
    currency_matches = re.findall(
        r"(?:ціна|цена|price)?[:\s\-–—]*(\d{1,2}\s?\d{3}|\d{3,5})\s*(?:грн\.?|₴|uah)",
        text,
        flags=re.IGNORECASE,
    )
    for m in currency_matches:
        val = int(re.sub(r"\s+", "", m))
        if 50 <= val <= 100000:
            found.append(val)

    if not found:
        labeled = re.findall(
            r"(?:ціна|цена|price|вартість|стоимость)\s*[:\-–—]?\s*(\d{1,2}\s?\d{3}|\d{3,5})",
            text,
            flags=re.IGNORECASE,
        )
        for m in labeled:
            val = int(re.sub(r"\s+", "", m))
            if 50 <= val <= 100000:
                found.append(val)

    if not found:
        return None, None

    # Якщо знайдено 2 різні ціни (наприклад, стара і зі знижкою)
    unique = []
    for v in found:
        if v not in unique:
            unique.append(v)

    if len(unique) >= 2 and re.search(r"стара|знижк|акці|скидк|sale|замість|вместо", text, re.IGNORECASE):
        return min(unique[:2]), max(unique[:2])

    return unique[0], None


def extract_sizes(text: str) -> List[str]:
    """Парсить розміри (XS, S, M, L, XL) включно з діапазонами S-XL або XS–L."""
    # Шукаємо рядок із розмірами або діапазон у всьому тексті
    size_lines = [
        line
        for line in text.splitlines()
        if re.search(r"розмір|размер|size|наявност|наличии|\b(XS|S|M|L|XL)\b", line, re.IGNORECASE)
    ]
    search_blob = "\n".join(size_lines) if size_lines else text

    # Перевіряємо діапазон на кшталт "XS-XL" або "S – XL"
    range_match = re.search(
        r"\b(XS|S|M|L|XL)\s*[-–—]\s*(XS|S|M|L|XL)\b",
        search_blob,
        flags=re.IGNORECASE,
    )
    if range_match:
        start_sz = range_match.group(1).upper()
        end_sz = range_match.group(2).upper()
        i1 = STANDARD_SIZES.index(start_sz)
        i2 = STANDARD_SIZES.index(end_sz)
        if i1 <= i2:
            return STANDARD_SIZES[i1 : i2 + 1]

    # Окремі токени розмірів
    tokens = re.findall(r"(?<![A-Za-zА-Яа-яІіЇїЄє])(XS|XL|S|M|L)(?![A-Za-zА-Яа-яІіЇїЄє])", search_blob, re.IGNORECASE)
    normalized = {t.upper() for t in tokens}
    ordered = [sz for sz in STANDARD_SIZES if sz in normalized]
    return ordered or ["S", "M", "L", "XL"]


def detect_category(name: str, text: str) -> Tuple[str, str]:
    blob = f"{name}\n{text}".lower()
    for cat_id, cat_label, keywords in CATEGORY_RULES:
        if any(kw in blob for kw in keywords):
            return cat_id, cat_label
    return "other", "Одяг"


def extract_labeled_field(text: str, labels: Sequence[str]) -> str:
    pattern = r"(?:^|\n)\s*(?:[^\w\n]{0,4}\s*)?(?:" + "|".join(labels) + r")\s*[:\-–—]\s*(.+)"
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return m.group(1).strip() if m else ""


def extract_title_and_description(text: str) -> Tuple[str, str]:
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not raw_lines:
        return "Товар ZARTY SHOP", ""

    title = ""
    desc_lines: List[str] = []

    for idx, line in enumerate(raw_lines):
        low = line.lower()
        # Пропускаємо рядки з хештегами або рекламними підписами контактів
        if line.startswith("#") and len(line.split()) <= 4:
            continue
        if any(noise in low for noise in FOOTER_NOISE_PATTERNS):
            continue

        cleaned = _clean_line(line)
        if not title and cleaned and not re.match(r"^(ціна|цена|розмір|размер|price)", cleaned, re.IGNORECASE):
            title = cleaned
            continue

        # У опис не дублюємо службові рядки суто ціни/розмірів
        if re.match(r"^(ціна|цена|стара ціна|нова ціна|price|розмір|размер|sizes?)\s*[:\-–—]?", cleaned, re.IGNORECASE):
            continue
        if cleaned:
            desc_lines.append(cleaned)

    if not title:
        title = _clean_line(raw_lines[0]) or "Товар ZARTY SHOP"

    description = "\n".join(desc_lines).strip()
    return title[:120], description


def group_telegram_messages(messages: List[Dict[str, Any]], album_window_sec: int = 8) -> List[Dict[str, Any]]:
    """Об'єднує повідомлення експорту Telegram Desktop у логічні пости з усіма фото альбому."""
    grouped: List[Dict[str, Any]] = []

    for msg in messages:
        if msg.get("type") != "message":
            continue

        text = extract_plain_text(msg.get("text", "")).strip()
        photo = msg.get("photo")
        unix_ts = int(msg.get("date_unixtime") or 0)
        date_str = str(msg.get("date") or "")[:10]

        # Якщо повідомлення не має тексту, але має фото і прийшло одразу після попереднього — це фото того ж альбому
        if (
            photo
            and not text
            and grouped
            and abs(unix_ts - grouped[-1]["unix_ts"]) <= album_window_sec
        ):
            grouped[-1]["photos"].append(photo)
            continue

        if not text and not photo:
            continue

        grouped.append(
            {
                "id": int(msg.get("id") or 0),
                "date": date_str,
                "unix_ts": unix_ts,
                "text": text,
                "photos": [photo] if photo else [],
            }
        )

    return grouped


def parse_telegram_export(
    export_data: Dict[str, Any],
    *,
    require_price: bool = True,
    require_photo: bool = False,
) -> List[ParsedProduct]:
    """Парсить структуру result.json з Telegram Desktop у список ParsedProduct."""
    messages = export_data.get("messages") or []
    posts = group_telegram_messages(messages)

    products: List[ParsedProduct] = []
    used_slugs: Dict[str, int] = {}

    for post in posts:
        text = post["text"]
        photos = post["photos"]

        if require_photo and not photos:
            continue
        if not text:
            continue

        price, old_price = extract_prices(text)
        if require_price and price is None:
            continue

        name, description = extract_title_and_description(text)
        sizes = extract_sizes(text)
        category, category_label = detect_category(name, text)
        material = extract_labeled_field(text, ("матеріал", "материал", "склад", "состав", "тканина", "ткань"))
        color = extract_labeled_field(text, ("колір", "цвет", "color"))
        fit = extract_labeled_field(text, ("крій", "крой", "посадка", "fit"))

        low_text = text.lower()
        in_stock = not any(pat in low_text for pat in OUT_OF_STOCK_PATTERNS)

        badge = ""
        if old_price and price and old_price > price:
            badge = "Знижка"
        elif any(w in low_text for w in ("новинк", "new drop", "new collection")):
            badge = "Новинка"
        elif any(w in low_text for w in ("хіт", "хит", "топ", "bestseller")):
            badge = "Хіт"

        base_slug = slugify(name)
        count = used_slugs.get(base_slug, 0) + 1
        used_slugs[base_slug] = count
        slug = base_slug if count == 1 else f"{base_slug}-{count}"

        msg_id = post["id"]
        sku = f"ZS-{msg_id:04d}" if msg_id else f"ZS-{len(products) + 1:04d}"

        products.append(
            ParsedProduct(
                tg_message_id=msg_id,
                name=name,
                slug=slug,
                sku=sku,
                category=category,
                category_label=category_label,
                price=price or 0,
                old_price=old_price,
                in_stock=in_stock,
                badge=badge,
                sizes=sizes,
                raw_photos=photos,
                description=description or name,
                material=material,
                fit=fit,
                color=color,
                created_at=post["date"],
            )
        )

    return products
