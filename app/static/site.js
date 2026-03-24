function showGlobalCopyToast(message, isError = false) {
  let toast = document.getElementById("global-copy-toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "global-copy-toast";
    toast.className = "toast";
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.className = `toast show${isError ? " error" : ""}`;
  setTimeout(() => {
    toast.className = "toast";
  }, 2500);
}

function syncTopbarHeightVar() {
  const topbar = document.querySelector(".topbar");
  if (!topbar) return;
  const h = topbar.offsetHeight || 74;
  document.documentElement.style.setProperty("--topbar-height", `${h}px`);
}

function buildMobileMenu() {
  const topbarWrap = document.querySelector(".topbar__wrap");
  const menu = document.querySelector(".menu");
  if (!topbarWrap || !menu || document.querySelector(".mobile-menu-toggle")) return;

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "mobile-menu-toggle";
  toggle.setAttribute("aria-label", "Открыть меню");
  toggle.innerHTML = "<span></span><span></span><span></span>";
  topbarWrap.appendChild(toggle);

  const overlay = document.createElement("div");
  overlay.className = "mobile-drawer-overlay";
  const drawer = document.createElement("aside");
  drawer.className = "mobile-drawer";
  const navLinks = Array.from(menu.querySelectorAll("a"))
    .map((a) => `<a href="${a.getAttribute("href")}">${a.textContent || ""}</a>`)
    .join("");
  const playLink = document.querySelector(".top-actions .play-btn");
  drawer.innerHTML = `
    ${navLinks}
    ${playLink ? `<a class="mobile-play" href="${playLink.getAttribute("href")}">${playLink.textContent || "Играть"}</a>` : ""}
  `;

  function closeMenu() {
    document.body.classList.remove("mobile-menu-open");
  }
  function openMenu() {
    document.body.classList.add("mobile-menu-open");
  }
  toggle.addEventListener("click", () => {
    if (document.body.classList.contains("mobile-menu-open")) closeMenu();
    else openMenu();
  });
  overlay.addEventListener("click", closeMenu);
  drawer.querySelectorAll("a").forEach((a) => a.addEventListener("click", closeMenu));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeMenu();
  });

  document.body.appendChild(overlay);
  document.body.appendChild(drawer);
}

async function copyIpText(ip) {
  try {
    await navigator.clipboard.writeText(ip);
    showGlobalCopyToast("IP скопирован");
  } catch (_err) {
    showGlobalCopyToast("Не удалось скопировать IP", true);
  }
}

document.querySelectorAll("[data-copy-ip]").forEach((el) => {
  el.addEventListener("click", () => {
    const ip = (el.getAttribute("data-ip") || el.textContent || "").replace("IP:", "").trim();
    if (!ip) return;
    copyIpText(ip);
  });
});

buildMobileMenu();
syncTopbarHeightVar();
window.addEventListener("resize", syncTopbarHeightVar);
