(() => {
  const reveal = document.querySelector(".login-tools input");
  const password = document.getElementById("password");
  if (reveal) {
    function sync() { password.type = reveal.checked ? "text" : "password"; }
    reveal.addEventListener("change", sync);
    password.form.addEventListener("input", () => {
      password.removeAttribute("aria-invalid");
      document.getElementById("login-error").textContent = "";
    });
    password.form.addEventListener("submit", () => {
      reveal.checked = false;
      sync();
      password.form.querySelector("[type=submit]").disabled = true;
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) { reveal.checked = false; sync(); }
    });
  }
  document.getElementById("first-password")?.addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.target;
    const save = form.querySelector("button");
    if (save.disabled) return;
    save.disabled = true;
    try {
      await apiRequest("/api/me/password", Object.fromEntries(new FormData(form)));
      location.replace("/login");
    } catch (error) {
      form.querySelector(".error").textContent = error.message;
      save.disabled = false;
    }
  });
})();

if (sessionStorage.getItem("loginHint") && document.querySelector("[name=account]")) {
  document.querySelector("[name=account]").value=sessionStorage.getItem("loginHint");
  sessionStorage.removeItem("loginHint");
  document.getElementById("password").focus();
}
