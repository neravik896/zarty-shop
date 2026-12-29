/**
 * ZARTY SHOP — Головний модуль інтернет-магазину (SPA, український інтерфейс)
 */
import { SHOP_CONFIG } from "./config.js";
import { fetchProducts, submitOrder } from "./api.js";
import {
  addToCart,
  buildManagerAskUrl,
  clearCart,
  escapeHtml,
  formatPrice,
  getAvailableCategories,
  getCartCount,
  getCartTotal,
  getFilteredProducts,
  getSimilarProducts,
  reconcileCart,
  removeFromCart,
  saveLastOrder,
  state,
  updateCartQuantity,
} from "./store.js";
import {
  renderDeliveryInfoBlock,
  renderProductCard,
  renderRequisitesCard,
  renderReturnsInfoBlock,
  renderSizeChartModal,
} from "./components.js";

const appEl = document.getElementById("app");
const cartBadgeEl = document.getElementById("cart-badge");
const cartDrawerEl = document.getElementById("cart-drawer");
const cartBackdropEl = document.getElementById("cart-backdrop");
const cartDrawerBodyEl = document.getElementById("cart-drawer-body");
const cartDrawerFooterEl = document.getElementById("cart-drawer-footer");
const cartDrawerCountEl = document.getElementById("cart-drawer-count");

const mobileMenuDrawerEl = document.getElementById("mobile-menu-drawer");
const mobileMenuBackdropEl = document.getElementById("mobile-menu-backdrop");

const modalBackdropEl = document.getElementById("modal-backdrop");
const modalContentEl = document.getElementById("modal-content");
const toastContainerEl = document.getElementById("toast-container");

// Локальний стан картки товару
const productViewState = {
  slug: "",
  imageIndex: 0,
  selectedSize: "",
  color: "",
  quantity: 1,
  activeTab: "delivery",
};

/* ==========================================================================
   Ініціалізація
   ========================================================================== */
let checkoutDraft = {};
const PAGE_SIZE = 24;
let submitting = false;
let cartWarning = "";
let catalogScroll = 0;
let categoryJump = false;
let restoreCatalog = false;
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const scrollBehavior = () => reducedMotion.matches ? "instant" : "smooth";

async function init() {
  const yearEl = document.getElementById("footer-year");
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  bindGlobalEvents();
  updateCartUI();
  if (!["catalog", "product", "checkout"].includes(getRoute().name)) renderRoute();

  await loadCatalog();
}

async function loadCatalog() {
  state.loading = true;
  state.error = "";
  const launchRoute = getRoute().name;
  if (["catalog", "product", "checkout"].includes(launchRoute)) renderRoute();
  try {
    state.products = await fetchProducts();
    if (document.activeElement?.id === "catalog-search") state.restoreSearch = true;
    if (reconcileCart()) {
      cartWarning = "Склад кошика або ціни змінилися. Перевірте товари, розмір і колір перед оформленням.";
      showToast(cartWarning);
    }
  } catch {
    state.error = "Каталог зараз недоступний. Перевірте з’єднання та повторіть спробу.";
  } finally {
    state.loading = false;
    updateCartUI();
    if (["catalog", "product", "checkout"].includes(getRoute().name)) renderRoute();
    if (state.restoreSearch) {
      document.getElementById("catalog-search")?.focus();
      state.restoreSearch = false;
    }
  }
}

function catalogStatus() {
  return `<div class="empty-state" role="status">${state.loading ? "Завантажуємо каталог…" :
    `<p>${escapeHtml(state.error)}</p><button type="button" class="btn btn--primary" data-retry>Спробувати ще раз</button>`}</div>`;
}

function filteredSizes() {
  const available = new Set(state.products.filter(p => state.filters.category === "all" ||
    p.category === state.filters.category).flatMap(p => p.sizes));
  const preferred = [...SHOP_CONFIG.allSizes, "One Size"];
  return [...preferred.filter(x => available.has(x)),
    ...[...available].filter(x => !preferred.includes(x)).sort((a,b) => a.localeCompare(b, "uk", { numeric: true }))];
}

function resetSelection(category = "all") {
  state.filters = { category, size: "all", search: "", sort: "featured", inStockOnly: false };
  state.visibleCount = PAGE_SIZE;
  categoryJump = true;
  navigate("#/");
}

/* ==========================================================================
   Маршрутизація (Hash SPA)
   ========================================================================== */
function getRoute() {
  const raw = location.hash.slice(1) || location.pathname;
  const path = raw.split("?")[0].replace(/\/+$/, "") || "/";
  if (path.startsWith("/product/")) {
    try {
      return { name: "product", slug: decodeURIComponent(path.slice("/product/".length)) };
    } catch { return { name: "product", slug: "" }; }
  }
  if (path === "/checkout") return { name: "checkout" };
  if (path === "/order-success") return { name: "order-success" };
  if (path === "/payment") return { name: "payment" };
  if (path === "/delivery") return { name: "delivery" };
  if (path === "/returns") return { name: "returns" };
  return { name: "catalog" };
}

function navigate(hash) {
  if (location.pathname !== "/") {
    history.pushState(null, "", "/" + hash);
    renderRoute();
  } else if (window.location.hash === hash) {
    renderRoute();
  } else {
    window.location.hash = hash;
  }
}

function updateActiveNav(routeName) {
  document.querySelectorAll(".nav__link[data-nav]").forEach((link) => {
    const isMatch =
      link.dataset.nav === routeName ||
      (routeName === "product" && link.dataset.nav === "catalog");
    link.classList.toggle("is-active", isMatch);
  });
}

function renderRoute() {
  if (!modalBackdropEl.hidden) closeModal();
  if (state.cartOpen) closeCartDrawer();
  if (state.mobileMenuOpen) closeMobileMenu();
  const route = getRoute();
  if (location.hash.startsWith("#/") && location.pathname !== "/") {
    history.replaceState(null, "", "/" + location.hash);
  }
  updateActiveNav(route.name);

  switch (route.name) {
    case "product":
      renderProductPage(route.slug);
      break;
    case "checkout":
      renderCheckoutPage();
      break;
    case "order-success":
      renderOrderSuccessPage();
      break;
    case "payment":
      renderPaymentPage();
      break;
    case "delivery":
      renderDeliveryPage();
      break;
    case "returns":
      renderReturnsPage();
      break;
    case "catalog":
    default:
      renderCatalogPage();
      break;
  }

  const product = route.name === "product" && state.products.find(p => [p.slug, p.id].includes(route.slug));
  const title = product ? `${product.name} · ${product.sku}` : appEl.querySelector("h1")?.textContent;
  document.title = route.name === "catalog" ? "ZARTY SHOP — Інтернет-магазин сучасного одягу" :
    title ? `${title} | ZARTY SHOP` : "ZARTY SHOP";
  const url = product ? `/product/${encodeURIComponent(product.slug)}` :
    route.name === "catalog" ? "/" : route.name === "product" ? location.pathname : "/" + route.name;
  document.querySelector("link[rel=canonical]").href = new URL(url, location.origin).href;
  const description = product ? `${product.name} — ${formatPrice(product.price)}. ${product.description.replace(/\s+/g, " ").slice(0, 115)}` :
    (route.name === "catalog" ? "Вуличний одяг, взуття та аксесуари ZARTY SHOP з доставкою Новою Поштою по Україні. Оберіть модель, колір і розмір." : document.title);
  document.querySelector('meta[name=description]').content = description;
  const meta = { type: product ? "product" : "website", title: document.title, description, url: location.origin + url,
    image: product?.images?.[0] || location.origin + "/images/brand/zarty-avatar.jpg" };
  Object.entries(meta).forEach(([k,v]) => document.querySelector(`meta[property="og:${k}"]`).content = v);
  if (route.name === "catalog" && categoryJump) {
    document.getElementById("catalog-anchor")?.scrollIntoView({ behavior: "instant" });
    categoryJump = false;
  } else {
    window.scrollTo({ top: route.name === "catalog" && restoreCatalog ? catalogScroll : 0, behavior: "instant" });
  }
  restoreCatalog = false;
}

