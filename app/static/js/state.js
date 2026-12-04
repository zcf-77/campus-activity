// 只记录本标签页内的列表位置。返回地址由已知路由和筛选枚举构造。
(() => {
  const {view, serverTime, boundary} = document.body.dataset;
  const admin = view === "activities.list_page";
  const key = "list:" + location.pathname + ":" +
    (new URLSearchParams(location.search).get("status") || "all");
  const list = document.querySelector(".events, .admin-table, .mine, .ledger");
  if (list) {
    list.addEventListener("click", event => {
      const row = event.target.closest("[data-activity-id]");
      if (!row) return;
      sessionStorage.setItem(key, JSON.stringify({top: scrollY, id: row.dataset.activityId}));
      if (admin) {
        const filter = new URLSearchParams(location.search).get("status") || "all";
        sessionStorage.setItem("filter:" + row.dataset.activityId, filter);
      }
    });
    const saved = JSON.parse(sessionStorage.getItem(key) || "null");
    if (saved) {
      sessionStorage.removeItem(key);
      if (admin && !list.querySelector('[data-activity-id="' + CSS.escape(saved.id) + '"]')) {
        showFeedback("活动已不在当前筛选中，可在全部活动中查看");
      }
      requestAnimationFrame(() => window.scrollTo(0, saved.top));
    }
  }
  if (["activities.detail", "activities.edit", "activities.update"].includes(view)) {
    const id = location.pathname.split("/")[3];
    const filter = sessionStorage.getItem("filter:" + id);
    const back = document.querySelector("a.back");
    if (back && ["draft", "published", "settled"].includes(filter)) {
      back.href = "/admin/activities?status=" + filter;
    }
  }
  if (boundary === undefined) return;

  const snapshot = document.querySelector("main").innerHTML;
  const timestamp = value => Date.parse(value.replace(" ", "T") + "+08:00");
  let timer;
  let fetching = false;

  function schedule(now, next) {
    clearTimeout(timer);
    if (!next) return;
    const delay = timestamp(next) - timestamp(now) + 100;
    timer = setTimeout(() => update(delay <= 2147483647), Math.min(delay, 2147483647));
  }

  async function update(atBoundary) {
    if (fetching || document.querySelector('[aria-busy="true"], form[data-sending]')) {
      if (atBoundary) timer = setTimeout(() => update(true), 500);
      return;
    }
    fetching = true;
    if (atBoundary) document.querySelector("#display-dialog[open], #checkin-dialog[open]")?.close();
    try {
      const response = await fetch(location.href, {cache: "no-store", signal: AbortSignal.timeout(8000)});
      if (response.redirected) {
        document.querySelector("dialog[open]")?.close();
        showFeedback("登录已失效，请重新登录");
        return;
      }
      if (!response.ok) throw new Error();
      const fresh = new DOMParser().parseFromString(await response.text(), "text/html");
      const next = fresh.body.dataset.boundary;
      if (next !== boundary || fresh.querySelector("main").innerHTML !== snapshot) {
        if (!document.querySelector('[aria-busy="true"]')) location.reload();
        else timer = setTimeout(() => update(true), 500);
        return;
      }
      schedule(fresh.body.dataset.serverTime, next);
    } catch {
      showFeedback("暂时无法更新活动状态，请刷新页面重试");
    } finally {
      fetching = false;
    }
  }

  schedule(serverTime, boundary);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) update(false);
  });
})();
