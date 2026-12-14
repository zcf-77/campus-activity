(() => {
 const dialog=document.getElementById("unit"),form=dialog.querySelector("form"),f=form.elements;
 const msg=form.querySelector("[role=alert]");
 let row,merge;
 function sync(){
   const parent={major:"college",grade:"major",class:"grade"}[f.kind.value];
   f.parent_id.parentElement.hidden=!!row||!parent;
   f.parent_id.value="";
   f.parent_id.required=!!parent&&!row;
   f.name.placeholder=f.kind.value==="grade"?"四位入学年份":"";
   for(const opt of f.parent_id.options) opt.hidden=!!opt.value && opt.dataset.kind!==parent;
 }
 function open(data,map=false){
   row=data; merge=map;
   form.reset();msg.textContent="";
   f.name.value=data?.name||"";
   f.enabled.checked=data?.enabled!=="0";
   f.kind.value=data?.kind||"college";
   f.kind.disabled=!!data;
   f.name.readOnly=map;
   f.source.parentElement.hidden=!map;
   f.enabled.parentElement.hidden=!data||map;
   sync();dialog.showModal();
 }
 f.kind.onchange=sync;
 document.getElementById("new-unit").onclick=()=>open(null);
 for(const button of document.querySelectorAll("[data-action]")) button.onclick=()=>open(button.closest("[data-id]").dataset,button.dataset.action==="map");
 document.getElementById("search").oninput=e=>{
   for(const item of document.querySelectorAll(".list[data-id]"))item.hidden=!item.textContent.includes(e.target.value.trim());
 };
 form.onsubmit=async e=>{
   e.preventDefault();
   const data=merge?{source:f.source.value}:{name:f.name.value,enabled:f.enabled.checked,kind:f.kind.value,parent_id:Number(f.parent_id.value)||null};
   if(row){data.version=Number(row.version);delete data.parent_id;}
   const release=lockDialog(dialog,form.querySelector(".s"),"保存中…");
   try{
    const r=await apiRequest("/api/admin/units"+(row?"/"+row.id:"")+(merge?"/map":""),data,row&&!merge?"PATCH":"POST");
    refreshPage(merge?"已归并 "+r.count+" 条资料":"已保存");
   }catch(err){release();msg.textContent=err.errors?.name||err.message;}
 };
})();