/* ==========================================================================
   Сторінка 1: Головна + Каталог
   ========================================================================== */
function renderSizeChips() {
  return `
              <span class="size-filter-label">Розмір:</span>
              <button
                type="button"
                class="size-chip ${state.filters.size === "all" ? "is-active" : ""}"
                aria-pressed="${state.filters.size === "all"}" data-filter-size="all"
              >Усі</button>
              ${filteredSizes()
                .map(
                  (sz) => `
                <button
                  type="button"
                  class="size-chip ${state.filters.size === sz ? "is-active" : ""}"
                  aria-pressed="${state.filters.size === sz}" data-filter-size="${escapeHtml(sz)}"
                >${escapeHtml(sz)}</button>
              `
                )
                .join("")}`;
}

function renderCatalogPage() {
  const categories = getAvailableCategories();
  const filtered = getFilteredProducts();

  appEl.innerHTML = `
    <section class="hero">
      <div class="container hero__grid">
        <div>
          <span class="hero__eyebrow">Нова колекція • ZARTY SHOP</span>
          <h1 class="hero__title">Вуличний одяг, <span>взуття й аксесуари</span></h1>
          <p class="hero__subtitle">
            Добірний вуличний одяг високої якості: худі, футболки, куртки, штани та аксесуари.
            Швидке замовлення на сайті та миттєвий супровід у Telegram.
          </p>
          <div class="hero__actions">
            <a href="#catalog-anchor" class="btn btn--neon btn--lg" data-scroll-to="catalog-anchor">
              Перейти до каталогу
            </a>
            <a
              href="${SHOP_CONFIG.telegramChannelUrl}"
              target="_blank"
              rel="noopener noreferrer"
              class="btn btn--outline-light btn--lg"
            >
              Telegram-канал @Zartyyshop1
            </a>
          </div>
        </div>

        <div class="hero__card">
          <div class="hero__brand-row">
            <img
              src="/images/brand/zarty-small.webp"
              alt="ZARTY SHOP"
              class="hero__avatar" width="64" height="64"
            />
            <div>
              <div style="font-weight:800;font-size:18px;letter-spacing:0.03em;">ZARTY SHOP</div>
              <div style="font-size:13px;color:#8fd4ff;">${SHOP_CONFIG.botDisplayName}</div>
            </div>
          </div>
          <div class="hero__perks">
            <div class="hero__perk">
              <span class="hero__perk-check">✓</span>
              <span>Доставка Новою Поштою за 1–3 робочі дні</span>
            </div>
            <div class="hero__perk">
              <span class="hero__perk-check">✓</span>
              <span>Офіційна оплата на рахунок ФОП (IBAN)</span>
            </div>
            <div class="hero__perk">
              <span class="hero__perk-check">✓</span>
              <span>Швидкий підбір розміру з менеджером @${SHOP_CONFIG.managerUsername}</span>
            </div>
            <div class="hero__perk">
              <span class="hero__perk-check">✓</span>
              <span>Обмін та повернення протягом 14 днів</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="section" id="catalog-anchor">
      <div class="container">
        <div class="section__head">
          <div>
            <h2 class="section__title">Каталог одягу</h2>
          </div>
          <span class="section__count" id="catalog-count" role="status">
            ${state.loading ? "Завантаження каталогу…" : state.error ? "" : `Знайдено товарів: ${filtered.length}`}
          </span>
        </div>

        <!-- Категорії -->
        <div class="category-tabs" role="group" aria-label="Категорії товарів">
          ${categories
            .map(
              (cat) => `
            <button
              type="button"
              class="category-tab ${state.filters.category === cat.id ? "is-active" : ""}"
              aria-pressed="${state.filters.category === cat.id}" data-filter-category="${escapeHtml(cat.id)}"
            >
              <span>${escapeHtml(cat.label)}</span>
              <span class="category-tab__count">${cat.count}</span>
            </button>
          `
            )
            .join("")}
        </div>

        <!-- Пошук, розміри, наявність, сортування -->
        <div class="filters-bar">
          <div class="filters-bar__left">
            <div class="search-input-wrap">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="11" cy="11" r="8"></circle>
                <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
              </svg>
              <input
                type="search"
                id="catalog-search"
                class="search-input"
                aria-label="Пошук за назвою або артикулом" placeholder="Назва або артикул"
                value="${escapeHtml(state.filters.search)}"
              />
            </div>

            <div class="size-filter-group" role="group" aria-label="Фільтр за розміром">
              ${renderSizeChips()}
            </div>
          </div>

          <div class="filters-bar__right">
            <label class="toggle-check" ${state.products.some(p => !p.inStock) ? "" : "hidden"}>
              <input
                type="checkbox"
                id="filter-in-stock"
                ${state.filters.inStockOnly ? "checked" : ""}
              />
              <span>Тільки в наявності</span>
            </label>

            <select id="catalog-sort" class="select-control" aria-label="Сортування">
              <option value="featured" ${state.filters.sort === "featured" ? "selected" : ""}>Рекомендовані</option>
              <option value="newest" ${state.filters.sort === "newest" ? "selected" : ""}>Новинки</option>
              <option value="price-asc" ${state.filters.sort === "price-asc" ? "selected" : ""}>Спочатку дешевші</option>
              <option value="price-desc" ${state.filters.sort === "price-desc" ? "selected" : ""}>Спочатку дорожчі</option>
            </select>
          </div>
        </div>

        <!-- Вітрина товарів -->
        <div id="catalog-grid-wrap">
          ${renderCatalogGridMarkup(filtered)}
        </div>
      </div>
    </section>

    <section class="section section--subtle">
      <div class="container">
        <div class="section__head">
          <h2 class="section__title">Доставка, оплата та сервіс</h2>
          <a href="#/payment" class="btn btn--outline btn--sm">Усі реквізити ФОП →</a>
        </div>
        ${renderDeliveryInfoBlock({ includeRequisites: false })}
      </div>
    </section>
  `;

  bindCatalogEvents();
}

function renderCatalogGridMarkup(products) {
  if (state.loading || state.error) return catalogStatus();
  if (!state.products.length) return '<div class="empty-state">Каталог поки порожній. Завітайте пізніше.</div>';
  if (!products.length) {
    return `
      <div class="empty-state">
        <div class="empty-state__icon">🔍</div>
        <h3>Товарів за вашим запитом не знайдено</h3>
        <p>Спробуйте змінити фільтри або скинути параметри пошуку.</p>
        <button type="button" class="btn btn--primary" id="reset-filters-btn">Скинути фільтри</button>
      </div>
    `;
  }
  return `<div class="products-grid">${products.slice(0, state.visibleCount).map(renderProductCard).join("")}</div>
    ${moreButton(products.length)}`;
}

function moreButton(total) {
  const left = total - state.visibleCount;
  return left > 0 ? `<button class="btn btn--outline catalog-more" type="button" data-more>
    Показати ще ${Math.min(PAGE_SIZE, left)} · залишилося ${left}</button>` : "";
}

function updateCatalogGridOnly() {
  state.visibleCount = PAGE_SIZE;
  const filtered = getFilteredProducts();
  const gridWrap = document.getElementById("catalog-grid-wrap");
  const countEl = document.getElementById("catalog-count");
  if (gridWrap) {
    gridWrap.innerHTML = renderCatalogGridMarkup(filtered);
    const resetBtn = document.getElementById("reset-filters-btn");
    if (resetBtn) resetBtn.addEventListener("click", resetFilters);
  }
  if (countEl && !state.loading && !state.error) {
    countEl.textContent = `Знайдено товарів: ${filtered.length}`;
  }
}

function resetFilters() {
  state.filters = {
    category: "all",
    size: "all",
    inStockOnly: false,
    search: "",
    sort: "featured",
  };
  state.visibleCount = PAGE_SIZE;
  renderCatalogPage();
}

