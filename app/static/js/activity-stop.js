(() => {
  const dialog = document.getElementById("stop-dialog");
  const reason = document.getElementById("stop-reason");
  const confirm = document.getElementById("stop-confirm");
  const error = document.getElementById("stop-error");
  const warning = document.getElementById("stop-warning");
  let current, token, requestKey;
  document.querySelectorAll("[data-stop]").forEach(button => {
    button.addEventListener("click", () => {
      current = button.dataset;
      token = null;
      requestKey = crypto.randomUUID();
      reason.value = "";
      reason.readOnly = false;
      error.textContent = "";
      const draft = current.stop === "draft";
      document.getElementById("stop-label").hidden = draft;
      document.getElementById("stop-dialog-title").textContent = draft ? "删除草稿" : "取消整场活动";
      document.getElementById("stop-title").textContent = current.title;
      warning.textContent = draft ? "删除后无法恢复。" :
        "将通知 " + current.count + " 位已报名学生及本场候补学生。取消后停止报名、签到和结算，无法恢复。";
      confirm.textContent = draft ? "确认删除" : "核对通知范围";
      dialog.showModal();
      if (!draft) reason.focus();
    });
  });
  confirm.addEventListener("click", async () => {
    const {id, version, stop} = current;
    const path = "/api/admin/activities/" + id;
    const data = {version: Number(version)};
    error.textContent = "";
    if (stop !== "draft" && !reason.value.trim()) {
      reason.focus();
      error.textContent = "请填写取消原因";
      return;
    }
    const unlock = lockDialog(dialog, confirm, "处理中…");
    reason.readOnly = true;
    try {
      if (stop === "draft") {
        await apiRequest(path, data, "DELETE", requestKey);
        if (location.pathname === "/admin/activities") refreshPage("草稿已删除");
        else location.replace("/admin/activities");
      } else if (!token) {
        data.reason = reason.value.trim();
        const result = await apiRequest(path + "/cancel-preview", data);
        token = result.preview_token;
        warning.textContent = "确认后通知 " + result.affected_count + " 位学生（报名 " + result.registered +
          " 人、候补 " + (result.affected_count - result.registered) + " 人），立即取消活动并释放留位。";
        unlock();
        confirm.textContent = "确认取消活动";
        confirm.focus();
      } else {
        await apiRequest(path + "/cancel", {...data, reason: reason.value.trim(), preview_token: token},
                         "POST", requestKey);
        refreshPage("活动已取消");
      }
    } catch (failure) {
      unlock();
      if (failure.code === "AUTH01") return;
      if (!failure.code || failure.code === "SYS02" || failure.code === "REV01") {
        dialog.close();
        refreshPage(failure.message);
        return;
      }
      reason.readOnly = false;
      token = null;
      if (stop !== "draft") confirm.textContent = "重新核对通知范围";
      error.textContent = failure.message;
    }
  });
})();
