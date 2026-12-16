const savedTheme = (() => {
  try {
    return localStorage.getItem("lg-theme");
  } catch {
    return null;
  }
})();
document.documentElement.dataset.theme =
  savedTheme === "dark" ||
  (savedTheme !== "light" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches)
    ? "dark"
    : "light";
