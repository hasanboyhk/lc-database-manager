(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const alertBox = (target, message, kind = "error") => { target.innerHTML = message ? `<div class="alert alert-${kind}">${ui.esc(message)}</div>` : ""; };

  document.querySelectorAll("[data-auth-tab]").forEach((tab) => tab.addEventListener("click", () => {
    document.querySelectorAll(".auth-tab").forEach((item) => item.classList.remove("active"));
    document.querySelectorAll(".auth-form").forEach((item) => item.classList.remove("active"));
    tab.classList.add("active");
    $(`#${tab.dataset.authTab}-form`).classList.add("active");
    alertBox($("#auth-alert"), "");
  }));

  $("#register-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.submitter;
    ui.setBusy(button, true, "Yaratilmoqda…");
    try {
      const result = await api.post("/auth/register", {
        slug: $("#tenant-slug").value.trim().toLowerCase(),
        tenant_name: $("#tenant-name").value.trim(),
        username: $("#owner-username").value.trim(),
        email: $("#owner-email").value.trim() || null,
        password: $("#owner-password").value,
      });
      ui.toast("Markaz muvaffaqiyatli yaratildi.", "success");
      window.setTimeout(() => { window.location.href = ui.tenantUrl(result.tenant.slug); }, 500);
    } catch (error) {
      alertBox($("#auth-alert"), error.message);
    } finally { ui.setBusy(button, false); }
  });

  async function loginSuperadmin() {
    const button = $("#superadmin-form button[type=submit]");
    ui.setBusy(button, true, "Tekshirilmoqda…");
    try {
      await api.post("/auth/superadmin/login", { username: $("#superadmin-username").value.trim(), password: $("#superadmin-password").value });
      showSuperadmin();
    } catch (error) { alertBox($("#auth-alert"), error.message); }
    finally { ui.setBusy(button, false); }
  }

  $("#superadmin-form").addEventListener("submit", (event) => { event.preventDefault(); loginSuperadmin(); });
  $("#bootstrap-button").addEventListener("click", async () => {
    const button = $("#bootstrap-button"); ui.setBusy(button, true, "Yaratilmoqda…");
    try {
      await api.post("/auth/superadmin/bootstrap", {
        username: $("#superadmin-username").value.trim(), password: $("#superadmin-password").value,
        email: null,
      }, { "X-Platform-Admin-Key": $("#platform-key").value });
      ui.toast("Superadmin yaratildi. Dashboard ochilmoqda.", "success"); showSuperadmin();
    } catch (error) { alertBox($("#auth-alert"), error.message); }
    finally { ui.setBusy(button, false); }
  });

  async function showSuperadmin() {
    $("#onboarding-view").hidden = true; $("#superadmin-view").hidden = false;
    await loadTenants();
  }
  async function loadTenants() {
    try {
      const tenants = await api.get("/superadmin/tenants");
      const list = $("#tenant-list");
      if (!tenants.length) { ui.showEmpty(list, "Markazlar topilmadi."); return; }
      list.innerHTML = tenants.map((tenant) => `<button class="tenant-choice" data-tenant-id="${tenant.id}" data-tenant-name="${ui.esc(tenant.name)}"><strong>${ui.esc(tenant.name)}</strong><small>${ui.esc(tenant.slug)} · #${tenant.id}</small></button>`).join("");
      list.querySelectorAll(".tenant-choice").forEach((item) => item.addEventListener("click", () => selectTenant(item, tenants)));
      selectTenant(list.querySelector(".tenant-choice"), tenants);
    } catch (error) { alertBox($("#superadmin-alert"), error.message); }
  }
  async function selectTenant(button, tenants) {
    document.querySelectorAll(".tenant-choice").forEach((item) => item.classList.remove("active")); button.classList.add("active");
    const id = button.dataset.tenantId; const tenant = tenants.find((item) => String(item.id) === id); $("#tenant-detail-title").textContent = tenant.name;
    try {
      const [students, groups, payments, attendance] = await Promise.all(["students", "groups", "payments", "attendance"].map((type) => api.get(`/superadmin/tenants/${id}/${type}`)));
      $("#tenant-detail").innerHTML = `<div class="cards"><div class="stat-card"><div class="stat-top">O‘quvchilar</div><b class="stat-value">${students.length}</b></div><div class="stat-card"><div class="stat-top">Guruhlar</div><b class="stat-value">${groups.length}</b></div><div class="stat-card"><div class="stat-top">To‘lovlar</div><b class="stat-value">${payments.length}</b></div><div class="stat-card"><div class="stat-top">Davomat</div><b class="stat-value">${attendance.length}</b></div></div><h3>So‘nggi o‘quvchilar</h3><table><thead><tr><th>Ism</th><th>Telefon</th><th>Holat</th></tr></thead><tbody>${students.slice(0, 8).map((s) => `<tr><td>${ui.esc(s.first_name)} ${ui.esc(s.last_name)}</td><td>${ui.esc(s.phone)}</td><td><span class="badge ${s.is_active ? "badge-green" : "badge-red"}">${s.is_active ? "Faol" : "Nofaol"}</span></td></tr>`).join("")}</tbody></table>`;
    } catch (error) { alertBox($("#superadmin-alert"), error.message); }
  }
  $("#refresh-tenants").addEventListener("click", loadTenants);
  $("#superadmin-logout").addEventListener("click", async () => { try { await api.post("/auth/superadmin/logout"); } finally { window.location.reload(); } });
})();
