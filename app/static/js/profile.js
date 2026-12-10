(() => {
  let version = Number(document.querySelector("[data-profile-version]").dataset.profileVersion);
  const help = document.getElementById("time-help");
  help?.addEventListener("change", async () => {
    help.disabled = true;
    try {
      const row = await apiRequest("/api/me/profile", {version, hide_time_help: !help.checked}, "PATCH");
      version = row.version;
      document.querySelector("[data-profile-version]").dataset.profileVersion=version;
      showFeedback("已保存提醒设置");
    } catch (error) {
      help.checked = !help.checked;
      showFeedback(error.message);
    } finally {
      help.disabled = false;
    }
  });

  const avatar = document.querySelector("#avatar form");
  const crop = document.getElementById("crop");
  const canvas = crop.querySelector("canvas");
  const ranges = [...crop.querySelectorAll("input")];
  let photo;
  function draw() {
    const [zoom, x, y] = ranges.map(el => el.valueAsNumber / 100);
    const size = Math.min(photo.width, photo.height) / (1 + zoom * 3);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(photo, (photo.width-size)*x, (photo.height-size)*y, size, size, 0, 0, 384, 384);
  }
  crop.addEventListener("input", draw);
  avatar.elements.file.addEventListener("change", async event => {
    const input = event.target;
    const file = input.files[0];
    photo?.close();
    photo = null;
    crop.hidden = true;
    const alert = avatar.querySelector("[role=alert]");
    alert.textContent = "";
    if (!file) return;
    try {
      if (!["image/jpeg","image/png"].includes(file.type) || file.size > 5000000) throw Error();
      const image = await createImageBitmap(file);
      if (file !== input.files[0]) { image.close(); return; }
      photo = image;
      draw();
      crop.hidden = false;
    } catch {
      alert.textContent = "请选择不超过 5 MB 的有效 JPEG 或 PNG 图片";
      input.value = "";
    }
  });
  function bind(id, send) {
    const dialog = document.getElementById(id);
    const form = dialog.querySelector("form");
    const alert = form.querySelector("[role=alert]");
    dialog.addEventListener("close", () => {
      alert.textContent = "";
      form.reset();
      if (form === avatar) {
        photo?.close();
        photo = null;
        crop.hidden = true;
      }
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (dialog.hasAttribute("aria-busy")) return;
      const data = Object.fromEntries(new FormData(form));
      const unlock = lockDialog(dialog, form.querySelector(".s"), "保存中…");
      try {
        await send(data, event.submitter);
        if (id === "change-password") {sessionStorage.setItem("notice:/login","密码已更新，请重新登录"); location.replace("/login");}
        else refreshPage("已保存");
      } catch (error) {
        alert.textContent = Object.values(error.errors || {})[0] || error.message;
        unlock();
      }
    });
  }
  bind("contact", data => apiRequest("/api/me/profile", {...data, version}, "PATCH"));
  bind("change-password", data => apiRequest("/api/me/password", data));
  const remove = document.getElementById("remove-avatar");
  if (remove) {
    remove.type = "submit";
    remove.formNoValidate = true;
  }
  bind("avatar", async (_, submitter) => {
    if (remove && remove === submitter) return apiRequest("/api/me/avatar", {version}, "DELETE");
    if (!photo) throw new Error("请等待图片加载完成");
    const form = new FormData();
    form.set("version", version);
    form.set("file", await new Promise(resolve => canvas.toBlob(resolve)), "avatar.png");
    return apiRequest("/api/me/avatar", form);
  });
})();
