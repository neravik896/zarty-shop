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
  cart: loadCart(),
  cartOpen: false,
  mobileMenuOpen: false,
  lastOrder: loadLastOrder(),
};

function loadCart() {
  try {
    const raw = localStorage.getItem(CART_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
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

function loadLastOrder() {
  try {
    const raw = localStorage.getItem(LAST_ORDER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveLastOrder(order) {
  state.lastOrder = order;
  try {
    localStorage.setItem(LAST_ORDER_KEY, JSON.stringify(order));
  } catch {
    // ignore
  }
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

export function addToCart(product, size, quantity = 1) {
  const safeQty = Math.max(1, Math.min(20, Number(quantity) || 1));
  const key = `${product.id}__${size}`;
  const existing = state.cart.find((item) => item.key === key);

  if (existing) {
    existing.quantity = Math.min(20, existing.quantity + safeQty);
  } else {
    state.cart.push({
      key,
      productId: product.id,
      slug: product.slug,
      sku: product.sku,
      name: product.name,
      price: product.price,
      size,
      quantity: safeQty,
      image: product.images[0] || "",
    });
  }
  saveCart();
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

  let list = state.products.filter((product) => {
    if (category !== "all" && product.category !== category) return false;
    if (size !== "all" && !product.sizes.includes(size)) return false;
    if (inStockOnly && !product.inStock) return false;
    if (q) {
      const hay = `${product.name} ${product.description} ${product.sku} ${product.categoryLabel} ${product.color}`.toLowerCase();
      if (!hay.includes(q)) return false;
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
      list = [...list].sort((a, b) => {
        if (a.inStock !== b.inStock) return a.inStock ? -1 : 1;
        if (a.featured !== b.featured) return a.featured ? -1 : 1;
        return 0;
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
    count: state.products.length,
  });

  for (const p of state.products) {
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
  const others = state.products.filter((p) => p.id !== currentProduct.id && p.inStock);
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

export function buildManagerAskUrl(product, selectedSize) {
  const text = `Вітаю! Цікавить товар з ZARTY SHOP: ${product.name} (${product.sku})${
    selectedSize ? `, розмір ${selectedSize}` : ""
  }. Підкажіть, будь ласка, щодо наявності та замірів.`;
  return `${SHOP_CONFIG.managerUrl}?text=${encodeURIComponent(text)}`;
}
