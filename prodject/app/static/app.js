const productsEl = document.getElementById("products");
const toastEl = document.getElementById("toast");
const playBtnEl = document.querySelector(".play-btn");
const serverIpEl = document.getElementById("server-ip");
const serverOnlineEl = document.getElementById("server-online");
const copyIpBtnEl = document.getElementById("copy-ip-btn");
const rillikRangeEl = document.getElementById("rillik-range");
const rillikAmountEl = document.getElementById("rillik-amount");
const rillikPriceEl = document.getElementById("rillik-price");
const rillikBuyEl = document.getElementById("rillik-buy");
const rillikPackEl = document.getElementById("rillik-pack");
const rillikRangeHintEl = document.getElementById("rillik-range-hint");
const sectionLinksEl = document.getElementById("section-links");
const recentPurchasesSectionEl = document.getElementById("recent-purchases-section");
const recentPurchasesEl = document.getElementById("recent-purchases");

const orderModalEl = document.getElementById("order-modal");
const modalProductMetaEl = document.getElementById("modal-product-meta");
const modalProductIdEl = document.getElementById("modal-product-id");
const modalProductTitleEl = document.getElementById("modal-product-title");
const modalProductPriceEl = document.getElementById("modal-product-price");
const orderAcceptEl = document.getElementById("order-accept");
const orderFormEl = document.getElementById("order-form");
const PRODUCT_IMAGE_URL = "/img/website1.png";

let allProducts = [];
let rillikConfig = null;
let selectedRillik = { amount: 0, priceRub: 0 };
let rillikMode = false;
let globalDiscountPercent = 0;
let allowedRillikAmounts = [];

function showToast(message, isError = false) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.className = `toast show${isError ? " error" : ""}`;
  setTimeout(() => {
    toastEl.className = "toast";
  }, 3500);
}

function openModal(product) {
  if (!orderModalEl || !modalProductIdEl || !modalProductMetaEl) return;
  rillikMode = false;
  modalProductIdEl.value = String(product.id);
  modalProductMetaEl.textContent = `${product.title} - ${product.final_price_rub} RUB`;
  if (modalProductTitleEl) modalProductTitleEl.textContent = product.title;
  if (modalProductPriceEl) modalProductPriceEl.textContent = `${product.final_price_rub} RUB`;
  if (orderAcceptEl) orderAcceptEl.checked = false;
  orderModalEl.classList.add("open");
  orderModalEl.setAttribute("aria-hidden", "false");
}

function openRillikModal() {
  if (!orderModalEl || !modalProductIdEl || !modalProductMetaEl) return;
  rillikMode = true;
  modalProductIdEl.value = "rillik-custom";
  modalProductMetaEl.textContent = `Риллики: ${selectedRillik.amount} - ${selectedRillik.priceRub} RUB`;
  if (modalProductTitleEl) modalProductTitleEl.textContent = `${selectedRillik.amount} рилликов`;
  if (modalProductPriceEl) modalProductPriceEl.textContent = `${selectedRillik.priceRub} RUB`;
  if (orderAcceptEl) orderAcceptEl.checked = false;
  orderModalEl.classList.add("open");
  orderModalEl.setAttribute("aria-hidden", "false");
}

function closeModal() {
  if (!orderModalEl) return;
  orderModalEl.classList.remove("open");
  orderModalEl.setAttribute("aria-hidden", "true");
}