function bindCatalogEvents() {
  document.querySelectorAll("[data-scroll-to]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById(btn.dataset.scrollTo);
      if (target) target.scrollIntoView({ behavior: scrollBehavior() });
    });
  });

  document.querySelectorAll("[data-filter-category]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.category = btn.dataset.filterCategory;
      if (!filteredSizes().includes(state.filters.size)) state.filters.size = "all";
      document.querySelectorAll("[data-filter-category]").forEach(tab => {
        tab.classList.toggle("is-active", tab === btn);
        tab.setAttribute("aria-pressed", String(tab === btn));
      });
      document.querySelector(".size-filter-group").innerHTML = renderSizeChips();
      updateCatalogGridOnly();
    });
  });

  document.querySelector(".size-filter-group").addEventListener("click", e => {
    const btn = e.target.closest("[data-filter-size]");
    if (!btn) return;
    state.filters.size = btn.dataset.filterSize;
    document.querySelectorAll("[data-filter-size]").forEach(chip => {
      chip.classList.toggle("is-active", chip === btn);
      chip.setAttribute("aria-pressed", String(chip === btn));
    });
    updateCatalogGridOnly();
  });

  document.getElementById("catalog-grid-wrap").addEventListener("click", e => {
    const more = e.target.closest("[data-more]");
    if (!more) return;
    const products = getFilteredProducts();
    const grid = document.querySelector(".products-grid");
    const start = state.visibleCount;
    state.visibleCount += PAGE_SIZE;
    grid.insertAdjacentHTML("beforeend", products.slice(start, state.visibleCount).map(renderProductCard).join(""));
    more.outerHTML = moreButton(products.length);
    grid.children[start]?.querySelector("a")?.focus({ preventScroll: true });
  });

  const searchInput = document.getElementById("catalog-search");
  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      state.filters.search = e.target.value;
      updateCatalogGridOnly();
    });
  }

  const inStockCheck = document.getElementById("filter-in-stock");
  if (inStockCheck) {
    inStockCheck.addEventListener("change", (e) => {
      state.filters.inStockOnly = e.target.checked;
      updateCatalogGridOnly();
    });
  }

  const sortSelect = document.getElementById("catalog-sort");
  if (sortSelect) {
    sortSelect.addEventListener("change", (e) => {
      state.filters.sort = e.target.value;
      updateCatalogGridOnly();
    });
  }

  const resetBtn = document.getElementById("reset-filters-btn");
  if (resetBtn) {
    resetBtn.addEventListener("click", resetFilters);
  }
}

/* ==========================================================================
   Сторінка 2: Картка товару
   ========================================================================== */
