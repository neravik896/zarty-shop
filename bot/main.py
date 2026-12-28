"""Точка входу: запускає Telegram-бот ZARTY SHOP | ЗАМОВЛЕННЯ та HTTP API (локально і на Render)."""
from __future__ import annotations

import asyncio
import logging
import signal

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from api_server import create_web_app
from config import load_settings
from database import Database
from handlers import setup_routers
from supabase_db import SupabaseDatabase

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("zarty_bot")


async def main() -> None:
    settings = load_settings()
    if settings.use_supabase:
        db = SupabaseDatabase(
            supabase_url=settings.supabase_url,
            supabase_key=settings.supabase_key,
            config_json_path=settings.config_json_path,
        )
        try:
            await db.init()
            logger.info("Сховище БД: Supabase (%s)", settings.supabase_url)
        except Exception as exc:
            logger.error(
                "Не вдалося підключитися до Supabase (%s). Тимчасовий перехід на локальний SQLite.",
                exc,
            )
            await db.close()
            db = Database(db_path=settings.db_path, config_json_path=settings.config_json_path)
            await db.init()
    else:
        db = Database(db_path=settings.db_path, config_json_path=settings.config_json_path)
        await db.init()
        logger.info("Сховище БД: локальний SQLite (%s)", settings.db_path)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    me = await bot.get_me()
    bot_info = {
        "id": str(me.id),
        "username": me.username or "",
        "first_name": me.first_name or settings.bot_display_name,
    }
    logger.info("Бот ініціалізовано: @%s (%s)", bot_info["username"], bot_info["first_name"])

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(setup_routers())

    # Передаємо залежності у всі хендлери aiogram 3
    dp["db"] = db
    dp["settings"] = settings

    # Запускаємо HTTP API сервер (+ вітрину сайту + Telegram Webhook на Render)
    web_app = create_web_app(
        bot=bot,
        dp=dp,
        db=db,
        settings=settings,
        bot_info=bot_info,
    )
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, host=settings.api_host, port=settings.api_port)
    await site.start()
    logger.info(
        "HTTP сервер (вітрина=%s, режим=%s) запущено на http://%s:%s",
        settings.serve_frontend,
        "webhook" if settings.use_webhook else "polling",
        settings.api_host,
        settings.api_port,
    )

    try:
        if settings.use_webhook:
            # На Render автоматично підключаємо Webhook на RENDER_EXTERNAL_URL
            await bot.set_webhook(
                url=settings.full_webhook_url,
                secret_token=settings.webhook_secret,
                allowed_updates=dp.resolve_used_update_types(),
                drop_pending_updates=False,
            )
            logger.info("Telegram Webhook активовано: %s", settings.full_webhook_url)

            stop_event = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                try:
                    loop.add_signal_handler(sig, stop_event.set)
                except NotImplementedError:
                    pass
            await stop_event.wait()
        else:
            await bot.delete_webhook(drop_pending_updates=True)
            await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        logger.info("Зупинка сервера та бота...")
        await runner.cleanup()
        if hasattr(db, "close"):
            await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
