// The requests of the app (docs/design/documents.md, 3.5 and 11): the session of the portal, the header
// X-Requested-With: documents (CSRF of the questions and the searches) and, for what changes something,
// the token of Django in X-CSRFToken. Or, mounted by a shell that gives it a token of context (setTokenSource;
// docs/design/software-architecture.md, 2.5), that token in Authorization, which needs no CSRF. What each route of the public API answers: for the documents of any
// collection, in sources/api.ts; for what is only of an expert, in expert/api.ts.

import { rememberFailure, report } from "./errors";
import { t } from "./texts";

/** The base of the API: that of the context of the component (setApiBase), /api/queve/v1 by default. */
export let API = "/api/queve/v1";

export function setApiBase(base: string): void {
  API = base.replace(/\/+$/, "");
}

/** The path (and the query and the fragment) of an absolute link of the API. */
export function pathOf(url: string | null | undefined): string {
  if (!url) return "";
  try {
    const found = new URL(url, window.location.origin);
    return found.pathname + found.search + found.hash;
  } catch {
    return url;
  }
}

export class ApiError extends Error {
  status: number;
  /** What a form of the server found wrong, by field (the API gives them by group; they are joined). */
  fields: Record<string, { message: string; code: string }[]>;
  /** The stable code of the error of the API (not_found, invalid_fields, limit_reached…). */
  code = "";
  /** The identifier that the proxy gave the request (X-Request-Id): what «Report» carries. */
  requestId = "";
  /** The error of the API as it came, with what some errors add (the projects of a conflict…). */
  details: Record<string, unknown> = {};

  constructor(message: string, status: number, fields: ApiError["fields"] = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

let csrfToken = "";
let widget = false;
let tokenSource: (() => Promise<string>) | null = null;

export function setCsrf(token: string): void {
  csrfToken = token;
}

/** Inside another web, every request of the app says so (?widget=1): it is the use of the
 *  embedding, not of the session that the browser may have in queve. */
export function setWidget(on: boolean): void {
  widget = on;
}

/** The token of context that a shell gives (its getToken()): every request goes with it. */
export function setTokenSource(source: (() => Promise<string>) | null): void {
  tokenSource = source;
}

/** The headers of a request that the app does not make itself (pdf.js): none. The API gives the links to its files
 *  signed (?access=…), because the browser asks for them by itself (a link, the player of the audio) without the header,
 *  and a token would expire while the PDF is open; inside another web too, where the frame has its tokens of context. */
export function embedHeaders(): Record<string, string> {
  return {};
}

/** The URL with one more parameter of its query ("download=1"), also when it already has one (a signed link). */
export function withParam(url: string, param: string): string {
  const [path, hash = ""] = url.split("#");
  return `${path}${path.includes("?") ? "&" : "?"}${param}${hash ? `#${hash}` : ""}`;
}

export function withChannel(url: string): string {
  return widget ? withParam(url, "widget=1") : url;
}

function headers(extra: Record<string, string> = {}): Record<string, string> {
  return { "X-Requested-With": "documents", ...(csrfToken ? { "X-CSRFToken": csrfToken } : {}), ...embedHeaders(), ...extra };
}

/** The headers, with the token of context of the shell (asked for each time: the shell keeps it until it expires). */
async function authorized(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const token = tokenSource ? await tokenSource() : "";
  return headers({ ...(token ? { Authorization: `Bearer ${token}` } : {}), ...extra });
}

/** The errors of a form, as the API gives them ({group: {field: [messages]}}), by field. */
export function fieldErrors(groups: Record<string, Record<string, string[]>> | undefined): ApiError["fields"] {
  const out: ApiError["fields"] = {};
  Object.values(groups ?? {}).forEach((group) =>
    Object.entries(group).forEach(([name, messages]) => {
      out[name] = [...(out[name] ?? []), ...messages.map((message) => ({ message, code: "" }))];
    }));
  return out;
}

async function failure(response: Response): Promise<ApiError> {
  let message = t("Error {0}", response.status);
  let fields: ApiError["fields"] = {};
  let code = "";
  let details: Record<string, unknown> = {};
  try {
    const body = await response.json();
    if (typeof body.error === "string") {
      message = body.error || message;          // the views of the pages
    } else if (body.error) {
      message = body.error.message || message;  // the API: the shape of OpenAI's
      code = body.error.code || "";
      fields = fieldErrors(body.error.fields);
      details = body.error;
    }
  } catch {
    if (response.status === 404) message = t("Not found.");
    if (response.status === 403) message = t("You do not have permission to do this.");
  }
  const error = new ApiError(message, response.status, fields);
  error.code = code;
  error.details = details;
  error.requestId = response.headers.get("X-Request-Id") ?? "";
  failed(error);
  return error;
}

/** A failure of the server (5xx) or without an answer is kept for «Report» and goes to GlitchTip; a refusal
 *  of queve (4xx, with its message) is not a failure (docs/design/error-monitoring.md, 1). */
function failed(error: ApiError): void {
  if (error.status >= 500 || error.status === 0) {
    rememberFailure(error.requestId);
    report(error);
  }
}

/** How long before a request whose connection was lost is sent again. */
const RESEND_MS = 250;

/** fetch, sent once more if the connection is lost before the answer and the request can be repeated without harm (a
 *  GET or a HEAD, or `repeatable`): Chromium closes its HTTP/2 connections when an address of the machine changes
 *  (net::ERR_NETWORK_CHANGED: a VPN, another Wi-Fi; in the machine of the tests, Docker starting a container), and the
 *  request on its way fails with a TypeError although the server is there. What changes something is not sent again (it
 *  may have arrived), nor what the page cancelled; a second failure is the error of the network. */
export async function fetchAgain(url: string, init: RequestInit = {}, repeatable?: boolean): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch (cause) {
    const again = repeatable ?? ["GET", "HEAD"].includes((init.method ?? "GET").toUpperCase());
    if (!again || !(cause instanceof TypeError) || init.signal?.aborted) throw cause;
    await new Promise((resolve) => setTimeout(resolve, RESEND_MS));
    return fetch(url, init);
  }
}

/** fetch, with a failure of the network as an ApiError without an answer. */
async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetchAgain(url, init);
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    const error = new ApiError(t("The server cannot be reached: check the connection."), 0);
    failed(error);
    throw error;
  }
}