function renderProductPage(slug) {
  if (state.loading || state.error) {
    appEl.innerHTML = catalogStatus();
    return;
  }

  const product = state.products.find((p) => p.slug === slug || p.id === slug);
  if (!product) {
    appEl.innerHTML = `
      <section class="section">
        <div class="container">
          <div class="empty-state">
            <div class="empty-state__icon">👕</div>
            <h1>Товар не знайдено</h1>
            <p>Можливо, позиція вже розпродана або посилання застаріло.</p>
            <a href="#/" data-all-products class="btn btn--primary">Повернутися до каталогу</a>
          </div>
        </div>
      </section>
    `;
    return;
  }

  // Скидаємо стан вибору, якщо відкрили інший товар
  if (productViewState.slug !== product.slug) {
    productViewState.slug = product.slug;
    productViewState.imageIndex = 0;
    productViewState.selectedSize = product.sizes.length === 1 ? product.sizes[0] : "";
    productViewState.color = product.colors.length > 1 ? product.colors[0] : "";
    productViewState.quantity = 1;
    productViewState.activeTab = "delivery";
  }

  const images = product.images.length ? product.images : [];
  const currentImg = images[productViewState.imageIndex] || images[0] || "";
  const similar = getSimilarProducts(product, 4);
  const askManagerUrl = buildManagerAskUrl(product, productViewState.selectedSize, productViewState.color);

  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <nav class="breadcrumbs" aria-label="Навігаційний ланцюжок">
          <a href="#/">Головна</a>
          <span>/</span>
          <a href="#/" data-jump-category="${escapeHtml(product.category)}">${escapeHtml(product.categoryLabel)}</a>
          <span>/</span>
          <span>${escapeHtml(product.name)}</span>
        </nav>

        <div class="product-detail">
          <!-- Галерея фото на чистому білому фоні -->
          <div class="gallery">
            <div class="gallery__stage" id="gallery-stage" title="Натисніть, щоб збільшити фото">
              ${
                currentImg
                  ? `<button type="button" class="gallery__zoom" aria-label="Збільшити фото"><img src="${escapeHtml(currentImg)}" alt="${escapeHtml(product.name)}" class="gallery__main-img" id="gallery-main-img" /></button>`
                  : `<div class="product-card__placeholder">ZARTY SHOP</div>`
              }
              ${
                images.length > 1
                  ? `
                    <button type="button" class="gallery__nav gallery__nav--prev" id="gallery-prev" aria-label="Попереднє фото">‹</button>
                    <button type="button" class="gallery__nav gallery__nav--next" id="gallery-next" aria-label="Наступне фото">›</button>
                  `
                  : ""
              }
            </div>

            ${
              images.length > 1
                ? `
                  <div class="gallery__thumbs" aria-label="Фотографії товару">
                    ${images
                      .map(
                        (img, idx) => `
                      <button
                        type="button"
                        class="gallery__thumb ${idx === productViewState.imageIndex ? "is-active" : ""}"
                        data-thumb-index="${idx}"
                        aria-pressed="${idx === productViewState.imageIndex}" aria-label="Фото ${idx + 1}"
                      >
                        <img src="${escapeHtml(img)}" alt="${escapeHtml(product.name)} мініатюра ${idx + 1}" />
                      </button>
                    `
                      )
                      .join("")}
                  </div>
                `
                : ""
            }
          </div>

          <!-- Інформація та купівля -->
          <div class="product-info">
            <div class="product-info__top">
              <span class="product-info__sku">Артикул: ${escapeHtml(product.sku)}</span>
              <span class="stock-dot ${product.inStock ? "stock-dot--in" : "stock-dot--out"}">
                ${product.inStock ? "В наявності • Готово до відправки" : "Немає в наявності"}
              </span>
            </div>

            <h1 class="product-info__title">${escapeHtml(product.name)}</h1>

            <div class="product-info__price-row">
              <span class="product-info__price">${formatPrice(product.price)}</span>
              ${
                product.oldPrice && product.oldPrice > product.price
                  ? `<span class="product-info__old-price">${formatPrice(product.oldPrice)}</span>`
                  : ""
              }
            </div>

            ${product.colors.length > 1 ? `
              <div class="picker-block">
                <label for="product-color" class="picker-block__head">Колір</label>
                <select class="form-select" id="product-color">
                  ${product.colors.map(c => `<option ${c === productViewState.color ? "selected" : ""}>${escapeHtml(c)}</option>`).join("")}
                </select>
              </div>` : ""}
            <!-- Вибір розміру -->
            <div class="picker-block">
              <div class="picker-block__head">
                <span>Оберіть розмір: <strong id="selected-size-label">${escapeHtml(productViewState.selectedSize || "—")}</strong></span>
                ${!product.sizeNote && product.sizes.every(s => SHOP_CONFIG.allSizes.includes(s)) && !["accessories", "bags"].includes(product.category)
                  ? '<button type="button" class="link-btn" id="open-size-chart-btn">Таблиця розмірів</button>' : ""}
              </div>
              ${product.sizeNote ? `<p class="variant-note">${escapeHtml(product.sizeNote)}</p>` : ""}
              <div class="size-selector" role="group" aria-label="Вибір розміру">
                ${product.sizes
                  .map((sz) => {
                    const selected = productViewState.selectedSize === sz;
                    return `
                      <button
                        type="button"
                        class="size-btn ${selected ? "is-selected" : ""}"
                        data-select-size="${escapeHtml(sz)}"
                        aria-pressed="${selected}"
                      >${escapeHtml(sz)}</button>
                    `;
                  })
                  .join("")}
              </div>
            </div>

            <!-- Вибір кількості -->
            <div class="picker-block">
              <div class="picker-block__head">
                <span>Кількість</span>
              </div>
              <div class="qty-control">
                <button type="button" class="qty-control__btn" id="qty-minus" aria-label="Зменшити кількість">−</button>
                <span class="qty-control__val" id="qty-value">${productViewState.quantity}</span>
                <button type="button" class="qty-control__btn" id="qty-plus" aria-label="Збільшити кількість">+</button>
              </div>
            </div>

            <!-- Кнопки дій -->
            <div class="product-actions">
              <button
                type="button"
                class="btn btn--primary btn--lg"
                id="add-to-cart-btn"
                ${product.inStock ? "" : "disabled"}
              >
                Додати в кошик
              </button>
              <button
                type="button"
                class="btn btn--dark btn--lg"
                id="buy-now-btn"
                ${product.inStock ? "" : "disabled"}
              >
                Купити зараз
              </button>
            </div>

            <a
              href="${askManagerUrl}"
              target="_blank"
              rel="noopener noreferrer"
              class="btn btn--tg btn--lg btn--full"
              id="ask-manager-link"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69.01-.03.01-.14-.07-.2-.08-.06-.19-.04-.27-.02-.12.02-1.96 1.25-5.54 3.67-.52.36-1 .53-1.42.52-.47-.01-1.37-.26-2.03-.48-.82-.27-1.47-.42-1.42-.88.03-.24.37-.48 1.02-.74 4-1.74 6.68-2.89 8.03-3.45 3.82-1.59 4.62-1.87 5.14-1.88.11 0 .37.03.54.17.14.12.18.28.2.45-.01.07.01.24 0 .33z"/>
              </svg>
              Запитати менеджера (@${SHOP_CONFIG.managerUsername})
            </a>

            <!-- Опис і характеристики -->
            <div class="product-description">
              <h2>Опис товару</h2>
              <p>${escapeHtml(product.description || "Якісний сучасний одяг від ZARTY SHOP.")}</p>
              ${
                product.material || product.fit || product.color || product.season
                  ? `
                    <div class="specs-list">
                      ${product.material ? `<div class="spec-item"><span>Матеріал</span><strong>${escapeHtml(product.material)}</strong></div>` : ""}
                      ${product.season ? `<div class="spec-item"><span>Сезон</span><strong>${escapeHtml(product.season)}</strong></div>` : ""}
                      ${product.fit ? `<div class="spec-item"><span>Крій / посадка</span><strong>${escapeHtml(product.fit)}</strong></div>` : ""}
                      ${product.color ? `<div class="spec-item"><span>Колір</span><strong>${escapeHtml(product.color)}</strong></div>` : ""}
                      <div class="spec-item"><span>Категорія</span><strong>${escapeHtml(product.categoryLabel)}</strong></div>
                    </div>
                  `
                  : ""
              }
            </div>
          </div>
        </div>

        <!-- Блоки: Доставка та оплата / Обмін і повернення -->
        <div class="product-tabs">
          <div class="tabs-nav" role="group" aria-label="Інформація для покупця">
            <button
              type="button"
              class="tabs-nav__btn ${productViewState.activeTab === "delivery" ? "is-active" : ""}"
              aria-pressed="${productViewState.activeTab === "delivery"}" data-product-tab="delivery"
            >
              Доставка та оплата
            </button>
            <button
              type="button"
              class="tabs-nav__btn ${productViewState.activeTab === "returns" ? "is-active" : ""}"
              aria-pressed="${productViewState.activeTab === "returns"}" data-product-tab="returns"
            >
              Обмін і повернення
            </button>
          </div>

          <div id="product-tab-panel">
            ${
              productViewState.activeTab === "delivery"
                ? renderDeliveryInfoBlock({ includeRequisites: true })
                : renderReturnsInfoBlock()
            }
          </div>
        </div>

        <!-- Схожі товари -->
        ${
          similar.length
            ? `
              <div class="mt-32" style="padding-top:24px;">
                <div class="section__head">
                  <h2 class="section__title">Схожі товари</h2>
                  <a href="#/" data-all-products class="btn btn--outline btn--sm">Увесь каталог →</a>
                </div>
                <div class="products-grid">
                  ${similar.map(renderProductCard).join("")}
                </div>
              </div>
            `
            : ""
        }
      </div>
    </section>
  `;

  bindProductPageEvents(product, images);
}

function bindProductPageEvents(product, images) {
  const jumpCat = document.querySelector("[data-jump-category]");
  if (jumpCat) {
    jumpCat.addEventListener("click", (e) => {
      e.preventDefault();
      resetSelection(jumpCat.dataset.jumpCategory);
    });
  }

  // Галерея
  const setImage = (idx) => {
    if (!images.length) return;
    productViewState.imageIndex = (idx + images.length) % images.length;
    const mainImg = document.getElementById("gallery-main-img");
    if (mainImg) mainImg.src = images[productViewState.imageIndex];
    document.querySelectorAll("[data-thumb-index]").forEach((el) => {
      const active = Number(el.dataset.thumbIndex) === productViewState.imageIndex;
      el.classList.toggle("is-active", active);
      el.setAttribute("aria-pressed", String(active));
      if (active) el.parentElement.scrollLeft = el.offsetLeft - el.parentElement.offsetLeft;
    });
  };

  document.getElementById("gallery-prev")?.addEventListener("click", (e) => {
    e.stopPropagation();
    setImage(productViewState.imageIndex - 1);
  });
  document.getElementById("gallery-next")?.addEventListener("click", (e) => {
    e.stopPropagation();
    setImage(productViewState.imageIndex + 1);
  });
  document.querySelectorAll("[data-thumb-index]").forEach((btn) => {
    btn.addEventListener("click", () => setImage(Number(btn.dataset.thumbIndex)));
  });

  // Лайтбокс по кліку на фото
  document.getElementById("gallery-stage")?.addEventListener("click", () => {
    const src = images[productViewState.imageIndex];
    if (!src) return;
    openModal(`
      <div class="modal__header">
        <h3 id="modal-title" class="modal__title">${escapeHtml(product.name)}</h3>
        <button type="button" class="icon-btn" data-close-modal aria-label="Закрити">✕</button>
      </div>
      <div class="modal__body" style="background:#fff;text-align:center;">
        <img src="${escapeHtml(src)}" alt="${escapeHtml(product.name)}" class="lightbox-img" />
      </div>
    `);
  });

  document.getElementById("product-color")?.addEventListener("change", e => {
    productViewState.color = e.target.value;
    document.getElementById("ask-manager-link").href = buildManagerAskUrl(product, productViewState.selectedSize, productViewState.color);
  });

  // Вибір розміру
  document.querySelectorAll("[data-select-size]").forEach((btn) => {
    btn.addEventListener("click", () => {
      productViewState.selectedSize = btn.dataset.selectSize;
      document.querySelectorAll("[data-select-size]").forEach((b) => {
        const active = b.dataset.selectSize === productViewState.selectedSize;
        b.classList.toggle("is-selected", active);
        b.setAttribute("aria-pressed", String(active));
      });
      const label = document.getElementById("selected-size-label");
      if (label) label.textContent = productViewState.selectedSize;
      const askLink = document.getElementById("ask-manager-link");
      if (askLink) askLink.href = buildManagerAskUrl(product, productViewState.selectedSize, productViewState.color);
    });
  });

  // Таблиця розмірів
  document.getElementById("open-size-chart-btn")?.addEventListener("click", () => {
    openModal(renderSizeChartModal());
  });

  // Кількість
  const qtyEl = document.getElementById("qty-value");
  const updateQty = () => {
    qtyEl.textContent = String(productViewState.quantity);
    document.getElementById("qty-minus").disabled = productViewState.quantity <= 1;
    document.getElementById("qty-plus").disabled = productViewState.quantity >= 20;
  };
  updateQty();
  document.getElementById("qty-minus")?.addEventListener("click", () => {
    productViewState.quantity = Math.max(1, productViewState.quantity - 1);
    updateQty();
  });
  document.getElementById("qty-plus")?.addEventListener("click", () => {
    productViewState.quantity = Math.min(20, productViewState.quantity + 1);
    updateQty();
  });

  function buy(now) {
    if (submitting) return;
    const { selectedSize, quantity, color } = productViewState;
    if (!selectedSize) {
      showToast("Спочатку виберіть розмір.");
      document.querySelector("[data-select-size]")?.focus();
      return;
    }
    // Для «Купити зараз» використовуємо точну кількість обраного варіанта.
    if (!addToCart(product, selectedSize, quantity, color, now)) {
      showToast("У кошику може бути до 20 одиниць одного варіанта.");
      openCartDrawer();
      return;
    }
    updateCartUI();
    if (now) navigate("#/checkout");
    else {
      showToast(`Додано до кошика: ${product.name} (${[selectedSize, color].filter(Boolean).join(", ")})`);
      openCartDrawer();
    }
  }
  document.getElementById("add-to-cart-btn")?.addEventListener("click", () => buy(false));
  document.getElementById("buy-now-btn")?.addEventListener("click", () => buy(true));

  // Вкладки Доставка та оплата / Обмін і повернення
  document.querySelectorAll("[data-product-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      productViewState.activeTab = btn.dataset.productTab;
      document.querySelectorAll("[data-product-tab]").forEach(b => {
        b.classList.toggle("is-active", b === btn);
        b.setAttribute("aria-pressed", String(b === btn));
      });
      const panel = document.getElementById("product-tab-panel");
      if (panel) {
        panel.innerHTML =
          productViewState.activeTab === "delivery"
            ? renderDeliveryInfoBlock({ includeRequisites: true })
            : renderReturnsInfoBlock();
      }
    });
  });
}

/* ==========================================================================
   Сторінка 3: Оформлення замовлення (Checkout)
   ========================================================================== */
function renderCheckoutPage() {
  if (state.loading || state.error) {
    appEl.innerHTML = catalogStatus();
    return;
  }
  if (!state.products.length || !state.cart.length) {
    appEl.innerHTML = `
      <section class="section">
        <div class="container">
          <div class="empty-state">
            <div class="empty-state__icon">🛍️</div>
            <h1>${state.cart.length ? "Каталог поки недоступний" : "Ваш кошик порожній"}</h1>
            <p>${cartWarning || (state.cart.length ? "Ваш кошик збережено. Спробуйте пізніше." : "Додайте товари з каталогу, щоб оформити замовлення.")}</p>
            <a href="#/" data-all-products class="btn btn--primary">Перейти до каталогу</a>
          </div>
        </div>
      </section>
    `;
    return;
  }

  const total = getCartTotal();

  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <nav class="breadcrumbs">
          <a href="#/">Головна</a>
          <span>/</span>
          <span>Оформлення замовлення</span>
        </nav>

        <div class="section__head">
          <h1 class="section__title">Оформлення замовлення</h1>
        </div>

        ${cartWarning ? `<p role="status">${escapeHtml(cartWarning)}</p>` : ""}
        <div class="checkout-grid">
          <form class="checkout-box" id="checkout-form" novalidate>
            <h2 class="checkout-box__title">1. Контактні дані отримувача</h2>

            <div class="form-grid">
              <div class="form-field form-field--full">
                <label class="form-label" for="customer_name">Ім'я та прізвище *</label>
                <input
                  type="text"
                  id="customer_name" autocomplete="name"
                  name="customer_name"
                  class="form-input"
                  placeholder="Наприклад: Олександр Коваленко"
                  required
                />
              </div>

              <div class="form-field">
                <label class="form-label" for="phone">Номер телефону *</label>
                <input
                  type="tel"
                  id="phone" autocomplete="tel"
                  name="phone"
                  class="form-input"
                  placeholder="+380 99 123 45 67"
                  required
                />
              </div>

              <div class="form-field">
                <label class="form-label" for="telegram_username">Telegram @username</label>
                <input
                  type="text"
                  id="telegram_username"
                  name="telegram_username"
                  class="form-input"
                  placeholder="@username або t.me/username"
                />
                <span class="form-hint">Для швидкого зв'язку менеджера та відправки ТТН</span>
              </div>
            </div>

            <hr class="divider" />
            <h2 class="checkout-box__title">2. Доставка Новою Поштою</h2>

            <div class="form-grid">
              <div class="form-field">
                <label class="form-label" for="city">Місто / населений пункт *</label>
                <input
                  type="text"
                  id="city" autocomplete="address-level2"
                  name="city"
                  class="form-input"
                  placeholder="Наприклад: Київ"
                  required
                />
              </div>

              <div class="form-field">
                <label class="form-label" for="delivery_type">Тип доставки *</label>
                <select id="delivery_type" name="delivery_type" class="form-select">
                  <option value="Відділення Нової Пошти">Відділення Нової Пошти</option>
                  <option value="Поштомат Нової Пошти">Поштомат Нової Пошти</option>
                  <option value="Кур'єр Нової Пошти">Кур'єр Нової Пошти</option>
                </select>
              </div>

              <div class="form-field form-field--full">
                <label class="form-label" for="delivery_branch">Номер відділення / поштомату або адреса *</label>
                <input
                  type="text"
                  id="delivery_branch"
                  name="delivery_branch"
                  class="form-input"
                  placeholder="Наприклад: Відділення №14 або Поштомат №2045"
                  required
                />
              </div>
            </div>

            <hr class="divider" />
            <h2 class="checkout-box__title">3. Спосіб оплати</h2>

            <div class="radio-cards">
              <label class="radio-card">
                <input type="radio" name="payment_method" value="Повна оплата за реквізитами ФОП (IBAN)" checked />
                <div>
                  <strong>Повна оплата за реквізитами ФОП (IBAN)</strong>
                  <span>Без переплат та комісій за накладений платіж Нової Пошти.</span>
                </div>
              </label>

              <label class="radio-card">
                <input type="radio" name="payment_method" value="Передплата ${SHOP_CONFIG.prepaymentAmount} грн на ФОП + накладений платіж" />
                <div>
                  <strong>Накладений платіж (передплата ${SHOP_CONFIG.prepaymentAmount} грн на ФОП)</strong>
                  <span>Мінімальна передплата ${SHOP_CONFIG.prepaymentAmount} грн за реквізитами ФОП, решта — при отриманні на Новій Пошті.</span>
                </div>
              </label>
            </div>

            <div class="form-field form-field--full mt-16">
              <label class="form-label" for="comment">Коментар до замовлення (необов'язково)</label>
              <textarea
                id="comment"
                name="comment"
                rows="3"
                class="form-textarea"
                placeholder="Наприклад: зріст/вага для перевірки розміру або побажання щодо відправки"
              ></textarea>
            </div>

            <p id="checkout-due" class="variant-note" role="status"></p>
            <div id="checkout-error" role="alert" tabindex="-1" class="mt-16" style="color:var(--danger);font-weight:600;font-size:14px;"></div>

            <button type="submit" class="btn btn--primary btn--lg btn--full mt-20" id="submit-order-btn">
              Підтвердити замовлення
            </button>
          </form>

          <div class="checkout-summary">
            <div class="checkout-box">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
                <h2 class="checkout-box__title" style="margin:0;">Ваше замовлення</h2>
                <button type="button" class="link-btn" id="checkout-edit-cart">Змінити</button>
              </div>

              <div class="order-summary-list">
                ${state.cart
                  .map(
                    (item) => `
                  <div class="order-summary-item">
                    ${
                      item.image
                        ? `<img src="${escapeHtml(item.image)}" alt="${escapeHtml(item.name)}" class="order-summary-item__img" />`
                        : ""
                    }
                    <div class="order-summary-item__info">
                      <div class="order-summary-item__name">${escapeHtml(item.name)}</div>
                      <div class="order-summary-item__meta">Розмір: ${escapeHtml(item.size)}${item.color ? " · " + escapeHtml(item.color) : ""} • ${item.quantity} шт.</div>
                    </div>
                    <div class="order-summary-item__price">${formatPrice(item.price * item.quantity)}</div>
                  </div>
                `
                  )
                  .join("")}
              </div>

              <div class="order-total-row">
                <span>Вартість товарів:</span>
                <span>${formatPrice(total)}</span>
              </div>
            </div>

            <div class="checkout-box" aria-live="polite" id="payment-split"></div>
          </div>
        </div>
      </div>
    </section>
  `;

  document.getElementById("checkout-edit-cart")?.addEventListener("click", openCartDrawer);

  const form = document.getElementById("checkout-form");
  for (const [name, value] of Object.entries(checkoutDraft)) {
    const field = form.elements.namedItem(name);
    if (field) field.value = value;
  }
  function updateDetails() {
    checkoutDraft = Object.fromEntries(new FormData(form));
    const { delivery_type, payment_method } = checkoutDraft;
    const courier = delivery_type.startsWith("Кур");
    form.elements.delivery_branch.placeholder = courier ? "Вулиця, будинок, квартира" : "Номер або адреса відділення / поштомату";
    document.querySelector('label[for="delivery_branch"]').textContent = courier ? "Адреса доставки *" : "Відділення / поштомат *";
    const now = payment_method.startsWith("Передплата") ? Math.min(total, SHOP_CONFIG.prepaymentAmount) : total;
    document.getElementById("checkout-due").textContent = now < total
      ? `Зараз — ${formatPrice(now)}. При отриманні за товар — ${formatPrice(total - now)}.`
      : `Повна оплата після підтвердження — ${formatPrice(total)}.`;
    document.getElementById("payment-split").innerHTML = paymentSummary(total, now) +
      '<p class="variant-note">Реквізити з’являться після підтвердження замовлення. Доставка й комісія за післяплату — за тарифами Нової Пошти.</p>';
    document.getElementById("submit-order-btn").textContent = submitting ?
      "Надсилаємо замовлення…" : `Підтвердити замовлення · ${formatPrice(total)}`;
  }
  updateDetails();
  form.addEventListener("input", e => {
    checkoutDraft = Object.fromEntries(new FormData(form));
    if (e.target.hasAttribute("aria-invalid")) clearCheckoutError(form);
  });
  form.addEventListener("change", e => {
    if (["payment_method", "delivery_type"].includes(e.target.name)) updateDetails();
  });
  form.addEventListener("submit", handleCheckoutSubmit);
}

