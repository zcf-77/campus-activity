(() => {
  const form=document.getElementById("register"), inputs=form.elements;
  const step=document.getElementById("progress"), back=document.getElementById("previous"), submit=document.getElementById("next");
  const msg=form.querySelector("[role=alert]");
  let index=0;
  function render() {
    form.querySelectorAll("fieldset").forEach((el,n)=>el.disabled=el.hidden=n!==index);
    const student=inputs.identity.value==="student";
    document.getElementById("number").textContent=student?"学号":"工号";
    for(const id of ["study","staff"]) {
      const box=document.getElementById(id);
      box.hidden=(id==="study")!==student;
      box.querySelectorAll("input").forEach(el=>el.disabled=box.hidden);
    }
    back.hidden=index===0;
    submit.textContent=index===2?"注册":"下一步";
    step.textContent=(index+1)+" / 3　"+["选择身份","完善资料","设置密码"][index];
    msg.textContent="";
  }
  inputs.identity.onchange=render;
  back.onclick=()=>{ index--;render(); };
  document.getElementById("show").onchange=e=>inputs.password.type=inputs.confirm.type=e.target.checked?"text":"password";
  form.oninput=()=>{
    const pass=inputs.password.value;
    document.getElementById("tips").textContent=pass.length<12?"密码至少 12 个字符":pass!==inputs.confirm.value?"两次密码不一致":"长度符合，密码一致";
  };
  form.onsubmit=async e=>{
    e.preventDefault();
    if(index<2){
      index++;
      render();
      form.querySelector("fieldset:not([hidden]) input:enabled").focus();
      return;
    }
    form.querySelectorAll("fieldset").forEach(el=>el.disabled=false);
    const data=Object.fromEntries(new FormData(form));
    render();
    submit.disabled=back.disabled=true;
    try {
      const result=await apiRequest("/api/auth/register",data);
      sessionStorage.setItem("loginHint",result.login_hint);
      sessionStorage.setItem("notice:/login","注册成功，请使用新账号登录");
      location.replace("/login");
    } catch(error) {
      const field=Object.keys(error.errors||{})[0];
      if(field) index=["account","identifier","name"].includes(field)?0:1;
      render();
      msg.textContent=error.errors?.[field]||error.message;
    } finally { submit.disabled=back.disabled=false; }
  };
  render();
})();
