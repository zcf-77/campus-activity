(() => {
  const root = "/api/admin/students";
  const el = id => document.getElementById(id);
  const edit = el("student-edit"), info = el("student-info"), confirm = el("student-confirm");
  const batch = el("import-students"), credentials = el("temporary");
  let current, editing, action, token, generation = 0;
  function add(box, label, type = "p") {
    const child = document.createElement(type);
    child.textContent = label;
    box.append(child);
    return child;
  }
  function errorMessage(error) {
    return Object.values(error.errors || {}).find(v => typeof v === "string") || error.message;
  }
  function submit(dialog, handler) {
    const form = dialog.querySelector("form");
    const alert = dialog.querySelector("[role=alert]");
    dialog.addEventListener("close", () => { form.reset(); alert.textContent = ""; });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (dialog.hasAttribute("aria-busy")) return;
      alert.textContent = "";
      const data = new FormData(form);
      const unlock = lockDialog(dialog, form.querySelector(".s"), "处理中…");
      try {
        await handler(data, unlock);
      } catch (error) {
        unlock();
        alert.textContent = errorMessage(error);
        if (error.code === "AUTH03") location.replace("/admin");
      }
    });
  }
  function showSecrets(rows) {
    const box = el("temporary-list");
    box.replaceChildren();
    for (const row of rows) {
      add(box, "账号 " + row.account, "h3");
      add(box, row.temporary_password, "code");
      add(box, "到期 " + row.expires_at);
    }
    if (!rows.length) add(box, "请核对建档结果。若已丢失临时凭据，请逐个重置。");
    credentials.showModal();
  }
  credentials.addEventListener("close", () => {
    el("temporary-list").replaceChildren();
    location.reload();
  });
  function startEdit(row) {
    editing = row;
    edit.querySelector("h2").textContent = row ? "编辑学生" : "新增学生";
    for (const input of edit.querySelectorAll("input")) {
      input.value = row?.[input.name] || "";
      input.disabled = input.name === "student_no" && Boolean(row?.student_no);
    }
    edit.showModal();
  }
  el("new-student").onclick = () => startEdit(null);
  submit(edit, async data => {
    const body = Object.fromEntries(data);
    if (editing) {
      body.version = editing.version;
      await apiRequest(root + "/" + editing.id, body, "PATCH");
      refreshPage("学生资料已保存");
    } else {
      const row = await apiRequest(root, body);
      edit.close();
      showSecrets(row.temporary_password ? [row] : []);
    }
  });

  async function history(tab, page = 1) {
    const key = ++generation;
    const box = el("student-content");
    box.replaceChildren();
    for (const b of info.querySelectorAll("[data-tab]")) b.classList.toggle("active", b.dataset.tab === tab);
    if (tab === "profile") {
      for (const [k, label] of Object.entries({account:"账号",student_no:"学号",college:"学院",major:"专业",class_name:"班级",entry_year:"入学年份"})) {
        add(box, label + "　" + (current[k] || "未登记")).className = "list";
      }
      return;
    }
    add(box, "正在加载…");
    try {
      const result = await apiRequest(root + "/" + current.id + "?tab=" + tab + "&page=" + page);
      if (key !== generation) return;
      box.replaceChildren();
      for (const row of result.items) {
        const item = add(box,"","div");
        item.className = "list";
        add(item,row.title,"b");
        if (tab === "points") add(item,row.credited_at + "　+" + row.amount + " 分");
        else add(item,row.start_at + "　" + (row.withdrawn_at ? "已退出" : row.status === "cancelled" ?
          "活动已取消" : row.checked_at ? "签到 " + row.checked_at : "报名 " + row.registered_at));
      }
      if (!result.total) add(box,"暂无记录");
      if (page > 1) add(box,"上一页","button").onclick = () => history(tab, page - 1);
      if (page*20 < result.total) add(box,"下一页","button").onclick = () => history(tab, page + 1);
    } catch (error) { box.textContent = error.message; }
  }
  for (const b of info.querySelectorAll("[data-tab]")) b.onclick = () => history(b.dataset.tab);
  document.querySelectorAll(".student-rows button").forEach(b => b.onclick = async () => {
    try {
      current = await apiRequest(root + "/" + (b.dataset.info || b.dataset.edit));
      if (b.dataset.edit) return startEdit(current);
      info.querySelector("h3").textContent = current.name + " · " + current.account;
      el("switch-status").textContent = current.enabled ? "停用" : "启用";
      history("profile");
      info.showModal();
    } catch (error) { showFeedback(error.message); }
  });
  info.querySelector("[data-edit]").onclick = () => startEdit(current);
  function ask(title, path, body, lines) {
    action = {path,body};
    confirm.querySelector("h2").textContent = title;
    const box = el("confirm-what");
    box.replaceChildren();
    add(box, current.name + " · " + current.account, "h3");
    lines.forEach(line => add(box,line));
    confirm.showModal();
  }
  el("reset").onclick = () => ask("重置密码", "reset-password", {version:current.version},
    ["旧密码和登录会话将立即失效。新临时凭据有效期 24 小时。"]);
  el("switch-status").onclick = async () => {
    try {
      const body = {enabled:!current.enabled, version:current.version};
      const result = await apiRequest(root+"/"+current.id+"/status-preview", body);
      body.preview_token = result.preview_token;
      const lines = body.enabled ? ["启用后须重新登录。"] :
        ["未开场报名 " + result.pending.length + " 场，将取消这些报名并释放候补和留位。",...result.pending.map(a => a.title+" · "+a.start_at)];
      ask(body.enabled ? "启用账号" : "停用账号", "status", body, lines);
    } catch(error) { el("student-content").textContent = error.message; }
  };
  submit(confirm, async () => {
    const row = await apiRequest(root+"/"+current.id+"/"+action.path, action.body);
    if (action.path === "status") return refreshPage("账号状态已更新");
    confirm.close();
    info.close();
    showSecrets(row.temporary_password ? [row] : []);
  });

  const summary = el("import-result");
  function clear() {
    token = null;
    batch.querySelector(".s").textContent = "预览";
    summary.replaceChildren();
  }
  batch.addEventListener("close", clear);
  batch.querySelector("input").onchange = clear;
  submit(batch, async (data, unlock) => {
    try {
      if (!token) {
        const result = await apiRequest(root + "/import-preview", data);
        unlock();
        token = result.preview_token;
        batch.querySelector(".s").textContent = "确认导入";
        summary.replaceChildren();
        add(summary,"共 " + result.count + " 人，请在 10 分钟内核对并确认。");
        result.items.forEach(row => add(summary,[row.student_no,row.name,row.college,row.major,row.class_name,row.entry_year,row.email].filter(Boolean).join(" · ")));
      } else {
        data.set("preview_token",token);
        const result = await apiRequest(root + "/import",data);
        batch.close();
        showSecrets(result.credentials);
      }
    } catch(error) {
      unlock();
      clear();
      for (const item of error.errors?.rows || []) add(summary,"第 "+item.row+" 行 · "+item.field+" · "+item.message);
      throw error;
    }
  });
})();
