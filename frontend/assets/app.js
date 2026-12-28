(() => {
  "use strict";

  const esc = (value) => String(value ?? "").replace(/[&<>'"]/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
  }[char]));

  const formatMoney = (amount, currency = "UZS") => {
    try {
      return new Intl.NumberFormat("uz-UZ", { style: "currency", currency }).format(amount);
    } catch (_) {
      return `${amount} ${currency}`;
    }
  };

  const formatDate = (value) => value ? new Date(value).toLocaleDateString("uz-UZ") : "—";

  function toast(message, kind = "info") {
    const region = document.querySelector("#toast-region") || (() => {
      const node = document.createElement("div");
      node.id = "toast-region";
      node.className = "toast-region";
      document.body.appendChild(node);
      return node;
    })();
    const item = document.createElement("div");
    item.className = `toast toast-${kind}`;
    item.textContent = message;
    region.appendChild(item);
    setTimeout(() => item.remove(), 4200);
  }

  function setBusy(button, busy, busyText = "Yuklanmoqda…") {
    if (!button) return;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.disabled = true;
      button.textContent = busyText;
    } else {
      button.disabled = false;
      button.textContent = button.dataset.originalText || button.textContent;
    }
  }

  function tenantUrl(slug) {
    const host = window.location.hostname;
    const port = window.location.port ? `:${window.location.port}` : "";
    const root = host.split(".").length > 1 ? host.split(".").slice(-2).join(".") : host;
    return `${window.location.protocol}//${slug}.${root}${port}`;
  }

  function showEmpty(target, message = "Hozircha ma’lumot yo‘q.") {
    target.innerHTML = `<div class="empty-state"><span class="empty-icon">✦</span><strong>${esc(message)}</strong><span>Yangi ma’lumot qo‘shilganda shu yerda ko‘rinadi.</span></div>`;
  }

  window.ui = { esc, formatMoney, formatDate, toast, setBusy, tenantUrl, showEmpty };
})();
