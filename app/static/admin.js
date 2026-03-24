const dashboardEl = document.getElementById("admin-dashboard");
const createFormEl = document.getElementById("product-create-form");
const statsEl = document.getElementById("admin-stats");
const searchEl = document.getElementById("admin-search");
const editModalEl = document.getElementById("admin-edit-modal");
const editFormEl = document.getElementById("admin-edit-form");
const recentPurchasesEl = document.getElementById("admin-recent-purchases");
const forumUsersEl = document.getElementById("admin-forum-users");

let dashboardData = null;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function calcFinalPrice(priceRub, productDiscount, globalDiscount) {
  const total = Math.max(0, Math.min(95, Number(productDiscount || 0) + Number(globalDiscount || 0)));
  return Math.max(1, Math.round(Number(priceRub) * (100 - total) / 100));
}

function mapGrantStatus(status) {
  const value = String(status || "").toLowerCase();
  const ru = {
    pending: "В ожидании",
    processing: "Обрабатывается",
    delivered: "Выдано",
    delivery_failed: "Ошибка выдачи",
    failed: "Ошибка",
    paid: "Оплачено",
    cancelled: "Отменено",
  };
  return ru[value] || status || "—";
}

function renderStats(data) {
  if (!statsEl) return;
  const totalProducts = data.products.length;
  const pending = data.grants.filter((g) => g.status === "pending").length;
  const delivered = data.grants.filter((g) => g.status === "delivered").length;
  const failed = data.grants.filter((g) => g.status === "delivery_failed" || g.status === "failed").length;
  const totalEarned = Number(data.total_earned_rub || 0);
  statsEl.innerHTML = `
    <article class="admin-stat"><div class="admin-stat__label">Товаров</div><div class="admin-stat__value">${totalProducts}</div></article>
    <article class="admin-stat"><div class="admin-stat__label">Глобальная скидка</div><div class="admin-stat__value">${data.global_discount_percent}%</div></article>
    <article class="admin-stat"><div class="admin-stat__label">Очередь (ожидают)</div><div class="admin-stat__value">${pending}</div></article>
    <article class="admin-stat"><div class="admin-stat__label">Выдано / Ошибки</div><div class="admin-stat__value">${delivered} / ${failed}</div></article>
    <article class="admin-stat"><div class="admin-stat__label">Заработано всего</div><div class="admin-stat__value">${totalEarned} ₽</div></article>
  `;
}

function openEditModal(product) {
  if (!editFormEl || !editModalEl) return;
  document.getElementById("edit-id").value = String(product.id);
  document.getElementById("edit-category").value = product.category || "Привилегии";
  document.getElementById("edit-title").value = product.title || "";
  document.getElementById("edit-description").value = product.description || "";
  document.getElementById("edit-price").value = String(product.price_rub || 1);
  document.getElementById("edit-discount").value = String(product.discount_percent || 0);
  document.getElementById("edit-command").value = product.command_template || "";
  document.getElementById("edit-image").value = product.image_url || "";
  document.getElementById("edit-online").checked = Boolean(product.requires_online);
  editModalEl.classList.add("open");
  editModalEl.setAttribute("aria-hidden", "false");
}

function closeEditModal() {
  if (!editModalEl) return;
  editModalEl.classList.remove("open");
  editModalEl.setAttribute("aria-hidden", "true");
}