function clearCheckoutError(form) {
  form.querySelectorAll('[aria-describedby="checkout-error"]').forEach(field => {
    field.removeAttribute("aria-invalid");
    field.removeAttribute("aria-describedby");
  });
  document.getElementById("checkout-error").textContent = "";
}

function paymentSummary(total, now) {
  return `<div class="order-total-row"><span>До сплати зараз</span><strong>${formatPrice(now)}</strong></div>
    ${now < total ? `<div class="order-balance">Залишок за товар при отриманні — ${formatPrice(total - now)}</div>` : ""}`;
}

async function handleCheckoutSubmit(e) {
  e.preventDefault();
  if (submitting || state.loading || state.error || !state.cart.length) return;
  const form = e.currentTarget;
  const errEl = document.getElementById("checkout-error");
  const submitBtn = document.getElementById("submit-order-btn");
  clearCheckoutError(form);

  const fd = new FormData(form);
  const customer_name = String(fd.get("customer_name") || "").trim().replace(/\s+[-–—]\s+/g, " ");
  const phone = String(fd.get("phone") || "").trim();
  const handle = String(fd.get("telegram_username") || "").trim();
  const link = handle.match(/^(?:https?:\/\/)?t\.me\/([a-z0-9_]+)\/?$/i);
  const telegram_username = link ? link[1] : handle.replace(/^@/, "");
  const city = String(fd.get("city") || "").trim();
  const delivery_type = String(fd.get("delivery_type") || "Відділення Нової Пошти").trim();
  const delivery_branch = String(fd.get("delivery_branch") || "").trim();
  const payment_method = String(fd.get("payment_method") || "Повна оплата за реквізитами ФОП (IBAN)").trim();
  const comment = String(fd.get("comment") || "").trim();

  function invalid(name, message) {
    const input = form.elements[name];
    errEl.textContent = message;
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", "checkout-error");
    input.focus();
  }
  if (customer_name.split(/\s+/).length < 2 || customer_name.split(/\s+/).some(t => !/\p{L}/u.test(t))) {
    return invalid("customer_name", "Вкажіть ім’я та прізвище отримувача.");
  }
  if (!/^(?:\+?38)?0(?!0{9}$)[0-9]{9}$/.test(phone.replace(/[\s().–—\-]/g, ""))) {
    return invalid("phone", "Вкажіть телефон у форматі +380 XX XXX XX XX або 0XX XXX XX XX.");
  }
  if (handle && !/^(?!.*__)[a-z][a-z0-9_]{3,30}[a-z0-9]$/i.test(telegram_username)) {
    return invalid("telegram_username", "Перевірте ім’я користувача Telegram.");
  }
  if (!/\p{L}/u.test(city)) return invalid("city", "Вкажіть населений пункт.");
  if (delivery_type.startsWith("Кур") && !/\p{L}/u.test(delivery_branch)) {
    return invalid("delivery_branch", "Вкажіть повну адресу доставки кур’єром.");
  }
  if (!delivery_branch) return invalid("delivery_branch", "Вкажіть номер або адресу відділення чи поштомату.");

  const total_amount = getCartTotal();
  const payload = {
    customer_name,
    phone,
    telegram_username,
    city,
    delivery_type,
    delivery_branch,
    payment_method,
    comment,
    total_amount,
    items: state.cart.map((item) => ({
      product_id: item.productId,
      sku: item.sku,
      name: item.name,
      size: item.size,
      color: item.color || "",
      quantity: item.quantity,
      price: item.price,
    })),
  };

  submitting = true;
  for (const input of form.elements) input.disabled = true;
  submitBtn.textContent = "Надсилаємо замовлення…";
  document.getElementById("checkout-edit-cart").disabled = true;
  try {
    const result = await submitOrder(payload);
    const expected = payment_method.startsWith("Передплата") ? Math.min(total_amount, SHOP_CONFIG.prepaymentAmount) : total_amount;
    if (result.due != null && result.due !== expected) {
      throw new Error("Сума змінилася. Уточніть статус у менеджера перед оплатою.");
    }
    saveLastOrder({ ...result, due: expected });
    checkoutDraft = {};
    cartWarning = "";
    clearCart();
    updateCartUI();
    submitting = false;
    navigate("#/order-success");
  } catch (err) {
    errEl.textContent = err.message || "Помилка оформлення. Спробуйте ще раз.";
    errEl.focus();
    for (const input of form.elements) input.disabled = false;
    submitBtn.textContent = `Підтвердити замовлення · ${formatPrice(total_amount)}`;
    document.getElementById("checkout-edit-cart").disabled = false;
  } finally {
    submitting = false;
  }
}

