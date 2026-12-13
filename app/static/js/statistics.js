document.getElementById("export-statistics")?.addEventListener("click", async () => {
  try {
    await downloadExport("/api/admin/statistics/export", Object.fromEntries(new URLSearchParams(location.search)));
  } catch (error) {
    if (error.code !== "AUTH01") showFeedback(error.message);
  }
});
