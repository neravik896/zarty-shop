/**
 * ZARTY SHOP — Конфігурація вітрини, контактів, реквізитів та API
 */
export const SHOP_CONFIG = {
  brandName: "ZARTY SHOP",
  botDisplayName: "ZARTY SHOP | ЗАМОВЛЕННЯ",
  tagline: "Стильний вуличний одяг преміальної якості",
  currency: "₴",
  currencyCode: "UAH",

  // Контакти бренду
  telegramChannelUrl: "https://t.me/Zartyyshop1",
  telegramChannelHandle: "@Zartyyshop1",
  managerUsername: "Nazar_tyt",
  managerUrl: "https://t.me/Nazar_tyt",
  // Юзернейм бота визначається автоматично з /api/health, але можна вказати резервний тут:
  fallbackBotUsername: "zarty_shopp_orders_bot",

  // Повні реквізити ФОП для оплати
  paymentRequisites: {
    title: "ZARTY SHOP | ЗАМОВЛЕННЯ",
    iban: "UA033220010000026001380084416",
    recipient: "ФОП Жаркова Олена Леонідівна",
    edrpou: "2427820042",
    purpose: "Оплата за товар",
  },

  // Поля реквізитів для рендеру з індивідуальною кнопкою копіювання
  paymentFields: [
    {
      key: "iban",
      label: "IBAN (рахунок)",
      value: "UA033220010000026001380084416",
      mono: true,
      highlight: true,
    },
    {
      key: "recipient",
      label: "Отримувач",
      value: "ФОП Жаркова Олена Леонідівна",
      mono: false,
      highlight: false,
    },
    {
      key: "edrpou",
      label: "ЄДРПОУ отримувача",
      value: "2427820042",
      mono: true,
      highlight: false,
    },
    {
      key: "purpose",
      label: "Обов'язкове призначення платежу",
      value: "Оплата за товар",
      mono: false,
      highlight: true,
      requiredNote: "Вкажіть саме це формулювання при переказі",
    },
  ],

  // Стандартна розмірна сітка
  allSizes: ["XS", "S", "M", "L", "XL", "XXL"],

  // Базові категорії (нові категорії з products.json підхопляться автоматично)
  categoryLabels: {
    all: "Усі товари",
    hoodies: "Худі та світшоти",
    tshirts: "Футболки",
    outerwear: "Верхній одяг",
    bottoms: "Штани та джогери",
    shoes: "Взуття",
    bags: "Сумки та гаманці",
    accessories: "Аксесуари",
    other: "Інше",
  },

  // URL бекенд-API Telegram-бота:
  // Якщо сайт віддається самим сервером бота (http://localhost:8080), залиште порожнім "".
  // Якщо фронтенд задеплоєно окремо (Vercel/Netlify), вкажіть URL вашого бота, напр. "https://api.zarty-shop.com"
  apiBaseUrl: window.ZARTY_API_URL || "",

  // Графік роботи
  workingHours: "Щодня з 09:00 до 21:00",
  prepaymentAmount: 200,
};
