const activityForm = document.getElementById("activity-form");
const publishDialog = document.getElementById("publish-dialog");

activityForm.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.isComposing && event.target.matches("input")) {
    event.preventDefault();
  }
});

function validateActivity(publish) {
  const fields = activityForm.elements;
  const payload = Object.fromEntries(new FormData(activityForm));
  const issues = {};
  for (const input of activityForm.querySelectorAll("input:not([type=hidden]),textarea")) {
    const key = input.name;
    payload[key] = input.value.trim();
    if (input.validity.badInput) issues[key] = "请检查输入格式";
    else if (!payload[key] && (publish || key === "title")) issues[key] = "请填写此项";
    else if (payload[key] && input.type === "number" && !/^\d+$/.test(payload[key])) {
      issues[key] = "请输入正整数";
    } else if (input.type === "number" && payload[key] && Number(payload[key]) < 1) {
      issues[key] = "请输入正整数";
    }
  }
  for (const key of ["title", "location", "description"]) {
    const max = key === "description" ? 2000 : 100;
    if (Array.from(payload[key]).length > max) issues[key] = "最多可输入 " + max + " 个字符";
  }
  if (publish) {
    for (const [start, end] of [["reg_start", "reg_end"], ["start_at", "end_at"], ["checkin_start", "checkin_end"]]) {
      if (payload[start] && payload[end] && payload[start] >= payload[end]) {
        issues[end] = "截止时间须晚于开始时间";
      }
    }
    if (payload.reg_end && payload.reg_end.replace("T", " ").replaceAll("-", "\u2011") <= document.body.dataset.serverTime) {
      issues.reg_end = "报名截止时间须晚于当前时间";
    }
    if (payload.start_at && payload.reg_end > payload.start_at) issues.reg_end = "报名截止时间不能晚于活动开始时间";
    if (payload.checkin_start && payload.checkin_start < payload.start_at) issues.checkin_start = "签到开始时间不能早于活动开始时间";
    if (payload.end_at && payload.checkin_end > payload.end_at) issues.checkin_end = "签到截止时间不能晚于活动结束时间";
  }
  document.getElementById("form-message").textContent = "";
  for (const span of activityForm.querySelectorAll("span.error")) {
    const key = span.id.replace("-error", "");
    const first = key === Object.keys(issues)[0];
    span.textContent = first ? issues[key] : "";
    fields.namedItem(key).setAttribute("aria-invalid", String(first));
  }
  if (Object.keys(issues).length) {
    const field = activityForm.querySelector('[aria-invalid="true"]');
    field.focus({preventScroll: true});
    field.scrollIntoView({block: "center"});
    return null;
  }
  return payload;
}

document.getElementById("publish").addEventListener("click", () => {
  const data = validateActivity(true);
  if (!data) return;
  publishDialog.querySelector("h3").textContent = data.title;
  publishDialog.querySelector('[data-value="location"]').textContent = data.location;
  for (const [key, start, end] of [
    ["registration", data.reg_start, data.reg_end],
    ["activity", data.start_at, data.end_at],
    ["checkin", data.checkin_start, data.checkin_end]
  ]) {
    const until = start.slice(0, 10) === end.slice(0, 10) ? end.slice(11) : end.replace("T", " ").replaceAll("-", "\u2011");
    publishDialog.querySelector('[data-value="' + key + '"]').textContent = start.replace("T", " ").replaceAll("-", "\u2011") + " 至 " + until;
  }
  publishDialog.querySelector('[data-value="capacity"]').textContent = data.capacity + " 人";
  publishDialog.querySelector('[data-value="points"]').textContent = data.points + " 分";
  publishDialog.showModal();
});

document.getElementById("confirm-publish").addEventListener("click", () => {
  publishDialog.close();
  activityForm.elements.namedItem("action").value = "publish";
  activityForm.requestSubmit();
});

for (const hint of activityForm.querySelectorAll("span.error:not(:empty)")) {
  const field = activityForm.elements.namedItem(hint.id.replace("-error", ""));
  if (field) field.setAttribute("aria-invalid", "true");
}
activityForm.querySelector('[aria-invalid="true"]')?.focus();
activityForm.addEventListener("submit", (event) => {
  const action = activityForm.elements.namedItem("action");
  if (!validateActivity(action.value === "publish")) {
    event.preventDefault();
    action.value = "save";
  }
});
const description = activityForm.elements.description;
function resizeDescription() {
  description.style.height = "auto";
  description.style.height = description.scrollHeight + 2 + "px";
}
description.addEventListener("input", resizeDescription);
window.addEventListener("resize", resizeDescription);
resizeDescription();

activityForm.addEventListener("input", event => {
  const input = event.target;
  const hint = document.getElementById(input.name + "-error");
  if (!hint) return;
  input.removeAttribute("aria-invalid");
  hint.textContent = "";
  document.getElementById("form-message").textContent = "";
});
