#!/usr/bin/env python3
"""CLI-скрипт імпорту каталогу ZARTY SHOP з експорту Telegram Desktop (result.json + фото).

Приклади запуску:
  # Базовий імпорт (вирівнює фото на білому фоні #FFFFFF)
  python3 import_script/import_catalog.py --export-dir /path/to/ChatExport

  # Імпорт з автоматичним видаленням фону (rembg) та накладанням на чистий білий фон
  python3 import_script/import_catalog.py --export-dir /path/to/ChatExport --remove-bg

  # Тестовий прогін на вбудованому прикладі без перезапису файлів
  python3 import_script/import_catalog.py --export-dir import_script/sample_export --dry-run
"""
from __future__ import annotations

import argparse
import json
import logging
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from image_processor import ProductImageProcessor
from parser import ParsedProduct, parse_telegram_export

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("zarty_import")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Імпорт каталогу товарів ZARTY SHOP з експорту Telegram-каналу (result.json + фото)."
    )
    parser.add_argument(
        "--export-dir",
        type=Path,
        required=True,
        help="Папка експорту Telegram Desktop, де лежить result.json і підпапка photos/.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=PROJECT_ROOT / "frontend" / "data" / "products.json",
        help="Шлях до JSON-каталогу сайту (за замовчуванням: frontend/data/products.json).",
    )
    parser.add_argument(
        "--output-images",
        type=Path,
        default=PROJECT_ROOT / "frontend" / "images" / "products",
        help="Папка для збереження оброблених фото товарів.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Опційно: шлях до SQLite БД бота (напр. bot/data/zarty_shop.db) для синхронізації таблиці products.",
    )
    parser.add_argument(
        "--remove-bg",
        action="store_true",
        help="Автоматично видаляти фон на фото через rembg і накладати на чистий білий фон (#FFFFFF).",
    )
    parser.add_argument(
        "--rembg-model",
        type=str,
        default="u2net",
        help="Модель rembg (напр. u2net, isnet-general-use, u2net_cloth_seg).",
    )
    parser.add_argument(
        "--no-white-canvas",
        action="store_true",
        help="Не центровати фото на білий холст 4:5 (лише скопіювати як є).",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        help="Об'єднати з існуючими товарами у products.json замість повної заміни.",
    )
    parser.add_argument(
        "--include-no-price",
        action="store_true",
        help="Імпортувати навіть пости без розпізнаної ціни.",
    )
    parser.add_argument(
        "--require-photo",
        action="store_true",
        help="Пропускати пости без фотографій.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Лише показати розпарсені товари без запису файлів і фото.",
    )
    return parser


def resolve_relative_image_url(saved_file: Path, frontend_root: Path) -> str:
    try:
        rel = saved_file.resolve().relative_to(frontend_root.resolve())
        return "./" + rel.as_posix()
    except ValueError:
        return saved_file.as_posix()


