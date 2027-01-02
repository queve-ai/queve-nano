// The requests of the components of the services (docs/design/software-architecture.md, 2.9): each one with the token
// of context that its page gives it (context.getToken), never the session nor a token kept by the module, because the
// shell, in the same page, calls the API with its session.
import { ApiError, fetchAgain, fieldErrors } from "./api";
import type { QueveContext } from "./context";
import { t } from "./texts";

export interface Client {
  /** The base of the API: /api/queve/v1. */
  base: string;
  get<T>(path: string): Promise<T>;
  send<T>(path: string, method: string, body?: unknown): Promise<T>;
  /** A JSON POST whose answer is read as it comes (its status, its headers, its bytes): a call to a model. */
  call(path: string, body: unknown, headers: Record<string, string>): Promise<Response>;
  /** A multipart POST (a form with its files). */
  form<T>(path: string, data: FormData): Promise<T>;
  /** A GET whose answer is read as it comes (the answer kept of a call to a model). */
  open(path: string): Promise<Response>;
  /** A GET of what is not JSON (a JSONL of the Batch API), as text. */
  text(path: string): Promise<string>;
}

async function failure(response: Response): Promise<ApiError> {
  let message = t("Error {0}", response.status);
  let fields: ApiError["fields"] = {};
  let code = "";
  try {
    const body = await response.json();
    const error = body.error ?? {};
    message = (typeof error === "string" ? error : error.message) || message;
    code = typeof error === "string" ? "" : error.code ?? "";
    fields = typeof error === "string" ? {} : fieldErrors(error.fields);
  } catch {
    if (response.status === 404) message = t("Not found.");
  }
  const found = new ApiError(message, response.status, fields);
  found.code = code;
  found.requestId = response.headers.get("X-Request-Id") ?? "";
  return found;
}

/** The client of a component, with its context. A path that starts with / is of the origin (/api/openai/v1/…); the
 * rest, under the base of the API. */
export function client(context: QueveContext): Client {
  const url = (path: string) => (path.startsWith("/") ? path : `${context.apiBase}/${path}`);
  async function ask(path: string, init: RequestInit): Promise<Response> {
    const token = context.getToken ? await context.getToken() : "";
    let response: Response;
    try {
      response = await fetchAgain(url(path), {
        ...init, credentials: "omit",
        headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(init.headers as Record<string, string> ?? {}) },
      });
    } catch {
      throw new ApiError(t("The server cannot be reached: check the connection."), 0);
    }
    if (!response.ok) throw await failure(response);
    return response;
  }
  async function request<T>(path: string, init: RequestInit): Promise<T> {
    const response = await ask(path, init);
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  return {
    base: context.apiBase,
    get: (path) => request(path, {}),
    send: (path, method, body) => request(path, {
      method, ...(body === undefined ? {} : { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
    }),
    call: (path, body, headers) => ask(path, {
      method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json", ...headers },
    }),
    form: (path, data) => request(path, { method: "POST", body: data }),
    open: (path) => ask(path, {}),
    text: async (path) => (await ask(path, {})).text(),
  };
}
