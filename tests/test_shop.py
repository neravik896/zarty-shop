"""Локальні перевірки без Telegram, платіжних операцій та зовнішньої БД."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import AioHTTPTestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bot"))
from api_server import create_web_app
from channel_parser import _extract_sizes, _extract_field
from database import Database
from storefront import present_product, COD, FULL, due_now, DELIVERY
from texts import format_client_order_summary, format_manager_order_notification


class ProductTests(unittest.TestCase):
    def test_label_and_dimensions(self):
        self.assertEqual(_extract_sizes("Розмір: S,M,Л,ХL,2ХЛ"), ["S", "M", "L", "XL", "XXL"])
        self.assertEqual(_extract_sizes("Розміри: 40-42", "shoes"), ["40", "41", "42"])
        self.assertEqual(_extract_sizes("Розмір: 25х15", "bags"), ["One Size"])
        self.assertFalse(_extract_field("Матеріал:\nРозмір: S", ["матеріал"]))

    def test_legacy_row(self):
        row = dict(name="Джинси (Сірі)", fit="Осінь,зима", color="Сірі, Сині", sizes=["M", "L"],
                   description="Розміра:29-38\nМатеріал: Денім")
        view = present_product(row)
        self.assertIn("29-38", view["size_note"])
        self.assertEqual(view["sizes"], ["M", "L"])
        self.assertEqual(view["colors"], ["Сірі", "Сині"])
        self.assertEqual(view["fit"], "")
        self.assertIn("зима", view["season"])
        self.assertEqual(row["name"], "Джинси (Сірі)")
        self.assertNotIn("Розміра", present_product(dict(row, description="Розміра:М,Л,2ХЛ"))["description"])

    def test_payment_split(self):
        self.assertEqual(due_now(dict(total_amount=749, payment_method=COD)), 200)
        self.assertEqual(due_now(dict(total_amount=749, payment_method=FULL)), 749)
        self.assertEqual(due_now(dict(total_amount=150, payment_method=COD)), 150)


class API(AioHTTPTestCase):
    async def get_application(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.cfg = SimpleNamespace(serve_frontend=True, frontend_dir=ROOT / "frontend",
            db_path=folder / "test.db", cors_origins="*", site_url="https://example.test",
            use_webhook=False, hide_demo_products=True, use_supabase=False, bot_display_name="Shop",
            payment_iban="", payment_purpose="", payment_recipient="", payment_edrpou="")
        self.db = Database(self.cfg.db_path, folder / "test.json")
        await self.db.init()
        await self.db.upsert_product(dict(id="1", sku="TEST", slug="shirt", name="Футболка", price=749,
                                          color="Чорний, Білий", sizes=["S", "L"]))
        self.body = dict(customer_name="Тест Тестовий", phone="099 000 00 00", city="Київ",
                         delivery_type=DELIVERY[0], delivery_branch="12", payment_method=COD, total_amount=749,
                         items=[dict(product_id="1", price=749, size="L", color="Білий", quantity=1)])
        return create_web_app(bot=AsyncMock(), dp=None, db=self.db, settings=self.cfg, bot_info={})

    async def test_sale_and_notification(self):
        with patch("api_server.notify_manager_order", return_value=True):
            resp = await self.client.post("/api/orders", json=self.body)
        self.assertEqual(resp.status, 201)
        data = await resp.json()
        self.assertEqual((data["total_amount"], data["due_now"]), (749, 200))
        order = await self.db.get_order_by_code(data["order_code"])
        self.assertIn("Білий", format_manager_order_notification(order))
        msg = format_client_order_summary(order, self.cfg)
        self.assertIn("549 грн", msg)
        self.assertIn("200 грн", msg)

    async def test_wrong_variant_price_or_contact(self):
        for change in [dict(price=800), dict(color="Синій"), dict(size="M"), dict(quantity=0)]:
            body = dict(self.body, items=[{**self.body["items"][0], **change}])
            self.assertEqual((await self.client.post("/api/orders", json=body)).status, 422)
        for change in [dict(phone="abc000000000"), dict(customer_name="12"), dict(total_amount=700)]:
            self.assertEqual((await self.client.post("/api/orders", json={**self.body, **change})).status, 422)
        self.assertEqual(await self.db.get_recent_orders(), [])

    async def test_empty_catalog_and_hidden_products(self):
        await self.db.set_product_hidden("1", True)
        self.assertEqual(await (await self.client.get("/api/products")).json(), {"products": []})
        self.assertEqual((await self.client.post("/api/orders", json=self.body)).status, 422)
        self.assertEqual((await self.client.get("/product/shirt")).status, 404)

    async def test_product_link(self):
        r = await self.client.get("/product/shirt")
        self.assertEqual(r.status, 200)
        doc = await r.text()
        self.assertIn("Футболка · TEST", doc)
        self.assertIn('href="https://example.test/product/shirt"', doc)

    async def test_unsent_notification_does_not_lose_order(self):
        with patch("api_server.notify_manager_order", return_value=False):
            r = await self.client.post("/api/orders", json={**self.body, "payment_method": FULL})
        data = await r.json()
        self.assertFalse(data["manager_notified"])
        self.assertEqual(data["due_now"], 749)
        self.assertEqual(len(await self.db.get_recent_orders()), 1)