function renderTables(data, search = "") {
  if (!dashboardEl) return;
  const query = search.trim().toLowerCase();
  const filteredProducts = !query
    ? data.products
    : data.products.filter((p) =>
        String(p.title || "").toLowerCase().includes(query) ||
        String(p.category || "").toLowerCase().includes(query)
      );

  const productRows = filteredProducts
    .map(
      (p) => `
      <tr>
        <td>${p.id}</td>
        <td>${escapeHtml(p.category || "Привилегии")}</td>
        <td>${escapeHtml(p.title)}</td>
        <td>${p.price_rub} ₽</td>
        <td>${calcFinalPrice(p.price_rub, p.discount_percent, data.global_discount_percent)} ₽</td>
        <td>${p.discount_percent}%</td>
        <td>${p.requires_online ? "Да" : "Нет"}</td>
        <td>
          <form class="mini-form" method="post" action="/api/admin/products/${p.id}/discount">
            <input type="number" name="discount_percent" min="0" max="95" value="${p.discount_percent}">
            <button type="submit">OK</button>
          </form>
        </td>
        <td><button class="admin-btn admin-btn--small js-edit-product" type="button" data-id="${p.id}">Изменить</button></td>
        <td>
          <form method="post" action="/api/admin/products/${p.id}/delete" onsubmit="return confirm('Удалить товар ${escapeHtml(p.title)}?')">
            <button type="submit">Удалить</button>
          </form>
        </td>
      </tr>
    `
    )
    .join("");

  const grantRows = data.grants
    .map((x) => {
      const rawStatus = String(x.status || "").toLowerCase();
      const canCancel = !["delivered", "cancelled"].includes(rawStatus);
      const cancelBtn = canCancel
        ? `<form method="post" action="/api/admin/grants/${x.id}/cancel" onsubmit="return confirm('Остановить выдачу #${x.id}?')"><button type="submit">Остановить</button></form>`
        : "—";
      return `
        <tr>
          <td>${x.id}</td>
          <td>${escapeHtml(x.nickname || "—")}</td>
          <td><span class="status-tag">${escapeHtml(mapGrantStatus(x.status))}</span></td>
          <td>${escapeHtml(x.source || "—")}</td>
          <td>${escapeHtml(x.created_at || "—")}</td>
          <td>${escapeHtml(x.last_error || "—")}</td>
          <td>${cancelBtn}</td>
        </tr>
      `;
    })
    .join("");

  dashboardEl.innerHTML = `
    <div class="admin-table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID</th><th>Категория</th><th>Название</th><th>Цена</th><th>Цена со скидкой</th><th>Скидка</th><th>Нужен онлайн</th><th>Изм. скидку</th><th>Ред.</th><th>Действие</th>
          </tr>
        </thead>
        <tbody>${productRows || '<tr><td colspan="10">Ничего не найдено</td></tr>'}</tbody>
      </table>
    </div>
    <h3 class="admin-subtitle">Последние выдачи</h3>
    <div class="admin-table-wrap">
      <table>
        <thead>
          <tr><th>ID</th><th>Ник</th><th>Статус</th><th>Источник</th><th>Создано</th><th>Ошибка</th><th>Действие</th></tr>
        </thead>
        <tbody>${grantRows || '<tr><td colspan="7">Пока нет данных</td></tr>'}</tbody>
      </table>
    </div>
  `;

  dashboardEl.querySelectorAll(".js-edit-product").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.getAttribute("data-id"));
      const product = (dashboardData?.products || []).find((p) => Number(p.id) === id);
      if (product) openEditModal(product);
    });
  });
}

