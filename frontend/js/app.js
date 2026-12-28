/**
 * ZARTY SHOP — Головний модуль інтернет-магазину (SPA, український інтерфейс)
 */
import { SHOP_CONFIG } from "./config.js";
import { checkBotHealth, fetchProducts, getBotUsername, submitOrder } from "./api.js";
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
  quantity: 1,
  activeTab: "delivery",
};

/* ==========================================================================
   Ініціалізація
   ========================================================================== */
async function init() {
  const yearEl = document.getElementById("footer-year");
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  bindGlobalEvents();
  updateCartUI();
  renderRoute();

  // Паралельно завантажуємо каталог і перевіряємо статус API бота
  checkBotHealth();
  try {
    state.products = await fetchProducts();
    state.loading = false;
  } catch (err) {
    state.loading = false;
    state.error = err.message || "Помилка завантаження каталогу.";
  }

  renderRoute();
}

/* ==========================================================================
   Маршрутизація (Hash SPA)
   ========================================================================== */
function getRoute() {
  const raw = window.location.hash.replace(/^#/, "") || "/";
  const [path] = raw.split("?");
  if (path.startsWith("/product/")) {
    return { name: "product", slug: decodeURIComponent(path.slice("/product/".length)) };
  }
  if (path === "/checkout") return { name: "checkout" };
  if (path === "/order-success") return { name: "order-success" };
  if (path === "/payment") return { name: "payment" };
  if (path === "/delivery") return { name: "delivery" };
  if (path === "/returns") return { name: "returns" };
  return { name: "catalog" };
}

function navigate(hash) {
  if (window.location.hash === hash) {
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
  const route = getRoute();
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

  window.scrollTo({ top: 0, behavior: "instant" });
}

/* ==========================================================================
   Сторінка 1: Головна + Каталог
   ========================================================================== */
function renderCatalogPage() {
  const categories = getAvailableCategories();
  const filtered = getFilteredProducts();

  appEl.innerHTML = `
    <section class="hero">
      <div class="container hero__grid">
        <div>
          <span class="hero__eyebrow">Нова колекція • ZARTY SHOP</span>
          <h1 class="hero__title">Стильний одяг у <span>чистому форматі</span></h1>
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
              src="./images/brand/zarty-avatar.jpg"
              alt="ZARTY SHOP"
              class="hero__avatar"
              onerror="this.style.display='none';"
            />
            <div>
              <div style="font-weight:800;font-size:18px;letter-spacing:0.03em;">ZARTY SHOP</div>
              <div style="font-size:13px;color:#8fd4ff;">${SHOP_CONFIG.botDisplayName}</div>
            </div>
          </div>
          <div class="hero__perks">
            <div class="hero__perk">
              <span class="hero__perk-check">✓</span>
              <span>Доставка Новою Поштою по Україні за 1–3 дні</span>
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
          <span class="section__count" id="catalog-count">
            ${state.loading ? "Завантаження каталогу..." : `Знайдено товарів: ${filtered.length}`}
          </span>
        </div>

        <!-- Категорії -->
        <div class="category-tabs" role="tablist" aria-label="Категорії товарів">
          ${categories
            .map(
              (cat) => `
            <button
              type="button"
              class="category-tab ${state.filters.category === cat.id ? "is-active" : ""}"
              data-filter-category="${escapeHtml(cat.id)}"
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
                placeholder="Пошук за назвою або артикулом..."
                value="${escapeHtml(state.filters.search)}"
              />
            </div>

            <div class="size-filter-group" aria-label="Фільтр за розміром">
              <span class="size-filter-label">Розмір:</span>
              <button
                type="button"
                class="size-chip ${state.filters.size === "all" ? "is-active" : ""}"
                data-filter-size="all"
              >Усі</button>
              ${SHOP_CONFIG.allSizes
                .map(
                  (sz) => `
                <button
                  type="button"
                  class="size-chip ${state.filters.size === sz ? "is-active" : ""}"
                  data-filter-size="${sz}"
                >${sz}</button>
              `
                )
                .join("")}
            </div>
          </div>

          <div class="filters-bar__right">
            <label class="toggle-check">
              <input
                type="checkbox"
                id="filter-in-stock"
                ${state.filters.inStockOnly ? "checked" : ""}
              />
              <span>Тільки в наявності</span>
            </label>

            <select id="catalog-sort" class="select-control" aria-label="Сортування">
              <option value="featured" ${state.filters.sort === "featured" ? "selected" : ""}>Популярні</option>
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
  if (state.loading) {
    return `<div class="empty-state"><p>Завантажуємо асортимент ZARTY SHOP...</p></div>`;
  }
  if (state.error) {
    return `
      <div class="empty-state">
        <div class="empty-state__icon">⚠️</div>
        <h3>Не вдалося завантажити каталог</h3>
        <p>${escapeHtml(state.error)}</p>
      </div>
    `;
  }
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
  return `<div class="products-grid">${products.map(renderProductCard).join("")}</div>`;
}

function updateCatalogGridOnly() {
  const filtered = getFilteredProducts();
  const gridWrap = document.getElementById("catalog-grid-wrap");
  const countEl = document.getElementById("catalog-count");
  if (gridWrap) {
    gridWrap.innerHTML = renderCatalogGridMarkup(filtered);
    const resetBtn = document.getElementById("reset-filters-btn");
    if (resetBtn) resetBtn.addEventListener("click", resetFilters);
  }
  if (countEl) {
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
  renderCatalogPage();
}

function bindCatalogEvents() {
  document.querySelectorAll("[data-scroll-to]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById(btn.dataset.scrollTo);
      if (target) target.scrollIntoView({ behavior: "smooth" });
    });
  });

  document.querySelectorAll("[data-filter-category]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.category = btn.dataset.filterCategory;
      renderCatalogPage();
    });
  });

  document.querySelectorAll("[data-filter-size]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.size = btn.dataset.filterSize;
      document.querySelectorAll("[data-filter-size]").forEach((b) =>
        b.classList.toggle("is-active", b.dataset.filterSize === state.filters.size)
      );
      updateCatalogGridOnly();
    });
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
  if (state.loading) {
    appEl.innerHTML = `<section class="section"><div class="container"><div class="empty-state"><p>Завантаження товару...</p></div></div></section>`;
    return;
  }

  const product = state.products.find((p) => p.slug === slug || p.id === slug);
  if (!product) {
    appEl.innerHTML = `
      <section class="section">
        <div class="container">
          <div class="empty-state">
            <div class="empty-state__icon">👕</div>
            <h3>Товар не знайдено</h3>
            <p>Можливо, позиція вже розпродана або посилання застаріло.</p>
            <a href="#/" class="btn btn--primary">Повернутися до каталогу</a>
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
    productViewState.selectedSize = product.sizes[0] || "M";
    productViewState.quantity = 1;
    productViewState.activeTab = "delivery";
  }

  const images = product.images.length ? product.images : [];
  const currentImg = images[productViewState.imageIndex] || images[0] || "";
  const similar = getSimilarProducts(product, 4);
  const askManagerUrl = buildManagerAskUrl(product, productViewState.selectedSize);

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
                  ? `<img src="${escapeHtml(currentImg)}" alt="${escapeHtml(product.name)}" class="gallery__main-img" id="gallery-main-img" />`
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
                  <div class="gallery__thumbs">
                    ${images
                      .map(
                        (img, idx) => `
                      <button
                        type="button"
                        class="gallery__thumb ${idx === productViewState.imageIndex ? "is-active" : ""}"
                        data-thumb-index="${idx}"
                        aria-label="Фото ${idx + 1}"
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

            <!-- Вибір розміру -->
            <div class="picker-block">
              <div class="picker-block__head">
                <span>Оберіть розмір: <strong id="selected-size-label">${escapeHtml(productViewState.selectedSize)}</strong></span>
                <button type="button" class="link-btn" id="open-size-chart-btn">Таблиця розмірів</button>
              </div>
              <div class="size-selector" role="radiogroup" aria-label="Вибір розміру">
                ${(product.sizes.some((s) => !SHOP_CONFIG.allSizes.includes(s))
                  ? product.sizes
                  : SHOP_CONFIG.allSizes
                )
                  .map((sz) => {
                    const available = product.sizes.includes(sz);
                    const selected = productViewState.selectedSize === sz;
                    return `
                      <button
                        type="button"
                        class="size-btn ${selected ? "is-selected" : ""}"
                        data-select-size="${escapeHtml(sz)}"
                        ${available ? "" : "disabled"}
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
              <h3>Опис товару</h3>
              <p>${escapeHtml(product.description || "Якісний сучасний одяг від ZARTY SHOP.")}</p>
              ${
                product.material || product.fit || product.color
                  ? `
                    <div class="specs-list">
                      ${product.material ? `<div class="spec-item"><span>Матеріал</span><strong>${escapeHtml(product.material)}</strong></div>` : ""}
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
          <div class="tabs-nav" role="tablist">
            <button
              type="button"
              class="tabs-nav__btn ${productViewState.activeTab === "delivery" ? "is-active" : ""}"
              data-product-tab="delivery"
            >
              Доставка та оплата
            </button>
            <button
              type="button"
              class="tabs-nav__btn ${productViewState.activeTab === "returns" ? "is-active" : ""}"
              data-product-tab="returns"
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
                  <a href="#/" class="btn btn--outline btn--sm">Увесь каталог →</a>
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
      state.filters.category = jumpCat.dataset.jumpCategory;
      navigate("#/");
    });
  }

  // Галерея
  const setImage = (idx) => {
    if (!images.length) return;
    productViewState.imageIndex = (idx + images.length) % images.length;
    const mainImg = document.getElementById("gallery-main-img");
    if (mainImg) mainImg.src = images[productViewState.imageIndex];
    document.querySelectorAll("[data-thumb-index]").forEach((el) => {
      el.classList.toggle("is-active", Number(el.dataset.thumbIndex) === productViewState.imageIndex);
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
        <h3 class="modal__title">${escapeHtml(product.name)}</h3>
        <button type="button" class="icon-btn" data-close-modal aria-label="Закрити">✕</button>
      </div>
      <div class="modal__body" style="background:#fff;text-align:center;">
        <img src="${escapeHtml(src)}" alt="${escapeHtml(product.name)}" class="lightbox-img" />
      </div>
    `);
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
      if (askLink) askLink.href = buildManagerAskUrl(product, productViewState.selectedSize);
    });
  });

  // Таблиця розмірів
  document.getElementById("open-size-chart-btn")?.addEventListener("click", () => {
    openModal(renderSizeChartModal());
  });

  // Кількість
  const qtyEl = document.getElementById("qty-value");
  document.getElementById("qty-minus")?.addEventListener("click", () => {
    productViewState.quantity = Math.max(1, productViewState.quantity - 1);
    if (qtyEl) qtyEl.textContent = String(productViewState.quantity);
  });
  document.getElementById("qty-plus")?.addEventListener("click", () => {
    productViewState.quantity = Math.min(20, productViewState.quantity + 1);
    if (qtyEl) qtyEl.textContent = String(productViewState.quantity);
  });

  // Додати в кошик
  document.getElementById("add-to-cart-btn")?.addEventListener("click", () => {
    if (!productViewState.selectedSize) {
      showToast("Будь ласка, оберіть розмір.");
      return;
    }
    addToCart(product, productViewState.selectedSize, productViewState.quantity);
    updateCartUI();
    showToast(`Додано до кошика: ${product.name} (${productViewState.selectedSize})`);
    openCartDrawer();
  });

  // Купити зараз
  document.getElementById("buy-now-btn")?.addEventListener("click", () => {
    if (!productViewState.selectedSize) {
      showToast("Будь ласка, оберіть розмір.");
      return;
    }
    addToCart(product, productViewState.selectedSize, productViewState.quantity);
    updateCartUI();
    navigate("#/checkout");
  });

  // Вкладки Доставка та оплата / Обмін і повернення
  document.querySelectorAll("[data-product-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      productViewState.activeTab = btn.dataset.productTab;
      document.querySelectorAll("[data-product-tab]").forEach((b) =>
        b.classList.toggle("is-active", b.dataset.productTab === productViewState.activeTab)
      );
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
  if (!state.cart.length) {
    appEl.innerHTML = `
      <section class="section">
        <div class="container">
          <div class="empty-state">
            <div class="empty-state__icon">🛍️</div>
            <h3>Ваш кошик порожній</h3>
            <p>Додайте товари з каталогу, щоб оформити замовлення у ZARTY SHOP.</p>
            <a href="#/" class="btn btn--primary">Перейти до каталогу</a>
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

        <div class="checkout-grid">
          <form class="checkout-box" id="checkout-form" novalidate>
            <h2 class="checkout-box__title">1. Контактні дані отримувача</h2>

            <div class="form-grid">
              <div class="form-field form-field--full">
                <label class="form-label" for="customer_name">Ім'я та прізвище *</label>
                <input
                  type="text"
                  id="customer_name"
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
                  id="phone"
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
                  placeholder="@your_username"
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
                  id="city"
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
                <input type="radio" name="payment_method" value="Передплата 200 грн на ФОП + накладений платіж" />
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

            <div id="checkout-error" class="mt-16" style="color:var(--danger);font-weight:600;font-size:14px;"></div>

            <button type="submit" class="btn btn--primary btn--lg btn--full mt-20" id="submit-order-btn">
              Підтвердити замовлення на ${formatPrice(total)}
            </button>
          </form>

          <aside style="display:flex;flex-direction:column;gap:20px;">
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
                      <div class="order-summary-item__meta">Розмір: ${escapeHtml(item.size)} • ${item.quantity} шт.</div>
                    </div>
                    <div class="order-summary-item__price">${formatPrice(item.price * item.quantity)}</div>
                  </div>
                `
                  )
                  .join("")}
              </div>

              <div class="order-total-row">
                <span>До сплати:</span>
                <span>${formatPrice(total)}</span>
              </div>
            </div>

            <!-- Повні реквізити ФОП прямо в чекауті з копіюванням кожного поля -->
            ${renderRequisitesCard({ compact: true, amount: total })}
          </aside>
        </div>
      </div>
    </section>
  `;

  document.getElementById("checkout-edit-cart")?.addEventListener("click", openCartDrawer);

  const form = document.getElementById("checkout-form");
  form?.addEventListener("submit", handleCheckoutSubmit);
}

async function handleCheckoutSubmit(e) {
  e.preventDefault();
  const form = e.currentTarget;
  const errEl = document.getElementById("checkout-error");
  const submitBtn = document.getElementById("submit-order-btn");
  if (errEl) errEl.textContent = "";

  const fd = new FormData(form);
  const customer_name = String(fd.get("customer_name") || "").trim();
  const phone = String(fd.get("phone") || "").trim();
  const telegram_username = String(fd.get("telegram_username") || "").trim().replace(/^@/, "");
  const city = String(fd.get("city") || "").trim();
  const delivery_type = String(fd.get("delivery_type") || "Відділення Нової Пошти").trim();
  const delivery_branch = String(fd.get("delivery_branch") || "").trim();
  const payment_method = String(fd.get("payment_method") || "Повна оплата за реквізитами ФОП (IBAN)").trim();
  const comment = String(fd.get("comment") || "").trim();

  if (customer_name.length < 2) {
    if (errEl) errEl.textContent = "Вкажіть, будь ласка, ваше ім'я та прізвище.";
    return;
  }
  if (phone.replace(/\D/g, "").length < 9) {
    if (errEl) errEl.textContent = "Вкажіть коректний номер телефону (наприклад, +380991234567).";
    return;
  }
  if (!city || !delivery_branch) {
    if (errEl) errEl.textContent = "Вкажіть місто та номер відділення/поштомату Нової Пошти.";
    return;
  }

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
      quantity: item.quantity,
      price: item.price,
    })),
  };

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Надсилаємо замовлення в Telegram...";
  }

  try {
    const result = await submitOrder(payload);
    saveLastOrder({
      ...payload,
      orderCode: result.orderCode,
      sentToBot: result.sentToBot,
      botOrderUrl: result.botOrderUrl,
      managerFallbackUrl: result.managerFallbackUrl || "",
      createdAt: new Date().toISOString(),
    });
    clearCart();
    updateCartUI();
    navigate("#/order-success");
  } catch (err) {
    if (errEl) errEl.textContent = err.message || "Помилка оформлення. Спробуйте ще раз.";
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = `Підтвердити замовлення на ${formatPrice(total_amount)}`;
    }
  }
}

