"""Конфігурація Telegram-бота ZARTY SHOP | ЗАМОВЛЕННЯ.

Усі секрети (BOT_TOKEN, ADMIN_CHAT_ID, WEBHOOK_SECRET тощо) завантажуються
виключно зі змінних середовища / файлу .env і ніколи не захардкоджені в коді.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BOT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BOT_DIR.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
PRODUCTS_JSON_PATH = FRONTEND_DIR / "data" / "products.json"


def _load_env() -> None:
    """Завантажує .env з папки bot/ або з кореня проєкту."""
    candidates = [BOT_DIR / ".env", PROJECT_ROOT / ".env"]
    for env_path in candidates:
        if env_path.exists():
            load_dotenv(env_path, override=False)


def _parse_int(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None


def _parse_bool(value: Optional[str], default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    bot_token: str
    manager_username: str
    admin_chat_id: Optional[int]

    shop_name: str
    bot_display_name: str
    channel_url: str
    site_url: str

    payment_iban: str
    payment_recipient: str
    payment_edrpou: str
    payment_purpose: str

    api_host: str
    api_port: int
    cors_origins: str
    serve_frontend: bool

    webhook_base_url: str
    webhook_path: str
    webhook_secret: str

    supabase_url: str
    supabase_key: str
    hide_demo_products: bool

    db_path: Path
    config_json_path: Path
    products_json_path: Path
    frontend_dir: Path

    @property
    def use_supabase(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def manager_url(self) -> str:
        clean = self.manager_username.lstrip("@")
        return f"https://t.me/{clean}"

    @property
    def use_webhook(self) -> bool:
        return bool(self.webhook_base_url)

    @property
    def full_webhook_url(self) -> str:
        base = self.webhook_base_url.rstrip("/")
        path = self.webhook_path if self.webhook_path.startswith("/") else f"/{self.webhook_path}"
        return f"{base}{path}"


def load_settings() -> Settings:
    _load_env()

    data_dir = Path(os.getenv("DATA_DIR", str(BOT_DIR / "data"))).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "Не задано BOT_TOKEN! Створіть файл bot/.env (за зразком bot/.env.example) "
            "або задайте змінну середовища BOT_TOKEN на Render."
        )

    manager_username = os.getenv("MANAGER_USERNAME", "Nazar_tyt").strip().lstrip("@")
    admin_chat_id = _parse_int(os.getenv("ADMIN_CHAT_ID"))

    # Render автоматично задає PORT (зазвичай 10000) та RENDER_EXTERNAL_URL
    port = _parse_int(os.getenv("PORT")) or _parse_int(os.getenv("API_PORT")) or 8080
    webhook_base_url = (
        os.getenv("WEBHOOK_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    )
    webhook_path = os.getenv("WEBHOOK_PATH", "/telegram/webhook").strip() or "/telegram/webhook"
    webhook_secret = os.getenv("WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        # Детермінований секретний токен для Telegram Webhook із BOT_TOKEN (без хардкоду)
        webhook_secret = hashlib.sha256(f"zarty:{bot_token}".encode("utf-8")).hexdigest()[:40]

    site_url = os.getenv("SITE_URL", "").strip() or webhook_base_url or f"http://localhost:{port}"

    return Settings(
        bot_token=bot_token,
        manager_username=manager_username,
        admin_chat_id=admin_chat_id,
        shop_name=os.getenv("SHOP_NAME", "ZARTY SHOP").strip(),
        bot_display_name=os.getenv("BOT_DISPLAY_NAME", "ZARTY SHOP | ЗАМОВЛЕННЯ").strip(),
        channel_url=os.getenv("CHANNEL_URL", "https://t.me/Zartyyshop1").strip(),
        site_url=site_url,
        payment_iban=os.getenv("PAYMENT_IBAN", "UA033220010000026001380084416").strip(),
        payment_recipient=os.getenv("PAYMENT_RECIPIENT", "ФОП Жаркова Олена Леонідівна").strip(),
        payment_edrpou=os.getenv("PAYMENT_EDRPOU", "2427820042").strip(),
        payment_purpose=os.getenv("PAYMENT_PURPOSE", "Оплата за товар").strip(),
        api_host=os.getenv("API_HOST", "0.0.0.0").strip(),
        api_port=port,
        cors_origins=os.getenv("CORS_ORIGINS", "*").strip(),
        serve_frontend=_parse_bool(os.getenv("SERVE_FRONTEND"), default=True),
        webhook_base_url=webhook_base_url,
        webhook_path=webhook_path,
        webhook_secret=webhook_secret,
        supabase_url=os.getenv("SUPABASE_URL", "").strip(),
        supabase_key=(
            os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
            or os.getenv("SUPABASE_KEY", "").strip()
        ),
        hide_demo_products=_parse_bool(os.getenv("HIDE_DEMO_PRODUCTS"), default=False),
        db_path=data_dir / "zarty_shop.db",
        config_json_path=data_dir / "config.json",
        products_json_path=PRODUCTS_JSON_PATH,
        frontend_dir=FRONTEND_DIR,
    )
