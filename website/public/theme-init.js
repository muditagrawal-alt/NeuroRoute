// Apply the saved or system theme before first paint (no inline script needed under strict CSP).
(function () {
  var mode = null;
  try {
    mode = localStorage.getItem("nr-theme");
  } catch (e) {}
  if (mode !== "light" && mode !== "dark") {
    mode = window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  document.documentElement.classList.toggle("dark", mode === "dark");
})();
