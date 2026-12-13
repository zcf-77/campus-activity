(() => {
  const reveal = document.querySelector(".login-tools input");
  const password = document.getElementById("password");
  if (reveal && password) {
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
      sessionStorage.setItem("notice:/login","密码已更新，请重新登录");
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

(() => {
  const input=document.querySelector('input[name=account]');
  if(!input)return;
  const remember=document.getElementById("remember"), clear=document.getElementById("clear-account");
  remember.checked=!!localStorage.getItem("remembered-account");
  if(!input.value) input.value=localStorage.getItem("remembered-account")||"";
  input.oninput=()=>clear.hidden=!input.value;
  input.oninput();
  clear.onclick=()=>{input.value="";input.oninput();input.focus();};
  input.form.addEventListener("submit",()=>{
    if(remember.checked)localStorage.setItem("remembered-account",input.value);
    else localStorage.removeItem("remembered-account");
  });
  document.getElementById("password").onkeyup=e=>document.getElementById("caps").hidden=!e.getModifierState("CapsLock");
})();