def sync_to_sqlite(db_path: Path, products: List[Dict[str, Any]]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                slug TEXT UNIQUE NOT NULL,
                sku TEXT NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                category_label TEXT NOT NULL,
                price INTEGER NOT NULL,
                old_price INTEGER,
                in_stock INTEGER NOT NULL DEFAULT 1,
                badge TEXT DEFAULT '',
                sizes_json TEXT NOT NULL,
                images_json TEXT NOT NULL,
                description TEXT DEFAULT '',
                material TEXT DEFAULT '',
                fit TEXT DEFAULT '',
                color TEXT DEFAULT '',
                featured INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        for p in products:
            conn.execute(
                """
                INSERT INTO products (
                    id, slug, sku, name, category, category_label, price, old_price,
                    in_stock, badge, sizes_json, images_json, description, material,
                    fit, color, featured, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    slug=excluded.slug,
                    sku=excluded.sku,
                    name=excluded.name,
                    category=excluded.category,
                    category_label=excluded.category_label,
                    price=excluded.price,
                    old_price=excluded.old_price,
                    in_stock=excluded.in_stock,
                    badge=excluded.badge,
                    sizes_json=excluded.sizes_json,
                    images_json=excluded.images_json,
                    description=excluded.description,
                    material=excluded.material,
                    fit=excluded.fit,
                    color=excluded.color,
                    featured=excluded.featured,
                    created_at=excluded.created_at
                """,
                (
                    p["id"],
                    p["slug"],
                    p["sku"],
                    p["name"],
                    p["category"],
                    p["category_label"],
                    int(p["price"]),
                    int(p["old_price"]) if p.get("old_price") else None,
                    1 if p.get("in_stock", True) else 0,
                    p.get("badge", ""),
                    json.dumps(p.get("sizes", []), ensure_ascii=False),
                    json.dumps(p.get("images", []), ensure_ascii=False),
                    p.get("description", ""),
                    p.get("material", ""),
                    p.get("fit", ""),
                    p.get("color", ""),
                    1 if p.get("featured") else 0,
                    p.get("created_at", ""),
                ),
            )
        conn.commit()
    logger.info("Синхронізовано %d товарів у SQLite БД: %s", len(products), db_path)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    export_dir: Path = args.export_dir.resolve()
    result_json_path = export_dir / "result.json"

    if not result_json_path.exists():
        logger.error("Файл result.json не знайдено у %s", export_dir)
        return 1

    export_data = json.loads(result_json_path.read_text(encoding="utf-8"))
    parsed: List[ParsedProduct] = parse_telegram_export(
        export_data,
        require_price=not args.include_no_price,
        require_photo=args.require_photo,
    )

    logger.info("Знайдено товарів у експорті: %d", len(parsed))
    if not parsed:
        logger.warning("Жодного товару не розпізнано. Перевірте формат постів у result.json.")
        return 0

    if args.dry_run:
        for idx, p in enumerate(parsed, start=1):
            print(
                f"{idx}. [{p.sku}] {p.name} | {p.price} грн"
                f"{f' (було {p.old_price} грн)' if p.old_price else ''} | "
                f"Категорія: {p.category_label} | Розміри: {', '.join(p.sizes)} | "
                f"Фото: {len(p.raw_photos)} | В наявності: {p.in_stock}"
            )
        return 0

    processor = ProductImageProcessor(
        remove_bg=args.remove_bg,
        rembg_model=args.rembg_model,
        white_canvas=not args.no_white_canvas,
    )

    frontend_root = PROJECT_ROOT / "frontend"
    imported_records: List[Dict[str, Any]] = []

    for item in parsed:
        image_urls: List[str] = []
        for photo_idx, rel_photo in enumerate(item.raw_photos, start=1):
            src_photo = export_dir / rel_photo
            if not src_photo.exists():
                logger.warning("Фото не знайдено: %s (пропущено)", src_photo)
                continue

            dst_photo = args.output_images / item.slug / f"{photo_idx}.jpg"
            saved_path = processor.process_image(src_photo, dst_photo)
            image_urls.append(resolve_relative_image_url(saved_path, frontend_root))

        imported_records.append(
            {
                "id": f"tg-{item.tg_message_id}" if item.tg_message_id else item.slug,
                "slug": item.slug,
                "sku": item.sku,
                "name": item.name,
                "category": item.category,
                "category_label": item.category_label,
                "price": item.price,
                "old_price": item.old_price,
                "in_stock": item.in_stock,
                "badge": item.badge,
                "sizes": item.sizes,
                "images": image_urls,
                "description": item.description,
                "material": item.material,
                "fit": item.fit,
                "color": item.color,
                "featured": bool(item.badge),
                "created_at": item.created_at,
                "tg_message_id": item.tg_message_id,
            }
        )

    final_products = imported_records
    if args.merge and args.output_json.exists():
        existing_raw = json.loads(args.output_json.read_text(encoding="utf-8"))
        existing_list = existing_raw.get("products", []) if isinstance(existing_raw, dict) else existing_raw
        by_id = {str(p.get("id")): p for p in existing_list}
        for rec in imported_records:
            by_id[str(rec["id"])] = rec
        final_products = list(by_id.values())

    output_payload = {
        "brand": "ZARTY SHOP",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "products": final_products,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(output_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Каталог успішно збережено у %s (%d товарів)", args.output_json, len(final_products))

    if args.db:
        sync_to_sqlite(args.db, final_products)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
