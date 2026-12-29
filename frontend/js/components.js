/**
 * ZARTY SHOP — Багаторазові UI-компоненти (український інтерфейс)
 */
import { SHOP_CONFIG } from "./config.js";
import { escapeHtml, formatPrice } from "./store.js";

/**
 * Картка товару для вітрини (чистий білий фон, охайні пропорції, жодної "каші")
 */
export function renderProductCard(product) {
  const mainImg = product.images[0] || "";
  const secondImg = product.images[1] || "";
  const discount =
    product.oldPrice && product.oldPrice > product.price
      ? Math.round((1 - product.price / product.oldPrice) * 100)
      : 0;

  return `
    <article class="product-card ${product.inStock ? "" : "product-card--out"}" data-product-slug="${escapeHtml(product.slug)}">
      <a href="/product/${encodeURIComponent(product.slug)}" class="product-card__media">
        ${
          mainImg
            ? `<img
                src="${escapeHtml(product.preview || mainImg)}" data-original="${escapeHtml(mainImg)}"
                alt="${escapeHtml(product.name)}"
                class="product-card__img product-card__img--primary"
                loading="lazy" decoding="async" width="400" height="500"
              />`
            : `<div class="product-card__placeholder">ZARTY SHOP</div>`
        }
        ${
          secondImg
            ? `<img
                data-src="${escapeHtml(secondImg)}"
                alt="" aria-hidden="true"
                class="product-card__img product-card__img--secondary"
                loading="lazy" decoding="async" width="400" height="500"
              />`
            : ""
        }

        <div class="product-card__badges">
          ${product.badge ? `<span class="badge badge--blue">${escapeHtml(product.badge)}</span>` : ""}
          ${discount > 0 ? `<span class="badge badge--neon">-${discount}%</span>` : ""}
          ${!product.inStock ? `<span class="badge badge--muted">Немає в наявності</span>` : ""}
        </div>
      </a>

      <div class="product-card__body">
        <div class="product-card__meta">
          <span class="product-card__category">${escapeHtml(product.categoryLabel)}</span>
          <span class="stock-dot ${product.inStock ? "stock-dot--in" : "stock-dot--out"}">
            ${product.inStock ? "В наявності" : "Очікується"}
          </span>
        </div>

        <h3 class="product-card__title">
          <a href="/product/${encodeURIComponent(product.slug)}">${escapeHtml(product.name)}</a>
        </h3>

        <span class="product-card__sku">${escapeHtml(product.sku)}</span>
        <div class="product-card__sizes" role="group" aria-label="Доступні розміри">
          ${product.sizes.map(sz => `<span class="size-pill">${escapeHtml(sz)}</span>`).join("")}
        </div>

        <div class="product-card__footer">
          <div class="price-box">
            <span class="price-box__current">${formatPrice(product.price)}</span>
            ${
              product.oldPrice && product.oldPrice > product.price
                ? `<span class="price-box__old">${formatPrice(product.oldPrice)}</span>`
                : ""
            }
          </div>

          <a
            href="/product/${encodeURIComponent(product.slug)}"
            class="btn btn--primary btn--sm" aria-label="Детальніше про ${escapeHtml(product.name)} · ${escapeHtml(product.sku)}"
          >
            Детальніше
          </a>
        </div>
      </div>
    </article>
  `;
}

/**
 * Картка з повними реквізитами ФОП та кнопкою копіювання для кожного поля
 */
