const previewButton = document.querySelector("[data-preview]");
const settlement = document.getElementById("settlement-dialog");
const confirmButton = settlement?.querySelector("[data-testid=points-confirm]");

previewButton?.addEventListener("click", async () => {
  previewButton.disabled = true;
  try {
    const result = await apiRequest(previewButton.dataset.preview);
    if (result.status === "settled") return refreshPage();
    for (const field of settlement.querySelectorAll("[data-value]")) {
      const key = field.dataset.value;
      field.textContent = result[key] + (key === "count" ? " 人" : " 分");
    }
    const list = settlement.querySelector("ul");
    list.replaceChildren();
    for (const member of result.members) {
      const row = document.createElement("li");
      row.textContent = [member.name, member.account, member.checked_at, member.amount + " 分"].join("　");
      list.append(row);
    }
    settlement.querySelector("details").open = false;
    settlement.querySelector("details").hidden = !result.members.length;
    previewButton.disabled = false;
    previewButton.focus();
    settlement.showModal();
  } catch (error) {
    if (error.code !== "AUTH01") showFeedback(error.message);
    previewButton.disabled = false;
  }
});

confirmButton?.addEventListener("click", async () => {
  confirmButton.disabled = true;
  try {
    await apiRequest(previewButton.dataset.preview, {});
    refreshPage();
  } catch (error) {
    if (error.code === "AUTH01") return;
    settlement.close();
    if (error.code === "SYS02") {
      try {
        const result = await apiRequest(previewButton.dataset.preview);
        if (result.status === "settled") return refreshPage();
      } catch (lookup) {
        if (lookup.code === "AUTH01") return;
      }
    }
    showFeedback(error.message);
    confirmButton.disabled = false;
  }
});
