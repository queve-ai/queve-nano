// The theme of the pages (docs/design/software-architecture.md, 2.10): that of the system, unless the
// person changes it with the button of the header; the choice is kept in the browser. Each press goes to
// the other theme; if it is the one of the system, the choice is forgotten and the page follows the system
// again. Loaded in <head>, without defer, so that the page is painted in its theme from the start. The
// button ([data-theme-toggle]) is hidden without JavaScript.
// The one theme of queve: the same rule as the interfaces built with @queve/ui-kit (frontend/ui-kit/src/theme.ts),
// the key "queve-theme" and the theme in force always in data-theme of <html>, "light" or "dark".
(function () {
  var KEY = "queve-theme", root = document.documentElement;
  var system = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var chosen = null;   // without storage (a private window), the choice lasts while the page is open
  function stored() {
    if (chosen) return chosen;
    try { var t = localStorage.getItem(KEY); return t === "light" || t === "dark" ? t : null; } catch (e) { return null; }
  }
  function systemTheme() { return system && system.matches ? "dark" : "light"; }
  function current() { return stored() || systemTheme(); }
  function apply() { root.setAttribute("data-theme", current()); }
  function show(button) {
    var dark = current() === "dark";
    var label = dark ? "Usar el tema claro" : "Usar el tema oscuro";
    button.setAttribute("aria-label", label);
    button.title = label;
    var use = button.querySelector("use");
    if (use) use.setAttribute("href", "/site/icons.svg#" + (dark ? "i-tema-claro" : "i-tema-oscuro"));
    button.hidden = false;
  }
  function showAll() { document.querySelectorAll("[data-theme-toggle]").forEach(show); }
  function choose(theme) {
    var keep = theme === systemTheme() ? null : theme;
    try { if (keep) localStorage.setItem(KEY, keep); else localStorage.removeItem(KEY); chosen = null; }
    catch (e) { chosen = keep; }
    apply();
    showAll();
  }
  apply();
  document.addEventListener("DOMContentLoaded", function () {
    showAll();
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.addEventListener("click", function () { choose(current() === "dark" ? "light" : "dark"); });
    });
  });
  if (system && system.addEventListener) system.addEventListener("change", function () { apply(); showAll(); });
  // Another tab changed it.
  addEventListener("storage", function (event) { if (event.key === KEY) { apply(); showAll(); } });
})();
