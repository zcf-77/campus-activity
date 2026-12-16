(() => {
  const el=id=>document.getElementById(id), f=el("recover").elements, info=el("info"), error=el("recover").querySelector(".error");
  let token, id, remaining=0;
  const manual=el("manual");
  function controls(state) {
    el("supplement").hidden=state!=="supplement";
    el("withdraw").hidden=!["pending","supplement"].includes(state);
    el("apply").hidden=!!f.credential.value.trim();
    el("query").disabled=!f.credential.value.trim();
    f.reason.parentElement.hidden=!!f.credential.value.trim() && state!=="supplement";
  }
  function restart() {
    token=id=null;
    manual.hidden=el("challenge-source").hidden=false;
    f.code.value=f.new_password.value=f.confirm_password.value="";
    el("verification").hidden=el("set").hidden=true;
    info.textContent=error.textContent="";
  }
  f.credential.oninput=()=>{restart();controls();};
  f.identifier.oninput=()=>{restart();f.credential.value="";controls();};
  controls();
  function action(name,run){
    if(!el(name))return;
    el(name).onclick=async e=>{
      e.preventDefault();
      error.textContent="";
      el(name).disabled=true;
      try{await run();}catch(err){error.textContent=err.errors?.code||err.errors?.reason||err.message;}
      finally{el(name).disabled=name==="send" && remaining>0;}
    };
  }
  const call=(path,data)=>apiRequest("/api/recovery/"+path,data);
  action("send",async()=>{
    const data=await call("challenges",{identifier:f.identifier.value,channel:f.channel.value});
    restart();id=data.challenge_id;
    el("verification").hidden=false;
    info.textContent="已发送至 "+data.channel+"，5 分钟有效";
    remaining=data.resend;
    const timer=setInterval(()=>{
      remaining--;
      el("send").textContent=remaining?remaining+" 秒后重发":"重新获取";
      if(!remaining){clearInterval(timer);el("send").disabled=false;}
    },1000);
  });
  async function inbox(){
    const item=await apiRequest("/api/demo/inbox");
    id=item.challenge_id;
    info.textContent="演示验证码 "+item.code;
    el("verification").hidden=false;
    f.code.focus();
  }
  action("restart",restart);
  action("mail",inbox);
  action("verify",async()=>{
    token=(await call("verify",{code:f.code.value,challenge_id:id})).token;
    el("verification").hidden=true;
    info.textContent="验证成功，请设置新密码";
    el("set").hidden=false;
    manual.hidden=el("challenge-source").hidden=true;
    f.new_password.focus();
  });
  action("finish",async()=>{
    if(!f.new_password.reportValidity() || !f.confirm_password.reportValidity())return;
    await call("reset",{token,new_password:f.new_password.value,confirm_password:f.confirm_password.value});
    sessionStorage.setItem("notice:/login","密码已重置，请重新登录");
    location.replace("/login");
  });
  action("apply",async()=>{
    if(!f.reason.value.trim()){error.textContent="请填写申请说明";f.reason.focus();return;}
    const r=await call("tickets",{identifier:f.identifier.value,reason:f.reason.value});
    f.credential.value=r.credential;
    f.reason.value="";controls(r.state);f.credential.select();
    info.textContent="已受理，请保存查询凭证。审核通过后查询领取验证码。";
  });
  for(const name of ["query","withdraw","supplement"])action(name,async()=>{
    const r=await call(name==="query"?"status":name,{credential:f.credential.value.trim(),reason:f.reason.value});
    if(name==="supplement")f.reason.value="";
    controls(r.state);
    info.textContent=({expired:"已失效",pending:"待审核",approved:"已通过",withdrawn:"已撤回",supplement:"待补充",rejected:"未通过"})[r.state]+" "+(r.comment||"");
    if(r.expired)info.textContent="申请已过领取期限，请清空凭证并重新申请";
    if(r.issued)info.textContent="验证码已领取。若已失效，请清空凭证并重新申请";
    if(r.code){id=r.challenge_id;info.textContent="恢复验证码 "+r.code+"，5 分钟有效";el("verification").hidden=false;f.code.focus();}
  });
})();
