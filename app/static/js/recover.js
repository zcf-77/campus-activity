(() => {
  const el=id=>document.getElementById(id), f=el("recover").elements, info=el("info"), error=el("recover").querySelector(".error");
  let token, id, remaining=0;
  function action(name,run){
    if(!el(name))return;
    el(name).onclick=async e=>{
      e.preventDefault();
      error.textContent="";
      el(name).disabled=true;
      try{await run();}catch(err){error.textContent=err.errors?.code||err.message;}
      finally{el(name).disabled=name==="send" && remaining>0;}
    };
  }
  const call=(path,data)=>apiRequest("/api/recovery/"+path,data);
  action("send",async()=>{
    const data=await call("challenges",{identifier:f.identifier.value,channel:f.channel.value});
    id=data.challenge_id;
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
  action("mail",inbox);
  action("verify",async()=>{
    token=(await call("verify",{code:f.code.value,challenge_id:id})).token;
    el("verification").hidden=true;
    info.textContent="验证成功，请设置新密码";
    el("set").hidden=false;
  });
  action("finish",async()=>{
    await call("reset",{token,new_password:f.new_password.value,confirm_password:f.confirm_password.value});
    sessionStorage.setItem("notice:/login","密码已重置，请重新登录");
    location.replace("/login");
  });
  action("apply",async()=>{
    const r=await call("tickets",{identifier:f.identifier.value,reason:f.reason.value});
    f.credential.value=r.credential;
    info.textContent="已受理，请保存查询凭证。审核通过后查询领取验证码。";
  });
  for(const name of ["query","withdraw","supplement"])action(name,async()=>{
    const r=await call(name==="query"?"status":name,{credential:f.credential.value,reason:f.reason.value});
    info.textContent=({pending:"待审核",approved:"已通过",withdrawn:"已撤回",supplement:"待补充",rejected:"未通过"})[r.state]+" "+(r.comment||"");
    if(r.code){id=r.challenge_id;info.textContent="恢复验证码 "+r.code;el("verification").hidden=false;f.code.focus();}
  });
})();
