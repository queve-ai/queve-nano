// A fake server for the tests of the screens: fetch answered by the test, with every request kept (its address,
// method, body and headers), so that a test can say what the screen sent. Only for Vitest: no page imports it.
import { vi } from "vitest";

export interface Sent {
  url: string;
  method: string;
  body: unknown;
  headers: Record<string, string>;
}

export function json(data: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
}

/** An error of the API, in its shape (that of OpenAI's): what ApiError reads. */
export function apiError(message: string, status: number, code = "", fields?: Record<string, Record<string, string[]>>): Response {
  return json({ error: { message, code, ...(fields ? { fields } : {}) } }, status);
}

/** fetch answered by `answer`; without an answer, a 404 of the API that names the request. The requests, in order. */
export function serve(answer: (request: Sent) => Response | undefined): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const request: Sent = {
      url,
      method: init.method ?? "GET",
      body: typeof init.body === "string" ? JSON.parse(init.body) : init.body ?? null,
      headers: (init.headers ?? {}) as Record<string, string>,
    };
    sent.push(request);
    return answer(request) ?? apiError(`sin respuesta para ${request.method} ${url}`, 404, "not_found");
  }));
  return sent;
}
