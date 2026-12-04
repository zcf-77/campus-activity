const password = document.getElementById("password");
const reveal = document.querySelector(".secret button");
function setVisible(visible) {
  password.type = visible ? "text" : "password";
  reveal.textContent = visible ? "隐藏" : "显示";
  reveal.setAttribute("aria-label", reveal.textContent + "密码");
}
reveal.addEventListener("click", () => setVisible(password.type === "password"));
password.form.addEventListener("input", () => {
  password.removeAttribute("aria-invalid");
  document.getElementById("login-error").textContent = "";
});
password.form.addEventListener("submit", () => setVisible(false));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) setVisible(false);
});