export async function getJSON<T>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await send(withChannel(url), { credentials: "same-origin", headers: await authorized(), ...init });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

export async function postJSON<T>(url: string, body: unknown, method = "POST", extra: Record<string, string> = {}): Promise<T> {
  const response = await send(withChannel(url), {
    method,
    credentials: "same-origin",
    headers: await authorized({ ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...extra }),
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) throw await failure(response);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function postForm<T>(url: string, form: FormData): Promise<T> {
  const response = await send(url, { method: "POST", credentials: "same-origin", headers: await authorized(), body: form });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

/** A POST answered with Server-Sent Events (ask): each "data:" line, parsed, to onEvent. */
export async function postStream(
  url: string,
  body: unknown,
  onEvent: (event: Record<string, unknown>) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await send(withChannel(url), {
    method: "POST",
    credentials: "same-origin",
    headers: await authorized({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) throw await failure(response);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const line = buffer.slice(0, cut).trim();
      buffer = buffer.slice(cut + 2);
      if (line.startsWith("data:")) onEvent(JSON.parse(line.slice(5)));
    }
  }
}

/** A multipart POST with the progress of the upload (fetch does not report it). */
export async function uploadForm<T>(url: string, form: FormData, onProgress?: (fraction: number) => void): Promise<T> {
  const sent = await authorized();
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", url);
    request.withCredentials = true;
    Object.entries(sent).forEach(([name, value]) => request.setRequestHeader(name, value));
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };
    request.onerror = () => {
      const error = new ApiError(t("It could not be uploaded: check the connection."), 0);
      failed(error);
      reject(error);
    };
    request.onload = () => {
      let body: Record<string, unknown> = {};
      try {
        body = JSON.parse(request.responseText || "{}");
      } catch {
        /* not JSON */
      }
      if (request.status >= 200 && request.status < 300) {
        resolve(body as T);
        return;
      }
      const found = (body.error ?? {}) as { message?: string; code?: string; fields?: Record<string, Record<string, string[]>> };
      const error = new ApiError(String(found.message ?? t("Error {0}", request.status)), request.status, fieldErrors(found.fields));
      error.code = found.code ?? "";
      error.requestId = request.getResponseHeader("X-Request-Id") ?? "";
      failed(error);
      reject(error);
    };
    request.send(form);
  });
}