function renderProducts(products) {
  if (!productsEl) return;
  productsEl.innerHTML = "";
  if (sectionLinksEl) sectionLinksEl.innerHTML = "";
  const visibleProducts = products.filter((p) => (p.category || "") !== "Риллики");
  const preferredOrder = ["Привилегии", "Кейсы", "Наборы", "Прочее"];
  const known = new Set(preferredOrder);
  const categories = [
    ...preferredOrder.filter((cat) => visibleProducts.some((p) => (p.category || "Прочее") === cat)),
    ...[...new Set(visibleProducts.map((p) => p.category || "Прочее"))].filter((cat) => !known.has(cat)),
  ];

  if (!categories.length) return;

  const section = document.createElement("section");
  section.className = "category-group";
  section.innerHTML = `<h3 class="category-group__title"></h3><div class="products products--inner"></div>`;
  const titleEl = section.querySelector(".category-group__title");
  const grid = section.querySelector(".products--inner");
  productsEl.appendChild(section);

  function paintCategory(category) {
    if (!titleEl || !grid) return;
    titleEl.textContent = category;
    grid.innerHTML = "";
    const items = visibleProducts.filter((p) => (p.category || "Прочее") === category);
    const orderedItems = [...items];
    if (category === "Кейсы") {
      const extractCount = (title) => {
        const m = String(title || "").match(/(\d+)/);
        return m ? Number(m[1]) : 9999;
      };
      const caseGroupRank = (title) => {
        const t = String(title || "").toLowerCase();
        if (t.includes("риллик")) return 1;
        if (t.includes("валют")) return 2;
        if (t.includes("кит")) return 3;
        if (t.includes("супер")) return 4;
        return 9;
      };
      orderedItems.sort((a, b) => {
        const ra = caseGroupRank(a.title);
        const rb = caseGroupRank(b.title);
        if (ra !== rb) return ra - rb;
        return extractCount(a.title) - extractCount(b.title);
      });
    }
    let delay = 0;
    orderedItems.forEach((product) => {
      const card = document.createElement("article");
      card.className = "product fade-in";
      card.style.animationDelay = `${delay}ms`;
      delay += 35;
      const oldPrice = product.final_price_rub < product.price_rub ? `<span class="product__old-price">${product.price_rub}₽</span>` : "";
      const discountPercent = product.final_price_rub < product.price_rub
        ? Math.max(1, Math.min(95, Number(globalDiscountPercent || 0) + Number(product.discount_percent || 0)))
        : 0;
      const discountBadge = discountPercent > 0 ? `<div class="product__discount-badge">-${discountPercent}%</div>` : "";
      const img = product.image_url || PRODUCT_IMAGE_URL;
      card.innerHTML = `
        <div class="product__image-wrap">
          ${discountBadge}
          <img class="product__image" src="${img}" alt="${product.title}">
          <div class="product__title-overlay"><h3>${product.title}</h3></div>
        </div>
        <div class="product__body">
          <div class="product__buy-row">
            <div class="product__price-wrap">${oldPrice}<span class="product__price">${product.final_price_rub}₽</span></div>
            <button class="buy-btn" type="button" data-id="${product.id}">Купить</button>
          </div>
        </div>
      `;
      grid.appendChild(card);
    });
    grid.querySelectorAll(".buy-btn").forEach((button) => {
      button.addEventListener("click", () => {
        const id = Number(button.getAttribute("data-id"));
        const product = allProducts.find((p) => p.id === id);
        if (product) openModal(product);
      });
    });
  }

  categories.forEach((category, index) => {
    if (!sectionLinksEl) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = `section-link${index === 0 ? " active" : ""}`;
    button.textContent = category;
    button.addEventListener("click", () => {
      sectionLinksEl.querySelectorAll(".section-link").forEach((el) => el.classList.remove("active"));
      button.classList.add("active");
      paintCategory(category);
    });
    sectionLinksEl.appendChild(button);
  });

  paintCategory(categories[0]);
}

async function loadProducts() {
  if (!productsEl) return;
  const res = await fetch("/api/products");
  if (!res.ok) throw new Error("Не удалось загрузить товары");
  const data = await res.json();
  globalDiscountPercent = Number(data.global_discount_percent || 0);
  allProducts = data.items;
  renderProducts(allProducts);
}

function calcRillikPrice(amount) {
  if (!rillikConfig) return 0;
  if (amount <= 0) return 0;
  let total = 0;
  const first = Math.min(amount, 1000);
  total += first * 0.2;
  if (amount > 1000) {
    const second = Math.min(amount, 10000) - 1000;
    total += second * 0.15;
  }
  if (amount > 10000) {
    const third = Math.min(amount, 20000) - 10000;
    total += third * 0.1;
  }
  if (amount > 20000) {
    const fourth = amount - 20000;
    total += fourth * 0.075;
  }
  return Math.round(total);
}

function updateRillikPrice() {
  if (!rillikRangeEl || !rillikAmountEl || !rillikPriceEl) return;
  const index = Number(rillikRangeEl.value || 0);
  const amount = allowedRillikAmounts[index] ?? 0;
  const priceRub = calcRillikPrice(amount);
  selectedRillik = { amount, priceRub };
  rillikAmountEl.textContent = `${amount}R`;
  rillikPriceEl.textContent = `${priceRub} ₽`;
  if (rillikPackEl) rillikPackEl.textContent = String(amount);
}

