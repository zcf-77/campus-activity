(() => {
  const api = "/api/me/messages";
  const bell = document.getElementById("bell-toggle");
  const count = bell.querySelector("span");
  const dialog = document.getElementById("bell-list");
  const items = document.getElementById("bell-items");
  const detail = document.getElementById("bell-content");
  const retry = document.getElementById("bell-retry");
  let timeout;
  let pending = false;
  let refreshAgain = false;
  let stopped = false;

  function updateCount(value) {
    count.textContent = value > 99 ? "99+" : value;
    count.hidden = value === 0;
    bell.setAttribute("aria-label", "消息通知，" + value + " 条未读");
  }

  async function showMessage(id, button) {
    button.disabled = true;
    try {
      const msg = await apiRequest(api + "/" + id);
      if (!dialog.open) return;
      detail.querySelector("h3").textContent = msg.title;
      detail.querySelector("small").textContent = msg.sent_at;
      detail.querySelector("p").textContent = msg.body;
      detail.querySelector("[role=alert]").textContent = "";
      const link = detail.querySelector("a");
      link.hidden = !msg.url;
      if (msg.url) {
        link.href = msg.url;
        link.textContent = msg.url.startsWith("/me/registrations?status=queue") ? "查看候补" : ({"/me/points":"查看积分","/me/tickets":"查看申请","/admin/reviews":"前往审核","/admin/notices":"查看通知"})[msg.url] || "查看活动";
      }
      dialog.close();
      detail.showModal();
      detail.dataset.current = String(id);
      if (!msg.read_at) {
        const result = await apiRequest(api + "/" + id + "/read", {});
        updateCount(result.unread_count);
        document.dispatchEvent(new Event("inbox:changed"));
      }
    } catch (error) {
      if (error.code === "AUTH01") return;
      if (detail.open && detail.dataset.current === String(id)) {
        detail.querySelector("[role=alert]").textContent = "未能标为已读，请返回后重新打开。";
      } else if (dialog.open) items.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }

  function render(messages) {
    items.replaceChildren();
    if (!messages.length) items.textContent = "暂无消息";
    for (const message of messages) {
      const entry = document.createElement("button");
      entry.textContent = message.title;
      entry.disabled = !!message.withdrawn_at;
      entry.classList.toggle("unread", !message.read_at);
      const meta = document.createElement("small");
      meta.textContent = (message.read_at ? "已读" : "未读") + "　" + message.sent_at;
      entry.append(meta);
      entry.addEventListener("click", () => showMessage(message.id, entry));
      items.append(entry);
    }
  }

  async function refresh() {
    clearTimeout(timeout);
    if (document.hidden || stopped) return;
    if (pending) {
      refreshAgain = true;
      return;
    }
    pending = true;
    retry.disabled = true;
    try {
      const data = await apiRequest(api);
      updateCount(data.unread_count);
      render(data.items);
    } catch (error) {
      if (error.code === "AUTH01") stopped = true;
      else items.textContent = "无法更新最近消息，请刷新重试。";
    } finally {
      pending = false;
      retry.disabled = false;
      if (!document.hidden && !stopped) timeout = setTimeout(refresh, refreshAgain ? 0 : 60000);
      refreshAgain = false;
    }
  }
  document.getElementById("bell-back").addEventListener("click", () => {
    detail.close();
    dialog.showModal();
    refresh();
  });
  items.textContent = "加载中…";
  for (const button of [bell, retry]) button.addEventListener("click", refresh);
  document.addEventListener("visibilitychange", refresh);
  document.addEventListener("inbox:changed", refresh);
  refresh();
})();