export function renderRequisitesCard({ compact = false, orderCode = "", amount = null } = {}) {
  const allCopyText = [
    SHOP_CONFIG.paymentRequisites.title,
    `IBAN: ${SHOP_CONFIG.paymentRequisites.iban}`,
    `Отримувач: ${SHOP_CONFIG.paymentRequisites.recipient}`,
    `ЄДРПОУ отримувача: ${SHOP_CONFIG.paymentRequisites.edrpou}`,
    `Обов'язково! Призначення платежу: ${SHOP_CONFIG.paymentRequisites.purpose}`,
  ].join("\n");

  return `
    <div class="requisites-card ${compact ? "requisites-card--compact" : ""}">
      <div class="requisites-card__header">
        <div>
          <span class="requisites-card__eyebrow">Офіційні реквізити для оплати</span>
          <h2 class="requisites-card__title">${escapeHtml(SHOP_CONFIG.paymentRequisites.title)}</h2>
        </div>
        <button
          type="button"
          class="btn btn--outline btn--sm copy-btn"
          data-copy-value="${escapeHtml(allCopyText)}"
          data-copy-label="Скопіювати все"
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
          </svg>
          <span>Скопіювати все</span>
        </button>
      </div>

      ${
        amount
          ? `<div class="requisites-card__summary">
              <span>${orderCode ? `Замовлення <strong>${escapeHtml(orderCode)}</strong> • ` : ""}До сплати зараз:</span>
              <strong class="requisites-card__amount">${formatPrice(amount)}</strong>
            </div>`
          : ""
      }

      <div class="requisites-list">
        ${SHOP_CONFIG.paymentFields
          .map(
            (field) => `
          <div class="requisite-row ${field.highlight ? "requisite-row--highlight" : ""}">
            <div class="requisite-row__info">
              <span class="requisite-row__label">${escapeHtml(field.label)}</span>
              <span class="requisite-row__value ${field.mono ? "is-mono" : ""}">${escapeHtml(field.value)}</span>
              ${
                field.requiredNote
                  ? `<span class="requisite-row__note">⚠ ${escapeHtml(field.requiredNote)}</span>`
                  : ""
              }
            </div>
            <button
              type="button"
              class="btn btn--copy copy-btn"
              data-copy-value="${escapeHtml(field.value)}"
              data-copy-label="Копіювати"
              aria-label="Скопіювати ${escapeHtml(field.label)}"
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
              </svg>
              <span>Копіювати</span>
            </button>
          </div>
        `
          )
          .join("")}
      </div>

      <div class="requisites-card__tip">
        <strong>Як оплатити за IBAN:</strong> відкрийте Приват24 або Monobank → «Платежі за реквізитами / IBAN» → вставте скопійований IBAN → перевірте отримувача та обов'язково вкажіть призначення платежу <strong>«Оплата за товар»</strong>.
      </div>
    </div>
  `;
}

/**
 * Інформаційний блок «Доставка та оплата» (використовується на сторінці товару та на окремій сторінці)
 */
export function renderDeliveryInfoBlock({ includeRequisites = true } = {}) {
  return `
    <div class="info-grid">
      <div class="info-card">
        <div class="info-card__icon" aria-hidden="true">🚚</div>
        <h2 class="info-card__title">Доставка Новою Поштою</h2>
        <ul class="info-list">
          <li>Відправка по всій Україні у <strong>відділення, поштомат або кур'єром</strong>.</li>
          <li>Термін доставки: <strong>1–3 робочі дні</strong>.</li>
          <li>Замовлення, оформлені та підтверджені до 16:00, відправляємо того ж дня.</li>
          <li>Після відправки ви отримаєте ТТН у Telegram.</li>
          <li>Вартість доставки розраховується за тарифами «Нової Пошти».</li>
        </ul>
      </div>

      <div class="info-card">
        <div class="info-card__icon" aria-hidden="true">🏦</div>
        <h2 class="info-card__title">Оплата за реквізитами ФОП</h2>
        <ul class="info-list">
          <li><strong>Повна оплата на рахунок ФОП (IBAN)</strong> — вигідно та без комісії за накладений платіж Нової Пошти.</li>
          <li><strong>Накладений платіж (Нова Пошта)</strong> — можливий за мінімальною передплатою <strong>${SHOP_CONFIG.prepaymentAmount} грн</strong> на офіційний рахунок ФОП (страховка доставки в обидві сторони).</li>
          <li>Обов'язково вказуйте призначення платежу: <strong>«Оплата за товар»</strong>.</li>
          <li>Після оплати натисніть кнопку <strong>«Оплатив ✅»</strong> у нашому боті <strong>ZARTY SHOP | ЗАМОВЛЕННЯ</strong>.</li>
        </ul>
      </div>
    </div>
    ${includeRequisites ? `<div class="mt-24">${renderRequisitesCard()}</div>` : ""}
  `;
}