async function loadRillikConfig() {
  if (!rillikRangeEl || !rillikAmountEl || !rillikPriceEl || !rillikBuyEl) return;
  const res = await fetch("/api/rilliks/config");
  if (!res.ok) throw new Error("Не удалось загрузить риллики");
  const data = await res.json();
  if (!data.enabled) {
    rillikRangeEl.disabled = true;
    rillikBuyEl.disabled = true;
    rillikAmountEl.textContent = "0";
    rillikPriceEl.textContent = "—";
    if (rillikPackEl) rillikPackEl.textContent = "Недоступно";
    return;
  }
  rillikConfig = data;
  allowedRillikAmounts = Array.isArray(data.allowed_amounts)
    ? data.allowed_amounts.map((x) => Number(x)).filter((x) => Number.isFinite(x) && x > 0)
    : [];
  if (allowedRillikAmounts.length === 0) throw new Error("Не удалось загрузить диапазон рилликов");
  rillikRangeEl.min = "0";
  rillikRangeEl.max = String(allowedRillikAmounts.length - 1);
  rillikRangeEl.step = "1";
  rillikRangeEl.value = String(Math.max(0, Number(data.default_index || 0)));
  if (rillikRangeHintEl) {
    rillikRangeHintEl.textContent = String(data.max_amount);
  }
  updateRillikPrice();
}

async function loadServerWidget() {
  if (!serverIpEl || !serverOnlineEl) return;
  try {
    const res = await fetch("/api/server/status");
    if (!res.ok) return;
    const data = await res.json();
    if (data.ip) serverIpEl.textContent = data.ip;
    if (data.online) serverOnlineEl.textContent = `Онлайн: ${data.online}`;
  } catch (_err) {
    // ignore
  }
}

async function loadRecentPurchases() {
  if (!recentPurchasesSectionEl || !recentPurchasesEl) return;
  try {
    const res = await fetch("/api/recent-purchases");
    if (!res.ok) return;
    const data = await res.json();
    if (!data.enabled || !Array.isArray(data.items) || data.items.length === 0) {
      recentPurchasesSectionEl.hidden = true;
      return;
    }
    recentPurchasesSectionEl.hidden = false;
    recentPurchasesEl.innerHTML = "";
    data.items.forEach((item) => {
      const isRillik = String(item.product_title || "").toLowerCase().includes("риллик");
      const feedImage = isRillik ? "/img/rilliks.png" : (item.product_image_url || PRODUCT_IMAGE_URL);
      const card = document.createElement("article");
      card.className = "recent-card";
      card.innerHTML = `
        <img class="recent-card__img" src="${feedImage}" alt="${item.product_title || 'Товар'}">
        <div class="recent-card__title">${item.product_title || "Покупка"}</div>
        <div class="recent-card__nick">${item.nickname || "Игрок"}</div>
      `;
      recentPurchasesEl.appendChild(card);
    });
  } catch (_err) {
    // ignore
  }
}

async function copyServerIp() {
  const ip = serverIpEl?.textContent?.trim();
  if (!ip) return;
  try {
    await navigator.clipboard.writeText(ip);
    showToast("IP скопирован");
  } catch (_err) {
    showToast("Не удалось скопировать IP", true);
  }
}

orderFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (orderAcceptEl && !orderAcceptEl.checked) {
    showToast("Подтверди согласие перед оплатой", true);
    return;
  }
  const nickname = document.getElementById("nickname").value.trim();
  const email = document.getElementById("email").value.trim();
  if (!email) {
    showToast("Укажи email", true);
    return;
  }
  const isRillikOrder = rillikMode || modalProductIdEl.value === "rillik-custom";

  try {
    const url = isRillikOrder ? "/api/order/rilliks" : "/api/order";
    const body = isRillikOrder
      ? { nickname, email, amount: selectedRillik.amount }
      : { nickname, email, product_id: Number(modalProductIdEl.value) };

    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Ошибка создания заказа");
    showToast(`Заказ ${data.order_uid} создан`);
    closeModal();
    window.open(data.payment_url, "_blank", "noopener");
  } catch (err) {
    showToast(err.message, true);
  }
});

document.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", closeModal));
serverIpEl?.addEventListener("click", copyServerIp);
copyIpBtnEl?.addEventListener("click", copyServerIp);
playBtnEl?.addEventListener("click", (e) => {
  e.preventDefault();
  copyServerIp();
});
rillikRangeEl?.addEventListener("input", updateRillikPrice);
rillikBuyEl?.addEventListener("click", () => {
  if (!selectedRillik.amount || !selectedRillik.priceRub) {
    showToast("Риллики недоступны", true);
    return;
  }
  openRillikModal();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModal();
});

Promise.all([loadProducts(), loadRillikConfig(), loadServerWidget(), loadRecentPurchases()]).catch((err) => showToast(err.message, true));
