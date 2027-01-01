/* An assistant of queve in an authorised web (docs/design/documents.md, 7): a floating button that
   opens the assistant in a small frame. The assistant itself has «Enlarge» (over the whole page),
   «Reduce» and «Close»: it asks for them with postMessage (version 1), and the web tells it
   how it is shown. Only the messages of queve, from that frame, count. */
(function () {
  if (window.__queveAssistant) return;
  window.__queveAssistant = true;
  var src = {{ src|safe }};
  var origin = new URL(src).origin;
  var css = {
    button: "position:fixed;right:20px;bottom:20px;z-index:2147483000;padding:12px 18px;border-radius:999px;border:0;background:#212121;color:#fff;font:600 15px system-ui,sans-serif;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.25)",
    small: "position:fixed;right:20px;bottom:76px;z-index:2147483000;width:min(420px,calc(100vw - 40px));height:min(620px,calc(100vh - 110px));border:1px solid #ddd;border-radius:14px;background:#fff;box-shadow:0 8px 30px rgba(0,0,0,.25)",
    full: "position:fixed;inset:0;z-index:2147483000;width:100%;height:100%;border:0;background:#fff"
  };
  var button = document.createElement("button");
  button.type = "button";
  button.textContent = {{ ask|safe }};
  button.setAttribute("aria-expanded", "false");
  button.style.cssText = css.button;
  var frame = document.createElement("iframe");
  frame.title = {{ title|safe }};
  frame.setAttribute("allow", "clipboard-write; fullscreen");
  var state = "closed";

  function tell() {
    if (frame.contentWindow && state !== "closed") frame.contentWindow.postMessage({ type: "queve:mode", version: 1, mode: state }, origin);
  }
  function show(next) {
    state = next;
    if (next !== "closed" && !frame.src) frame.src = src;
    frame.style.cssText = (next === "full" ? css.full : css.small) + (next === "closed" ? ";display:none" : "");
    button.style.display = next === "full" ? "none" : "block";
    button.setAttribute("aria-expanded", next === "closed" ? "false" : "true");
    tell();
  }
  button.addEventListener("click", function () { show(state === "closed" ? "small" : "closed"); });
  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (event.origin !== origin || event.source !== frame.contentWindow || data.version !== 1) return;
    if (data.type === "queve:ready") tell();
    if (data.type === "queve:expand") show("full");
    if (data.type === "queve:shrink") show("small");
    if (data.type === "queve:close") { show("closed"); button.focus(); }
  });
  document.body.appendChild(frame);
  document.body.appendChild(button);
  show("closed");
})();
