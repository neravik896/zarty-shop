# ZARTY SHOP — Інтернет-магазин одягу, Telegram-бот та імпорт каталогу

Повноцінний проєкт інтернет-магазину одягу **ZARTY SHOP** під ключ:
- **Вітрина сайту (`frontend/`)** — український інтерфейс, глибока синя / неоново-синя палітра, чистий білий фон усіх карток товарів, адаптивна верстка, каталог із фільтрами, картка товару, кошик, оформлення замовлення та офіційні реквізити ФОП із копіюванням кожного поля.
- **Telegram-бот (`bot/`, ZARTY SHOP | ЗАМОВЛЕННЯ)** — `aiogram 3.x` + SQLite + вбудований HTTP API сервер (`aiohttp`), автопідключення менеджера `@Nazar_tyt`, миттєві заявки із сайту й бота, видача реквізитів клієнту та інлайн-кнопки (`Оплатив ✅`, `Зв'язатися з менеджером`, `Перейти в канал`, `Написати клієнту`).
- **Скрипт імпорту (`import_script/`)** — імпорт товарів із експорту Telegram Desktop (`result.json` + фото) з опційним автоматичним очищенням фону через `rembg` і накладанням на чистий білий фон `#FFFFFF`.

---

## Структура проєкту

```text
zarty-shop/
├── frontend/                   # Інтернет-магазин (HTML/CSS/ES Modules, без потреби збірки)
│   ├── index.html
│   ├── css/styles.css          # Синя бренд-палітра ZARTY SHOP + чистий білий фон карток
│   ├── js/
│   │   ├── config.js           # Контакти, реквізити ФОП, налаштування API
│   │   ├── store.js            # Стан кошика, фільтри, сортування, localStorage
│   │   ├── api.js              # Інтеграція з HTTP API бота
│   │   ├── components.js       # Картки товарів, реквізити з копіюванням, доставка, обмін
│   │   └── app.js              # Маршрутизація, сторінка товару, чекаут
│   ├── data/products.json      # Каталог товарів (оновлюється скриптом імпорту)
│   └── images/                 # Аватарка бренду та студійні фото товарів на білому фоні
├── bot/                        # Telegram-бот ZARTY SHOP | ЗАМОВЛЕННЯ (aiogram 3.x)
│   ├── .env                    # Секрети (не комітити у Git!)
│   ├── .env.example            # Шаблон змінних середовища
│   ├── requirements.txt
│   ├── config.py               # Завантаження .env
│   ├── database.py             # SQLite (замовлення, налаштування) + config.json
│   ├── texts.py                # Форматування повідомлень і реквізитів
│   ├── keyboards.py            # Інлайн-кнопки клієнта та менеджера
│   ├── services.py             # Надсилання заявок менеджеру
│   ├── handlers/               # /start (автопідключення менеджера), замовлення, адмінка
│   ├── api_server.py           # HTTP API (/api/orders, /api/products, /api/health) + роздача сайту
│   └── main.py                 # Точка запуску бота та API
├── import_script/              # Імпорт каталогу з Telegram-каналу
│   ├── requirements.txt
│   ├── parser.py               # Парсер result.json (альбоми, ціни, знижки, розміри, категорії)
│   ├── image_processor.py      # Обробка фото + rembg + чистий білий фон #FFFFFF
│   ├── import_catalog.py       # CLI-скрипт імпорту
│   └── sample_export/          # Приклад експорту Telegram Desktop для тесту
└── README.md
```

---

## 1. Локальний запуск (сайт + Telegram-бот разом)

Потрібен **Python 3.9+** (рекомендовано 3.10–3.12).

```bash
cd zarty-shop

# 1. Створюємо віртуальне середовище
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 2. Встановлюємо залежності бота
pip install -r bot/requirements.txt

# 3. Перевіряємо bot/.env (токен BOT_TOKEN і MANAGER_USERNAME=Nazar_tyt вже прописані)
# За потреби вкажіть резервний ADMIN_CHAT_ID у bot/.env

# 4. Запускаємо бота + вбудований HTTP API + вітрину сайту
python3 bot/main.py
```

Після запуску:
- Інтернет-магазин доступний у браузері за адресою: **http://localhost:8080**
- API перевірки стану: **http://localhost:8080/api/health**
- Telegram-бот працює у режимі polling та миттєво приймає заявки із сайту.

