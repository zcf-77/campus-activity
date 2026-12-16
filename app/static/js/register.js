(() => {
  const form=document.getElementById("register"), inputs=form.elements;
  const step=document.getElementById("progress"), back=document.getElementById("previous");
  const submit=document.getElementById("next"), msg=form.querySelector("[role=alert]");
  const stages=[...form.querySelectorAll("fieldset")];
  let index=0;
  function render() {
    stages.forEach((el,n)=>el.disabled=el.hidden=n!==index);
    const student=inputs.identity.value==="student";
    document.getElementById("number").textContent=student?"学号":"工号";
    for(const id of ["study","staff"]) {
      const box=document.getElementById(id);
      box.hidden=(id==="study")!==student;
      box.querySelectorAll("input,select").forEach(el=>el.disabled=box.hidden);
    }
    back.hidden=index===0;
    submit.textContent=index===2?"注册":"下一步";
    step.textContent=(index+1)+" / 3　"+["选择身份","完善资料","设置密码"][index];
    msg.textContent="";
  }
  function jump(n) {
    index=n;
    render();
    stages[index].querySelector("input:enabled").focus();
  }
  inputs.identity.onchange=render;
  back.onclick=()=>jump(index-1);
  form.addEventListener("input",e=>{
    e.target.removeAttribute("aria-invalid");
    msg.textContent="";
  });
  form.onsubmit=async e=>{
    e.preventDefault();
    if(submit.disabled)return;
    stages.forEach((el,n)=>el.disabled=n>index);
    const data=Object.fromEntries(new FormData(form));
    stages.forEach(el=>el.disabled=true);
    submit.disabled=back.disabled=true;
    try {
      if(index<2) {
        await apiRequest("/api/auth/register/check",data);
        jump(index+1);
        return;
      }
      const result=await apiRequest("/api/auth/register",data);
      sessionStorage.setItem("loginHint",result.login_hint);
      sessionStorage.setItem("notice:/login","注册成功，请使用新账号登录");
      location.replace("/login");
    } catch(error) {
      const field=Object.keys(error.errors||{})[0];
      const name=({account:"identifier",student_no:"identifier",new_password:"password",confirm_password:"confirm"})[field]||field;
      const control=inputs.namedItem(name);
      if(control)index=stages.indexOf(control.closest("fieldset"));
      render();
      msg.textContent=error.errors?.[field]||error.message;
      if(control) {
        control.setAttribute("aria-invalid","true");
        control.focus();
      }
    } finally { submit.disabled=back.disabled=false; }
  };
  render();
})();