/* ==========================================================================
   Сторінка 4: Успішне оформлення замовлення + Реквізити + Перехід у бот
   ========================================================================== */
function renderOrderSuccessPage() {
  const order = state.lastOrder;
  if (!order || order.expires < Date.now()) {
    history.replaceState(null, "", "/");
    renderRoute();
    return;
  }

  const botUrl = order.botOrderUrl;

  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <div class="success-panel">
          <div class="success-panel__badge${order.managerNotified ? "" : " is-pending"}">
            ${order.managerNotified ? "✅" : "⏳"} Замовлення ${escapeHtml(order.orderCode)}
            ${order.managerNotified ? "оформлено" : "очікує підтвердження"}
          </div>
          <h1 class="success-panel__title">Дякуємо за замовлення у ZARTY SHOP!</h1>
          <p class="text-muted">
            ${
              order.managerNotified
                ? "Замовлення передано менеджеру. Після оплати надішліть підтвердження в бот або менеджеру."
                : "Замовлення збережено, але сповіщення менеджера не підтверджено. Повідомте менеджеру номер замовлення й дочекайтеся підтвердження перед оплатою."
            }
          </p>

          <div class="mt-24">
            ${order.managerNotified ? `
              <p>Вартість товарів — ${formatPrice(order.total)}. ${order.due < order.total ? `Залишок при отриманні — ${formatPrice(order.total - order.due)}.` : ""}</p>
              ${renderRequisitesCard({ orderCode: order.orderCode, amount: order.due })}` : ""}
          </div>

          <div class="success-panel__actions">
            ${
              botUrl && order.managerNotified
                ? `
                  <a href="${escapeHtml(botUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn--primary btn--lg">
                    Підтвердити оплату в Telegram
                  </a>
                `
                : ""
            }
            <a href="${SHOP_CONFIG.managerUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--tg btn--lg">
              Зв'язатися з менеджером
            </a>
            <a href="${SHOP_CONFIG.telegramChannelUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--lg">
              Перейти в канал
            </a>
            <a href="#/" data-all-products class="btn btn--outline btn--lg">Повернутися в каталог</a>
          </div>
        </div>
      </div>
    </section>
  `;
}

/* ==========================================================================
   Сторінка 5: Реквізити для оплати
   ========================================================================== */
function renderPaymentPage() {
  appEl.innerHTML = `
    <section class="section">
      <div class="container" style="max-width:860px;">
        <nav class="breadcrumbs">
          <a href="#/">Головна</a>
          <span>/</span>
          <span>Оплата та реквізити ФОП</span>
        </nav>

        <h1 class="section__title mb-16">Оплата за реквізитами ФОП</h1>
        <p class="text-muted mb-16">
          У ZARTY SHOP оплата здійснюється на офіційний розрахунковий рахунок ФОП (IBAN).
          Натисніть кнопку <strong>«Копіювати»</strong> біля потрібного поля — дані миттєво скопіюються в буфер обміну.
        </p>

        ${renderRequisitesCard()}

        <div class="info-grid mt-24">
          <div class="info-card">
            <h2 class="info-card__title">Оплата через Monobank / Приват24</h2>
            <ol class="info-list">
              <li>Скопіюйте <strong>IBAN</strong> вище та вставте у розділі «Переказ за реквізитами / IBAN».</li>
              <li>Перевірте отримувача: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.recipient)}</strong>.</li>
              <li>Перевірте ЄДРПОУ: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.edrpou)}</strong>.</li>
              <li>У полі «Призначення платежу» обов'язково вкажіть: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.purpose)}</strong>.</li>
            </ol>
          </div>

          <div class="info-card">
            <h2 class="info-card__title">Після оплати</h2>
            <p class="text-muted" style="font-size:14px;margin-top:0;">
              Натисніть кнопку <strong>«Оплатив ✅»</strong> у нашому Telegram-боті <strong>${SHOP_CONFIG.botDisplayName}</strong> або надішліть скріншот квитанції менеджеру.
            </p>
            <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:14px;">
              <a href="${SHOP_CONFIG.managerUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--primary btn--sm">
                Написати менеджеру @${SHOP_CONFIG.managerUsername}
              </a>
              <a href="${SHOP_CONFIG.telegramChannelUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">
                Telegram-канал
              </a>
            </div>
          </div>
        </div>
      </div>
    </section>
  `;
}

/* ==========================================================================
   Сторінка 6: Доставка та оплата
   ========================================================================== */
function renderDeliveryPage() {
  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <nav class="breadcrumbs">
          <a href="#/">Головна</a>
          <span>/</span>
          <span>Доставка та оплата</span>
        </nav>
        <h1 class="section__title mb-16">Доставка та оплата</h1>
        <p class="text-muted mb-16">
          Ми швидко пакуємо та відправляємо кожне замовлення Новою Поштою по всій Україні.
        </p>
        ${renderDeliveryInfoBlock({ includeRequisites: true })}
      </div>
    </section>
  `;
}

