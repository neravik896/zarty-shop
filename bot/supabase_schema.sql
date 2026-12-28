-- ============================================================================
-- ZARTY SHOP — Схема бази даних для Supabase (PostgreSQL)
-- Вставте цей скрипт у Supabase → SQL Editor → Run
-- ============================================================================

-- 1. Налаштування магазину (зберігає manager_chat_id менеджера @Nazar_tyt)
CREATE TABLE IF NOT EXISTS public.settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Замовлення з сайту та Telegram-бота
CREATE TABLE IF NOT EXISTS public.orders (
    id BIGSERIAL PRIMARY KEY,
    order_code TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL DEFAULT 'site',
    status TEXT NOT NULL DEFAULT 'new',
    customer_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    telegram_username TEXT NOT NULL DEFAULT '',
    client_tg_id BIGINT,
    city TEXT NOT NULL,
    delivery_type TEXT NOT NULL DEFAULT 'Відділення Нової Пошти',
    delivery_branch TEXT NOT NULL,
    payment_method TEXT NOT NULL DEFAULT 'Повна оплата за реквізитами ФОП (IBAN)',
    comment TEXT NOT NULL DEFAULT '',
    total_amount INTEGER NOT NULL DEFAULT 0,
    items JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_orders_client_tg_id ON public.orders (client_tg_id);
CREATE INDEX IF NOT EXISTS idx_orders_created_at ON public.orders (created_at DESC);

-- 3. Товари каталогу (синхронізуються автоматично з Telegram-каналу @Zartyyshop1)
CREATE TABLE IF NOT EXISTS public.products (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'other',
    category_label TEXT NOT NULL DEFAULT 'Одяг',
    price INTEGER NOT NULL DEFAULT 0,
    old_price INTEGER,
    in_stock BOOLEAN NOT NULL DEFAULT TRUE,
    badge TEXT NOT NULL DEFAULT '',
    sizes JSONB NOT NULL DEFAULT '["S","M","L","XL"]'::jsonb,
    images JSONB NOT NULL DEFAULT '[]'::jsonb,
    description TEXT NOT NULL DEFAULT '',
    material TEXT NOT NULL DEFAULT '',
    fit TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT '',
    featured BOOLEAN NOT NULL DEFAULT FALSE,
    hidden BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_products_hidden ON public.products (hidden);
CREATE INDEX IF NOT EXISTS idx_products_updated_at ON public.products (updated_at DESC);

-- Увімкнення Row Level Security (сервер бота працює через service_role ключ)
ALTER TABLE public.settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;

-- Дозволяємо публічне читання активних товарів (якщо знадобиться напряму)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'products' AND policyname = 'Public read active products'
    ) THEN
        CREATE POLICY "Public read active products"
            ON public.products
            FOR SELECT
            USING (hidden = FALSE);
    END IF;
END $$;
