// ============================================================
//  main.js — RetinaGuard Global JS
//  Sidebar toggle, general UI utilities
// ============================================================

// ── CSRF: attach the token to every same-origin state-changing fetch ──
// Flask-WTF's CSRFProtect rejects POST/PUT/PATCH/DELETE without it.
(function () {
  const meta = document.querySelector('meta[name="csrf-token"]');
  if (!meta || !window.fetch) return;
  const token = meta.getAttribute("content");
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    init = init || {};
    const method = (init.method || "GET").toUpperCase();
    const url = new URL(typeof input === "string" ? input : input.url, window.location.href);
    if (!["GET", "HEAD", "OPTIONS"].includes(method) && url.origin === window.location.origin) {
      const headers = new Headers(init.headers || {});
      headers.set("X-CSRFToken", token);
      init.headers = headers;
    }
    return origFetch(input, init);
  };
})();

document.addEventListener("DOMContentLoaded", function () {

  // ── Sidebar mobile toggle ──────────────────────────────────
  const toggle  = document.getElementById("sidebar-toggle");
  const sidebar = document.getElementById("sidebar");

  if (toggle && sidebar) {
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));

    // Close when clicking outside on mobile
    document.addEventListener("click", (e) => {
      if (window.innerWidth < 992 &&
          sidebar.classList.contains("open") &&
          !sidebar.contains(e.target) &&
          e.target !== toggle) {
        sidebar.classList.remove("open");
      }
    });
  }

  // ── Auto-dismiss flash alerts ─────────────────────────────
  document.querySelectorAll(".alert-dismissible").forEach((alert) => {
    setTimeout(() => {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      if (bsAlert) bsAlert.close();
    }, 5000);
  });

  // ── Animate cards on load ─────────────────────────────────
  document.querySelectorAll(".rg-stat-card, .rg-card, .rg-scan-card").forEach((el, i) => {
    el.style.animationDelay = `${i * 40}ms`;
    el.classList.add("rg-animate");
  });

});
