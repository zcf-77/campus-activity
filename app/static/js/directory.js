(() => {
  const units=JSON.parse(document.getElementById("units").textContent);
  const fill=(id,rows)=>document.getElementById(id).replaceChildren(...rows.map(u=>new Option(u.name,u.name)));
  const find=name=>document.querySelector("input[name="+name+"]");
  fill("colleges",units.filter(u=>u.kind==="college"));
  fill("departments",units.filter(u=>["department","college"].includes(u.kind)));
  if (!find("college")) return;
  function sync() {
    let college=units.find(u=>u.kind==="college" && u.name===find("college").value);
    const majors=units.filter(u=>u.kind==="major" && u.parent_id===college?.id);
    fill("majors",majors);
    let major=majors.find(u=>u.name===find("major").value);
    fill("classes",units.filter(u=>u.kind==="class" && u.parent_id===major?.id));
  }
  for (const key of ["college","major","entry_year"]) find(key).oninput=()=>{
    if(key==="college") find("major").value="";
    find("class_name").value="";
    sync();
  };
  sync();
})();
