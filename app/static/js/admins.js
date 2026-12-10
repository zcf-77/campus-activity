(() => {
 const box=document.getElementById("permission"),form=box.querySelector("form"),f=form.elements;
 let uid;
 f.capability.onchange=()=>f.scope.parentElement.hidden=f.capability.value!=="college";
 for(const b of document.querySelectorAll("[data-assign]"))b.onclick=()=>{
   uid=Number(b.dataset.assign);form.reset();f.capability.onchange();
   form.querySelector("h3").textContent=b.dataset.name;form.querySelector("[role=alert]").textContent="";box.showModal();
 };
 form.onsubmit=async e=>{
   e.preventDefault();
   const data=Object.fromEntries(new FormData(form));
   const release=lockDialog(box,form.querySelector(".s"),"授权中…");
   try{await apiRequest("/api/admin/grants",{user_id:uid,...data});refreshPage("已授权");}
   catch(err){release();form.querySelector("[role=alert]").textContent=err.message;}
 };
 for(const b of document.querySelectorAll("[data-status],[data-revoke]"))b.onclick=async()=>{
   const d=b.dataset;
   if(!confirm("确认"+b.textContent+"？"))return;
   try{
     if(d.revoke)await apiRequest("/api/admin/grants/"+d.revoke,{},"DELETE");
     else await apiRequest("/api/admin/admins/"+d.status+"/status",{version:Number(d.version),enabled:d.enabled==="0"});
     refreshPage("已更新");
   }catch(err){showFeedback(err.errors?.owner||err.message);}
 };
})();