/* ==========================================================================
   Сторінка 7: Обмін і повернення
   ========================================================================== */
function renderReturnsPage() {
  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <nav class="breadcrumbs">
          <a href="#/">Головна</a>
          <span>/</span>
          <span>Обмін і повернення</span>
        </nav>
        <h1 class="section__title mb-16">Обмін і повернення</h1>
        <p class="text-muted mb-16">
          Ми дбаємо про комфорт кожного клієнта ZARTY SHOP і завжди йдемо назустріч при підборі або обміні розміру.
        </p>
        ${renderReturnsInfoBlock()}
        <div class="mt-24">
          <a href="${SHOP_CONFIG.managerUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--primary">
            Звернутися до менеджера @${SHOP_CONFIG.managerUsername}
          </a>
        </div>
      </div>
    </section>
  `;
}

/* ==========================================================================
   Кошик (Drawer)
   ========================================================================== */
function updateCartUI() {
  const count = getCartCount();
  const total = getCartTotal();

  document.getElementById("open-cart-btn").setAttribute("aria-label", `Відкрити кошик, товарів: ${count}`);
  if (cartBadgeEl) cartBadgeEl.textContent = String(count);
  if (cartDrawerCountEl) cartDrawerCountEl.textContent = count ? `(${count})` : "";

  if (!cartDrawerBodyEl || !cartDrawerFooterEl) return;

  if (!state.cart.length) {
    cartDrawerBodyEl.innerHTML = `
      <div class="empty-state" style="padding:36px 16px;">
        <div class="empty-state__icon">🛍️</div>
        <h3>Кошик порожній</h3>
        <p>Оберіть речі з каталогу, щоб оформити замовлення.</p>
      </div>
    `;
    cartDrawerFooterEl.innerHTML = `
      <button type="button" class="btn btn--primary btn--full" id="cart-continue-btn">
        Перейти до каталогу
      </button>
    `;
    document.getElementById("cart-continue-btn")?.addEventListener("click", () => {
      closeCartDrawer();
      resetSelection();
    });
    return;
  }

  cartDrawerBodyEl.innerHTML = state.cart
    .map(
      (item) => `
      <div class="cart-item">
        ${
          item.image
            ? `<img src="${escapeHtml(item.image)}" alt="${escapeHtml(item.name)}" class="cart-item__img" />`
            : ""
        }
        <div class="cart-item__content">
          <a href="/product/${encodeURIComponent(item.slug)}" class="cart-item__title" data-close-cart>
            ${escapeHtml(item.name)}
          </a>
          <div class="cart-item__meta">Розмір: <strong>${escapeHtml(item.size)}</strong>${item.color ? " · " + escapeHtml(item.color) : ""} • ${formatPrice(item.price)}</div>
          <div class="cart-item__controls">
            <div class="qty-mini">
              <button type="button" data-cart-dec="${escapeHtml(item.key)}" aria-label="Менше">−</button>
              <span>${item.quantity}</span>
              <button type="button" data-cart-inc="${escapeHtml(item.key)}" ${item.quantity >= 20 ? "disabled" : ""} aria-label="Більше">+</button>
            </div>
            <strong style="color:var(--blue-deep);">${formatPrice(item.price * item.quantity)}</strong>
            <button type="button" class="remove-btn" data-cart-remove="${escapeHtml(item.key)}">Видалити</button>
          </div>
        </div>
      </div>
    `
    )
    .join("");

  cartDrawerFooterEl.innerHTML = `
    <div class="order-total-row" style="padding-top:0;margin-bottom:14px;">
      <span>Разом:</span>
      <span>${formatPrice(total)}</span>
    </div>
    <button type="button" class="btn btn--primary btn--lg btn--full" id="cart-go-checkout">
      Оформити замовлення
    </button>
  `;

  function refreshCart(control, value) {
    updateCartUI();
    if (getRoute().name === "checkout") renderCheckoutPage();
    const next = [...cartDrawerBodyEl.querySelectorAll(`[data-cart-${control}]`)]
      .find(node => node.getAttribute(`data-cart-${control}`) === value && !node.disabled);
    (next || document.getElementById("close-cart-btn")).focus({preventScroll:true});
    if (getRoute().name === "checkout") previouslyFocused = document.getElementById("checkout-edit-cart") || document.getElementById("open-cart-btn");
  }

  cartDrawerBodyEl.querySelectorAll("[data-cart-dec]").forEach((btn) =>
    btn.addEventListener("click", () => {
      updateCartQuantity(btn.dataset.cartDec, -1);
      refreshCart("dec", btn.dataset.cartDec);
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-cart-inc]").forEach((btn) =>
    btn.addEventListener("click", () => {
      updateCartQuantity(btn.dataset.cartInc, 1);
      refreshCart("inc", btn.dataset.cartInc);
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-cart-remove]").forEach((btn) =>
    btn.addEventListener("click", () => {
      removeFromCart(btn.dataset.cartRemove);
      refreshCart("remove", btn.dataset.cartRemove);
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-close-cart]").forEach((el) =>
    el.addEventListener("click", closeCartDrawer)
  );
  document.getElementById("cart-go-checkout")?.addEventListener("click", () => {
    closeCartDrawer();
    if (getRoute().name !== "checkout") navigate("#/checkout");
  });
}

let previouslyFocused;
function enterOverlay(panel) {
  previouslyFocused = document.activeElement;
  for (const el of document.querySelectorAll("body > header, body > .top-bar, main, footer")) el.inert = true;
  document.body.style.overflow = "hidden";
  panel.querySelector("button")?.focus({ preventScroll: true });
}
function leaveOverlay() {
  for (const el of document.querySelectorAll("body > header, body > .top-bar, main, footer")) el.inert = false;
  document.body.style.overflow = "";
  previouslyFocused?.focus({ preventScroll: true });
  previouslyFocused = null;
}

function openCartDrawer() {
  if (submitting) return;
  state.cartOpen = true;
  cartBackdropEl.hidden = false;
  cartDrawerEl.hidden = false;
  enterOverlay(cartDrawerEl);
}

function closeCartDrawer() {
  state.cartOpen = false;
  cartBackdropEl.hidden = true;
  cartDrawerEl.hidden = true;
  leaveOverlay();
}

function openMobileMenu() {
  if (submitting) return;
  state.mobileMenuOpen = true;
  mobileMenuBackdropEl.hidden = false;
  mobileMenuDrawerEl.hidden = false;
  enterOverlay(mobileMenuDrawerEl);
}

function closeMobileMenu() {
  state.mobileMenuOpen = false;
  mobileMenuBackdropEl.hidden = true;
  mobileMenuDrawerEl.hidden = true;
  leaveOverlay();
}

/* ==========================================================================
   Модальні вікна, буфер обміну, тости
   ========================================================================== */
function openModal(html) {
  modalContentEl.innerHTML = html;
  modalBackdropEl.hidden = false;
  enterOverlay(modalBackdropEl);
  modalContentEl.querySelectorAll("[data-close-modal]").forEach((btn) =>
    btn.addEventListener("click", closeModal)
  );
}

function closeModal() {
  modalBackdropEl.hidden = true;
  modalContentEl.innerHTML = "";
  leaveOverlay();
}

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  const copied = document.execCommand("copy");
  ta.remove();
  if (!copied) throw new Error("Копіювання недоступне");
}

let toastTimer;
function showToast(message) {
  clearTimeout(toastTimer);
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  const close = document.createElement("button");
  close.type = "button";
  close.setAttribute("aria-label", "Закрити сповіщення");
  close.textContent = "×";
  close.addEventListener("click", () => el.remove());
  el.append(close);
  toastContainerEl.replaceChildren(el);
  toastTimer = setTimeout(() => el.remove(), 3000);
}

function bindGlobalEvents() {
  history.scrollRestoration = "manual";
  // Зберігаємо старі посилання з #/product/ і відкриваємо нові без перезавантаження.
  const routeChanged = () => {
    if (submitting) {
      history.replaceState(null, "", "/#/checkout");
      return;
    }
    restoreCatalog = getRoute().name === "catalog" && !!history.state?.returnToCatalog;
    if (restoreCatalog) {
      catalogScroll = history.state.catalogScroll;
      state.visibleCount = history.state.visibleCount || PAGE_SIZE;
    }
    renderRoute();
  };
  window.addEventListener("popstate", routeChanged);
  document.addEventListener("click", e => {
    const link = e.target.closest("a");
    if (e.target.closest("[data-retry]")) loadCatalog();
    if (!link || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || link.target === "_blank") return;
    if (submitting) { e.preventDefault(); return; }
    if (link.hasAttribute("data-all-products")) {
      e.preventDefault();
      resetSelection();
    } else if (link.origin === location.origin && link.getAttribute("href").startsWith("/product/")) {
      e.preventDefault();
      if (getRoute().name === "catalog") {
        history.replaceState({ returnToCatalog: true, catalogScroll: window.scrollY, visibleCount: state.visibleCount }, "");
      }
      history.pushState(null, "", link.pathname);
      renderRoute();
      appEl.focus({ preventScroll: true });
    }
  });
  document.addEventListener("error", e => {
    const img = e.target;
    if (!(img instanceof HTMLImageElement)) return;
    if (img.dataset.original && img.src !== img.dataset.original) {
      img.src = img.dataset.original;
      delete img.dataset.original;
    } else if (img.matches(".brand__avatar, .hero__avatar")) {
      img.hidden = true;
      const fallback = img.parentElement.querySelector(".brand__avatar-fallback");
      if (fallback) fallback.style.display = "flex";
    }
  }, true);
  // Друге фото потрібне тільки для картки під курсором.
  appEl.addEventListener("pointerover", e => {
    if (e.pointerType === "touch") return;
    const img = e.target.closest(".product-card")?.querySelector("img[data-src]");
    if (img) {
      img.addEventListener("load", () => img.classList.add("is-loaded"), { once: true });
      img.addEventListener("error", () => img.remove(), { once: true });
      img.src = img.dataset.src;
      delete img.dataset.src;
    }
  });
  document.addEventListener("keydown", e => {
    if (e.key !== "Tab") return;
    const panel = state.cartOpen ? cartDrawerEl : state.mobileMenuOpen ? mobileMenuDrawerEl :
      !modalBackdropEl.hidden ? modalContentEl : null;
    if (!panel) return;
    const controls = [...panel.querySelectorAll("a[href], button:enabled")];
    const first = controls[0], last = controls[controls.length - 1];
    if (!panel.contains(document.activeElement) || (!e.shiftKey && document.activeElement === last) ||
        (e.shiftKey && document.activeElement === first)) {
      e.preventDefault();
      (e.shiftKey ? last : first)?.focus();
    }
  });

  document.getElementById("open-cart-btn")?.addEventListener("click", openCartDrawer);
  document.getElementById("close-cart-btn")?.addEventListener("click", closeCartDrawer);
  cartBackdropEl?.addEventListener("click", closeCartDrawer);

  document.getElementById("open-mobile-menu-btn")?.addEventListener("click", openMobileMenu);
  document.getElementById("close-mobile-menu-btn")?.addEventListener("click", closeMobileMenu);
  mobileMenuBackdropEl?.addEventListener("click", closeMobileMenu);
  document.querySelectorAll("[data-close-menu]").forEach((el) =>
    el.addEventListener("click", closeMobileMenu)
  );

  // Кнопка пошуку у шапці: переходить на каталог і фокусує поле пошуку
  document.getElementById("open-search-btn")?.addEventListener("click", () => {
    if (submitting) return;
    resetSelection();
    setTimeout(() => {
      const input = document.getElementById("catalog-search");
      if (input) {
        input.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
        input.focus();
      }
    }, 60);
  });

  // Закриття модалок по кліку на фон або Escape
  modalBackdropEl?.addEventListener("click", (e) => {
    if (e.target === modalBackdropEl) closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!modalBackdropEl.hidden) closeModal();
      if (state.cartOpen) closeCartDrawer();
      if (state.mobileMenuOpen) closeMobileMenu();
    }
  });

  // Глобальний делегований обробник кнопок копіювання реквізитів
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest(".copy-btn");
    if (!btn) return;
    const value = btn.dataset.copyValue || "";
    const defaultLabel = btn.dataset.copyLabel || "Копіювати";
    if (!value) return;

    try {
      await copyText(value);
      const span = btn.querySelector("span");
      btn.classList.add("is-copied");
      if (span) span.textContent = "Скопійовано ✓";
      showToast("Реквізити скопійовано в буфер обміну");
      clearTimeout(btn.copyTimer);
      btn.copyTimer = setTimeout(() => {
        btn.classList.remove("is-copied");
        if (span) span.textContent = defaultLabel;
      }, 1800);
    } catch {
      showToast("Не вдалося скопіювати. Виділіть текст вручну.");
    }
  });
}

init();
