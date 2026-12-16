(() => {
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
  const password=document.getElementById("password"), reveal=document.querySelector("[aria-controls=password]");
  const retry=document.getElementById("retry"), account=input.value;
  const deadline=Date.now()+Number(retry.dataset.seconds)*1000;
  const error=document.getElementById("login-error");
  let timer;
  function show(visible) {
    password.type=visible?"text":"password";
    reveal.setAttribute("aria-pressed",String(visible));
    reveal.setAttribute("aria-label",visible?"隐藏密码":"显示密码");
  }
  function count() {
    const seconds=Math.ceil((deadline-Date.now())/1000);
    retry.hidden=seconds<=0 || input.value!==account;
    if(!retry.hidden)retry.textContent="剩余 "+Math.floor(seconds/60)+" 分 "+(seconds%60)+" 秒";
    if(seconds<=0)clearInterval(timer);
  }
  if(Number(retry.dataset.seconds)>0){timer=setInterval(count,1000);count();}
  reveal.onclick=()=>{show(password.type==="password");password.focus();};
  document.addEventListener("visibilitychange",()=>{if(document.hidden)show(false);});
  remember.checked=!!localStorage.getItem("remembered-account");
  if(!input.value)input.value=localStorage.getItem("remembered-account")||"";
  clear.hidden=!input.value;
  input.form.addEventListener("input",()=>{
    clear.hidden=!input.value;
    password.removeAttribute("aria-invalid");
    error.textContent="";
    count();
  });
  clear.onclick=()=>{input.value="";input.dispatchEvent(new Event("input",{bubbles:true}));input.focus();};
  const submit=input.form.querySelector("[type=submit]");
  input.form.addEventListener("submit",()=>{
    show(false);
    submit.disabled=true;
    if(remember.checked)localStorage.setItem("remembered-account",input.value);
    else localStorage.removeItem("remembered-account");
  });
  window.addEventListener("pageshow",()=>{submit.disabled=false;});
  password.onkeyup=e=>document.getElementById("caps").hidden=!e.getModifierState("CapsLock");
  password.onblur=()=>document.getElementById("caps").hidden=true;
})();
