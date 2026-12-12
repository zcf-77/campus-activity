(() => {
  const register = document.querySelector("[data-register]");
  const conflicts = document.getElementById("registration-conflict");
  const confirm = document.getElementById("confirm-register");
  const withdraw = document.getElementById("withdraw-dialog");
  const remove = document.getElementById("confirm-withdraw");
  const notice = document.getElementById("event-notice");
  let preview;

  function recover(error) {
    if (error.code !== "AUTH01") refreshPage(error.message);
  }
  async function enroll(confirmed) {
    const body = {preview_token:preview.preview_token};
    if (confirmed) body.confirmed = true;
    const action = register.dataset.hold ? "/waitlist/" + register.dataset.hold + "/confirm" : "/registrations";
    await apiRequest("/api/activities/" + register.dataset.register + action, body);
    refreshPage("报名成功");
  }
  register?.addEventListener("click", async () => {
    register.disabled = true;
    try {
      preview = await apiRequest("/api/activities/" + register.dataset.register + "/registration-preview",
        register.dataset.hold ? {wait_id: Number(register.dataset.hold)} : {});
      if (!preview.conflicts.length) {
        await enroll(false);
        return;
      }
      const list = conflicts.querySelector(".hint");
      list.replaceChildren();
      for (const item of preview.conflicts) {
        const line = document.createElement("p");
        line.textContent = item.title + "　" + item.start_time + " 至 " + item.end_time;
        list.append(line);
      }
      register.disabled = false;
      register.focus();
      conflicts.showModal();
    } catch (error) {
      recover(error);
    }
  });
  confirm?.addEventListener("click", async () => {
    lockDialog(conflicts, confirm, "报名中…");
    try {
      await enroll(true);
    } catch (error) {
      recover(error);
    }
  });

  for (const button of document.querySelectorAll("[data-queue]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        const row = await apiRequest(button.dataset.queue, {});
        refreshPage(row.state === "left" ? "已退出候补" : "已加入候补");
      } catch (error) {
        recover(error);
      }
    });
  }

  for (const button of document.querySelectorAll("[data-withdraw]")) {
    button.addEventListener("click", () => {
      withdraw.querySelector("h3").textContent = button.dataset.title;
      withdraw.querySelector("p").textContent = button.dataset.start + " 开始";
      withdraw.querySelector(".hint").textContent = button.dataset.closed === "1"
        ? "取消后立即释放名额。报名已截止，无法重新报名。"
        : "取消后立即释放名额。报名截止前仍可重新报名，原名额不保留。";
      remove.dataset.url = button.dataset.withdraw;
      withdraw.showModal();
    });
  }
  remove?.addEventListener("click", async () => {
    lockDialog(withdraw, remove, "取消中…");
    try {
      await apiRequest(remove.dataset.url, {});
      refreshPage("已取消报名");
    } catch (error) {
      recover(error);
    }
  });

  for (const button of document.querySelectorAll("[data-read]")) {
    button.addEventListener("click", async () => {
      notice.querySelector("h3").textContent = button.querySelector("b").textContent;
      notice.querySelector("p").textContent = button.querySelector("template").content.textContent;
      notice.querySelector("[role=alert]").textContent = "";
      notice.dataset.current = button.dataset.read;
      notice.showModal();
      try {
        await apiRequest("/api/me/messages/" + button.dataset.read + "/read", {});
        document.dispatchEvent(new Event("inbox:changed"));
      } catch (error) {
        if (notice.dataset.current === button.dataset.read) {
          notice.querySelector("[role=alert]").textContent = "未能标为已读，请重新打开。";
        }
      }
    });
  }
})();
