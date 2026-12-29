/**
 * ZARTY SHOP — Стан додатку (кошик, фільтри, форматування, локальне сховище)
 */
import { SHOP_CONFIG } from "./config.js";

const CART_STORAGE_KEY = "zarty_shop_cart_v1";
const LAST_ORDER_KEY = "zarty_shop_last_order_v1";

export const state = {
  products: [],
  loading: true,
  error: "",
  filters: {
    category: "all",
    size: "all",
    inStockOnly: false,
    search: "",
    sort: "featured",
  },
  visibleCount: 24,
  cart: loadCart(),
  cartOpen: false,
  mobileMenuOpen: false,
  lastOrder: readConfirmation(),
};

function loadCart() {
  try {
    const raw = localStorage.getItem(CART_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter(i => i && typeof i.key === "string" && Number.isInteger(i.quantity)) : [];
  } catch {
    return [];
  }
}

function saveCart() {
  try {
    localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(state.cart));
  } catch {
    // Ігноруємо помилки приватного режиму браузера
  }
}

// Попередня версія зберігала повну адресу та телефон без строку дії.
try { localStorage.removeItem(LAST_ORDER_KEY); } catch { /* приватний режим */ }

function readConfirmation() {
  try {
    const receipt = JSON.parse(sessionStorage.getItem("zarty_confirmation") || "null");
    return receipt?.orderCode && receipt.expires > Date.now() ? receipt : null;
  } catch { return null; }
}

export function saveLastOrder(order) {
  state.lastOrder = { ...order, expires: Date.now() + 30 * 60 * 1000 };
  try {
    // Лише коротка квитанція у поточній вкладці, без контактних даних.
    sessionStorage.setItem("zarty_confirmation", JSON.stringify(state.lastOrder));
  } catch { /* приватний режим */ }
}

export function reconcileCart() {
  const products = new Map(state.products.map(p => [p.id, p]));
  let changed = false;
  if (!products.size) return false;
  const merged = new Map();
  for (const item of state.cart) {
    const p = products.get(item.productId);
    if (!p?.inStock || !p.sizes.includes(item.size) || item.quantity < 1 || item.quantity > 20) {
      changed = true;
      continue;
    }
    const match = p.colors.find(c => item.color ? c.toLowerCase() === String(item.color).toLowerCase() :
      String(item.name).toLowerCase().endsWith("(" + c.toLowerCase() + ")"));
    if (!match && (p.colors.length > 1 || item.color)) {
      changed = true;
      continue;
    }
    const color = p.colors.length > 1 ? match : "";
    const key = variantKey(p.id, item.size, color);
    const previous = merged.get(key);
    if (previous || item.key !== key || item.price !== p.price || item.name !== p.name) changed = true;
    merged.set(key, { key, productId: p.id, name: p.name, price: p.price, sku: p.sku, slug: p.slug,
      size: item.size, color, quantity: Math.min(20, (previous?.quantity || 0) + item.quantity),
      image: p.images[0] || "" });
  }
  state.cart = Array.from(merged.values());
  saveCart();
  return changed;
}

export function formatPrice(amount) {
  const num = Number(amount) || 0;
  return `${num.toLocaleString("uk-UA")} ${SHOP_CONFIG.currency}`;
}

export function getCartCount() {
  return state.cart.reduce((sum, item) => sum + item.quantity, 0);
}

export function getCartTotal() {
  return state.cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
}

function variantKey(id, size, color) {
  return `${id}__${size}${color ? "__" + color : ""}`;
}

export function addToCart(product, size, quantity = 1, color = "", replaceQuantity = false) {
  const safeQty = Math.max(1, Math.min(20, Number(quantity) || 1));
  const key = variantKey(product.id, size, color);
  const existing = state.cart.find((item) => item.key === key);

  if (existing) {
    const next = replaceQuantity ? safeQty : existing.quantity + safeQty;
    if (next > 20) return false;
    existing.quantity = next;
  } else {
    state.cart.push({
      key,
      productId: product.id,
      slug: product.slug,
      sku: product.sku,
      name: product.name,
      price: product.price,
      size,
      color,
      quantity: safeQty,
      image: product.images[0] || "",
    });
  }
  saveCart();
  return true;
}

