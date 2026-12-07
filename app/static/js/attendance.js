(() => {
  const select = document.getElementById("attendance-select");
  select?.addEventListener("change", () => select.form.requestSubmit());
  const button = document.querySelector("[data-display]");
  const roster = document.getElementById("roster");
  const path = roster?.dataset.attendance || button?.dataset.display.replace(/code$/, "attendance");
  if (!path) return;
  const dialog = document.getElementById("display-dialog");
  const project = dialog?.querySelector("[data-project]");
  const output = dialog?.querySelector("output");
  const parse = value => Date.parse(value.replace(" ", "T") + "+08:00");
  let now = parse(document.body.dataset.serverTime);
  let base = 0;
  let start, end, ticker;
  let checked = Number(roster?.dataset.checked);
  let registered = Number(roster?.dataset.registered);
  let refreshNeeded = false;
  let fetching = false;
  function tick() {
    if (!dialog?.open) return;
    const current = now + performance.now() - base;
    if (current >= end) {
      refreshNeeded = true;
      dialog.close();
      return;
    }
    const before = current < start;
    const seconds = Math.ceil(((before ? start : end) - current) / 1000);
    const clock = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
    dialog.querySelector("[data-window]").textContent = before ? "尚未开放" : "签到中";
    dialog.querySelector("[data-countdown]").textContent = (before ? "距离开放 " : "距离截止 ") + clock;
  }
  button?.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const data = await apiRequest(button.dataset.display);
      start = parse(data.checkin_start);
      end = parse(data.checkin_end);
      if (now + performance.now() - base >= end) return refreshPage();
      output.textContent = data.checkin_code;
      button.disabled = false;
      button.focus();
      dialog.showModal();
      tick();
      clearInterval(ticker);
      ticker = setInterval(tick, 1000);
      await poll();
    } catch (error) {
      button.disabled = false;
      if (error.code !== "AUTH01") showFeedback(error.message);
    }
  });
  function stopProjecting() {
    dialog.classList.remove("projecting");
    project.textContent = "全屏展示";
    if (document.fullscreenElement === document.documentElement) document.exitFullscreen().catch(() => {});
  }
  project?.addEventListener("click", () => {
    if (dialog.classList.contains("projecting")) {
      dialog.close();
      return;
    }
    dialog.classList.add("projecting");
    project.textContent = "退出展示";
    if (document.fullscreenEnabled) {
      document.documentElement.requestFullscreen().catch(() => {
        project.title = "当前浏览器不允许全屏，已切换为窗口展示";
      });
    }
  });
  document.addEventListener("fullscreenchange", () => {
    if (dialog?.open && dialog.classList.contains("projecting") && !document.fullscreenElement) {
      dialog.close();
    }
  });
  dialog?.addEventListener("close", () => {
    clearInterval(ticker);
    stopProjecting();
    output.textContent = "";
    if (refreshNeeded) refreshPage();
  });
  async function poll() {
    if (fetching || document.hidden || (!dialog?.open && !roster)) return;
    if (document.querySelector("dialog[open]:not(#display-dialog)")) return;
    fetching = true;
    try {
      const data = await apiRequest(path + "?full_screen=1");
      now = parse(data.now);
      base = performance.now();
      start = parse(data.checkin_start);
      end = parse(data.checkin_end);
      const changed = Number.isFinite(checked) && (checked !== data.checked || registered !== data.registered);
      checked = data.checked;
      registered = data.registered;
      refreshNeeded ||= changed || data.status === "cancelled";
      if (dialog?.open) {
        dialog.querySelector("[data-checked]").textContent = "已签到 " + checked + " / " + registered + " 人";
        if (data.status === "cancelled") dialog.close();
        else tick();
      } else if (refreshNeeded && !document.querySelector("dialog[open], #roster :focus")) {
        refreshPage();
      }
    } catch (error) {
      dialog?.close();
      if (error.code !== "AUTH01") showFeedback(error.message);
    } finally {
      fetching = false;
    }
  }
  if (button || roster?.dataset.live === "1") {
    setInterval(poll, 10000);
    document.addEventListener("visibilitychange", poll);
  }
})();

(() => {
  const roster = document.getElementById("roster");
  if (!roster) return;
  const activityPath = roster.dataset.attendance.replace(/attendance$/, "");
  const exportButton = document.querySelector("[data-export-roster]");
  exportButton?.addEventListener("click", async () => {
    const query = new URLSearchParams(location.search);
    exportButton.disabled = true;
    try {
      await downloadExport(activityPath + "export", {
        type: "roster", state: query.get("state") || "active", q: query.get("q") || ""
      });
    } catch (error) {
      if (error.code !== "AUTH01") showFeedback(error.message);
    } finally {
      exportButton.disabled = false;
    }
  });

  const modal = document.getElementById("manual-dialog");
  if (!modal) return;
  const confirm = document.getElementById("manual-confirm");
  const reason = document.getElementById("manual-reason");
  const error = document.getElementById("manual-error");
  let registrationId;
  for (const opener of document.querySelectorAll("[data-manual]")) {
    opener.addEventListener("click", () => {
      registrationId = Number(opener.dataset.manual);
      document.getElementById("manual-name").textContent = opener.dataset.name + "　" + opener.dataset.number;
      reason.value = "";
      reason.readOnly = false;
      error.textContent = "";
      modal.showModal();
      reason.focus();
    });
  }
  reason.addEventListener("input", () => { error.textContent = ""; });
  confirm.addEventListener("click", async () => {
    const note = reason.value.trim();
    if (!note) {
      error.textContent = "请填写补签原因";
      reason.focus();
      return;
    }
    const unlock = lockDialog(modal, confirm, "补签中…");
    reason.readOnly = true;
    try {
      const result = await apiRequest(activityPath + "checkins", {
        registration_id: registrationId, reason: note
      });
      refreshPage((result.replayed ? "已保留首次签到记录　" : "补签成功　") + result.checked_at);
    } catch (failure) {
      if (failure.code === "AUTH01") return;
      if (failure.code !== "CHK07") {
        refreshPage(failure.message);
        return;
      }
      unlock();
      error.textContent = failure.message;
      reason.readOnly = false;
      reason.focus();
    }
  });
})();
