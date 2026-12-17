(() => {
  const $ = id => document.getElementById(id);
  const form = $("activity-form");
  const field = key => form.elements.namedItem(key);
  let editing = !!form.dataset.id;
  const updating = form.dataset.published === "1";
  const mode = JSON.parse(form.dataset.mode);
  const help = $("time-help");
  const review = $("publish-dialog");
  const title = $("form-message");
  const names = {reg_start: "开始报名", reg_end: "截止报名", start_at: "活动开始",
    end_at: "活动结束", checkin_start: "开放签到", checkin_end: "截止签到", location: "活动地点"};
  const times = Object.keys(names).slice(0, 6);
  const text = (parent, tag, value) => {
    const element = document.createElement(tag);
    element.textContent = value;
    parent.append(element);
    return element;
  };
  let dirty = false;
  let submitting = false;
  const scopeRows = $("scope-rows");
  const scopeLocked = scopeRows.dataset.locked === "1";
  let scopeData = JSON.parse($("scopes").value);
  function syncScopes() {
    $("scopes").value = JSON.stringify(scopeData);
    $("scopes").dispatchEvent(new Event("input", {bubbles:true}));
  }
  function drawScopes() {
    scopeRows.replaceChildren();
    if (!scopeData.length) text(scopeRows, "p", "全校学生");
    scopeData.forEach((item,i) => {
      const row = document.createElement("div");
      row.className = "half";
      for (const [key,label] of Object.entries({college:"学院",major:"专业",entry_year:"入学年份",class_name:"班级"})) {
        const input = document.createElement("input");
        input.placeholder = label;
        input.setAttribute("aria-label", label + (i + 1));
        if (key === "college") input.setAttribute("list","colleges");
        input.value = item[key] || "";
        input.readOnly = scopeLocked;
        input.addEventListener("input", () => { item[key]=input.value;syncScopes(); });
        row.append(input);
      }
      if (!scopeLocked) {
        const remove = text(row,"button","移除此范围");
        remove.type="button"; remove.className="t";
        remove.onclick=() => {scopeData.splice(i,1);drawScopes();syncScopes();};
      }
      scopeRows.append(row);
    });
  }
  drawScopes();
  $("add-scope")?.addEventListener("click", () => {
    scopeData.push({});drawScopes();syncScopes();scopeRows.lastElementChild.querySelector("input").focus();
  });

  let timer, storing, generation = 0;
  const status = $("save-status");
  function autosave() {
    clearTimeout(timer);
    if (!dirty || submitting || form.inert || review.open || !$("title").value.trim()) return;
    if (storing) return;
    const snapshot = generation;
    const body = Object.fromEntries(new FormData(form));
    for (const k of ["csrf_token","preview_token","cover","request_key","remove_cover"]) delete body[k];
    body.action = updating ? "update" : "save";
    if (updating) body.revision = status.dataset.revision;
    const path = "/api/admin/activities/" + (editing ? form.dataset.id+"/revision" : "drafts");
    status.textContent = "保存中…";
    storing = apiRequest(path,body,editing ? "PATCH":"POST").then(data => {
      if (updating) status.dataset.revision = data.version;
      else {
        field("version").value = data.version;
        if (!editing) {
          editing=true;
          form.dataset.id = data.activity_id;
          form.action = "/admin/activities/" + data.activity_id;
          history.replaceState(null,"",form.action+"/edit");
        }
      }
      const fileChange = custom && imageUrl || field("remove_cover")?.value === "1";
      if (generation === snapshot && !fileChange) dirty=false;
      status.textContent = fileChange ? "文字已保存，封面待提交" : "已保存草稿";
    }).catch(error => {
      status.textContent = "自动保存失败 · " + error.message;
    }).finally(() => {
      storing=null;
      if (snapshot !== generation) timer=setTimeout(autosave,3000);
    });
  }
  form.addEventListener("focusout", e => {
    if (!e.relatedTarget?.closest("button") && e.target.matches("input,textarea")) autosave();
  });
  let manualEnd = editing || !!$("end_at").value;
  const baseClock = Date.parse(document.body.dataset.serverTime.replace(" ", "T") + "Z");
  const stamp = () => new Date(baseClock + performance.now()).toISOString().slice(0, 16);
  const shift = (date, minutes) => {
    if (!date || !Number.isFinite(Date.parse(date + "Z"))) return "";
    return new Date(Date.parse(date + "Z") + minutes * 60000).toISOString().slice(0, 16);
  };

  if (form.dataset.showHelp === "1") help.showModal();
  $("got-it").addEventListener("click", async event => {
    const skip = $("skip-help");
    if (!skip || skip.checked === skip.defaultChecked) return help.close();
    const unlock = lockDialog(help, event.currentTarget, "保存中…");
    try {
      const result = await apiRequest("/api/me/profile", {
        version: Number(form.dataset.userVersion), hide_time_help: skip.checked
      }, "PATCH");
      form.dataset.userVersion = result.version;
      skip.defaultChecked = skip.checked;
      help.close();
    } catch (error) {
      $("help-error").textContent = error.message;
    } finally {
      unlock();
    }
  });
  help.addEventListener("close", () => {
    if ($("skip-help")) $("skip-help").checked = $("skip-help").defaultChecked;
  });

  function redraw() {
    const groups = new Map();
    const start = $("start_at").value;
    const end = $("end_at").value;
    const minutes = (Date.parse(end + "Z") - Date.parse(start + "Z")) / 60000;
    $("length").textContent = minutes > 0 ? "活动时长 " + minutes + " 分钟" : "";
    for (const key of times) {
      const instant = key === "reg_start" && mode.immediate;
      const value = instant ? stamp() : $(key).value;
      if (!value) continue;
      const label = names[key] + (instant ? "（发布时）" : "");
      groups.set(value, [...(groups.get(value) || []), label]);
    }
    const rail = $("rail");
    rail.replaceChildren();
    for (const date of [...groups.keys()].sort()) {
      const line = text(rail, "div", groups.get(date).join(" / "));
      line.append(document.createElement("br"));
      text(line, "strong", date.replace("T", " "));
    }
    if (!groups.size) text(rail, "p", "选择活动时间后预览安排");
    field("schedule_mode").value = JSON.stringify(mode);
  }

  function update(key) {
    const start = $("start_at").value;
    const write = (name, value) => {
      if (!$(name).readOnly) $(name).value = value;
    };
    if (key === "start_at" && !manualEnd) write("end_at", shift(start, 120));
    if (key === "end_at") manualEnd = true;
    const end = $("end_at").value;
    if (key === "reg_end") {
      delete mode.lead_minutes;
      $("lead").value = "";
    }
    if (key === "checkin_start") delete mode.offset_minutes;
    if (key === "checkin_end") {
      delete mode.duration_minutes;
      $("duration").value = "";
    }
    $("adjustment").textContent = "";
    if (mode.lead_minutes != null && start && !$("reg_end").readOnly) {
      let cutoff = shift(start, mode.lead_minutes * -1);
      if (mode.lead_minutes === 120 && cutoff <= (mode.immediate ? stamp() : $("reg_start").value)) {
        cutoff = start;
        $("adjustment").textContent = "报名时间不足，已调整为活动开始时截止。";
      }
      write("reg_end", cutoff);
    }
    if (mode.offset_minutes != null && start) write("checkin_start", shift(start, mode.offset_minutes));
    if (mode.duration_minutes && $("checkin_start").value) {
      const cutoff = shift($("checkin_start").value, mode.duration_minutes);
      write("checkin_end", end && end < cutoff ? end : cutoff);
    }
    redraw();
  }
  function immediate() {
    if (!$("instant")) return;
    mode.immediate = $("instant").checked;
    $("reg_start").disabled = mode.immediate;
    if (mode.immediate) $("reg_start").value = "";
  }
  immediate();
  for (const [key, prop, input] of [["lead","lead_minutes","reg_end"],["duration","duration_minutes","checkin_end"]]) {
    const select = $(key);
    select.value = mode[prop] ?? "";
    select.addEventListener("change", () => {
      if (select.value === "") {
        delete mode[prop];
        $(input).focus();
      } else mode[prop] = Number(select.value);
      update(key);
    });
  }
  $("instant")?.addEventListener("change", () => { immediate(); update("instant"); });
  for (const key of times) $(key).addEventListener("input", () => update(key));
  $("automatic").addEventListener("click", () => {
    dirty = true;
    if (!$("reg_end").readOnly) mode.lead_minutes = $("lead").value = 120;
    if (!$("checkin_start").readOnly) mode.offset_minutes = 0;
    if (!$("checkin_end").readOnly) mode.duration_minutes = $("duration").value = 30;
    update("automatic");
  });
  redraw();

  const image = $("cover-image");
  let custom = image.src.includes("/cover") && image.src.includes("/api/");
  let imageUrl;
  function defaultImage() {
    if (custom) return;
    const categories = ["志愿服务","学术讲座","文体活动","社会实践","创新创业","其他活动"];
    const index = categories.indexOf($("category").value);
    image.src = "/static/images/cover" + (index < 0 ? 5 : index) + ".png";
  }
  $("category").addEventListener("change", defaultImage);
  let selectedCover, validatingCover;
  async function validateCover(input) {
    const file = input.files[0];
    if (!file) return;
    const next = URL.createObjectURL(file);
    try {
      if (file.size > 5000000 || !["image/jpeg","image/png"].includes(file.type)) {
        throw new Error();
      }
      const candidate = new Image();
      candidate.src = next;
      await candidate.decode();
      if (file !== input.files[0]) {
        URL.revokeObjectURL(next);
        return;
      }
      if (candidate.naturalWidth * candidate.naturalHeight > 20000000) throw new Error();
    } catch {
      URL.revokeObjectURL(next);
      if (file !== input.files[0]) return;
      const previous = new DataTransfer();
      if (selectedCover) previous.items.add(selectedCover);
      input.files = previous.files;
      $("cover-error").textContent = "请选择可读取的 JPEG 或 PNG 图片，最大 5 MB、2000 万像素";
      return;
    }
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    selectedCover = file;
    image.src = imageUrl = next;
    custom = true;
    field("remove_cover").value = "0";
  }
  $("cover")?.addEventListener("change", event => {
    validatingCover = validateCover(event.target);
  });
  $("remove-cover")?.addEventListener("click", () => {
    dirty = true;
    selectedCover = undefined;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = undefined;
    $("cover-error").textContent = "";
    $("cover").value = "";
    field("remove_cover").value = "1";
    custom = false;
    defaultImage();
  });

  function fail(key, message) {
    const box = $(key + "-error");
    if (!box) {
      title.textContent = message;
      title.scrollIntoView({block: "center"});
      return;
    }
    box.textContent = message;
    const input = $(key);
    input.setAttribute("aria-invalid", "true");
    input.focus({preventScroll:true});
    input.scrollIntoView({block: "center"});
  }
  form.addEventListener("input", event => {
    dirty = true;
    generation++;
    clearTimeout(timer);timer=setTimeout(autosave,3000);
    title.textContent = "";
    const input = event.target;
    input.removeAttribute("aria-invalid");
    const box = $(input.id + "-error");
    if (box) box.textContent = "";
  });
  window.addEventListener("beforeunload", event => {
    if (dirty && !submitting) { event.preventDefault(); event.returnValue = true; }
  });
  form.addEventListener("submit", event => { if (!submitting) event.preventDefault(); });
  async function commit() {
    clearTimeout(timer);
    if (storing) await storing;
    if (validatingCover) await validatingCover;
    if (submitting) return;
    submitting = true;
    form.requestSubmit();
  }
  form.querySelector("[data-testid=activities-save]")?.addEventListener("click", () => {
    if (!$("title").value.trim()) return fail("title", "请填写此项");
    field("action").value = "save";
    commit();
  });

  function showPreview(result) {
    const contents = $("review");
    contents.replaceChildren();
    $("review-title").textContent = $("title").value;
    if (updating) {
      const changedCapacity = result.capacity !== result.previous_capacity;
      if (!Object.keys(result.diff).length && !changedCapacity) return commit();
      if (changedCapacity) {
        text(contents, "b", "名额上限");
        text(contents, "p", result.previous_capacity + " 人 → " + result.capacity + " 人");
      }
      for (const [key, values] of Object.entries(result.diff)) {
        text(contents, "b", names[key]);
        text(contents, "p", "原　" + values.before);
        text(contents, "p", "新　" + values.after);
      }
      const notice = result.affected_count ?
        "通知 " + result.registered + " 位报名学生和 " + result.queued + " 位候补学生。" :
        (changedCapacity && result.queued && result.capacity > result.previous_capacity
          ? "如有空位，将按候补顺序发出留位通知。" : "本次无需发送安排变更通知。");
      $("confirm-publish").textContent = result.affected_count ? "确认修改并通知" : "确认修改";
      text(contents, "p", notice + (result.exit_until ? "可退出至 " + result.exit_until : "")).className = "hint";
    } else {
      const thumbnail = image.cloneNode();
      thumbnail.removeAttribute("id");
      thumbnail.style.width = "120px";
      contents.append(thumbnail);
      text(contents, "p", $("category").value + "　·　" + $("organizer").value + "　·　" + $("location").value);
      for (const [label, start, end] of [["报名","reg_start","reg_end"],["活动","start_at","end_at"],["签到","checkin_start","checkin_end"]]) {
        const from = result.schedule[start], to = result.schedule[end];
        const range = from.slice(0, 16) + " 至 " + (from.slice(0,10) === to.slice(0,10) ? to.slice(11,16) : to.slice(0,16));
        text(contents, "p", label + "　" + range).style.wordBreak = "keep-all";
      }
      text(contents,"p","报名范围　"+result.audience+($("wait_enabled").value==="1" ? "　·　可候补" : ""));
      text(contents, "b", "容量 " + $("capacity").value + " 人　每人 " + $("points").value + " 分");
      text(contents, "p", "首次报名后锁定活动名称、分类、主办单位和积分。").className = "hint";
    }
    review.showModal();
  }
  $("publish").addEventListener("click", async event => {
    const button = event.currentTarget;
    clearTimeout(timer);
    if (storing) await storing;
    if (validatingCover) await validatingCover;
    field("action").value = updating ? "update" : "publish";
    field("preview_token").value = "";
    const payload = new FormData(form);
    if (editing) payload.set("activity_id", form.dataset.id);
    title.textContent = "";
    button.disabled = true;
    form.inert = true;
    try {
      const result = await apiRequest("/api/admin/activities/preview", payload);
      field("preview_token").value = result.preview_token;
      form.inert = false;
      button.disabled = false;
      button.focus();
      showPreview(result);
    } catch (error) {
      form.inert = false;
      button.disabled = false;
      const first = Object.entries(error.errors || {})[0];
      if (first) fail(...first);
      else fail("form", error.message);
    }
  });
  $("confirm-publish").addEventListener("click", () => { review.close(); commit(); });
})();
