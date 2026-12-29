"""Парсер постів Telegram-каналу ZARTY SHOP для автоматичної публікації на сайт."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

STANDARD_CLOTHING_SIZES = ["XS", "S", "M", "L", "XL", "XXL"]

CATEGORY_RULES: List[Tuple[str, str, Sequence[str]]] = [
    (
        "outerwear",
        "Верхній одяг",
        ("пуховик", "куртк", "вітровк", "ветровк", "безрукавк", "жилет", "бомбер", "пальт", "плащ", "анорак", "jacket", "windbreaker"),
    ),
    (
        "hoodies",
        "Худі, зіпки та кофти",
        ("худі", "худи", "зіпк", "зипк", "зіп", "зип", "світшот", "свитшот", "кофт", "фліс", "толстовк", "светр", "світер", "свитер", "кардиган", "лонгслів", "лонгслив", "hoodie", "sweatshirt"),
    ),
    (
        "tshirts",
        "Футболки та поло",
        ("футболк", "поло", "майк", "t-shirt", "tshirt", "tee"),
    ),
    (
        "bottoms",
        "Штани, шорти та костюми",
        ("костюм", "джинс", "flare jeans", "штан", "шорт", "джогер", "карго", "брюк", "боксер", "білизн", "pants", "cargo", "joggers", "jeans"),
    ),
    (
        "shoes",
        "Взуття",
        ("кросівк", "кроссовк", "кед", "взутт", "обув", "тапк", "шльопк", "черевик", "ботінк", "лофер", "sneakers"),
    ),
    (
        "bags",
        "Сумки та гаманці",
        ("сумк", "месенджер через плече", "рюкзак", "ранец", "бананк", "клатч", "гаманец", "кошелек", "портмоне", "барсетк", "bag", "wallet"),
    ),
    (
        "accessories",
        "Аксесуари та прикраси",
        ("ремін", "ремен", "годинник", "часы", "підвіск", "подвеск", "браслет", "ланцюж", "цепочк", "шапк", "кепк", "бейсболк", "балаклав", "рукавиц", "рукавичк", "перчатк", "шарф", "баф", "окуляр", "шкарпет", "носк", "панам", "парфум", "cap", "beanie", "watch"),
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

DROP_LINE_PATTERNS = ("drop", "дроп", "опт")

FOOTER_NOISE_PATTERNS = (
    "для замовлення",
    "для заказа",
    "пишіть менеджеру",
    "пишите менеджеру",
    "@nazar_tyt",
    "t.me/",
    "відгуки",
    "каталог товару",
    "купити для себе",
)

DECOR_EMOJI_RE = re.compile(
    r"[🔤⌨️☄️⚡️⚡🐳🔥✨🆕👉👈➡️⬇️⬆️🔝💬📌✅❌💸🏷👕🧥🧢📦🥰]|[\uFE0F\u20E3]"
)
KEYCAP_PRICE_LINE_RE = re.compile(r"^[🔤⌨️0-9\uFE0F\u20E3\s]+$")


def _slugify(text: str, msg_id: int) -> str:
    out = []
    for ch in text.lower():
        if ch in TRANSLIT_MAP:
            out.append(TRANSLIT_MAP[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
        else:
            out.append("-")
    base = re.sub(r"-{2,}", "-", "".join(out)).strip("-")[:56] or "item"
    return f"{base}-{msg_id}"


def _strip_decor(text: str) -> str:
    return re.sub(r"\s+", " ", DECOR_EMOJI_RE.sub("", text)).strip()


def _clean_title(raw_title: str) -> str:
    t = _strip_decor(raw_title)
    t = re.sub(r"\bвід\s+бренду\s+бренду\b", "від бренду", t, flags=re.IGNORECASE)
    t = re.sub(r"\bвід\s+бренду\s*(?=$|[+🐊(]|з\s+повним|в\s+повному|2\s*х|монограм)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\bвід\s+бренду\s+", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\bвід\s*(?=$|[+🐊(]|з\s+повним|в\s+повному)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\+\s*", " + ", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—,:.")
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t or "Товар ZARTY SHOP"


def _extract_prices(text: str) -> Tuple[Optional[int], Optional[int]]:
    retail = re.search(
        r"купити\s+для\s+себе\s*[-–—:]\s*(\d{1,2}\s?\d{3}|\d{3,5})\s*(?:грн\.?|₴|uah)?",
        text,
        flags=re.IGNORECASE,
    )
    if retail:
        val = int(re.sub(r"\s+", "", retail.group(1)))
        if 50 <= val <= 100000:
            return val, None

    non_drop = [ln for ln in text.splitlines() if not any(k in ln.lower() for k in DROP_LINE_PATTERNS)]
    blob = "\n".join(non_drop)

    arrow = re.search(
        r"(\d[\d\s]{2,6})\s*(?:грн|₴|uah)?\s*(?:->|→|=>)\s*(\d[\d\s]{2,6})\s*(?:грн|₴|uah)?",
        blob,
        flags=re.IGNORECASE,
    )
    if arrow:
        old_p = int(re.sub(r"\s+", "", arrow.group(1)))
        new_p = int(re.sub(r"\s+", "", arrow.group(2)))
        return (new_p, old_p) if old_p > new_p else (new_p, None)

    found: List[int] = []
    for m in re.findall(
        r"(?:ціна|цена|price)?[:\s\-–—]*(\d{1,2}\s?\d{3}|\d{3,5})\s*(?:грн\.?|₴|uah)",
        blob,
        flags=re.IGNORECASE,
    ):
        val = int(re.sub(r"\s+", "", m))
        if 50 <= val <= 100000 and val not in found:
            found.append(val)

    if not found:
        for ln in non_drop:
            if "️⃣" in ln:
                digits = "".join(re.findall(r"(\d)\uFE0F?\u20E3", ln))
                if digits:
                    val = int(digits)
                    if 50 <= val <= 100000 and val not in found:
                        found.append(val)

    if not found:
        for m in re.findall(
            r"(?:ціна|цена|price|вартість|стоимость)\s*[:\-–—]?\s*(\d{1,2}\s?\d{3}|\d{3,5})",
            blob,
            flags=re.IGNORECASE,
        ):
            val = int(re.sub(r"\s+", "", m))
            if 50 <= val <= 100000 and val not in found:
                found.append(val)

    if not found:
        return None, None

    if len(found) >= 2 and re.search(r"стара|знижк|акці|скидк|sale|замість|вместо", blob, re.IGNORECASE):
        return min(found[:2]), max(found[:2])
    return found[0], None


def _norm_size(tok: str) -> Optional[str]:
    return {
        "XS": "XS", "ХС": "XS", "S": "S", "С": "S",
        "M": "M", "М": "M", "L": "L", "Л": "L",
        "XL": "XL", "ХЛ": "XL", "XXL": "XXL", "ХХЛ": "XXL", "2XL": "XXL",
    }.get(tok.strip().upper())


def _extract_sizes(text: str, category: str = "") -> List[str]:
    size_lines = [ln for ln in text.splitlines() if re.search(r"розмір|размер|size", ln, re.IGNORECASE)]
    blob = "\n".join(size_lines) if size_lines else text

    if size_lines and category in ("shoes", "bottoms"):
        sizes = re.findall(r"\b(?:[2-4][0-9]|50)\b", blob)
        if sizes and not re.search(r"[xх×]|см", blob, re.I):
            if len(sizes) == 2 and re.search(r"\d\s*[-–—]\s*\d", blob):
                lo, hi = map(int, sizes)
                if 0 < hi - lo <= 15:
                    return [str(n) for n in range(lo, hi + 1)]
            return list(dict.fromkeys(sizes))
    if re.search(r"універсальн|универсальн|one\s*size|регулюється", blob, re.IGNORECASE):
        return ["One Size"]
    if size_lines and re.search(r"\d+\s*[xх×]\s*\d+", blob, re.IGNORECASE):
        return ["One Size"]

    if size_lines:
        blob = blob.upper().translate(str.maketrans("СМЛХ", "SMLX"))
    rng = re.search(
        r"(?<![A-Za-zА-Яа-яІіЇїЄє])(XS|ХС|S|С|M|М|L|Л|XL|ХЛ|XXL|ХХЛ|2XL)\s*[-–—]\s*(XS|ХС|S|С|M|М|L|Л|XL|ХЛ|XXL|ХХЛ|2XL)(?![A-Za-zА-Яа-яІіЇїЄє])",
        blob,
        flags=re.IGNORECASE,
    )
    if rng:
        s1, s2 = _norm_size(rng.group(1)), _norm_size(rng.group(2))
        if s1 and s2:
            i1, i2 = STANDARD_CLOTHING_SIZES.index(s1), STANDARD_CLOTHING_SIZES.index(s2)
            if i1 <= i2:
                return STANDARD_CLOTHING_SIZES[i1 : i2 + 1]

    tokens = re.findall(
        r"(?<![A-Za-zА-Яа-яІіЇїЄє])(XXL|ХХЛ|2XL|XS|ХС|XL|ХЛ|S|С|M|М|L|Л)(?![A-Za-zА-Яа-яІіЇїЄє])",
        blob,
        flags=re.IGNORECASE,
    )
    norm = {_norm_size(t) for t in tokens}
    ordered = [s for s in STANDARD_CLOTHING_SIZES if s in norm]
    if ordered:
        return ordered
    return ["One Size"] if category in ("bags", "accessories") else ["S", "M", "L", "XL"]


def _detect_category(name: str, text: str) -> Tuple[str, str]:
    low_name = name.lower()
    for cid, label, keywords in CATEGORY_RULES:
        if any(k in low_name for k in keywords):
            return cid, label
    blob = f"{name}\n{text}".lower()
    for cid, label, keywords in CATEGORY_RULES:
        if any(k in blob for k in keywords):
            return cid, label
    return "other", "Одяг"


def _extract_field(text: str, labels: Sequence[str]) -> str:
    pattern = r"(?:^|\n)\s*(?:[^\w\n]{0,6}\s*)?(?:" + "|".join(labels) + r")[ \t]*[:\-–—][ \t]*(\S[^\n]*)"
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return _strip_decor(m.group(1)) if m else ""


def _extract_colors(text: str) -> str:
    direct = _extract_field(text, ("колір", "цвет", "color"))
    if direct:
        return direct
    colors: List[str] = []
    capture = False
    for ln in [x.strip() for x in text.splitlines()]:
        low = ln.lower()
        if "кольор" in low or "цвет" in low:
            capture = True
            after = _strip_decor(re.sub(r"^.*?:", "", ln).strip())
            if after and len(after) < 40:
                colors.append(after)
            continue
        if capture:
            if not ln or KEYCAP_PRICE_LINE_RE.match(ln) or any(n in low for n in FOOTER_NOISE_PATTERNS) or any(d in low for d in DROP_LINE_PATTERNS):
                break
            c = _strip_decor(ln)
            if c and len(c) < 45 and ":" not in c and not re.search(r"бірки|етикетки|зберігає тепло", c, re.I):
                colors.append(c)
            else:
                break
    return ", ".join(dict.fromkeys(colors))


def parse_channel_post_to_product(
    *,
    message_id: int,
    text: str,
    photo_file_ids: List[str],
    date_iso: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    raw = (text or "").strip()
    if not raw:
        return None

    price, old_price = _extract_prices(raw)
    if price is None:
        return None

    raw_lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    color = _extract_colors(raw)
    title = _clean_title(raw_lines[0])
    if color:
        first_color = color.split(",")[0].strip()
        if first_color:
            first_color = first_color[0].upper() + first_color[1:]
        if first_color and first_color.lower() not in title.lower() and len(title) < 38:
            title = f"{title} ({first_color})"

    desc_lines: List[str] = []
    for line in raw_lines[1:]:
        low = line.lower()
        if KEYCAP_PRICE_LINE_RE.match(line):
            continue
        if any(n in low for n in FOOTER_NOISE_PATTERNS) or any(d in low for d in DROP_LINE_PATTERNS):
            continue
        if line.startswith("#") and len(line.split()) <= 4:
            continue
        cleaned = _strip_decor(line)
        if not cleaned or re.match(r"^(ціна|цена|стара ціна|нова ціна|price)\s*[:\-–—]?", cleaned, re.IGNORECASE):
            continue
        desc_lines.append(cleaned)

    category, category_label = _detect_category(title, raw)
    sizes = _extract_sizes(raw, category=category)
    material = _extract_field(raw, ("матеріал", "материал", "склад", "состав", "тканина", "ткань"))
    fit = _extract_field(raw, ("крій", "крой", "посадка", "fit"))
    low_all = raw.lower()
    in_stock = not any(pat in low_all for pat in OUT_OF_STOCK_PATTERNS)

    badge = "Новинка"
    if old_price and old_price > price:
        badge = "Знижка"
    elif any(w in low_all for w in ("хіт", "хит", "bestseller")):
        badge = "Хіт"

    image_urls = [f"/api/tg-photo/{fid}" for fid in photo_file_ids]
    created_at = (date_iso or datetime.now(timezone.utc).isoformat())[:10]

    return {
        "id": f"tg-{message_id}",
        "tg_message_id": message_id,
        "slug": _slugify(title, message_id),
        "sku": f"ZS-{message_id:04d}",
        "name": title[:120],
        "category": category,
        "category_label": category_label,
        "price": price,
        "old_price": old_price,
        "in_stock": in_stock,
        "badge": badge,
        "sizes": sizes,
        "images": image_urls,
        "description": "\n".join(desc_lines).strip() or title,
        "material": material,
        "fit": fit,
        "color": color,
        "featured": True,
        "created_at": created_at,
    }
