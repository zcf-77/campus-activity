for (const form of document.querySelectorAll("form[data-live-filter]")) {
  const start = form.elements.from_date;
  const end = form.elements.to_date;
  function checkDates() {
    if (start && end) {
      end.setCustomValidity(start.value && end.value && end.value < start.value ? "截止日期不能早于起始日期" : "");
    }
  }
  form.addEventListener("input", event => {
    if (event.target.type === "date") {
      if (form.elements.period) form.elements.period.value = "";
      checkDates();
    }
  });
  form.addEventListener("change", event => {
    if (event.target.tagName !== "SELECT") return;
    if (event.target.name === "period") {
      start.value = end.value = "";
      checkDates();
    }
    form.requestSubmit();
  });
  form.addEventListener("keydown", event => {
    if (event.target.type === "search" && event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("search", event => {
    if (!event.target.value && new URLSearchParams(location.search).get("q")) form.requestSubmit();
  }, true);
  form.addEventListener("formdata", e => {
    for (const [key, val] of [...e.formData]) if (!val) e.formData.delete(key);
  });
}
