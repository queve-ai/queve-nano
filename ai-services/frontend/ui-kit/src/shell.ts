// The minimal shell of the SDK (docs/design/software-architecture.md, 2.5 and 2.9), for now a page of tests
// (/sdk/shell/): it mounts a component of a service outside the pages of queve, with its context (context.ts): the token
// of context of the person in the project, which it gets with the OAuth of queve (the code of authorization with PKCE;
// portal/identity/oauth.py) and gives to the component as getToken(). Whoever already entered queve sees nothing:
// the login is that of queve.
//
//   /sdk/shell/?project=<id>&collection=<id>[&element=queve-notebook]
//
// `element`, the component (by default that of the page, data-element); every other parameter but `project` is an
// attribute of it.

import { API_BASE, type QueveContext } from "./context";
import type { QueveElement } from "./element";
import { apply, initialTheme } from "./theme";
import { t } from "./texts";

const PENDING = "queve.shell.pending";
const MARGIN_MS = 30_000;

interface Pending {
  verifier: string;
  state: string;
  /** The query of the page, to mount the same component when it comes back. */
  query: string;
}

function b64url(bytes: Uint8Array): string {
  let text = "";
  bytes.forEach((b) => (text += String.fromCharCode(b)));
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function random(): string {
  return b64url(crypto.getRandomValues(new Uint8Array(32)));
}

async function challengeOf(verifier: string): Promise<string> {
  return b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
}

function fail(node: HTMLElement, message: string): void {
  node.setAttribute("role", "alert");
  node.textContent = message;
}

/** To /oauth/authorize, and back here with the code. */
async function login(node: HTMLElement, query: URLSearchParams): Promise<never> {
  const pending: Pending = { verifier: random(), state: random(), query: query.toString() };
  sessionStorage.setItem(PENDING, JSON.stringify(pending));
  const asked = new URLSearchParams({
    response_type: "code", client_id: node.dataset.client ?? "", redirect_uri: window.location.origin + window.location.pathname,
    code_challenge: await challengeOf(pending.verifier), code_challenge_method: "S256", state: pending.state,
    project: query.get("project") ?? "",
  });
  window.location.assign(`${node.dataset.authorize}?${asked}`);
  return new Promise<never>(() => undefined);
}

/** The code of the address, exchanged for the token of context. */
async function exchange(node: HTMLElement, params: URLSearchParams): Promise<{ token: string; until: number; query: URLSearchParams }> {
  const pending = JSON.parse(sessionStorage.getItem(PENDING) ?? "null") as Pending | null;
  sessionStorage.removeItem(PENDING);
  if (!pending || params.get("state") !== pending.state) throw new Error(t("The return of the sign-in is not of this page."));
  if (params.get("error")) throw new Error(params.get("error_description") || t("You could not be signed in ({0}).", params.get("error")!));
  const response = await fetch(node.dataset.token ?? "", {
    method: "POST",
    body: new URLSearchParams({
      grant_type: "authorization_code", code: params.get("code") ?? "", code_verifier: pending.verifier,
      client_id: node.dataset.client ?? "", redirect_uri: window.location.origin + window.location.pathname,
    }),
  });
  if (!response.ok) throw new Error(t("The context token could not be obtained ({0}).", response.status));
  const data = (await response.json()) as { access_token: string; expires_in: number };
  return { token: data.access_token, until: Date.now() + data.expires_in * 1000, query: new URLSearchParams(pending.query) };
}

/** The attributes of the component that the address gives. Never one that runs code (`onfocus`…) or changes how it looks: anybody
 * can write a link. */
export function attributesOf(query: URLSearchParams): [string, string][] {
  return [...query].filter(([name]) => !["project", "element", "style"].includes(name.toLowerCase()) && !/^on/i.test(name));
}

/** Mounts in `node` the component of the address with its context. The script of the page defines the elements. */
export async function startShell(node: HTMLElement): Promise<void> {
  const params = new URLSearchParams(window.location.search);
  try {
    if (!params.get("code") && !params.get("error")) {
      if (!params.get("project")) throw new Error(t("The project is missing: ?project=…"));
      await login(node, params);
    }
    const held = await exchange(node, params);
    const { query } = held;
    const project = query.get("project") ?? "";
    history.replaceState(null, "", `${window.location.pathname}?${query}`);
    // getToken(): the one it has while it lasts; then, the login again (nothing to see with the session open).
    const getToken = async () => (held.until - MARGIN_MS > Date.now() ? held.token : login(node, query));
    const tag = query.get("element") || node.dataset.element || "";
    if (!customElements.get(tag)) throw new Error(t("There is no component «{0}» on this page.", tag));
    const element = document.createElement(tag) as QueveElement;
    attributesOf(query).forEach(([name, value]) => element.setAttribute(name, value));
    const context: QueveContext = {
      project: { id: project }, theme: apply(initialTheme(window.location.search, false)), language: document.documentElement.lang || "en",
      apiBase: API_BASE, getToken, navigate: (url) => window.location.assign(url),
    };
    element.context = context;
    node.replaceChildren(element);
    node.dataset.ready = "true";
  } catch (error) {
    fail(node, error instanceof Error ? error.message : String(error));
  }
}
