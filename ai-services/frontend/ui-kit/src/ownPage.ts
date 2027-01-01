// The own page of a service (capability own-pages@1; docs/service-development-guide.md, 13.9): a page that the service
// serves itself at its own address, the same for everybody (queve_service.pages), with a node that says the
// component and its attributes, and the project of the address:
//
//   <div id="queve-own-page" data-element="queve-expert" data-project="7k3m9x2q7a" data-api="/api/queve/v1"
//        data-csrf-cookie="portal_csrftoken" data-attributes='{"collection": "a1b2c3d4e5"}' [data-frame="1"]
//        [data-token-service="documents": where the tokens are of one service each]
//        [data-capabilities='["jobs@1"]': on a platform that is not queve, the optional parts of the contract that it has]>
//
// The script of the page defines its element and calls startOwnPage(node), which mounts it with its context: the token
// of context of the person, asked for with the session of the portal (its CSRF token, from its cookie, which the page
// does not see), or none for nobody (the API answers what is public). Inside another web (data-frame), the frame has
// no session: the component offers to enter (context.login), which opens a window of queve (/frame-login) that hands
// the frame a grant, and the frame asks its tokens with it (grantTokens).

import type { QueveContext } from "./context";
import { grantTokens, sessionTokens, TokenError } from "./contextToken";
import type { QueveElement } from "./element";
import { apply, initialTheme } from "./theme";
import { t } from "./texts";

export const NODE = "queve-own-page";
const CHECK_MS = 500;

/** The value of a cookie of the page (the CSRF token of the portal, which Django lets the scripts read). */
export function cookie(name: string, source = document.cookie): string {
  for (const part of source.split(";")) {
    const [key, ...value] = part.trim().split("=");
    if (key === name) return decodeURIComponent(value.join("="));
  }
  return "";
}

/** The tokens of the session of the person in the project, or null for nobody (without the session, or without the
 *  CSRF token of its cookie: what is public). The first token is asked for now, to know it. */
export async function sessionOrNobody(project: string, csrf: string, service = ""): Promise<(() => Promise<string>) | null> {
  if (!csrf) return null;
  const getToken = sessionTokens(project, csrf, service);
  try {
    await getToken();
    return getToken;
  } catch (error) {
    if (error instanceof TokenError && (error.status === 401 || error.status === 403)) return null;
    throw error;
  }
}

/** Inside another web: the person enters in a window of queve, which hands this frame its grant for the project. Only
 *  the window that it opened, of queve (this same origin), counts. */
export function loginInFrame(project: string, open = window.open.bind(window)): Promise<string> {
  return new Promise((resolve, reject) => {
    const popup = open(`/frame-login?project=${encodeURIComponent(project)}`, "queve-login", "popup,width=520,height=720");
    if (!popup) {
      reject(new Error(t("The browser has blocked the window to sign in: allow the pop-up windows of this site.")));
      return;
    }
    const finish = (result: string | Error) => {
      window.removeEventListener("message", listener);
      clearInterval(watch);
      if (result instanceof Error) reject(result);
      else resolve(result);
    };
    const listener = (event: MessageEvent) => {
      const data = event.data as { type?: string; version?: number; grant?: string; error?: string } | null;
      if (event.origin !== window.location.origin || event.source !== popup || data?.type !== "queve:frame-login"
        || data.version !== 1) return;
      finish(data.grant ? data.grant : new Error(data.error || t("You could not be signed in.")));
    };
    window.addEventListener("message", listener);
    const watch = setInterval(() => {
      if (popup.closed) finish(new Error(t("The window was closed without signing in.")));
    }, CHECK_MS);
  });
}

function fail(node: HTMLElement, message: string): void {
  node.setAttribute("role", "alert");
  node.textContent = message;
}

/** Mounts in `node` the component of the page with its context. The script of the page defines the element first. */
export async function startOwnPage(node: HTMLElement): Promise<QueveElement | null> {
  const data = node.dataset;
  const tag = data.element ?? "";
  const project = data.project ?? "";
  const framed = data.frame === "1";
  try {
    if (!customElements.get(tag)) throw new Error(t("There is no component «{0}» on this page.", tag));
    const element = document.createElement(tag) as QueveElement;
    for (const [name, value] of Object.entries(JSON.parse(data.attributes || "{}") as Record<string, unknown>)) {
      element.setAttribute(name, String(value));
    }
    const base: QueveContext = {
      project: { id: project }, theme: apply(initialTheme(window.location.search, !framed)),
      language: document.documentElement.lang || "en", apiBase: data.api || "/api/queve/v1", getToken: null,
      navigate: (url) => window.location.assign(url),
      ...(data.capabilities ? { capabilities: JSON.parse(data.capabilities) as string[] } : {}),
    };
    if (framed) {
      // The frame has no session: nobody until the person enters in the window of queve.
      const login = async () => {
        const grant = await loginInFrame(project);
        element.context = { ...base, getToken: grantTokens(grant) };
      };
      element.context = { ...base, login };
    } else {
      const getToken = await sessionOrNobody(project, cookie(data.csrfCookie || "csrftoken"), data.tokenService);
      const here = window.location.pathname + window.location.search;
      const login = async () => window.location.assign(`/login/authenticate/?next=${encodeURIComponent(here)}`);
      element.context = getToken ? { ...base, getToken } : { ...base, login };
    }
    node.removeAttribute("role");
    node.replaceChildren(element);
    node.dataset.ready = "true";
    return element;
  } catch (error) {
    fail(node, error instanceof Error ? error.message : String(error));
    return null;
  }
}