/**
 * Інформаційний блок «Обмін і повернення»
 */
export function renderReturnsInfoBlock() {
  return `
    <div class="info-grid">
      <div class="info-card">
        <div class="info-card__icon" aria-hidden="true">🔄</div>
        <h2 class="info-card__title">Обмін розміру або моделі</h2>
        <ul class="info-list">
          <li>Якщо розмір не підійшов — ми швидко обміняємо товар протягом <strong>14 календарних днів</strong> з моменту отримання.</li>
          <li>Товар має бути без слідів носіння, прання, зі збереженими фірмовими бірками та упаковкою.</li>
          <li>Напишіть менеджеру <a href="${SHOP_CONFIG.managerUrl}" target="_blank" rel="noopener noreferrer">@${SHOP_CONFIG.managerUsername}</a> — допоможемо підібрати ідеальний розмір за замірами.</li>
        </ul>
      </div>

      <div class="info-card">
        <div class="info-card__icon" aria-hidden="true">🛡️</div>
        <h2 class="info-card__title">Повернення коштів</h2>
        <ul class="info-list">
          <li>Повернення можливе протягом <strong>14 днів</strong> відповідно до Закону України «Про захист прав споживачів».</li>
          <li>Перевіряйте посилку безпосередньо у відділенні Нової Пошти.</li>
          <li>У разі виробничого браку або помилки комплектації — доставку в обидві сторони повністю оплачує <strong>ZARTY SHOP</strong>.</li>
          <li>Повернення коштів здійснюється протягом 1–3 банківських днів після отримання та перевірки товару на складі.</li>
        </ul>
      </div>
    </div>
  `;
}

/**
 * Модалка «Таблиця розмірів»
 */
export function renderSizeChartModal() {
  return `
    <div class="modal__header">
      <h3 id="modal-title" class="modal__title">Таблиця розмірів ZARTY SHOP</h3>
      <button type="button" class="icon-btn" data-close-modal aria-label="Закрити">✕</button>
    </div>
    <div class="modal__body">
      <p class="text-muted mb-16">
        Усі речі мають сучасний комфортний крій. Якщо ви вагаєтесь між двома розмірами або любите більш вільну посадку — напишіть менеджеру, і ми зробимо точні заміри!
      </p>
      <div class="table-wrap">
        <table class="size-table">
          <thead>
            <tr>
              <th>Розмір</th>
              <th>Зріст (см)</th>
              <th>Вага (кг)</th>
              <th>Обхват грудей (см)</th>
              <th>Талія (см)</th>
            </tr>
          </thead>
          <tbody>
            <tr><td><strong>XS</strong></td><td>155–166</td><td>48–58</td><td>84–90</td><td>68–74</td></tr>
            <tr><td><strong>S</strong></td><td>165–174</td><td>58–68</td><td>90–96</td><td>74–80</td></tr>
            <tr><td><strong>M</strong></td><td>172–181</td><td>68–78</td><td>96–102</td><td>80–86</td></tr>
            <tr><td><strong>L</strong></td><td>178–187</td><td>78–88</td><td>102–110</td><td>86–94</td></tr>
            <tr><td><strong>XL</strong></td><td>184–195</td><td>88–102</td><td>110–118</td><td>94–104</td></tr>
            <tr><td><strong>XXL</strong></td><td colspan="4">Уточніть заміри конкретної моделі в менеджера</td></tr>
          </tbody>
        </table>
      </div>
      <div class="modal__actions mt-20">
        <a href="${SHOP_CONFIG.managerUrl}" target="_blank" rel="noopener noreferrer" class="btn btn--primary">
          Підібрати розмір з менеджером @${SHOP_CONFIG.managerUsername}
        </a>
      </div>
    </div>
  `;
}
