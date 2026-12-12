(() => {
  const form = document.getElementById("participation-request");
  const modal = form.closest("dialog");
  const error = form.querySelector("[role=alert]");
  const preview = form.querySelector("img");
  let source, key;
  const clear = () => {
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.removeAttribute("src");
    preview.hidden = true;
  };
  modal.addEventListener("close", clear);
  for (const button of document.querySelectorAll("[data-ticket]")) {
    button.onclick = () => {
      source = button.dataset;
      form.reset();
      error.textContent = "";
      form.querySelector("h3").textContent = button.textContent.trim() + " · " + source.title;
      form.querySelector("p").textContent = "申请截止 " + source.deadline;
      key = crypto.randomUUID();
      modal.showModal();
      form.elements.reason.focus();
    };
  }
  form.oninput = () => { key = crypto.randomUUID(); error.textContent = ""; };
  form.elements.evidence.onchange = event => {
    clear();
    const file = event.target.files[0];
    if (!file) return;
    if (file.size > 5000000 || !["image/jpeg","image/png"].includes(file.type)) {
      event.target.value = "";
      error.textContent = "请选择 5 MB 以内的 JPG 或 PNG 图片";
      return;
    }
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
  };
  form.onsubmit = async event => {
    event.preventDefault();
    const data = new FormData(form);
    if (!form.elements.evidence.files.length) data.delete("evidence");
    data.set("kind", source.ticket);
    data.set("registration_id", source.registration);
    if (source.record) data.set("record_id", source.record);
    const unlock = lockDialog(modal, form.querySelector(".s"), "提交中…");
    try {
      await apiRequest("/api/me/participation-tickets", data, "POST", key);
      location.assign("/me/tickets");
    } catch (e) {
      unlock();
      error.textContent = e.errors?.reason || e.message;
    }
  };
})();
