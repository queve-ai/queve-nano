// The routes of the app, inside the address of the assistant (the addresses do not change:
// docs/design/addresses.md). Django serves the same page at each of them, and the app reads the
// path; moving between them does not reload the page.
import { useSyncExternalStore } from "react";

export type Route =
  | { name: "chat" }
  /** `base`: the address of the expert of the document (this one, or another of the project when
   *  the questions go to all of them). `highlight`: a fragment (hl); `element`: an element of the
   *  conversion (el), to cite without the index. */
  | { name: "doc"; base: string; doc: string; page: number | null; highlight: number | null; anchor: string; element?: string }
  | { name: "manage"; path: string[] }
  | { name: "new" }
  | { name: "unknown" };

export function parse(base: string, location: { pathname: string; search: string; hash: string }, projectBase?: string): Route {
  const query = new URLSearchParams(location.search);
  const number = (name: string) => {
    const value = Number(query.get(name));
    return Number.isInteger(value) && value > 0 ? value : null;
  };
  const element = query.get("el") ?? "";
  const doc = (expert: string, slug: string): Route =>
    ({ name: "doc", base: expert, doc: slug, page: number("p"), highlight: number("hl"), anchor: decodeURIComponent(location.hash.slice(1)),
       ...(/^[a-z]+-\d+$/.test(element) ? { element } : {}) });
  if (!location.pathname.startsWith(base)) {
    // A document of another expert of the project: /p/<project>/experts/<id>/docs/<documento>.
    const other = projectBase && location.pathname.startsWith(projectBase)
      ? location.pathname.slice(projectBase.length).replace(/\/+$/, "").split("/") : [];
    if (other.length === 3 && other[1] === "docs") return doc(`${projectBase}${other[0]}/`, other[2]);
    return { name: "unknown" };
  }
  const rest = location.pathname.slice(base.length).replace(/\/+$/, "");
  const parts = rest ? rest.split("/") : [];
  if (parts.length === 0 || (parts.length === 1 && parts[0] === "embed")) return { name: "chat" };
  if (parts[0] === "docs" && parts.length === 2) return doc(base, parts[1]);
  if (parts[0] === "manage") return { name: "manage", path: parts.slice(1) };
  if (parts[0] === "new" && parts.length === 1) return { name: "new" };
  return { name: "unknown" };
}

// Inside another web the location lives in memory: the address of the frame stays that of the
// embedding (reloading it goes back to the chat), and only it is allowed in that web.
let memory: string | null = null;

export function setMemoryRouting(initial: string): void {
  memory ??= initial;
}

export function currentLocation(): { pathname: string; search: string; hash: string } {
  if (memory === null) return window.location;
  const url = new URL(memory, window.location.origin);
  return { pathname: url.pathname, search: url.search, hash: url.hash };
}

const listeners = new Set<() => void>();
function notify() {
  listeners.forEach((listener) => listener());
}
if (typeof window !== "undefined") window.addEventListener("popstate", notify);

// Out of the component: the navigate() of its context (@queve/ui-kit/context), or the browser.
let leaving: ((url: string) => void) | null = null;

export function setLeave(navigate: ((url: string) => void) | null): void {
  leaving = navigate;
}

/** Go to another page of queve, out of the app. */
export function leave(url: string): void {
  if (leaving) leaving(url);
  else window.location.assign(url);
}

/** The address of the page, with the project as `base` (that of the bootstrap) has it: its name, if it has one, where it
 *  was opened with its identifier (docs/design/addresses.md, 2). The routes are read against `base`. */
export function toPrincipal(base: string): void {
  const project = /^\/p\/[^/]+\//;
  const wanted = project.exec(base)?.[0];
  const given = project.exec(window.location.pathname)?.[0];
  if (memory !== null || !wanted || !given || wanted === given) return;
  const { pathname, search, hash } = window.location;
  navigate(wanted + pathname.slice(given.length) + search + hash, true);
}

/** Go to an address of the app without reloading (the same origin; the rest, as a link). */
export function navigate(url: string, replace = false): void {
  if (memory !== null) memory = url;
  else if (replace) history.replaceState(null, "", url);
  else history.pushState(null, "", url);
  notify();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function snapshot() {
  return memory ?? location.pathname + location.search + location.hash;
}

export function useRoute(base: string, projectBase?: string): Route {
  const href = useSyncExternalStore(subscribe, snapshot, snapshot);
  void href;
  return parse(base, currentLocation(), projectBase);
}
