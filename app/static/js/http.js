async function apiRequest(path, body, method = "POST", key = crypto.randomUUID()) {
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
