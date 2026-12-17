(() => {
  const root = "/api/admin/notices";
  const compose = document.querySelector("#notice-compose");
  const form = compose.querySelector("form");
  const check = document.querySelector("#notice-preview");
  const detail = document.querySelector("#notice-detail");
  const fields = form.elements;
  const feedback = form.querySelector("[role=alert]");
  const send = check.querySelector(".s");
  const toggle = () => {
    const campus = fields.kind.value !== "activity";
    document.getElementById("correction").hidden = !parent;
    document.getElementById("chosen").hidden = campus || fields.scope.value !== "selected";
    document.getElementById("org-filter").hidden = !campus;
    fields.college.required = fields.kind.value === "college";
    document.querySelector("#audience").hidden = campus;
    fields.activity_id.required = !campus;
  };
  fields.kind.addEventListener("change", toggle);
  const open = () => { feedback.textContent = ""; toggle(); compose.showModal(); };
  const previewButton = form.querySelector(".s");
  const orgFields = ["college","major","entry_year","class_name"];
  function targets(){
    const kind=fields.kind.value;
    if(kind!=="activity"){
      const filters=Object.fromEntries(orgFields.filter(k=>fields[k].value.trim()).map(k=>[k,fields[k].value.trim()]));
      return Object.keys(filters).length ? {kind,filters} : {kind};
    }
    const info={kind,activity_id:Number(fields.activity_id.value),scope:fields.scope.value};
    if(info.scope==="selected") info.students=fields.students.value.split(/[,，\s]+/).filter(Boolean);
    return info;
  }
  let draftId,parent;
  function content(){
    const result={...targets(),title:fields.title.value.trim(),body:fields.body.value.trim(),pinned:fields.pinned.checked};
    if(fields.planned_at.value)result.planned_at=fields.planned_at.value;
    if(draftId)result.draft_id=draftId;
    if(parent)result.parent_id=parent;
    return result;
  }
  function restore(item,id){
    form.reset(); draftId=id; parent=item.parent_id;
    fields.kind.disabled=false;fields.activity_id.disabled=false;
    for(const k of ["kind","activity_id","scope","title","body","planned_at",...orgFields]){
      fields[k].value=item[k]??item.filters?.[k]??(k==="scope"?"all":"");
    }
    fields.students.value=item.students?.join("，")||"";
    fields.pinned.checked=item.pinned;
    fields.kind.disabled=fields.activity_id.disabled=!!parent;
    open();recount();
  }
  document.querySelectorAll("[data-plan]").forEach(b=>b.onclick=()=>{
    restore(JSON.parse(b.dataset.content),+b.dataset.plan);
    if (b.dataset.state==="review") {
      fields.planned_at.value="";
      feedback.textContent="发送条件已变化，请核对名单并重新选择发送时间。留空将立即发送。";
    }
  });
  document.querySelectorAll("[data-stop]").forEach(b=>b.onclick=async()=>{
    try{await apiRequest(root+"/plans/"+b.dataset.stop+"/cancel",{});location.reload();}
    catch(e){showFeedback(e.message);}
  });
  document.getElementById("draft").onclick=async e=>{
    const b=e.currentTarget;b.disabled=true;
    try{await apiRequest(root+"/drafts",content());location.reload();}
    catch(err){feedback.textContent=err.message;b.disabled=false;}
  };
  let sequence=0;
  async function recount(){
    toggle();
    const seq=++sequence, q=targets(); if(parent)q.parent_id=parent;
    const count=document.getElementById("target-count");
    const list=document.getElementById("target-list");
    list.textContent="";
    previewButton.disabled=true;
    if(q.kind==="activity"&&!q.activity_id){
      count.textContent=fields.activity_id.options.length>1?"请先选择活动":"暂无可用活动，请先发布活动";
      return;
    }
    if(q.kind==="college"&&!q.filters?.college){count.textContent="请选择所属学院";return;}
    try{
      const r=await apiRequest(root+"/audience",q);
      if(seq!==sequence)return;
      count.textContent=r.count?"预计接收 "+r.count+" 人 · 查看名单":"当前范围没有接收人，请调整范围";
      list.textContent=r.labels.join("、");
      previewButton.disabled=!r.count;
    } catch(e){if(seq===sequence)count.textContent=e.message;}
  }
  form.addEventListener("change",e=>{if(e.target.matches("select"))recount();});
  form.addEventListener("input",e=>{
    if(orgFields.includes(e.target.name)||e.target.name==="students")recount();
  });
  document.getElementById("new-notice").onclick = () => {
    form.reset(); draftId=parent=null; fields.kind.disabled=false;fields.activity_id.disabled=false;
    open();recount();
  };
  apiRequest(root+"/options").then(opts=>{
    for(const k of orgFields)for(const v of opts[k]){
      document.getElementById("org-"+k).append(new Option(v,v));
    }
  }).catch(e=>showFeedback(e.message));
  if (form.dataset.auto === "1") {
    const url = new URL(location.href);
    url.searchParams.delete("compose");
    history.replaceState(null, "", url);
    open();recount();
  }
  let data, key, uncertain;
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (compose.hasAttribute("aria-busy")) return;
    data = content();
    if (data.kind === "activity") {
      data.activity_id = Number(fields.activity_id.value);
      data.scope = fields.scope.value;
    }
    feedback.textContent = "";
    const unlock = lockDialog(compose, form.querySelector(".s"), "正在核对…");
    try {
      const result = await apiRequest(root+"/preview", data);
      data.preview_token = result.preview_token;
      key = crypto.randomUUID();
      check.querySelector("h3").textContent = data.title;
      check.querySelector("p").textContent = data.body;
      check.querySelector("b").textContent = result.scope+" · "+result.count+" 人";
      check.querySelector("[role=alert]").textContent = "";
      uncertain = false;
      send.textContent = data.planned_at?"确认定时 · "+data.planned_at.replace("T"," "):"确认发送";
      check.showModal();
    } catch (error) { feedback.textContent = error.message; }
    finally { unlock(); }
  });
  function show(row) {
    detail.querySelector("h3").textContent = row.title;
    detail.querySelector("small").textContent = (row.activity_title || (row.scope==="全校"?"校园公告":"学院通知"))+" · "+row.sent_at;
    detail.querySelector("p").textContent = row.withdrawn_at ? "" : row.body;
    detail.querySelector("details").open=false;
    detail.querySelector("b").textContent = row.scope+" "+row.count+" 人　已读 "+row.read_count+"　未读 "+row.unread_count;
    const alert=detail.querySelector("[role=alert]");
    alert.textContent=row.withdrawn_at?"已撤回":"";
    detail.querySelector("#members").textContent=row.members.map(m=>m.name+" "+m.suffix+(m.read_at?" 已读":" 未读")).join("、");
    detail.querySelector("#manage").hidden=!!row.withdrawn_at;
    detail.querySelectorAll("[data-op]").forEach(b=>{
      const op=b.dataset.op;
      b.disabled=(op==="remind"&&!row.unread_count)||(row.activity_status==="cancelled"&&op!=="withdraw");
      b.onclick=async()=>{
        if(op==="correct"){
          detail.close();
          const item={...row,scope:"all",parent_id:row.id,title:("更正："+row.title).slice(0,100)};
          if(row.kind==="campus" && row.scope!=="全校" && !fields.kind.querySelector('[value=campus]')){
            item.kind="college";
            item.filters={college:row.scope.split(" / ")[0]};
          }
          item.scope=({"活动宣传":"promo","已签到":"present","未签到":"absent"})[row.scope]||"all";
          restore(item);
          return;
        }
        if(op==="withdraw"&&!confirm("撤回后接收人将无法查看原文，确定撤回？"))return;
        b.disabled=true;
        try{
          const r=await apiRequest(root+"/"+row.id+"/"+op,{});
          if(op==="withdraw")location.reload();
          else alert.textContent="已提醒 "+r.count+" 人";
        }catch(e){alert.textContent=e.message;b.disabled=false;}
      };
    });
    detail.showModal();
  }
  send.onclick = async () => {
    if (send.disabled) return;
    const unlock = lockDialog(check, send, uncertain ? "查询中…" : "发送中…");
    try {
      const result = uncertain ? await apiRequest("/api/me/receipts/"+key) : await apiRequest(root,data,"POST",key);
      if(result.plan_id){location.reload();return;}
      const row = uncertain ? await apiRequest(root+"/"+result.notice_id) : result;
      check.close();
      compose.close();
      unlock();
      show(row);
      detail.addEventListener("close", () => setTimeout(()=>{if(!compose.open)location.reload();},0), {once:true});
    } catch (error) {
      unlock();
      if (!error.code || ["SYS01","SYS02","SYS03"].includes(error.code) || uncertain) {
        uncertain = true;
        send.textContent = "重新查询";
        check.querySelector("[role=alert]").textContent = "发送结果暂未确认，请查询发送记录。";
      } else {
        check.close();
        feedback.textContent = error.message;
      }
    }
  };
  if (form.dataset.record) {
    const url = new URL(location.href);
    url.searchParams.delete("notice_id");
    history.replaceState(null, "", url);
    apiRequest(root+"/"+form.dataset.record).then(show).catch(e=>showFeedback(e.message));
  }
  document.querySelectorAll("[data-notice]").forEach(button => button.onclick = async () => {
    try { show(await apiRequest(root+"/"+button.dataset.notice)); }
    catch(error) { showFeedback(error.message); }
  });
})();
