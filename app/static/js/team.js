(() => {
  const base = "/api" + location.pathname;
  async function run(button, url, data, method="POST") {
    if (button.disabled) return;
    button.disabled = true;
    try {
      await apiRequest(url, data, method);
      refreshPage("操作成功");
    } catch (e) {
      if (e.code !== "AUTH01") showFeedback(e.message);
      button.disabled = false;
    }
  }
  for (const el of document.querySelectorAll("[data-transfer]")) {
    el.onclick=()=>run(el, "/api/admin/transfers/"+el.dataset.transfer+"/decision", {action:el.value});
  }
  for (const el of document.querySelectorAll("[data-revoke]")) {
    el.onclick=()=>run(el, base+"/collaborators/"+el.dataset.revoke, {}, "DELETE");
  }
  for (const form of document.querySelectorAll("#collaborate, #handoff")) {
    form.onsubmit = e => {
      e.preventDefault();
      const data=Object.fromEntries(new FormData(form));
      const assign=form.id==="collaborate";
      const key=assign?"user_id":"receiver_id";
      data[key]=Number(data[key]);
      run(form.querySelector("button"), base+(assign?"/collaborators":"/transfers"), data);
    };
  }
})();
