// The messages between the assistant and the web that embeds it, version 1
// (services/documents/templates/documents/widget.js): the web can change the theme and, with the
// floating button, says how the assistant is shown (small or over the whole page); the assistant
// says that it is ready, and asks to be enlarged, reduced or closed. Only the authorised webs count.

export type FrameMode = "small" | "full" | null;
import type { Boot } from "./boot";
import { t } from "../texts";

export function toParent(boot: Boot, type: "queve:ready" | "queve:close" | "queve:expand" | "queve:shrink"): void {
  if (boot.mode !== "embed" || window.parent === window) return;
  for (const origin of boot.embed?.origins ?? []) window.parent.postMessage({ type, version: 1 }, origin);
}

/** The web that embeds this frame, if it is one of the authorised ones. */
export function parentOrigin(boot: Boot): string {
  const allowed = boot.embed?.origins ?? [];
  const candidates = [
    ...Array.from((window.location as Location & { ancestorOrigins?: DOMStringList }).ancestorOrigins ?? []),
    document.referrer ? new URL(document.referrer).origin : "",
  ];
  return candidates.find((origin) => allowed.includes(origin)) ?? "";
}

// «Sign in with your account» inside another web: the page of the frame (an own page of the service with `frame`,
// @queve/ui-kit/own-page) gives its component `login`, which opens a window of queve with the usual login; the window
// hands this frame a grant, and the page gives the component a new context with its tokens of context
// (app/elements.tsx paints the app again, with the person).
let frameLogin: (() => Promise<void>) | null = null;

export function setFrameLogin(login: (() => Promise<void>) | null): void {
  frameLogin = login;
}

export function loginInFrame(boot: Boot): Promise<void> {
  if (!boot.embed?.login || !frameLogin) return Promise.reject(new Error(t("This website does not let you sign in with an account.")));
  return frameLogin();
}
