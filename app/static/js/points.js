const previewButton = document.querySelector("[data-preview]");
const settlement = document.getElementById("settlement-dialog");
const confirmButton = settlement?.querySelector("[data-testid=points-confirm]");

function renderPreview(result) {
  for (const field of settlement.querySelectorAll("[data-value]")) {
    const key = field.dataset.value;
    field.textContent = result[key] + (key === "count" ? " 人" : " 分");
  }
  const list = settlement.querySelector("ul");
  list.replaceChildren();
  for (const member of result.members) {
    const row = document.createElement("li");
    for (const text of [member.name, member.account, member.checked_at, member.amount + " 分"]) {
      const cell = document.createElement("span");
      cell.textContent = text;
      row.append(cell);
    }
    list.append(row);
  }
  settlement.querySelector("details").open = false;
  settlement.querySelector("details").hidden = !result.count;
  settlement.querySelector("[data-empty]").hidden = Boolean(result.count);
  confirmButton.textContent = result.count ? "确认结算" : "完成零人结算";
}

previewButton?.addEventListener("click", async () => {
  previewButton.disabled = true;
  try {
    const result = await apiRequest(previewButton.dataset.preview);
    if (result.status === "settled") return refreshPage();
    renderPreview(result);
    previewButton.disabled = false;
    previewButton.textContent = "结算积分";
    document.getElementById("feedback").hidden = true;
    previewButton.focus();
    settlement.showModal();
  } catch (error) {
    if (error.code !== "AUTH01") showFeedback(error.message);
    previewButton.disabled = false;
  }
});

confirmButton?.addEventListener("click", async () => {
  if (confirmButton.disabled) return;
  const unlock = lockDialog(settlement, confirmButton, "结算中…");
  try {
    await apiRequest(previewButton.dataset.preview, {});
    refreshPage();
  } catch (error) {
    if (error.code === "AUTH01") return;
    if (error.code === "SYS02" || !error.code) {
      confirmButton.textContent = "核实中…";
      try {
        const result = await apiRequest(previewButton.dataset.preview);
        if (result.status === "settled") return refreshPage();
      } catch (lookup) {
        if (lookup.code === "AUTH01") return;
      }
      previewButton.textContent = "重新查询";
      showFeedback("结算结果暂未确认，请重新查询后核对名单。");
    } else {
      showFeedback(error.message);
    }
    unlock();
    settlement.close();
    previewButton.focus();
  }
});
