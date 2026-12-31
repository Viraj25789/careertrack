/* CareerTrack — Shared Frontend Helpers (CSRF, Toasts, XSS Escaping, Theme, Modal) */

const CT = {
  getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) return meta.content;
    const match = document.cookie.match(/(?:^|;\s*)careertrack_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  },

  escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  safeHref(url) {
    if (!url) return "";
    const trimmed = String(url).trim();
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    if (trimmed.startsWith("/")) return trimmed;
    return "";
  },

  formatDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
      if (isNaN(d.getTime())) return iso;
      return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
    } catch {
      return iso;
    }
  },

  formatDateTime(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      if (isNaN(d.getTime())) return iso;
      return d.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  },

  statusBadge(status) {
    const s = (status || "applied").toLowerCase();
    return `<span class="ct-badge ct-badge-${CT.escapeHtml(s)}">${CT.escapeHtml(s)}</span>`;
  },

  priorityBadge(priority) {
    const p = (priority || "Medium").toLowerCase();
    const cls = p === "high" ? "bg-danger-subtle text-danger" : p === "low" ? "bg-secondary-subtle text-secondary" : "bg-warning-subtle text-warning-emphasis";
    return `<span class="badge rounded-pill ${cls}">${CT.escapeHtml(priority)}</span>`;
  },

  async apiFetch(url, options = {}) {
    const opts = { ...options };
    opts.headers = { ...(opts.headers || {}) };
    opts.credentials = "same-origin";

    const method = (opts.method || "GET").toUpperCase();
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      const csrf = CT.getCsrfToken();
      if (csrf) opts.headers["X-CSRF-Token"] = csrf;
    }
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== "string") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    if (!opts.headers["Accept"]) {
      opts.headers["Accept"] = "application/json";
    }

    const res = await fetch(url, opts);
    if (res.status === 401 && !url.includes("/auth/login")) {
      window.location.href = "/login";
      throw new Error("Please sign in to continue.");
    }
    if (res.status === 204) return null;

    let data = null;
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      data = await res.json();
    } else {
      data = { detail: await res.text() };
    }

    if (!res.ok) {
      let message = "Request failed. Please check your input.";
      if (data && data.detail) {
        if (typeof data.detail === "string") message = data.detail;
        else if (Array.isArray(data.detail) && data.detail[0]?.msg) message = data.detail[0].msg;
      }
      throw new Error(message);
    }
    return data;
  },

  toast(message, type = "success") {
    const container = document.getElementById("ctToastContainer");
    if (!container) return;
    const iconMap = {
      success: "bi-check-circle-fill text-success",
      danger: "bi-exclamation-circle-fill text-danger",
      warning: "bi-exclamation-triangle-fill text-warning",
      info: "bi-info-circle-fill text-primary",
    };
    const el = document.createElement("div");
    el.className = "toast show align-items-center border shadow-sm mb-2";
    el.setAttribute("role", "alert");
    el.style.background = "var(--ct-surface)";
    el.style.color = "var(--ct-text)";
    el.innerHTML = `
      <div class="d-flex">
        <div class="toast-body d-flex align-items-center gap-2">
          <i class="bi ${iconMap[type] || iconMap.info}"></i>
          <span>${CT.escapeHtml(message)}</span>
        </div>
        <button type="button" class="btn-close me-2 m-auto" aria-label="Close"></button>
      </div>`;
    el.querySelector(".btn-close").addEventListener("click", () => el.remove());
    container.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  },

  confirm(message, title = "Confirm Action", confirmLabel = "Confirm", danger = true) {
    return new Promise((resolve) => {
      const modalEl = document.getElementById("ctConfirmModal");
      if (!modalEl) {
        resolve(window.confirm(message));
        return;
      }
      modalEl.querySelector("#ctConfirmTitle").textContent = title;
      modalEl.querySelector("#ctConfirmMessage").textContent = message;
      const okBtn = modalEl.querySelector("#ctConfirmOkBtn");
      okBtn.textContent = confirmLabel;
      okBtn.className = `btn ${danger ? "btn-danger" : "btn-ct-primary"}`;

      const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
      let settled = false;

      const onOk = () => {
        settled = true;
        cleanup();
        modal.hide();
        resolve(true);
      };
      const onHide = () => {
        cleanup();
        if (!settled) resolve(false);
      };
      const cleanup = () => {
        okBtn.removeEventListener("click", onOk);
        modalEl.removeEventListener("hidden.bs.modal", onHide);
      };
      okBtn.addEventListener("click", onOk);
      modalEl.addEventListener("hidden.bs.modal", onHide);
      modal.show();
    });
  },

  initTheme() {
    const saved = localStorage.getItem("ct_theme") || "light";
    document.documentElement.setAttribute("data-bs-theme", saved);
    CT._updateThemeIcon(saved);
  },

  toggleTheme() {
    const current = document.documentElement.getAttribute("data-bs-theme") || "light";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-bs-theme", next);
    localStorage.setItem("ct_theme", next);
    CT._updateThemeIcon(next);
    window.dispatchEvent(new CustomEvent("ct:theme-changed", { detail: next }));
  },

  _updateThemeIcon(theme) {
    document.querySelectorAll(".js-theme-icon").forEach((icon) => {
      icon.classList.remove("bi-sun-fill", "bi-moon-stars-fill");
      icon.classList.add(theme === "dark" ? "bi-sun-fill" : "bi-moon-stars-fill");
    });
  },

  async logout() {
    try {
      await CT.apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Redirect even if cookie was already cleared
    }
    window.location.href = "/login";
  },
};

document.addEventListener("DOMContentLoaded", () => {
  CT.initTheme();

  // Sidebar mobile toggle
  const sidebar = document.getElementById("ctSidebar");
  const backdrop = document.getElementById("ctSidebarBackdrop");
  const toggleBtn = document.getElementById("ctSidebarToggle");
  if (toggleBtn && sidebar && backdrop) {
    const toggle = () => {
      sidebar.classList.toggle("show");
      backdrop.classList.toggle("show");
    };
    toggleBtn.addEventListener("click", toggle);
    backdrop.addEventListener("click", toggle);
  }

  document.querySelectorAll(".js-theme-toggle").forEach((btn) => {
    btn.addEventListener("click", () => CT.toggleTheme());
  });
  document.querySelectorAll(".js-logout-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      CT.logout();
    });
  });
});
