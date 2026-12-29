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

async function requestJSON(path, options = {}, timeout = 15000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(buildApiUrl(path), {
      ...options,
      signal: controller.signal,
      headers: { Accept: "application/json", ...options.headers },
    });
    const data = await res.json();
    if (!res.ok || data?.ok === false) {
      throw new Error(data?.error || "Сервер не підтвердив запит.");
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchProducts() {
  // Демо доступне лише за явним вибором на локальному сервері розробника.
  const demo = ["localhost", "127.0.0.1"].includes(location.hostname) && window.ZARTY_DEMO === true;
  const data = await requestJSON(demo ? "/data/products.json" : "/api/products", { cache: "no-store" });
  const list = Array.isArray(data) ? data : data?.products;
  if (!Array.isArray(list)) throw new Error("Невірний формат каталогу.");
  backendAvailable = !demo;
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
    inStock: item.in_stock !== false && Number(item.price) > 0 && !!item.sizes?.length,
    badge: item.badge || "",
    sizes: Array.isArray(item.sizes) && item.sizes.length ? item.sizes : [],
    images: Array.isArray(item.images) && item.images.length ? item.images.filter(Boolean).map(src => new URL(src, location.origin).href) : [],
    description: item.description || "",
    material: item.material || "",
    fit: item.fit || "",
    color: item.color || "",
    colors: Array.isArray(item.colors) ? item.colors : [],
    season: item.season || "",
    sizeNote: item.size_note || "",
    featured: Boolean(item.featured),
    createdAt: item.created_at || "",
  }));
}

export async function submitOrder(orderPayload) {
  let data;
  try {
    data = await requestJSON("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(orderPayload),
    }, 30000);
  } catch (error) {
    if (error instanceof TypeError || error instanceof SyntaxError || error.name === "AbortError") {
      throw new Error("Немає підтвердження сервера. Перед повторною спробою уточніть статус у менеджера. Не переказуйте кошти.");
    }
    throw error;
  }
  if (data?.ok !== true || typeof data.order_code !== "string" || !data.order_code.trim() ||
      data.total_amount !== orderPayload.total_amount) {
    throw new Error("Не вдалося підтвердити замовлення. Зв’яжіться з менеджером до оплати.");
  }
  return {
    orderCode: data.order_code,
    total: data.total_amount,
    due: data.due_now,
    botOrderUrl: data.bot_order_url || "",
    managerNotified: data.manager_notified === true,
  };
}
