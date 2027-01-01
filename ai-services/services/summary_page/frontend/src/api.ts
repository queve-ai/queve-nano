// What the page asks, with the token of context of the person (getToken() of the context), never with the session: the
// API of the service (POST /api/queve/v1/summary_page, service.py) and the jobs of queve (/api/queve/v1/jobs), where
// its type of job is ordered and listed like any other.
import type { QueveContext } from "@queve/ui-kit/context";
import type { ModelOption } from "@queve/ui-kit/models";
import { t } from "./texts";

/** Its type of job ([[job_type]] of the manifest). */
export const JOB_TYPE = "summary_page";

/** A job, as the public API of queve gives it (only what the page shows). */
export interface Job {
  id: string;
  title: string;
  status: string;
  status_label: string;
  url: string;
  estimated_cost: string | null;
}

/** What the API answered: its data, or the message and the code of its error. */
export type Answer<T> = { data: T; error?: undefined; code?: undefined } | { data?: undefined; error: string; code: string };

const offline = () => t("The server cannot be reached: check the connection.");

async function send(context: QueveContext, method: "GET" | "POST", path: string, body?: unknown): Promise<Response> {
  const token = context.getToken ? await context.getToken() : "";
  return fetch(`${context.apiBase}${path}`, {
    method, credentials: "omit",
    headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}),
               ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

async function refusal(response: Response): Promise<{ error: string; code: string }> {
  const error = (await response.json().catch(() => ({}))).error ?? {};
  return { error: error.message || t("Error {0}", response.status), code: error.code ?? "" };
}

/** A request of JSON to the API (`path`, under its base). */
export async function call<T>(context: QueveContext, method: "GET" | "POST", path: string,
                              body?: unknown): Promise<Answer<T>> {
  let response: Response;
  try {
    response = await send(context, method, path, body);
  } catch {
    return { error: offline(), code: "" };
  }
  return response.ok ? { data: await response.json() as T } : refusal(response);
}

/** The models between which the person may choose, the one by default first; none if they cannot be known now. */
export async function models(context: QueveContext): Promise<ModelOption[]> {
  return (await call<{ data: ModelOption[] }>(context, "GET", "/summary_page/models")).data?.data ?? [];
}

/** The summary of `text` as the model writes it (Server-Sent Events of the route with "stream": true), with the model
 *  `model` ("", the one by default): each piece to `onPiece`. What went wrong, its message; null if all went well. */
export async function streamSummary(context: QueveContext, text: string, model: string,
                                    onPiece: (piece: string) => void): Promise<string | null> {
  let response: Response;
  try {
    response = await send(context, "POST", "/summary_page", { text, stream: true, ...(model ? { model } : {}) });
  } catch {
    return offline();
  }
  if (!response.ok || !response.body) return (await refusal(response)).error;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return null;
    buffer += decoder.decode(value, { stream: true });
    // Each event, a line "data: {…}" and a blank line.
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const line = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      if (!line.startsWith("data: ")) continue;
      const event = JSON.parse(line.slice("data: ".length));
      if (event.delta) onPiece(event.delta);
      if (event.error) return event.error;
      if (event.done) return null;
    }
  }
}
