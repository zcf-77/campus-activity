// 只记录本标签页内的列表位置。返回地址由已知路由和筛选枚举构造。
(() => {
  const {view, serverTime, boundary} = document.body.dataset;
  const admin = view === "activities.list_page";
  const key = "list:" + location.pathname + location.search;
  const list = admin && document.querySelector(".admin-table");
  if (list) {
    list.addEventListener("click", event => {
      const row = event.target.closest("[data-activity-id]");
      if (!row || event.target.closest("button")) return;
      const id = row.dataset.activityId;
      sessionStorage.setItem(key, JSON.stringify({top: scrollY, id}));
      sessionStorage.setItem("filter:" + id, location.search);
    });
    const saved = JSON.parse(sessionStorage.getItem(key) || "null");
    if (saved) {
      sessionStorage.removeItem(key);
      const row = list.querySelector('[data-activity-id="' + CSS.escape(saved.id) + '"]');
      if (!row) showFeedback("活动已不在当前筛选中，可在全部活动中查看");
      requestAnimationFrame(() => {
        row?.querySelector("a")?.focus({preventScroll:true});
        window.scrollTo(0, saved.top);
      });
    }
  }
  if (view === "activities.detail") {
    const id = location.pathname.split("/")[3];
    const filter = sessionStorage.getItem("filter:" + id);
    const back = document.querySelector("a.back");
    if (back && filter?.startsWith("?")) back.href = "/admin/activities" + filter;
  }
  if (boundary === undefined) return;

  function content(doc) {
    const copy = doc.querySelector("main").cloneNode(true);
    copy.querySelectorAll("#feedback, dialog, [data-deadline]").forEach(node => node.remove());
    return copy.innerHTML;
  }
  const snapshot = content(document);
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
    if (atBoundary) document.querySelector("#display-dialog[open], #checkin-dialog[open], dialog[open]:has(#student-sign)")?.close();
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
      if (next !== boundary || content(fresh) !== snapshot) {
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
