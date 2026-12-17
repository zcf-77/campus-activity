(() => {
  const root = "/api/me/messages";
  const all = document.getElementById("mark-all");
  const filter = document.getElementById("only-unread");
  const page = document.getElementById("messages");
  const dialog = document.getElementById("letter");
  const address = new URL(location.href);
  address.searchParams.delete("notice_id");
  let reading = false;
  function changed() {
    document.dispatchEvent(new Event("inbox:changed"));
  }
  filter.onchange = () => {
    address.searchParams.delete("page");
    address.searchParams.set("unread", filter.checked ? "1" : "0");
    location.assign(address);
  };
  all.onclick = async () => {
    all.disabled = true;
    try {
      const result = await apiRequest(root+"/read-all", {through_id:Number(all.dataset.through),kind:new URLSearchParams(location.search).get("kind") || ""});
      refreshPage("已标记 "+result.changed+" 条消息");
    } catch(error) {
      all.disabled = false;
      showFeedback(error.message);
    }
  };
  function update(row, result) {
    if (row?.classList.contains("new")) {
      const count = Math.max(0, Number(all.dataset.unread) - 1);
      all.dataset.unread = String(count);
      document.getElementById("filtered-count").textContent = count + " 条未读";
      all.disabled = !count;
    }

    row?.classList.remove("new");
    if (filter.checked) {
      const remove = () => {
        const next = row?.nextElementSibling?.querySelector("[data-letter]") ||
                     row?.previousElementSibling?.querySelector("[data-letter]");
        row?.remove();
        if (!page.querySelector("[data-letter]")) location.reload();
        else (next || filter).focus();
      };
      if (dialog.open) dialog.addEventListener("close",remove,{once:true});
      else remove();
    }
  }
  async function open(id) {
    if (reading) return;
    reading = true;
    const row = page.querySelector('[data-letter="'+id+'"]')?.closest(".list");
    const alert = dialog.querySelector("[role=alert]");
    alert.textContent = "";
    try {
      const result = await apiRequest(root+"/"+id);
      dialog.querySelector("h3").textContent = result.title;
      dialog.querySelector("small").textContent = result.sent_at;
      dialog.querySelector(".body").textContent = result.body;
      const link = dialog.querySelector("a");
      link.hidden = !result.url;
      if (result.url) {
        link.href = result.url;
        link.textContent = result.link_label;
      }
      dialog.showModal();
      if (!result.read_at || row?.classList.contains("new")) {
        const receipt = await apiRequest(root+"/"+id+"/read",{});
        update(row,receipt);
        changed();
      }
    } catch(error) {
      if (dialog.open) alert.textContent = "未能更新已读状态，请重新打开。";
      else showFeedback(error.message);
    } finally {
      reading = false;
    }
  }
  document.addEventListener("inbox:changed", () => {
    if (!reading) {
      if (document.querySelector("#bell-content[open]")) {
        document.getElementById("bell-content").addEventListener("close",() => location.reload(),{once:true});
      } else location.reload();
    }
  });
  for (const button of page.querySelectorAll("[data-letter]")) button.onclick = () => open(button.dataset.letter);
  if (page.dataset.selected) {
    history.replaceState(null,"",address);
    open(page.dataset.selected);
  }
})();