### Підключення менеджера (`@Nazar_tyt`)
1. Відкрийте бота в Telegram з акаунту **`@Nazar_tyt`** і натисніть **`/start`**.
2. Бот автоматично збереже ваш числовий `chat_id` у `bot/data/zarty_shop.db` та `bot/data/config.json` і відповість:
   > `Вы подключены как менеджер ZARTY SHOP. Сюда будут приходить новые заказы ✅`
3. Резервний варіант: можна додатково прописати числовий `ADMIN_CHAT_ID` у `bot/.env`.

### Якщо потрібно відкрити тільки фронтенд (без бота)
```bash
cd frontend
python3 -m http.server 8000
```
Відкрийте **http://localhost:8000**. Для локального перегляду прикладів без API можна задати `window.ZARTY_DEMO = true` перед завантаженням модуля. Для оформлення замовлень потрібен активний API. Під час збою сайт зберігає кошик і не генерує номер замовлення самостійно.

---

## 2. Імпорт каталогу з Telegram-каналу (`https://t.me/Zartyyshop1`)

1. У **Telegram Desktop** відкрийте канал ZARTY SHOP → меню (`⋮`) → **Export chat history**:
   - Формат: **Machine-readable JSON** (`result.json`)
   - Увімкніть галочку **Photos**
2. Встановіть залежності скрипта імпорту:
   ```bash
   pip install -r import_script/requirements.txt
   ```
3. Запустіть імпорт:

   **Тестовий перегляд (без запису файлів):**
   ```bash
   python3 import_script/import_catalog.py --export-dir /шлях/до/ChatExport --dry-run
   ```

   **Імпорт із автоматичним видаленням фону (`rembg`) та чистим білим фоном `#FFFFFF`:**
   ```bash
   python3 import_script/import_catalog.py \
     --export-dir /шлях/до/ChatExport \
     --remove-bg \
     --db bot/data/zarty_shop.db
   ```

   **Швидкий імпорт без `rembg` (центрує фото на чистому білому холсті 4:5):**
   ```bash
   python3 import_script/import_catalog.py --export-dir /шлях/до/ChatExport
   ```

   Додаткові прапорці:
   - `--merge` — додати нові товари до наявного `frontend/data/products.json` без видалення старих;
   - `--rembg-model isnet-general-use` — обрати альтернативну модель вирізання фону;
   - `--require-photo` — імпортувати лише пости з фотографіями.

---

## 3. Деплой у продакшн

### Варіант A: Один сервер (VPS / Railway / Render / Fly.io) — найпростіший
Оскільки `bot/main.py` одночасно запускає Telegram-бота, HTTP API та роздає статичний `frontend/` (`SERVE_FRONTEND=true`):
1. Завантажте проєкт на VPS або підключіть репозиторій на **Railway / Render**.
2. Додайте змінні середовища з `bot/.env.example` (обов'язково `BOT_TOKEN`, `MANAGER_USERNAME=Nazar_tyt`, `API_PORT=8080`).
3. Команда запуску: `python3 bot/main.py`.
4. На VPS налаштуйте **Nginx + Certbot (HTTPS)** як reverse-proxy на `http://127.0.0.1:8080` та `systemd`-сервіс для автозапуску.

### Варіант B: Фронтенд окремо (Vercel / Netlify / Cloudflare Pages) + Бот на VPS/Railway
1. Задеплойте папку `bot/` на VPS або Railway (`SERVE_FRONTEND=false`, `CORS_ORIGINS=https://your-shop-domain.com`).
2. У `frontend/js/config.js` вкажіть `apiBaseUrl: "https://api.your-shop-domain.com"` (або задайте `window.ZARTY_API_URL` в `index.html`).
3. Задеплойте папку `frontend/` на **Vercel / Netlify / Cloudflare Pages** (команда збірки не потрібна, publish directory = `frontend`).

---

## Реквізити та контакти ZARTY SHOP

- **Магазин:** ZARTY SHOP
- **Бот замовлень:** ZARTY SHOP | ЗАМОВЛЕННЯ
- **Telegram-канал:** https://t.me/Zartyyshop1
- **Менеджер:** [@Nazar_tyt](https://t.me/Nazar_tyt)
- **IBAN:** `UA033220010000026001380084416`
- **Отримувач:** ФОП Жаркова Олена Леонідівна
- **ЄДРПОУ отримувача:** `2427820042`
- **Обов'язкове призначення платежу:** `Оплата за товар`
