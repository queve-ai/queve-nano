// The API of «Saludos» (service.py of the service, /api/queve/v1/projects/<project>/hello), asked with the token of context
// of the person (getToken() of the context: docs/service-development-guide.md, 4), never with the session.
import type { QueveContext } from "@queve/ui-kit/context";
import { t } from "./texts";

export interface Greeting {
  id: number;
  name: string;
  text: string;
  created_at: string;
}

export interface Greetings {
  greetings: Greeting[];
  can_greet: boolean;
  max_name: number;
}

/** What the API answered: its data, or the message and the code of its error. */
export type Answer<T> = { data: T; error?: undefined; code?: undefined } | { data?: undefined; error: string; code: string };

export async function call<T>(context: QueveContext, method: "GET" | "POST", body?: unknown): Promise<Answer<T>> {
  const token = context.getToken ? await context.getToken() : "";
  const headers = { ...(token ? { Authorization: `Bearer ${token}` } : {}),
                    ...(body === undefined ? {} : { "Content-Type": "application/json" }) };
  let response: Response;
  try {
    response = await fetch(`${context.apiBase}/projects/${encodeURIComponent(context.project.id)}/hello`, {
      method, headers, credentials: "omit", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
  } catch {
    return { error: t("The server cannot be reached: check the connection."), code: "" };
  }
  const answer = await response.json().catch(() => ({}));
  if (response.ok) return { data: answer as T };
  const error = answer.error ?? {};
  return { error: (typeof error === "string" ? error : error.message) || t("Error {0}", response.status),
           code: typeof error === "string" ? "" : error.code ?? "" };
}
