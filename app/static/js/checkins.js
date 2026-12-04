const checkinForm = document.getElementById("checkin-form");
if (checkinForm) {
  const field = checkinForm.elements.checkin_code;
  const clearError = () => {
    field.removeAttribute("aria-invalid");
    document.getElementById("checkin-error").textContent = "";
  };
  field.addEventListener("input", clearError);
  checkinForm.closest("dialog").addEventListener("close", () => {
    checkinForm.reset();
    clearError();
  });
}
checkinForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = checkinForm.elements.checkin_code;
  const submit = checkinForm.querySelector("[data-testid=checkins-submit]");
  const feedback = document.getElementById("checkin-error");
  if (submit.disabled) return;
  const unlock = lockDialog(checkinForm.closest("dialog"), submit, "签到中…");
  feedback.textContent = "";
  try {
    await apiRequest(checkinForm.action, {checkin_code: input.value});
    refreshPage();
  } catch (error) {
    if (error.code === "AUTH01") return;
    if (!error.code || ["CHK01", "CHK02", "CHK03", "SYS02"].includes(error.code)) {
      refreshPage(error.message);
      return;
    }
    unlock();
    feedback.textContent = error.message;
    input.setAttribute("aria-invalid", "true");
    input.focus();
    input.select();
  }
});

const displayButton = document.querySelector("[data-display]");
displayButton?.addEventListener("click", async () => {
  displayButton.disabled = true;
  try {
    const data = await apiRequest(displayButton.dataset.display);
    const dialog = document.getElementById("display-dialog");
    const stamp = value => Date.parse(value.replace(" ", "T") + "+08:00");
    const now = stamp(document.body.dataset.serverTime) + performance.now();
    if (now >= stamp(data.checkin_end)) return refreshPage();
    const status = dialog.querySelector("[data-window]");
    status.textContent = now < stamp(data.checkin_start) ? "尚未开放" : "签到中";
    dialog.querySelector("output").textContent = data.checkin_code;
    displayButton.disabled = false;
    displayButton.focus();
    dialog.showModal();
    dialog.addEventListener("close", () => {
      dialog.querySelector("output").textContent = "";
    }, {once: true});
  } catch (error) {
    if (error.code !== "AUTH01") showFeedback(error.message);
    displayButton.disabled = false;
  }
});
