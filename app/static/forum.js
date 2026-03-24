const forumSectionsEl = document.getElementById("forum-sections");
const forumTicketsListEl = document.getElementById("forum-tickets-list");
const forumRightPanelEl = document.getElementById("forum-right-panel");
const forumListTitleEl = document.getElementById("forum-list-title");
const forumStatusFilterEl = document.getElementById("forum-status-filter");
const forumCreateBtnEl = document.getElementById("forum-create-btn");
const forumAccountBtnEl = document.getElementById("forum-account-btn");
const toastEl = document.getElementById("toast");

const authModalEl = document.getElementById("forum-auth-modal");
const authFormEl = document.getElementById("forum-auth-form");
const authUsernameEl = document.getElementById("forum-auth-username");
const authPasswordEl = document.getElementById("forum-auth-password");
const logoutBtnEl = document.getElementById("forum-logout-btn");
const authTabEls = document.querySelectorAll(".forum-auth-tab");

const FORM_TEMPLATES = {
  "complaint-admin": {
    title: "ФОРМА ПОДАЧИ ЖАЛОБЫ НА ПЕРСОНАЛ",
    fields: ["Ник нарушителя", "Ваш ник", "Суть нарушения", "Доказательства"],
  },
  "complaint-player": {
    title: "ФОРМА ПОДАЧИ ЖАЛОБЫ НА ИГРОКА",
    fields: ["Ник нарушителя", "Ваш ник", "Суть нарушения", "Доказательства"],
  },
  "complaint-anticheat": {
    title: "ФОРМА ПОДАЧИ ЖАЛОБЫ НА АНТИЧИТ",
    fields: ["Ваш ник", "Суть нарушения", "Доказательства"],
  },
  bugs: {
    title: "ФОРМА ПОДАЧИ БАГОВ",
    fields: ["Ваш ник", "Суть бага", "Доказательства"],
  },
  support: {
    title: "Форма обращения в поддержку",
    fields: ["Ваш ник", "Категория проблемы", "Подробное описание", "Что уже пробовали сделать", "Скриншоты/чек при оплате"],
  },
  "apply-helper": {
    title: "👩‍⚕️ ФОРМА ПОДАЧИ НА ХЕЛПЕРА",
    rules: [
      "Подать заявку можно будет с 13 лет, возрасты ниже - отказ",
      "Если у вас нет микрофона, то моментальный отказ",
      "Если вы не указывайте ни одного контактного данного: моментальный отказ",
      "Если часовой пояс сильно отличается от времени сервера, то отказ",
    ],
    fields: [
      "Ваше настоящее имя, никнейм на сервере",
      "Ваши контактные данные (любые)",
      "Ваш возраст",
      "Часовой пояс (МСК+3)",
      "Как давно узнали о сервере",
      "На каких проектах были до этого сервера (должность важна)",
      "Изучили правила сервера? (да/нет)",
      "Есть ли у вас микрофон для обзвона (да/нет)",
      "О себе (30+ слов)",
      "Почему мы должны брать именно вас (50+ слов)",
    ],
    footer: ["Обязательно прочитайте правила!", "КД 2 ДНЯ"],
  },
  "apply-youtube": {
    title: "ФОРМА ПОДАЧИ ЗАЯВКИ НА ЮТ",
    rules: ["Если ваш канал меньше 10 подписчиков - моментальный отказ", "Если не предоставили контактные данные - моментальный отказ"],
    fields: ["Ваш ник", "Ссылка на канал", "Контактные данные"],
  },
  "apply-tiktok": {
    title: "ФОРМА ПОДАЧИ ЗАЯВКИ НА ТИК ТОК",
    rules: [
      "Если ваш канал меньше 50 подписчиков - моментальный отказ",
      "Если не предоставили контактные данные - моментальный отказ",
      "Просмотры минимум 100",
    ],
    fields: ["Ваш ник", "Ссылка на канал", "Контактные данные"],
  },
};

const state = {
  bootstrap: null,
  currentSection: "all",
  currentStatus: "all",
  authMode: "login",
  openedTicketId: null,
};

function showToast(message, isError = false) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.className = `toast show${isError ? " error" : ""}`;
  setTimeout(() => {
    toastEl.className = "toast";
  }, 3200);
}

