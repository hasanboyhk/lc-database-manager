(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  $("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.submitter;
    ui.setBusy(button, true, "Tekshirilmoqda…");
    try {
      await api.post("/auth/login", { username: $("#username").value.trim(), password: $("#password").value });
      window.location.href = "./";
    } catch (error) {
      $("#auth-alert").innerHTML = `<div class="alert alert-error">${ui.esc(error.message)}</div>`;
    } finally { ui.setBusy(button, false); }
  });
})();
