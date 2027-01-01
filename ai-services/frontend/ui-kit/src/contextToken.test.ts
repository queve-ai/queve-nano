// The token of context (docs/design/software-architecture.md, 2.5): with a shell that gives it, every request of the
// app goes with it instead of the CSRF token; and the session asks for it once while it lasts.
import { afterEach, describe, expect, it, vi } from "vitest";
import { embedHeaders, getJSON, postJSON, setCsrf, setTokenSource, withParam } from "./api";
import { sessionTokens } from "./contextToken";

afterEach(() => {
  vi.unstubAllGlobals();
  setTokenSource(null);
  setCsrf("");
});

function recorder() {
  const sent: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    sent.push({ url, init });
    return new Response(JSON.stringify({ token: "t1", expires_in: 300 }), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

describe("the token of a shell", () => {
  it("goes in Authorization in every request, not to pdf.js (the links to the files come signed)", async () => {
    const sent = recorder();
    setTokenSource(async () => "ctx-1");
    await getJSON("/api/queve/v1/experts/x");
    await postJSON("/api/queve/v1/experts/x/search", { query: "q" });
    for (const { init } of sent) expect((init.headers as Record<string, string>).Authorization).toBe("Bearer ctx-1");
    expect(embedHeaders()).toEqual({});
  });

  it("a signed link keeps its query when a parameter is added", () => {
    expect(withParam("/api/queve/v1/experts/x/documents/1/pdf?access=abc:def", "download=1"))
      .toBe("/api/queve/v1/experts/x/documents/1/pdf?access=abc:def&download=1");
    expect(withParam("/a/pdf#p=2", "download=1")).toBe("/a/pdf?download=1#p=2");
  });

  it("without a shell, the session as always", async () => {
    const sent = recorder();
    setCsrf("csrf-1");
    await postJSON("/api/queve/v1/experts/x", { name: "n" }, "PATCH");
    const headers = sent[0].init.headers as Record<string, string>;
    expect(headers.Authorization).toBeUndefined();
    expect(headers["X-CSRFToken"]).toBe("csrf-1");
    expect(embedHeaders()).toEqual({});
  });
});

describe("the token of the session", () => {
  it("that is refused says why in the words of the platform, not in ours", async () => {
    const refused = (body: string) => vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status: 404 })));
    refused(JSON.stringify({ error: { message: "No puedes pagar con ese proyecto, o ya no existe." } }));
    await expect(sessionTokens("p", "csrf")()).rejects.toThrow("No puedes pagar con ese proyecto, o ya no existe.");
    refused("<html>");
    await expect(sessionTokens("p", "csrf")()).rejects.toThrow("(404)");
  });

  it("is asked for once while it lasts, with the CSRF token", async () => {
    const sent = recorder();
    const getToken = sessionTokens("7k3m9x2q7a", "csrf-1");
    expect(await getToken()).toBe("t1");
    expect(await getToken()).toBe("t1");
    expect(sent).toHaveLength(1);
    expect(sent[0].url).toBe("/api/queve/v1/me/context-token");
    expect(JSON.parse(String(sent[0].init.body))).toEqual({ project: "7k3m9x2q7a" });
    expect((sent[0].init.headers as Record<string, string>)["X-CSRFToken"]).toBe("csrf-1");
  });
});
