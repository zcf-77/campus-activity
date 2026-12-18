(() => {
  const dialog = document.getElementById("settlement-dialog");
  if (!dialog) return;
  const confirm = dialog.querySelector("[data-testid=points-confirm]");
  const download = document.getElementById("export-batch");
  let control, preview, key;

  function render(data) {
    const paid = data.status === "settled";
    document.getElementById("settlement-dialog-title").textContent = paid ? "发放明细" : "确认结算积分";
    document.getElementById("batch-title").textContent = control.dataset.title;
    document.getElementById("batch-origin").textContent = paid
      ? (data.settled_by || "经办人未登记") + "　" + data.settled_at : "有效报名 " + data.registered + " 人";
    for (const item of dialog.querySelectorAll("[data-value]")) {
      const name = item.dataset.value;
      item.textContent = data[name] + (name === "count" ? " 人" : " 分");
    }
    document.getElementById("batch-summary").textContent =
      "现场 " + data.onsite + " 人　补签 " + data.manual + " 人　未签到 " + data.absent + " 人";
    const list = dialog.querySelector("ol");
    list.replaceChildren();
    for (const member of data.members) {
      const item = document.createElement("li");
      item.className = "list";
      const person = document.createElement("div");
      person.className = "grow";
      person.style.overflowWrap = "anywhere";
      person.textContent = member.name + "　" + (member.student_no || member.account);
      const meta = document.createElement("p");
      meta.textContent = (member.method === "manual" ? "补签" : "现场") + "　" + member.checked_at;
      person.append(meta);
      const amount = document.createElement("b");
      amount.textContent = member.amount + " 分";
      item.append(person, amount);
      list.append(item);
    }
    if (data.adjustments.length) {
      const summary = document.getElementById("batch-summary");
      const amount = data.adjustment_total;
      const line = document.createElement("p");
      line.textContent = "原发 " + data.total + " 分　调整 " + (amount>0?"+":"") + amount + " 分　净额 " + data.net_total + " 分";
      summary.append(line);
      for (const item of data.adjustments) {
        const row = document.createElement("li");
        row.className = "list";
        const who = document.createElement("div");
        who.className = "grow";
        who.textContent = item.name + "　" + item.student_no;
        const link = document.createElement("a");
        link.href = "/admin/reviews?id=" + item.ticket_id;
        link.textContent = "申诉 #" + item.ticket_id + " · " + item.credited_at;
        link.style.display = "block";
        who.append(link);
        const delta = document.createElement("b");
        delta.textContent = (item.amount > 0 ? "+" : "") + item.amount + " 分";
        row.append(who,delta);
        list.append(row);
      }
    }
    const details = dialog.querySelector("details");
    details.hidden = !data.count && !data.adjustments.length;
    details.open = false;
    dialog.querySelector("[data-empty]").hidden = !!data.count || paid;
    confirm.hidden = paid;
    confirm.textContent = data.count ? "确认结算" : "完成零人结算";
    download.hidden = !paid || details.hidden;
    dialog.querySelector(".actions [data-close]").textContent = paid ? "关闭" : "取消";
  }

  async function open(button) {
    if (control?.disabled || dialog.open) return;
    control = button;
    control.disabled = true;
    try {
      preview = await apiRequest(button.dataset.preview);
      key = crypto.randomUUID();
      render(preview);
      control.disabled = false;
      control.textContent = preview.status === "settled" ? "发放明细" :
        control.closest("table") ? "核对结算" : "结算积分";
      document.getElementById("feedback").hidden = true;
      control.focus();
      dialog.showModal();
    } catch (error) {
      control.disabled = false;
      if (error.code !== "AUTH01") showFeedback(error.message);
    }
  }
  for (const button of document.querySelectorAll("[data-preview]")) {
    button.addEventListener("click", () => open(button));
  }

  function success() {
    if (location.pathname === "/admin/settlements") {
      location.replace("/admin/settlements?status=settled&activity_id=" + control.dataset.id);
    } else refreshPage();
  }
  confirm.addEventListener("click", async () => {
    if (confirm.disabled || preview.status === "settled" || !dialog.open) return;
    const path = control.dataset.preview;
    const unlock = lockDialog(dialog, confirm, "结算中…");
    const pending = setTimeout(() => { confirm.textContent = "核实中…"; }, 10000);
    try {
      await apiRequest(path, {preview_token: preview.preview_token}, "POST", key);
      success();
    } catch (error) {
      if (error.code === "AUTH01") return;
      if (error.code === "SYS02" || !error.code) {
        confirm.textContent = "核实中…";
        try {
          const data = await apiRequest(path);
          if (data.status === "settled") return success();
        } catch (lookup) {
          if (lookup.code === "AUTH01") return;
        }
        control.textContent = "重新查询";
        showFeedback("结算结果尚未确认，请重新查询。");
      } else showFeedback(error.message);
      unlock();
      dialog.close();
      control.focus();
    } finally {
      clearTimeout(pending);
    }
  });
  download.addEventListener("click", async () => {
    dialog.close();
    try {
      await downloadExport("/api/admin/activities/" + control.dataset.id + "/export", {type: "points"});
    } catch (error) {
      if (error.code !== "AUTH01") showFeedback(error.message);
    }
  });
  document.getElementById("export-ledger")?.addEventListener("click", async () => {
    const query = new URLSearchParams(location.search);
    const data = {};
    for (const name of ["activity_id", "from_date", "to_date"]) {
      if (query.get(name)) data[name] = name === "activity_id" ? Number(query.get(name)) : query.get(name);
    }
    try {
      await downloadExport("/api/admin/settlements/export", data);
    } catch (error) {
      if (error.code !== "AUTH01") showFeedback(error.message);
    }
  });
})();
