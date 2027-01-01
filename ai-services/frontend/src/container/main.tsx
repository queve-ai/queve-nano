// The entry of the frame of the services on another platform (App.tsx), built apart from the shell (vite.container.config.ts).
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { setCsrf } from "@queve/ui-kit/api";
import { App } from "./App";

const root = document.getElementById("queve-services");
if (root) {
  const csrf = root.dataset.csrf ?? "";
  setCsrf(csrf);
  createRoot(root).render(<StrictMode><App csrf={csrf} title={root.dataset.title ?? ""} /></StrictMode>);
}
