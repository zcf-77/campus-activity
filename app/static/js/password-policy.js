(() => {
  const form = document.querySelector("form[data-password-policy]");
  if (!form) return;
  const fields = form.elements;
  const password = fields.new_password || fields.password;
  const confirm = fields.confirm_password || fields.confirm;
  const note = form.querySelector("[data-password-note]");
  const reveal = form.querySelector("[data-show-password]");
  const meter = document.createElement("meter");
  meter.min = 0;
  meter.max = 3;
  meter.low = 1.5;
  meter.high = 2.5;
  meter.optimum = 3;
  meter.setAttribute("aria-label", "密码强度");
  meter.hidden = true;
  note.before(meter);

  function explain(value) {
    const size = Array.from(value).length;
    if (!value) return "8～14 字符需含大写、小写、数字、符号中的三类，也可用 15～64 字符长短语";
    if (!value.trim() || size < 8 || size > 64) return "密码须为 8 至 64 个字符";
    const groups = [/\p{Lu}/u, /\p{Ll}/u, /\p{Nd}/u, /[^\p{L}\p{N}\s]/u].filter(re => re.test(value)).length;
    if (size < 15 && groups < 3) return "请使用大小写字母、数字、特殊符号中的至少三类";
    const normalized = value.normalize("NFKC").toLowerCase();
    const flat = normalized.replace(/\s/g, "");
    if (new Set(flat).size < 4 || /(.)\1{3}/u.test(flat) || /^(.+?)\1{2,}$/u.test(flat)) return "请避免重复字符或片段";
    for (const seq of ["01234567890", "abcdefghijklmnopqrstuvwxyz", "qwertyuiop", "asdfghjkl", "zxcvbnm"]) {
      for (let i=0; i<=seq.length-5; i++) {
        const part=seq.slice(i,i+5);
        if (flat.includes(part) || flat.includes([...part].reverse().join(""))) return "请避免连续的数字、字母或键盘序列";
      }
    }
    if (/password|p@ssword|passw0rd|admin|qwerty|welcome|iloveyou|letmein/.test(flat)) return "密码过于常见，请换一个";
    for (const key of ["identifier","mobile","email","name"]) {
      const part=fields[key]?.value.trim().normalize("NFKC").toLowerCase().split("@")[0];
      if (part && part.length >= (key==="name"?2:3) && normalized.includes(part)) return "请避免使用个人信息";
    }
    if (fields.current_password?.value===value) return "新密码不能与当前密码相同";
    return "";
  }
  function update() {
    const value = password.value;
    const issue = explain(value);
    const mismatch = confirm.value && confirm.value !== value;
    meter.hidden = !value;
    meter.value = issue ? 1 : Array.from(value).length>=15 ? 3 : 2;
    note.textContent = issue || (mismatch ? "两次密码不一致" : meter.value===3 ? "强度较高" : "强度合格");
    password.setCustomValidity(value ? issue : "");
    confirm.setCustomValidity(mismatch ? "两次密码不一致" : "");
  }
  function visibility(show) {
    for (const el of [password, confirm, fields.current_password]) {
      if (el) el.type = show ? "text" : "password";
    }
    reveal.checked = show;
  }
  form.addEventListener("input", update);
  reveal.addEventListener("change", () => visibility(reveal.checked));
  form.addEventListener("reset", () => {
    visibility(false);
    queueMicrotask(update);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) visibility(false);
  });
  update();
})();
