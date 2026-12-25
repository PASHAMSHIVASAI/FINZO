(function () {
  window.FINZO = window.FINZO || {};

  window.FINZO.formatMoney = function (amount, symbol) {
    const curr = symbol || document.body.dataset.currency || "₹";
    const num = Number(amount || 0);
    const sign = num < 0 ? "-" : "";
    const abs = Math.abs(num);
    const hasFraction = Math.abs(abs - Math.round(abs)) > 0.001;
    const locale = curr === "₹" ? "en-IN" : "en-US";
    const formatted = abs.toLocaleString(locale, {
      minimumFractionDigits: hasFraction ? 2 : 0,
      maximumFractionDigits: hasFraction ? 2 : 0,
    });
    return `${sign}${curr}${formatted}`;
  };

  window.FINZO.escapeHtml = function (str) {
    const div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  };

  // Mobile sidebar drawer
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const menuBtn = document.getElementById("mobileMenuBtn");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
  }

  if (menuBtn && sidebar && backdrop) {
    menuBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", closeSidebar);
  }

  // Modal helpers
  window.FINZO.openModal = function (id) {
    const el = document.getElementById(id);
    if (el) el.classList.add("open");
  };

  window.FINZO.closeModal = function (id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove("open");
  };

  document.addEventListener("click", (e) => {
    if (e.target.classList && e.target.classList.contains("modal-overlay")) {
      e.target.classList.remove("open");
    }
  });
})();
