/**
 * ZARTY SHOP — Робота з API бота та завантаженням каталогу
 */
import { SHOP_CONFIG } from "./config.js";

let cachedBotUsername = SHOP_CONFIG.fallbackBotUsername || "";
let backendAvailable = false;

function buildApiUrl(path) {
  const base = (SHOP_CONFIG.apiBaseUrl || "").replace(/\/+$/, "");
  return `${base}${path}`;
}

/**
 * Перевіряє доступність API сервера бота та отримує username бота
 */
export async function checkBotHealth() {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2500);
    const response = await fetch(buildApiUrl("/api/health"), {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    clearTimeout(timer);

    if (response.ok) {
      const data = await response.json();
      backendAvailable = true;
      if (data.bot_username) {
        cachedBotUsername = data.bot_username.replace(/^@/, "");
      }
      return data;
    }
  } catch {
    backendAvailable = false;
  }
  return null;
}

export function getBotUsername() {
  return cachedBotUsername;
}

export function isBackendAvailable() {
  return backendAvailable;
}

/**
 * Завантажує каталог товарів (спочатку з API, при недоступності — з локального data/products.json)
 */
export async function fetchProducts() {
  // Пробуємо завантажити з API, якщо ми на тому ж хості або вказано apiBaseUrl
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2200);
    const res = await fetch(buildApiUrl("/api/products"), {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    clearTimeout(timer);
    if (res.ok) {
      const payload = await res.json();
      const items = Array.isArray(payload) ? payload : payload.products;
      if (Array.isArray(items) && items.length > 0) {
        backendAvailable = true;
        return normalizeProducts(items);
      }
    }
  } catch {
    // Fallback до локального JSON
  }

  const localRes = await fetch("./data/products.json", { cache: "no-store" });
  if (!localRes.ok) {
    throw new Error("Не вдалося завантажити каталог товарів.");
  }
  const localData = await localRes.json();
  const list = Array.isArray(localData) ? localData : localData.products || [];
  return normalizeProducts(list);
}

function normalizeProducts(list) {
  return list.map((item, idx) => ({
    id: String(item.id ?? idx + 1),
    slug: item.slug || `product-${item.id ?? idx + 1}`,
    sku: item.sku || `ZS-${String(idx + 101).padStart(4, "0")}`,
    name: item.name || "Товар ZARTY SHOP",
    category: item.category || "other",
    categoryLabel: item.category_label || SHOP_CONFIG.categoryLabels[item.category] || "Одяг",
    price: Number(item.price) || 0,
    oldPrice: item.old_price ? Number(item.old_price) : null,
    inStock: item.in_stock !== false,
    badge: item.badge || "",
    sizes: Array.isArray(item.sizes) && item.sizes.length ? item.sizes : ["S", "M", "L", "XL"],
    images: Array.isArray(item.images) && item.images.length ? item.images : [],
    description: item.description || "",
    material: item.material || "",
    fit: item.fit || "",
    color: item.color || "",
    featured: Boolean(item.featured),
    createdAt: item.created_at || "",
  }));
}

/**
 * Надсилає оформлене замовлення у Telegram-бот через POST /api/orders.
 * Якщо сервер бота не запущено (статичний режим), формує локальний код замовлення
 * та резервне посилання у Telegram менеджеру / боту.
 */
export async function submitOrder(orderPayload) {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 7000);
    const res = await fetch(buildApiUrl("/api/orders"), {
      method: "POST",
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(orderPayload),
    });
    clearTimeout(timer);

    if (res.ok) {
      const data = await res.json();
      if (data.bot_username) {
        cachedBotUsername = data.bot_username.replace(/^@/, "");
      }
      return {
        ok: true,
        sentToBot: true,
        orderCode: data.order_code,
        botOrderUrl:
          data.bot_order_url ||
          (cachedBotUsername
            ? `https://t.me/${cachedBotUsername}?start=order_${encodeURIComponent(data.order_code)}`
            : ""),
        managerNotified: Boolean(data.manager_notified),
      };
    }

    const errBody = await res.json().catch(() => ({}));
    if (res.status === 400 || res.status === 422) {
      throw new Error(errBody.error || "Перевірте коректність заповнених полів.");
    }
  } catch (err) {
    if (err.message && err.message.includes("Перевірте")) {
      throw err;
    }
    // Переходимо на резервний Telegram-режим, якщо API офлайн
  }

  // Fallback для чисто статичного хостингу без бекенду
  const randomCode = `ZS-${Math.floor(1000 + Math.random() * 9000)}`;
  const itemsText = orderPayload.items
    .map(
      (i, n) =>
        `${n + 1}. ${i.name} | Розмір: ${i.size} | ${i.quantity} шт. × ${i.price} грн`
    )
    .join("\n");

  const fullText = [
    `Нове замовлення ${randomCode} (ZARTY SHOP)`,
    "",
    itemsText,
    `Разом: ${orderPayload.total_amount} грн`,
    "",
    `Ім'я: ${orderPayload.customer_name}`,
    `Телефон: ${orderPayload.phone}`,
    orderPayload.telegram_username ? `Telegram: @${orderPayload.telegram_username.replace(/^@/, "")}` : "",
    `Нова Пошта: ${orderPayload.city}, ${orderPayload.delivery_type} — ${orderPayload.delivery_branch}`,
    `Оплата: ${orderPayload.payment_method}`,
    orderPayload.comment ? `Коментар: ${orderPayload.comment}` : "",
  ]
    .filter(Boolean)
    .join("\n");

  return {
    ok: true,
    sentToBot: false,
    orderCode: randomCode,
    botOrderUrl: cachedBotUsername
      ? `https://t.me/${cachedBotUsername}?start=order_${encodeURIComponent(randomCode)}`
      : "",
    managerFallbackUrl: `https://t.me/${SHOP_CONFIG.managerUsername}?text=${encodeURIComponent(fullText)}`,
    managerNotified: false,
  };
}
