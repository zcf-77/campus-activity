(() => {
  const el=id=>document.getElementById(id),form=el("edit-profile"),numbers=form.elements;
  const show=active=>{
    form.hidden=!active;
    el("edit-info").hidden=el("read-info").hidden=active;
    if(active) numbers.name.focus();
  };
  el("edit-info").onclick=()=>show(true);
  let dirty=false;
  form.oninput=()=>{
    dirty=true;
    el("sensitive").hidden=numbers.identifier.value===numbers.identifier.defaultValue;
  };
  form.onreset=()=>{dirty=false;show(false);el("sensitive").hidden=true;};
  form.onkeydown=e=>{if(e.key==="Escape")form.reset();};
  window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
  form.onsubmit=async e=>{
    e.preventDefault();
    const body={version:Number(document.querySelector("[data-profile-version]").dataset.profileVersion)};
    for(const field of form.elements) if(field.name && field.value!==field.defaultValue) body[field.name]=field.value;
    if(Object.keys(body).length===1)return form.reset();
    form.querySelector(".s").disabled=true;
    try{
      await apiRequest("/api/me/profile",body,"PATCH");
      dirty=false;
      refreshPage("资料已更新");
    }catch(err){form.querySelector("[role=alert]").textContent=Object.values(err.errors||{})[0]||err.message;}
    finally{form.querySelector(".s").disabled=false;}
  };
  for(const box of document.querySelectorAll("[data-pref]"))box.onchange=async()=>{
    box.disabled=true;
    try{await apiRequest("/api/me/preferences",{[box.dataset.pref]:box.checked},"PATCH");}
    catch(err){box.checked=!box.checked;showFeedback(err.message);}
    finally{box.disabled=false;}
  };
  const passwords=document.querySelector("#change-password form").elements;
  passwords.confirm_password.form.oninput=()=>{
    const value=passwords.new_password.value;
    el("password-note").textContent=value.length<12?"密码长度 12～64 个字符":value!==passwords.confirm_password.value?"两次密码不一致":"两次密码一致";
  };
  el("reveal-all").onchange=e=>{
    for(const name of ["current_password","new_password","confirm_password"]) passwords[name].type=e.target.checked?"text":"password";
  };
  for(const id of ["devices","history"])el(id).onclick=async()=>{
    const devices=id==="devices";
    try {
      const result=await apiRequest("/api/me/"+(devices?"sessions":"logins"));
      const list=el("session-list");
      list.replaceChildren();
      for(const item of result.devices||result.events){
        const part=document.createElement("p");
        part.textContent=(item.issued_at||item.occurred_at)+" "+(item.current?"当前设备":item.result==="ok"?"成功":item.result?"失败":"")+" "+item.device;
        list.append(part);
        if(devices&&!item.current){
          const btn=document.createElement("button");
          btn.textContent="退出该设备";
          btn.onclick=async()=>{
            try{await apiRequest("/api/me/sessions/"+item.id,{},"DELETE");part.remove();btn.remove();}
            catch(err){showFeedback(err.message);}
          };
          list.append(btn);
        }
      }
      if(!list.children.length)list.textContent="暂无记录";
    }catch(err){showFeedback(err.message);}
  };
  el("revoke-all").onclick=async()=>{
    try{await apiRequest("/api/me/sessions/revoke-others",{});el("session-list").textContent="其他设备已退出";}
    catch(err){showFeedback(err.message);}
  };
})();
