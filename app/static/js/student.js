(() => {
  const main = document.querySelector("main");
  const view = location.pathname + location.search;
  const saved = sessionStorage.getItem("return:" + view);
  if (saved) {
    sessionStorage.removeItem("return:" + view);
    const {id, top} = JSON.parse(saved);
    const row = main.querySelector('[data-activity-id="' + CSS.escape(id) + '"]');
    if (!row && location.pathname !== "/home") showFeedback("活动不在当前筛选中，请查看全部活动。");
    requestAnimationFrame(() => {
      (row?.matches("a") ? row : row?.querySelector("a"))?.focus({preventScroll: true});
      window.scrollTo(0, top);
    });
  }
  main.addEventListener("click", event => {
    const link = event.target.closest('a[href^="/activities/"]');
    if (!link) return;
    const key = "return:source:" + link.pathname;
    sessionStorage.setItem(key, view);
    sessionStorage.setItem("return:" + view, JSON.stringify({top: scrollY, id: link.pathname.split("/")[2]}));
  });
  const back = document.querySelector("a.back[data-source]");
  if (back) {
    const savedUrl = sessionStorage.getItem("return:source:" + location.pathname);
    if (savedUrl && savedUrl.split("?")[0] === back.pathname) back.href = savedUrl;
  }
  for (const img of main.querySelectorAll("img[data-cover-index]")) {
    const fallback = () => { img.src = "/static/images/cover" + img.dataset.coverIndex + ".png"; };
    if (img.complete && !img.naturalWidth) fallback();
    else img.addEventListener("error", fallback, {once:true});
  }

  const catalog = main.querySelector(".student-filter:has(.period-picker)");
  if (catalog) {
    const date = catalog.querySelector("[name=date]");
    const search = catalog.querySelector("button.s");
    date.addEventListener("input", () => {
      search.value = "";
      catalog.querySelectorAll("[aria-pressed]").forEach(b => b.setAttribute("aria-pressed", "false"));
    });
    catalog.addEventListener("submit", event => {
      if (event.submitter?.value) date.value = "";
    });
  }

  const deadlines = main.querySelectorAll("span[data-deadline]");
  if (deadlines.length) {
    const timestamp = value => Date.parse(value.replace(" ", "T") + "+08:00");
    const start = timestamp(document.body.dataset.serverTime);
    const base = performance.now();
    const tick = () => {
      for (const item of deadlines) {
        const remaining = timestamp(item.dataset.deadline) - start - (performance.now() - base);
        const label = item.hasAttribute("data-offer") ? "留位" : "签到";
        item.textContent = remaining <= 0 ? label + "已截止" : label + "剩余 " + Math.ceil(remaining / 60000) + " 分钟";
      }
    };
    tick();
    setInterval(tick, 1000);
  }

  const sign = document.getElementById("student-sign");
  if (sign) {
    const box = sign.closest("dialog");
    const code = sign.querySelector("input");
    const error = sign.querySelector("[role=alert]");
    function clear() {
      code.removeAttribute("aria-invalid");
      error.textContent = "";
    }
    code.addEventListener("input", clear);
    for (const button of main.querySelectorAll("[data-attend]")) {
      button.addEventListener("click", () => {
        clear();
        sign.reset();
        sign.dataset.id = button.dataset.attend;
        sign.querySelector("[data-event-name]").textContent = button.dataset.title;
        box.showModal();
      });
    }
    sign.addEventListener("submit", async event => {
      event.preventDefault();
      if (box.hasAttribute("aria-busy")) return;
      const release = lockDialog(box, sign.querySelector(".s"), "签到中…");
      try {
        await apiRequest("/api/activities/" + sign.dataset.id + "/checkins", {checkin_code: code.value});
        refreshPage("签到成功");
      } catch (failure) {
        release();
        if (failure.code === "AUTH01") return;
        if (!["CHK04", "CHK05"].includes(failure.code)) return refreshPage(failure.message);
        error.textContent = failure.message;
        code.setAttribute("aria-invalid", "true");
        code.focus();
        code.select();
        code.scrollIntoView({block:"center"});
      }
    });
  }
})();