export function updateCartQuantity(key, delta) {
  const item = state.cart.find((i) => i.key === key);
  if (!item) return;
  item.quantity += delta;
  if (item.quantity <= 0) {
    state.cart = state.cart.filter((i) => i.key !== key);
  } else if (item.quantity > 20) {
    item.quantity = 20;
  }
  saveCart();
}

export function removeFromCart(key) {
  state.cart = state.cart.filter((i) => i.key !== key);
  saveCart();
}

export function clearCart() {
  state.cart = [];
  saveCart();
}

export function getFilteredProducts() {
  const { category, size, inStockOnly, search, sort } = state.filters;
  const q = search.trim().toLowerCase();
  const words = q.split(/\s+/).filter(Boolean);

  let list = state.products.filter((product) => {
    if (product.duplicateOf && !q.includes(product.sku.toLowerCase().replace(/^zs-/, ""))) return false;
    if (category !== "all" && product.category !== category) return false;
    if (size !== "all" && !product.sizes.includes(size)) return false;
    if (inStockOnly && !product.inStock) return false;
    if (q) {
      const hay = `${product.name} ${product.description} ${product.sku} ${product.categoryLabel} ${product.color}`.toLowerCase();
      if (!words.every(word => hay.includes(word))) return false;
    }
    return true;
  });

  switch (sort) {
    case "price-asc":
      list = [...list].sort((a, b) => a.price - b.price);
      break;
    case "price-desc":
      list = [...list].sort((a, b) => b.price - a.price);
      break;
    case "newest":
      list = [...list].sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)));
      break;
    case "featured":
    default:
      // На початку стрічки показуємо нові моделі з різних категорій.
      const next = new Map(), rank = new Map();
      for (const item of list) {
        const count = next.get(item.category) || 0;
        rank.set(item, count);
        next.set(item.category, count + 1);
      }
      list.sort((a, b) => {
        if (a.inStock !== b.inStock) return a.inStock ? -1 : 1;
        if (a.featured !== b.featured) return a.featured ? -1 : 1;
        return rank.get(a) - rank.get(b);
      });
      break;
  }

  return list;
}

export function getAvailableCategories() {
  const seen = new Map();
  seen.set("all", {
    id: "all",
    label: SHOP_CONFIG.categoryLabels.all,
    count: 0,
  });

  for (const p of state.products) {
    if (p.duplicateOf) continue;
    seen.get("all").count += 1;
    const id = p.category || "other";
    if (!seen.has(id)) {
      seen.set(id, {
        id,
        label: p.categoryLabel || SHOP_CONFIG.categoryLabels[id] || id,
        count: 0,
      });
    }
    seen.get(id).count += 1;
  }

  return Array.from(seen.values());
}

export function getSimilarProducts(currentProduct, limit = 4) {
  const others = state.products.filter((p) => p.id !== currentProduct.id && !p.duplicateOf && p.sku !== currentProduct.duplicateOf && p.inStock);
  const sameCategory = others.filter((p) => p.category === currentProduct.category);
  const rest = others.filter((p) => p.category !== currentProduct.category);
  return [...sameCategory, ...rest].slice(0, limit);
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function buildManagerAskUrl(product, selectedSize, color = "") {
  const text = `Вітаю! Цікавить товар з ZARTY SHOP: ${product.name} (${product.sku})${
    selectedSize ? `, розмір ${selectedSize}` : ""
  }${color ? `, колір: ${color}` : ""}. Підкажіть, будь ласка, щодо наявності та замірів.`;
  return `${SHOP_CONFIG.managerUrl}?text=${encodeURIComponent(text)}`;
}