async function api(url, options = {}) {
  const res = await fetch(url, options);
  let data = {};
  try {
    data = await res.json();
  } catch (_e) {
    data = {};
  }
  if (!res.ok) throw new Error(data.detail || "Ошибка запроса");
  return data;
}

function getSectionBySlug(slug) {
  return (state.bootstrap?.sections || []).find((x) => x.slug === slug) || null;
}

function getCurrentUser() {
  return state.bootstrap?.current_user || null;
}

function isModerator() {
  return Boolean(state.bootstrap?.is_moderator);
}

function updateAccountButton() {
  if (!forumAccountBtnEl) return;
  const user = getCurrentUser();
  forumAccountBtnEl.textContent = user ? `@${user.username}` : "Войти";
}

function setAuthMode(mode) {
  state.authMode = mode === "register" ? "register" : "login";
  authTabEls.forEach((el) => {
    const active = el.getAttribute("data-auth-mode") === state.authMode;
    el.classList.toggle("active", active);
  });
}

function openAuthModal() {
  if (!authModalEl) return;
  authModalEl.classList.add("open");
  authModalEl.setAttribute("aria-hidden", "false");
  const user = getCurrentUser();
  if (logoutBtnEl) logoutBtnEl.classList.toggle("forum-hidden", !user);
}

function closeAuthModal() {
  if (!authModalEl) return;
  authModalEl.classList.remove("open");
  authModalEl.setAttribute("aria-hidden", "true");
}

function renderSections() {
  if (!forumSectionsEl) return;
  const grouped = {};
  (state.bootstrap?.sections || []).forEach((section) => {
    if (!grouped[section.group]) grouped[section.group] = [];
    grouped[section.group].push(section);
  });

  const groupsHtml = Object.entries(grouped)
    .map(([groupName, items]) => {
      const rows = items
        .map(
          (s) => `
          <button type="button" class="forum-section-btn ${state.currentSection === s.slug ? "active" : ""}" data-section="${s.slug}">
            ${s.title}
          </button>
        `
        )
        .join("");
      return `
        <div class="forum-section-group">
          <div class="forum-section-group__title">${groupName}</div>
          ${rows}
        </div>
      `;
    })
    .join("");

  forumSectionsEl.innerHTML = `
    <button type="button" class="forum-section-btn ${state.currentSection === "all" ? "active" : ""}" data-section="all">Все заявки</button>
    ${groupsHtml}
  `;

  forumSectionsEl.querySelectorAll("[data-section]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.currentSection = btn.getAttribute("data-section") || "all";
      state.currentStatus = "all";
      state.openedTicketId = null;
      renderSections();
      updateListHeader();
      await loadTickets();
      renderPinnedOrHint();
    });
  });
}

function renderStatusFilter() {
  if (!forumStatusFilterEl) return;
  const options = ["<option value=\"all\">Все теги</option>"]
    .concat((state.bootstrap?.status_tags || []).map((tag) => `<option value="${tag}">${tag}</option>`))
    .join("");
  forumStatusFilterEl.innerHTML = options;
  forumStatusFilterEl.value = state.currentStatus;
}

function updateListHeader() {
  if (!forumListTitleEl) return;
  if (state.currentSection === "all") {
    forumListTitleEl.textContent = "Все заявки";
    return;
  }
  const section = getSectionBySlug(state.currentSection);
  forumListTitleEl.textContent = section ? section.title : "Заявки";
}

function getTemplateForSection(sectionSlug) {
  return FORM_TEMPLATES[sectionSlug] || null;
}

