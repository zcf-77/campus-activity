function newRequestKey() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, n => n.toString(16).padStart(2, "0")).join("");
}

async function apiRequest(path, body, method = "POST", key = newRequestKey()) {
  const options = {signal: AbortSignal.timeout(10000), headers: {Accept: "application/json"}, cache: "no-store"};
  if (body !== undefined) {
    options.method = method;
    options.headers["Idempotency-Key"] = key;
    if (!(body instanceof FormData)) options.headers["Content-Type"] = "application/json";
    options.headers["X-CSRF-Token"] = document.querySelector('meta[name="csrf-token"]').content;
    options.body = body instanceof FormData ? body : JSON.stringify(body);
  }
  let response;
  let result;
  try {
    response = await fetch(path, options);
    result = await response.json();
  } catch {
    if (body !== undefined && !path.endsWith("preview") && !path.endsWith("/password")) {
      try {
        const lookup = await fetch("/api/me/receipts/" + encodeURIComponent(key),
          {cache:"no-store", signal:AbortSignal.timeout(4000)});
        if (lookup.ok) {
          const saved = (await lookup.json()).data;
          if (["register", "withdraw", "checkin"].includes(saved.operation)) return saved;
          if (saved.operation === "settle") return {status:"settled"};
          throw Object.assign(new Error("操作已生效，请刷新查看最新记录。"), {code:"RECORDED"});
        }
      } catch (error) {
        if (error.code === "RECORDED") throw error;
      }
    }
    throw new Error("网络连接异常，请刷新页面核对结果");
  }
  if (!response.ok) {
    const error = Object.assign(new Error(result.message), result);
    if (response.status === 401) {
      document.querySelector("dialog[open]")?.close();
      showFeedback(error.message);
      const login = document.createElement("a");
      login.href = "/login";
      login.textContent = "重新登录";
      document.getElementById("feedback").append("　", login);
    }
    throw error;
  }
  return result.data;
}

function showFeedback(message) {
  const box = document.getElementById("feedback");
  box.textContent = message;
  box.hidden = false;
  box.scrollIntoView({block: "nearest"});
}

function refreshPage(message) {
  if (message) sessionStorage.setItem("notice:" + location.pathname, message);
  location.reload();
}

const noticeKey = "notice:" + location.pathname;
if (sessionStorage.getItem(noticeKey)) {
  showFeedback(sessionStorage.getItem(noticeKey));
  sessionStorage.removeItem(noticeKey);
}

window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});

document.addEventListener("submit", (event) => {
  if (event.defaultPrevented || !event.target.matches("form[method=post]")) return;
  if (event.target.dataset.sending) event.preventDefault();
  else event.target.dataset.sending = "true";
});

async function downloadExport(path, params) {
  const state = await apiRequest(path + "-preview", params);
  const name = state.filename || (params.type === "roster" ? "报名名单" : "积分明细");
  const dialog = document.createElement("dialog");
  dialog.innerHTML = '<form method="dialog"><h2></h2><p></p><div class="row"><button class="t" value="cancel" autofocus>取消</button><button value="ok">确认导出</button></div></form>';
  dialog.querySelector("h2").textContent = "导出" + name;
  const scope = Object.values({title:state.activity_title, ...params, activity_id:"", type: "", state: ({active:"有效报名",present:"已签到",absent:"未签到",withdrawn:"退出记录"})[params.state]}).filter(Boolean);
  dialog.querySelector("p").textContent = (scope.join(" · ") || "当前范围") + "，共 " + state.count + " 条记录";
  document.body.append(dialog);
  dialog.showModal();
  await new Promise(resolve => dialog.addEventListener("close", resolve, {once: true}));
  dialog.remove();
  if (dialog.returnValue !== "ok") return;
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type":"application/json", "Idempotency-Key":newRequestKey(),
      "X-CSRF-Token":document.querySelector('meta[name="csrf-token"]').content},
    body: JSON.stringify({...params, preview_token:state.preview_token}), signal:AbortSignal.timeout(30000)
  });
  if (!response.ok) throw new Error((await response.json()).message);
  const link = document.createElement("a");
  link.download = name + ".xlsx";
  link.href = URL.createObjectURL(await response.blob());
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
