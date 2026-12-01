document.addEventListener("click", (event) => {
  if (event.target.closest("[data-close]")) event.target.closest("dialog").close();
  const opener = event.target.closest("[data-open]");
  if (opener) document.getElementById(opener.dataset.open).showModal();
});

document.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-activity-id]");
  if (row && !event.target.closest("a,button") && !window.getSelection().toString()) {
    row.querySelector("a")?.click();
  }
});
