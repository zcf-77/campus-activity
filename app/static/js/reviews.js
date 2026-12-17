(() => {
  const apply=document.getElementById("apply");
  if (apply) {
    const { capability, scope } = apply.elements;
    const update = () => {
      scope.disabled = scope.parentElement.hidden = capability.value !== "college";
      scope.required = !scope.disabled;
    };
    capability.addEventListener("change", update);
    update();
  }
  for(const form of document.querySelectorAll("#apply,[data-ticket]"))form.onsubmit=async e=>{
    e.preventDefault();
    const data=Object.fromEntries(new FormData(form)),d=form.dataset,b=e.submitter;
    const error=form.querySelector("[role=alert]"),action=b.value;
    error.textContent="";
    if(form!==apply && d.admin!=="1" && action==="supplement" && !data.reason?.trim()){
      error.textContent="请填写补充说明";
      form.elements.reason.focus();
      return;
    }
    if(action==="withdraw"&&!confirm("确认撤回申请？"))return;
    b.disabled=true;
    try {
      let url="/api/me/tickets";
      if(form!==apply){
        data.version=Number(d.version);
        if(d.admin==="1"){
          url="/api/admin/reviews/"+d.ticket;
          if(action==="approve"&&"target" in data){
            const target=data.target===""?null:Number(data.target),comment=data.comment;
            const p=await apiRequest(url+"/adjustment-preview",{target,comment});
            if(!confirm("当前 "+p.current+" 分，调整至 "+p.target+" 分，变动 "+p.delta+" 分。确认通过？"))return;
            data.target=target;data.preview_token=p.preview_token;
          }
          url+=action==="claim"?"/claim":"/decision";data.action=action;
        }else url+="/"+d.ticket+"/"+action;
      }
      const saved = await apiRequest(url,data);
      if (form === apply) {
        location.assign("/me/tickets?id=" + saved.id);
        return;
      }
      refreshPage("办理进度已更新");
    }catch(err){error.textContent=Object.values(err.errors||{})[0]||err.message;}
    finally{b.disabled=false;}
  };
})();
