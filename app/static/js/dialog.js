document.addEventListener("click", (event) => {
  const dialog = event.target.closest("dialog");
  if (event.target.closest("[data-close]") && !dialog?.hasAttribute("aria-busy")) dialog?.close();
  const opener = event.target.closest("[data-open]");
  if (opener) document.getElementById(opener.dataset.open).showModal();
});

document.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-activity-id]");
  if (row && !event.target.closest("a,button") && !window.getSelection().toString()) {
    row.querySelector("a")?.click();
  }
});

function lockDialog(dialog, button, label) {
  const previous = button.textContent;
  const controls = [...dialog.querySelectorAll("button:enabled, input:enabled, select:enabled, textarea:enabled")];
  const prevent = event => event.preventDefault();
  dialog.setAttribute("aria-busy", "true");
  dialog.addEventListener("cancel", prevent);
  controls.forEach(control => control.disabled = true);
  button.textContent = label;
  function unlock() {
    dialog.removeEventListener("close", unlock);
    dialog.removeEventListener("cancel", prevent);
    dialog.removeAttribute("aria-busy");
    controls.forEach(control => control.disabled = false);
    button.textContent = previous;
  }
  dialog.addEventListener("close", unlock);
  return unlock;
}

document.addEventListener("submit", event => {
  const form = event.target;
  if (!form.matches(".query-row,.page-jump,.student-filters,.student-filter")) return;
  if (form.hasAttribute("aria-busy")) {
    event.preventDefault();
    return;
  }
  if (!event.defaultPrevented) form.setAttribute("aria-busy","true");
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[aria-busy]").forEach(form => form.removeAttribute("aria-busy"));
});