function buildTemplateBody(sectionSlug) {
  const tpl = getTemplateForSection(sectionSlug);
  if (!tpl) return "";
  return tpl.fields.map((field, idx) => `${idx + 1}. ${field}:`).join("\n");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderTemplateBox(tpl) {
  const rules = (tpl.rules || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("");
  const fields = tpl.fields.map((f, i) => `<p><strong>${i + 1}.</strong> ${escapeHtml(f)}</p>`).join("");
  const footer = (tpl.footer || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("");
  return `
    <div class="forum-template-card">
      <div class="forum-template-card__title">${escapeHtml(tpl.title)}</div>
      ${rules ? `<ul class="forum-template-card__rules">${rules}</ul>` : ""}
      <div class="forum-template-card__fields">${fields}</div>
      ${footer ? `<ul class="forum-template-card__footer">${footer}</ul>` : ""}
    </div>
  `;
}

async function uploadForumImage(file) {
  const fd = new FormData();
  fd.append("image", file);
  const res = await fetch("/api/forum/upload-image", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Не удалось загрузить изображение");
  return data.url;
}

function renderPinnedCard(sectionSlug) {
  if (!sectionSlug || sectionSlug === "all") return "";
  const section = getSectionBySlug(sectionSlug);
  const tpl = getTemplateForSection(sectionSlug);
  if (!section || !tpl) return "";
  return `
    <article class="forum-ticket forum-ticket--pinned" data-pinned-section="${sectionSlug}">
      <div class="forum-ticket__top">
        <h4>Форма подачи: ${section.title}</h4>
        <span class="status-tag">Закреплено</span>
      </div>
      <p>Открой этот пункт перед публикацией: модератор проверяет заявку по этой форме.</p>
    </article>
  `;
}

function renderPinnedOrHint() {
  const sectionSlug = state.currentSection;
  const section = getSectionBySlug(sectionSlug);
  const tpl = section ? getTemplateForSection(section.slug) : null;
  if (!forumRightPanelEl) return;
  if (!section || !tpl) {
    forumRightPanelEl.innerHTML = `
      <h3>Выбери заявку</h3>
      <p>Открой тикет слева или нажми "Создать заявку".</p>
    `;
    return;
  }
  forumRightPanelEl.innerHTML = `
    ${renderTemplateBox(tpl)}
    <button type="button" class="admin-btn" id="forum-create-in-section">Создать заявку в этом разделе</button>
  `;
  document.getElementById("forum-create-in-section")?.addEventListener("click", () => {
    if (!getCurrentUser()) {
      openAuthModal();
      showToast("Нужен вход в аккаунт форума", true);
      return;
    }
    renderCreateForm(section.slug);
  });
}

function renderTickets(items) {
  if (!forumTicketsListEl) return;
  const pinned = renderPinnedCard(state.currentSection);
  const cards = items
    .map(
      (t) => `
      <article class="forum-ticket ${state.openedTicketId === t.id ? "active" : ""}" data-ticket-id="${t.id}">
        <div class="forum-ticket__top">
          <h4>${t.title}</h4>
          <span class="status-tag">${t.status_tag}</span>
        </div>
        <p>${t.author_username} • сообщений: ${t.messages_count || 1}</p>
      </article>
    `
    )
    .join("");
  forumTicketsListEl.innerHTML = `${pinned}${cards || "<p>Пока нет заявок в этом разделе.</p>"}`;

  forumTicketsListEl.querySelectorAll("[data-ticket-id]").forEach((el) => {
    el.addEventListener("click", async () => {
      const id = Number(el.getAttribute("data-ticket-id"));
      if (!id) return;
      state.openedTicketId = id;
      renderTickets(items);
      await openTicket(id);
    });
  });

  forumTicketsListEl.querySelectorAll("[data-pinned-section]").forEach((el) => {
    el.addEventListener("click", () => {
      renderPinnedOrHint();
    });
  });
}

async function loadTickets() {
  const params = new URLSearchParams();
  params.set("section", state.currentSection);
  params.set("status", state.currentStatus);
  const data = await api(`/api/forum/tickets?${params.toString()}`);
  renderTickets(data.items || []);
}

function renderCreateForm(defaultSection) {
  if (!forumRightPanelEl) return;
  const user = getCurrentUser();
  if (!user) {
    openAuthModal();
    return;
  }
  const sections = state.bootstrap?.sections || [];
  const startSlug = defaultSection && defaultSection !== "all" ? defaultSection : sections[0]?.slug;
  const sectionOptions = sections
    .map((s) => `<option value="${s.slug}" ${s.slug === startSlug ? "selected" : ""}>${s.title}</option>`)
    .join("");
  forumRightPanelEl.innerHTML = `
    <h3>Создание заявки</h3>
    <form id="forum-create-form" class="forum-form">
      <label>Раздел
        <select id="forum-create-section">${sectionOptions}</select>
      </label>
      <div id="forum-create-template" class="forum-rule-box"></div>
      <label>Заголовок
        <input type="text" id="forum-create-title" minlength="5" maxlength="140" required>
      </label>
      <label>Описание
        <textarea id="forum-create-body" minlength="10" maxlength="6000" rows="11" required></textarea>
      </label>
      <label>Прикрепить изображение (необязательно)
        <input type="file" id="forum-create-image" accept="image/*">
      </label>
      <div id="forum-create-upload-status" class="forum-upload-status">Файл не выбран</div>
      <button type="submit" class="admin-btn">Опубликовать заявку</button>
    </form>
  `;
  const sectionSelect = document.getElementById("forum-create-section");
  const templateBox = document.getElementById("forum-create-template");
  const bodyEl = document.getElementById("forum-create-body");
  function updateTemplate() {
    const slug = sectionSelect?.value;
    const tpl = getTemplateForSection(slug);
    if (!tpl || !templateBox || !bodyEl) return;
    templateBox.innerHTML = renderTemplateBox(tpl);
    if (!bodyEl.value.trim()) bodyEl.value = buildTemplateBody(slug);
  }
  sectionSelect?.addEventListener("change", updateTemplate);
  updateTemplate();

  document.getElementById("forum-create-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      let attachmentUrl = null;
      const fileInput = document.getElementById("forum-create-image");
      const statusEl = document.getElementById("forum-create-upload-status");
      const file = fileInput?.files?.[0];
      if (file) {
        if (statusEl) statusEl.textContent = "Загрузка изображения...";
        attachmentUrl = await uploadForumImage(file);
        if (statusEl) statusEl.textContent = "Изображение загружено";
      }
      await api("/api/forum/tickets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          section_slug: sectionSelect?.value,
          title: document.getElementById("forum-create-title")?.value || "",
          body: document.getElementById("forum-create-body")?.value || "",
          attachment_url: attachmentUrl,
        }),
      });
      showToast("Заявка отправлена на проверку");
      state.currentSection = sectionSelect?.value || "all";
      state.currentStatus = "all";
      renderSections();
      updateListHeader();
      await loadTickets();
      renderPinnedOrHint();
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

function canWriteToTicket(ticket) {
  const user = getCurrentUser();
  if (!user) return false;
  if (isModerator()) return true;
  if (Number(ticket.author_user_id) !== Number(user.id)) return false;
  return Number(ticket.is_closed) !== 1;
}

function renderModeration(ticket) {
  if (!isModerator()) return "";
  const tags = (state.bootstrap?.status_tags || [])
    .map((tag) => `<option value="${tag}" ${tag === ticket.status_tag ? "selected" : ""}>${tag}</option>`)
    .join("");
  return `
    <div class="forum-mod-actions">
      <h4>Модерация</h4>
      <form id="forum-set-tag-form" class="mini-form">
        <select id="forum-set-tag">${tags}</select>
        <button type="submit">Поставить тег</button>
      </form>
      <div class="forum-mod-actions__buttons">
        <button type="button" id="forum-close-ticket">Закрыть</button>
        <button type="button" id="forum-delete-ticket">Удалить</button>
      </div>
    </div>
  `;
}

async function openTicket(ticketId) {
  if (!forumRightPanelEl) return;
  try {
    const data = await api(`/api/forum/tickets/${ticketId}`);
    const { ticket, messages } = data;
    forumRightPanelEl.innerHTML = `
      <div class="forum-ticket-view">
        <h3>${ticket.title}</h3>
        <p class="forum-ticket-view__meta">${ticket.author_username} • ${ticket.created_at} • ${ticket.status_tag}</p>
        <div class="forum-message-list">
          ${messages
            .map(
              (m) => `
            <article class="forum-message ${m.author_role === "moderator" ? "moderator" : ""}">
              <div class="forum-message__head">${m.author_username} • ${m.created_at}</div>
              <div class="forum-message__body">${String(m.body).replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll("\n", "<br>")}</div>
              ${m.attachment_url ? `<a class="forum-message__image-link" href="${m.attachment_url}" target="_blank" rel="noopener"><img class="forum-message__image" src="${m.attachment_url}" alt="Вложение"></a>` : ""}
            </article>
          `
            )
            .join("")}
        </div>
        ${renderModeration(ticket)}
        ${
          canWriteToTicket(ticket)
            ? `
            <form id="forum-message-form" class="forum-form">
              <label>Ответ
                <textarea id="forum-message-body" minlength="1" maxlength="4000" rows="4" required></textarea>
              </label>
              <label>Прикрепить изображение (необязательно)
                <input type="file" id="forum-message-image" accept="image/*">
              </label>
              <div id="forum-message-upload-status" class="forum-upload-status">Файл не выбран</div>
              <button type="submit" class="admin-btn">Отправить</button>
            </form>
          `
            : "<p>Писать в тикет может только автор и модерация. Закрытый тикет для автора недоступен для новых сообщений.</p>"
        }
      </div>
    `;

    document.getElementById("forum-message-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = document.getElementById("forum-message-body")?.value || "";
      try {
        let attachmentUrl = null;
        const fileInput = document.getElementById("forum-message-image");
        const statusEl = document.getElementById("forum-message-upload-status");
        const file = fileInput?.files?.[0];
        if (file) {
          if (statusEl) statusEl.textContent = "Загрузка изображения...";
          attachmentUrl = await uploadForumImage(file);
          if (statusEl) statusEl.textContent = "Изображение загружено";
        }
        await api(`/api/forum/tickets/${ticketId}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ body, attachment_url: attachmentUrl }),
        });
        await openTicket(ticketId);
        await loadTickets();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("forum-set-tag-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const tag = document.getElementById("forum-set-tag")?.value || "";
      try {
        await api(`/api/forum/tickets/${ticketId}/moderate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "set_tag", status_tag: tag }),
        });
        await openTicket(ticketId);
        await loadTickets();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("forum-close-ticket")?.addEventListener("click", async () => {
      try {
        await api(`/api/forum/tickets/${ticketId}/moderate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "close" }),
        });
        await openTicket(ticketId);
        await loadTickets();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("forum-delete-ticket")?.addEventListener("click", async () => {
      if (!confirm("Удалить тикет без возможности восстановления?")) return;
      try {
        await api(`/api/forum/tickets/${ticketId}/moderate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "delete" }),
        });
        state.openedTicketId = null;
        renderPinnedOrHint();
        await loadTickets();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  } catch (err) {
    showToast(err.message, true);
  }
}

async function boot() {
  try {
    state.bootstrap = await api("/api/forum/bootstrap");
    updateAccountButton();
    renderSections();
    renderStatusFilter();
    updateListHeader();
    await loadTickets();
    renderPinnedOrHint();
  } catch (err) {
    showToast(err.message, true);
  }
}

forumStatusFilterEl?.addEventListener("change", async () => {
  state.currentStatus = forumStatusFilterEl.value || "all";
  await loadTickets();
});

forumCreateBtnEl?.addEventListener("click", () => {
  if (!getCurrentUser()) {
    openAuthModal();
    showToast("Сначала войди в аккаунт форума", true);
    return;
  }
  renderCreateForm(state.currentSection);
});

forumAccountBtnEl?.addEventListener("click", () => {
  openAuthModal();
});

authTabEls.forEach((el) => {
  el.addEventListener("click", () => setAuthMode(el.getAttribute("data-auth-mode")));
});

authFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const endpoint = state.authMode === "register" ? "/api/forum/auth/register" : "/api/forum/auth/login";
  try {
    await api(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: authUsernameEl?.value || "",
        password: authPasswordEl?.value || "",
      }),
    });
    state.bootstrap = await api("/api/forum/bootstrap");
    updateAccountButton();
    closeAuthModal();
    showToast(state.authMode === "register" ? "Аккаунт создан" : "Вход выполнен");
  } catch (err) {
    showToast(err.message, true);
  }
});

logoutBtnEl?.addEventListener("click", async () => {
  try {
    await api("/api/forum/auth/logout", { method: "POST" });
    state.bootstrap = await api("/api/forum/bootstrap");
    updateAccountButton();
    closeAuthModal();
    showToast("Вы вышли из аккаунта");
    renderPinnedOrHint();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.querySelectorAll("[data-forum-auth-close]").forEach((el) => {
  el.addEventListener("click", closeAuthModal);
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeAuthModal();
});

setAuthMode("login");
boot();
