const registerButton = document.querySelector("[data-register]");
registerButton?.addEventListener("click", async () => {
  registerButton.disabled = true;
  try {
    await apiRequest(registerButton.dataset.register, {});
    refreshPage();
  } catch (error) {
    if (error.code === "AUTH01") return;
    if (error.code?.startsWith("REG") || error.code === "SYS02") {
      refreshPage(error.message);
    } else {
      showFeedback(error.message);
      registerButton.disabled = false;
    }
  }
});
