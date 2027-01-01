// The routes of the shell of queve (docs/design/software-architecture.md, 2.9): the pages of management that it paints
// (pages.ts) and those that the services declare in their manifests (GET /shell), by their address, which does not
// change (docs/design/addresses.md). Django serves the page of the shell at each of them; moving between two of them
// does not reload the page, and a link to any other address (a page of Django, of the services host, of the chat) is
// followed as always.
import { useSyncExternalStore } from "react";

export interface Located {
  pathname: string;
  search: string;
  hash: string;
}

/** An address with its parameters: "/admin/projects/", "/p/:project/batch". A parameter is one segment. */
export interface Pattern {
  path: string;
}

/** The parameters of `pathname` if it is an address of `pattern` (null if not). */
export function match(pattern: string, pathname: string): Record<string, string> | null {
  const want = pattern.split("/");
  const have = pathname.split("/");
  if (want.length !== have.length) return null;
  const params: Record<string, string> = {};
  for (let i = 0; i < want.length; i += 1) {
    if (want[i].startsWith(":")) {
      if (!have[i]) return null;
      try {
        params[want[i].slice(1)] = decodeURIComponent(have[i]);
      } catch {
        return null;
      }
    } else if (want[i] !== have[i]) {
      return null;
    }
  }
  return params;
}

const listeners = new Set<() => void>();
function notify(): void {
  listeners.forEach((listener) => listener());
}
if (typeof window !== "undefined") window.addEventListener("popstate", notify);

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function snapshot(): string {
  return window.location.pathname + window.location.search + window.location.hash;
}

/** The address of the page, again when the shell moves (navigate) or the browser goes back. */
export function useLocation(): Located {
  useSyncExternalStore(subscribe, snapshot, snapshot);
  const { pathname, search, hash } = window.location;
  return { pathname, search, hash };
}

/** Go to an address of the shell without reloading the page. */
export function go(url: string, replace = false): void {
  if (replace) history.replaceState(null, "", url);
  else history.pushState(null, "", url);
  window.scrollTo(0, 0);
  notify();
}

/** The address of a link of the page that the shell can paint (`known`), or null: what the browser follows. Only the
 * plain click of a link of the same origin, without a target nor a download. */
export function ownLink(event: MouseEvent, known: (pathname: string) => boolean): string | null {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
    return null;
  }
  const link = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
  if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) return null;
  const url = new URL(link.href, window.location.href);
  if (url.origin !== window.location.origin || !known(url.pathname)) return null;
  // A link to a part of the same page is the browser's.
  if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) return null;
  return url.pathname + url.search + url.hash;
}
