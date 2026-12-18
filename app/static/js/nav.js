(() => {
  const toggle = document.querySelector("#toggle-menu");
  const side = document.getElementById("side");
  const screen = document.querySelector(".drawer-screen");
  document.addEventListener("submit", event => {
    if (!event.target.matches('form[action="/logout"]')) return;
    for (const key of Object.keys(sessionStorage)) {
      if (/^(list|notice|filter|return|menu):/.test(key)) sessionStorage.removeItem(key);
    }
  });
  if (!toggle) return;
  const narrow = matchMedia("(max-width:1100px)");
  function render(expanded) {
    toggle.setAttribute("aria-expanded", expanded);
    document.body.classList.toggle("collapsed", !expanded && !narrow.matches);
    side.classList.toggle("open", expanded && narrow.matches);
    screen.hidden = !(expanded && narrow.matches);
    if (!narrow.matches) sessionStorage.setItem("menu:collapsed", String(!expanded));
    document.querySelector("main").inert = !screen.hidden;
    document.querySelector(".masthead").inert = !screen.hidden;
  }
  function close() {
    render(false);
    toggle.focus();
  }
  function reset() {
    render(!narrow.matches && sessionStorage.getItem("menu:collapsed") !== "true");
  }
  reset();
  narrow.addEventListener("change", reset);
  toggle.addEventListener("click", () => {
    render(toggle.getAttribute("aria-expanded") !== "true");
    if (!screen.hidden) side.querySelector("a").focus();
  });
  screen.addEventListener("click", close);
  side.querySelector(".drawer-close").addEventListener("click", close);
  document.addEventListener("keydown", event => {
    if (!screen.hidden && event.key === "Escape") close();
  });
})();
