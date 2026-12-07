(() => {
  const root = "/api/admin/notices";
  const compose = document.querySelector("#notice-compose");
  const form = compose.querySelector("form");
  const check = document.querySelector("#notice-preview");
  const detail = document.querySelector("#notice-detail");
  const fields = form.elements;
  const feedback = form.querySelector("[role=alert]");
  const send = check.querySelector(".s");
  const toggle = () => {
    const campus = fields.kind.value === "campus";
    document.querySelector("#audience").hidden = campus;
    fields.activity_id.required = !campus;
  };
  fields.kind.addEventListener("change", toggle);
  const open = () => { feedback.textContent = ""; toggle(); compose.showModal(); };
  document.getElementById("new-notice").onclick = open;
  if (form.dataset.auto === "1") {
    const url = new URL(location.href);
    url.searchParams.delete("compose");
    history.replaceState(null, "", url);
    open();
  }
  let data, key, uncertain;
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (compose.hasAttribute("aria-busy")) return;
    data = {title:fields.title.value.trim(),body:fields.body.value.trim(),kind:fields.kind.value};
    if (data.kind === "activity") {
      data.activity_id = Number(fields.activity_id.value);
      data.scope = fields.scope.value;
    }
    feedback.textContent = "";
    const unlock = lockDialog(compose, form.querySelector(".s"), "正在核对…");
    try {
      const result = await apiRequest(root+"/preview", data);
      data.preview_token = result.preview_token;
      key = crypto.randomUUID();
      check.querySelector("h3").textContent = data.title;
      check.querySelector("p").textContent = data.body;
      check.querySelector("b").textContent = result.scope+" · "+result.count+" 人";
      check.querySelector("[role=alert]").textContent = "";
      uncertain = false;
      send.textContent = "确认发送";
      check.showModal();
    } catch (error) { feedback.textContent = error.message; }
    finally { unlock(); }
  });
  function show(row) {
    detail.querySelector("h3").textContent = row.title;
    detail.querySelector("small").textContent = (row.activity_title || "校园公告")+" · "+row.sent_at;
    detail.querySelector("p").textContent = row.body;
    detail.querySelector("b").textContent = row.scope+" "+row.count+" 人　已读 "+row.read_count+"　未读 "+row.unread_count;
    detail.showModal();
  }
  send.onclick = async () => {
    if (send.disabled) return;
    const unlock = lockDialog(check, send, uncertain ? "查询中…" : "发送中…");
    try {
      const result = uncertain ? await apiRequest("/api/me/receipts/"+key) : await apiRequest(root,data,"POST",key);
      const row = uncertain ? await apiRequest(root+"/"+result.notice_id) : result;
      check.close();
      compose.close();
      show(row);
      detail.addEventListener("close", () => location.reload(), {once:true});
    } catch (error) {
      unlock();
      if (!error.code || ["SYS01","SYS02","SYS03"].includes(error.code) || uncertain) {
        uncertain = true;
        send.textContent = "重新查询";
        check.querySelector("[role=alert]").textContent = "发送结果暂未确认，请查询发送记录。";
      } else {
        check.close();
        feedback.textContent = error.message;
      }
    }
  };
  document.querySelectorAll("[data-notice]").forEach(button => button.onclick = async () => {
    try { show(await apiRequest(root+"/"+button.dataset.notice)); }
    catch(error) { showFeedback(error.message); }
  });
})();