function renderRecentPurchases(data) {
  if (!recentPurchasesEl) return;
  const rows = (data.recent_purchases || [])
    .map(
      (p) => `
      <tr>
        <td>${p.id}</td>
        <td>${escapeHtml(p.nickname || "—")}</td>
        <td>${escapeHtml(p.product_title || "—")}</td>
        <td>${Number(p.amount_rub || 0)} ₽</td>
        <td>${escapeHtml(p.source || "—")}</td>
        <td>${escapeHtml(p.created_at || "—")}</td>
        <td>
          <form method="post" action="/api/admin/recent-purchases/${p.id}/delete" onsubmit="return confirm('Удалить запись #${p.id}?')">
            <button type="submit">Удалить</button>
          </form>
        </td>
      </tr>
    `
    )
    .join("");
  recentPurchasesEl.innerHTML = `
    <div class="admin-table-wrap">
      <table>
        <thead>
          <tr><th>ID</th><th>Ник</th><th>Покупка</th><th>Сумма</th><th>Источник</th><th>Дата</th><th>Действие</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="7">Пока нет записей</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

function renderForumUsers(data) {
  if (!forumUsersEl) return;
  const rows = (data.forum_users || [])
    .map(
      (u) => `
      <tr>
        <td>${u.id}</td>
        <td>${escapeHtml(u.username)}</td>
        <td>${escapeHtml(u.role)}</td>
        <td>${escapeHtml(u.created_at || "—")}</td>
        <td>
          <form class="mini-form" method="post" action="/api/admin/forum-users/${u.id}/set-role">
            <select name="role">
              <option value="user" ${u.role === "user" ? "selected" : ""}>user</option>
              <option value="moderator" ${u.role === "moderator" ? "selected" : ""}>moderator</option>
            </select>
            <button type="submit">Сохранить</button>
          </form>
        </td>
      </tr>
    `
    )
    .join("");
  forumUsersEl.innerHTML = `
    <div class="admin-table-wrap">
      <table>
        <thead>
          <tr><th>ID</th><th>Ник</th><th>Роль</th><th>Создан</th><th>Изменить роль</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="5">Пользователи форума ещё не регистрировались</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

async function loadDashboard() {
  if (!dashboardEl) return;
  const res = await fetch("/api/admin/dashboard");
  if (!res.ok) {
    dashboardEl.innerHTML = "<p>Не удалось загрузить админ-данные</p>";
    return;
  }
  dashboardData = await res.json();
  renderStats(dashboardData);
  renderTables(dashboardData, searchEl?.value || "");
  renderRecentPurchases(dashboardData);
  renderForumUsers(dashboardData);
  const globalDiscountInput = document.querySelector('form[action="/api/admin/settings/global-discount"] input[name="discount_percent"]');
  if (globalDiscountInput) globalDiscountInput.value = String(dashboardData.global_discount_percent);
  const recentEnabledInput = document.getElementById("recent-enabled");
  const recentLimitInput = document.getElementById("recent-limit");
  const forumCooldownInput = document.getElementById("forum-cooldown-hours");
  if (recentEnabledInput) recentEnabledInput.checked = Boolean(dashboardData.recent_purchases_enabled);
  if (recentLimitInput) recentLimitInput.value = String(dashboardData.recent_purchases_limit || 8);
  if (forumCooldownInput) forumCooldownInput.value = String(dashboardData.forum_ticket_cooldown_hours || 3);
}

createFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(createFormEl);
  const payload = {
    category: formData.get("category"),
    title: formData.get("title"),
    description: formData.get("description"),
    price_rub: Number(formData.get("price_rub")),
    command_template: formData.get("command_template"),
    image_url: formData.get("image_url") || null,
    discount_percent: Number(formData.get("discount_percent") || 0),
    requires_online: formData.get("requires_online") === "on",
  };
  const res = await fetch("/api/admin/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    createFormEl.reset();
    await loadDashboard();
  } else {
    alert("Не удалось создать товар");
  }
});

editFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(editFormEl);
  const id = Number(formData.get("id"));
  const payload = {
    category: formData.get("category"),
    title: formData.get("title"),
    description: formData.get("description"),
    price_rub: Number(formData.get("price_rub")),
    command_template: formData.get("command_template"),
    image_url: formData.get("image_url") || null,
    discount_percent: Number(formData.get("discount_percent") || 0),
    requires_online: formData.get("requires_online") === "on",
  };
  const res = await fetch(`/api/admin/products/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    alert("Не удалось сохранить изменения");
    return;
  }
  closeEditModal();
  await loadDashboard();
});

searchEl?.addEventListener("input", () => {
  if (!dashboardData) return;
  renderTables(dashboardData, searchEl.value || "");
});

document.querySelectorAll("[data-admin-close]").forEach((el) => {
  el.addEventListener("click", closeEditModal);
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeEditModal();
});

loadDashboard();
