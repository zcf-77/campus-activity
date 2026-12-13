(() => {
  const form = document.getElementById("system-settings");
  const error = document.getElementById("settings-error");

  async function send(button, path, body, method, message) {
    button.disabled = true;
    error.textContent = "";
    try {
      await apiRequest(path, body, method);
      refreshPage(message);
    } catch (e) {
      if (e.code !== "AUTH01") error.textContent = e.errors?.term_end || e.message;
      button.disabled = false;
    }
  }

  form?.addEventListener("submit", event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    if (data.term_start >= data.term_end) {
      error.textContent = "结束日期须晚于开始日期";
      form.elements.term_end.focus();
      return;
    }
    data.version = Number(form.dataset.version);
    data.demo = form.elements.demo.checked;
    send(form.querySelector("button"), "/api/admin/settings", data, "PATCH", "设置已保存");
  });
  for (const item of document.querySelectorAll("[data-retry]")) {
    item.addEventListener("click", () =>
      send(item, "/api/admin/jobs/" + item.dataset.retry + "/retry", {}, "POST", "已提交重试"));
  }
})();
