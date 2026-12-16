(() => {
  const units=JSON.parse(document.getElementById("units").textContent);
  const fill=(id,rows)=>document.getElementById(id).replaceChildren(...rows.map(u=>new Option(u.aliases?u.name+"（原 "+u.aliases+"）":u.name,u.name)));
  const find=name=>document.querySelector("input[name="+name+"]");
  fill("colleges",units.filter(u=>u.kind==="college"));
  const type=document.querySelector("select[name=unit_type]");
  if(type) {
    const syncDepartments=()=>fill("departments",units.filter(u=>u.kind===type.value));
    type.addEventListener("change",()=>{
      find("department").value="";
      syncDepartments();
    });
    type.form.addEventListener("reset",()=>queueMicrotask(syncDepartments));
    syncDepartments();
  }
  if (!find("college")) return;
  function sync() {
    let college=units.find(u=>u.kind==="college" && u.name===find("college").value);
    const majors=units.filter(u=>u.kind==="major" && u.parent_id===college?.id);
    fill("majors",majors);
    let major=majors.find(u=>u.name===find("major").value);
    const grades=units.filter(u=>u.kind==="grade" && u.parent_id===major?.id);
    fill("grades",grades);
    const year=find("entry_year").value;
    const grade=grades.find(u=>u.name===year);
    fill("classes",units.filter(u=>u.kind==="class" && (grade ? u.parent_id===grade.id :
      !grades.length && year && u.parent_id===major?.id)));
  }
  for (const key of ["college","major","entry_year"]) find(key).oninput=()=>{
    if(key==="college") find("major").value="";
    if(key!=="entry_year") find("entry_year").value="";
    find("class_name").value="";
    sync();
  };
  find("college").form.addEventListener("reset",()=>queueMicrotask(sync));
  sync();
})();
