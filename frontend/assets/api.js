(() => {
  "use strict";

  const API_BASE = window.APP_CONFIG?.apiBase || "";

  async function request(path, options = {}) {
    const config = { ...options, credentials: "include", headers: { ...(options.headers || {}) } };
    if (config.body && typeof config.body !== "string") {
      config.headers["Content-Type"] = "application/json";
      config.body = JSON.stringify(config.body);
    }
    const response = await fetch(`${API_BASE}${path}`, config);
    const type = response.headers.get("content-type") || "";
    const payload = type.includes("application/json") ? await response.json() : null;
    if (!response.ok) {
      const message = payload?.detail || `So'rov bajarilmadi (${response.status}).`;
      const error = new Error(message);
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  window.api = {
    get: (path) => request(path),
    post: (path, body, headers = {}) => request(path, { method: "POST", body, headers }),
    patch: (path, body) => request(path, { method: "PATCH", body }),
    delete: (path) => request(path, { method: "DELETE" }),
    request,
  };
})();
