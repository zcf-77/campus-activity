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
    numbers.current_password.required=!el("sensitive").hidden;
  };
  form.onreset=()=>{dirty=false;show(false);el("sensitive").hidden=true;numbers.current_password.required=false;form.querySelector("[role=alert]").textContent="";};
  form.onkeydown=e=>{if(e.key==="Escape")form.reset();};
  window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
  form.onsubmit=async e=>{
    e.preventDefault();
    const body={version:Number(document.querySelector("[data-profile-version]").dataset.profileVersion)};
    for(const field of form.elements) {
      const original=field.tagName==="SELECT"?[...field.options].find(o=>o.defaultSelected)?.value:field.defaultValue;
      if(field.name && field.value!==original) body[field.name]=field.value;
    }
    if(body.department) body.unit_type=numbers.unit_type.value;
    if(Object.keys(body).length===1)return form.reset();
    form.querySelector(".s").disabled=true;
    try{
      await apiRequest("/api/me/profile",body,"PATCH");
      dirty=false;
      refreshPage("资料已更新");
    }catch(err){
      form.querySelector("[role=alert]").textContent=Object.values(err.errors||{})[0]||err.message;
      const key=Object.keys(err.errors||{})[0];
      numbers.namedItem(key==="account"?"identifier":key)?.focus();
    }
    finally{form.querySelector(".s").disabled=false;}
  };
  for(const box of document.querySelectorAll("[data-pref]"))box.onchange=async()=>{
    box.disabled=true;
    try{await apiRequest("/api/me/preferences",{[box.dataset.pref]:box.checked},"PATCH");}
    catch(err){box.checked=!box.checked;showFeedback(err.message);}
    finally{box.disabled=false;}
  };
  for(const id of ["devices","history"])el(id).onclick=async()=>{
    const devices=id==="devices";
    try {
      const result=await apiRequest("/api/me/"+(devices?"sessions":"logins"));
      const list=el("session-list");
      list.replaceChildren();
      for(const item of result.devices||result.events){
        const part=document.createElement("p");
        part.textContent=(item.issued_at||item.occurred_at)+" "+(item.current?"当前设备":({ok:"成功",disabled:"账号停用",expired:"临时密码过期",claimed:"临时密码已使用",failed:"登录失败"}[item.result]||""))+" "+item.device;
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
