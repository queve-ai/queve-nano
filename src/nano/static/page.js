// The theme: the one of the system, unless the person chooses the other one. The choice is kept
// in the browser. Loaded in <head>, so that the page is painted in its theme from the start.
// Adapted from queve (Apache-2.0).
(function () {
  var KEY = "queve-theme", root = document.documentElement;
  var system = window.matchMedia("(prefers-color-scheme: dark)"), chosen = null;
  try { chosen = localStorage.getItem(KEY); } catch (e) { /* a private window */ }
  function current() { return chosen === "light" || chosen === "dark" ? chosen : system.matches ? "dark" : "light"; }
  function apply() {
    var dark = current() === "dark";
    root.setAttribute("data-theme", current());
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.title = dark ? button.dataset.light : button.dataset.dark;
      button.setAttribute("aria-label", button.title);
      button.querySelector("use").setAttribute("href", "/portal/static/icons.svg#" + (dark ? "light" : "dark"));
      button.hidden = false;
    });
  }
  apply();
  system.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", function () {
    apply();
    document.addEventListener("click", function (event) {
      if (!event.target.closest("[data-theme-toggle]")) return;
      var next = current() === "dark" ? "light" : "dark";
      chosen = next === (system.matches ? "dark" : "light") ? null : next;
      try { if (chosen) localStorage.setItem(KEY, chosen); else localStorage.removeItem(KEY); } catch (e) { /* only this page */ }
      apply();
    });
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      if (!navigator.clipboard) return;
      button.hidden = false;
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(document.getElementById(button.dataset.copy).textContent)
          .then(function () { button.textContent = button.dataset.done; });
      });
    });
    document.querySelectorAll("[data-send]").forEach(function (field) {
      field.addEventListener("change", function () { field.form.submit(); });
    });
  });
})();