/* ==========================================================================
   Сторінка 4: Успішне оформлення замовлення + Реквізити + Перехід у бот
   ========================================================================== */
function renderOrderSuccessPage() {
  const order = state.lastOrder;
  if (!order) {
    navigate("#/");
    return;
  }

  const botUsername = getBotUsername();
  const botUrl =
    order.botOrderUrl ||
    (botUsername ? `https://t.me/${botUsername}?start=order_${encodeURIComponent(order.orderCode)}` : "");

  appEl.innerHTML = `
    <section class="section">
      <div class="container">
        <div class="success-panel">
          <div class="success-panel__badge">✅ Замовлення ${escapeHtml(order.orderCode)} оформлено</div>
          <h1 class="success-panel__title">Дякуємо за замовлення у ZARTY SHOP!</h1>
          <p class="text-muted">
            ${
              order.sentToBot
                ? `Заявку автоматично передано менеджеру <strong>@${SHOP_CONFIG.managerUsername}</strong> у Telegram. Перейдіть у бот <strong>${SHOP_CONFIG.botDisplayName}</strong>, щоб отримати реквізити в чаті та підтвердити оплату кнопкою <strong>«Оплатив ✅»</strong>.`
                : `Ви можете оплатити замовлення за офіційними реквізитами ФОП нижче та надіслати підтвердження нашому менеджеру <strong>@${SHOP_CONFIG.managerUsername}</strong> у Telegram.`
            }
          </p>

          <div class="mt-24">
            ${renderRequisitesCard({ orderCode: order.orderCode, amount: order.total_amount })}
          </div>

          <div class="success-panel__actions">
            ${
              botUrl
                ? `
                  <a href="${escapeHtml(botUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn--primary btn--lg">
                    Відкрити бот «${SHOP_CONFIG.botDisplayName}» (Оплатив ✅)
                  </a>
                `
                : ""
            }
            ${
              !order.sentToBot && order.managerFallbackUrl
                ? `
                  <a href="${escapeHtml(order.managerFallbackUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn--primary btn--lg">
                    Надіслати замовлення менеджеру @${SHOP_CONFIG.managerUsername}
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
            <a href="#/" class="btn btn--outline btn--lg">Повернутися в каталог</a>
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
            <h3 class="info-card__title">Оплата через Monobank / Приват24</h3>
            <ol class="info-list">
              <li>Скопіюйте <strong>IBAN</strong> вище та вставте у розділі «Переказ за реквізитами / IBAN».</li>
              <li>Перевірте отримувача: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.recipient)}</strong>.</li>
              <li>Перевірте ЄДРПОУ: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.edrpou)}</strong>.</li>
              <li>У полі «Призначення платежу» обов'язково вкажіть: <strong>${escapeHtml(SHOP_CONFIG.paymentRequisites.purpose)}</strong>.</li>
            </ol>
          </div>

          <div class="info-card">
            <h3 class="info-card__title">Після оплати</h3>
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
      navigate("#/");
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
          <a href="#/product/${encodeURIComponent(item.slug)}" class="cart-item__title" data-close-cart>
            ${escapeHtml(item.name)}
          </a>
          <div class="cart-item__meta">Розмір: <strong>${escapeHtml(item.size)}</strong> • ${formatPrice(item.price)}</div>
          <div class="cart-item__controls">
            <div class="qty-mini">
              <button type="button" data-cart-dec="${escapeHtml(item.key)}" aria-label="Менше">−</button>
              <span>${item.quantity}</span>
              <button type="button" data-cart-inc="${escapeHtml(item.key)}" aria-label="Більше">+</button>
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

  cartDrawerBodyEl.querySelectorAll("[data-cart-dec]").forEach((btn) =>
    btn.addEventListener("click", () => {
      updateCartQuantity(btn.dataset.cartDec, -1);
      updateCartUI();
      if (getRoute().name === "checkout") renderCheckoutPage();
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-cart-inc]").forEach((btn) =>
    btn.addEventListener("click", () => {
      updateCartQuantity(btn.dataset.cartInc, 1);
      updateCartUI();
      if (getRoute().name === "checkout") renderCheckoutPage();
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-cart-remove]").forEach((btn) =>
    btn.addEventListener("click", () => {
      removeFromCart(btn.dataset.cartRemove);
      updateCartUI();
      if (getRoute().name === "checkout") renderCheckoutPage();
    })
  );
  cartDrawerBodyEl.querySelectorAll("[data-close-cart]").forEach((el) =>
    el.addEventListener("click", closeCartDrawer)
  );
  document.getElementById("cart-go-checkout")?.addEventListener("click", () => {
    closeCartDrawer();
    navigate("#/checkout");
  });
}

function openCartDrawer() {
  state.cartOpen = true;
  cartBackdropEl.hidden = false;
  cartDrawerEl.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeCartDrawer() {
  state.cartOpen = false;
  cartBackdropEl.hidden = true;
  cartDrawerEl.hidden = true;
  document.body.style.overflow = "";
}

function openMobileMenu() {
  state.mobileMenuOpen = true;
  mobileMenuBackdropEl.hidden = false;
  mobileMenuDrawerEl.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeMobileMenu() {
  state.mobileMenuOpen = false;
  mobileMenuBackdropEl.hidden = true;
  mobileMenuDrawerEl.hidden = true;
  document.body.style.overflow = "";
}

/* ==========================================================================
   Модальні вікна, буфер обміну, тости
   ========================================================================== */
function openModal(html) {
  modalContentEl.innerHTML = html;
  modalBackdropEl.hidden = false;
  document.body.style.overflow = "hidden";
  modalContentEl.querySelectorAll("[data-close-modal]").forEach((btn) =>
    btn.addEventListener("click", closeModal)
  );
}

function closeModal() {
  modalBackdropEl.hidden = true;
  modalContentEl.innerHTML = "";
  document.body.style.overflow = "";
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
  document.execCommand("copy");
  document.body.removeChild(ta);
}

function showToast(message) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  toastContainerEl.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(8px)";
    el.style.transition = "all 0.2s ease";
    setTimeout(() => el.remove(), 220);
  }, 2600);
}

function bindGlobalEvents() {
  window.addEventListener("hashchange", renderRoute);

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
    if (getRoute().name !== "catalog") {
      navigate("#/");
    }
    setTimeout(() => {
      const input = document.getElementById("catalog-search");
      if (input) {
        input.scrollIntoView({ behavior: "smooth", block: "center" });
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
      setTimeout(() => {
        btn.classList.remove("is-copied");
        if (span) span.textContent = defaultLabel;
      }, 1800);
    } catch {
      showToast("Не вдалося скопіювати. Виділіть текст вручну.");
    }
  });
}

init();
