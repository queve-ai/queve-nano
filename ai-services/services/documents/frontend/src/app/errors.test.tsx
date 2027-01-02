// The errors of the app (docs/design/error-monitoring.md, 4.4): what the SDK sends, the failures that «Informar»
// carries and the screen when the app breaks.
import * as Sentry from "@sentry/react";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getJSON } from "@queve/ui-kit/api";
import { ErrorBoundary } from "./ErrorBoundary";
import { DATA_COLLECTION, options, recentFailures, reportUrl, scrub } from "@queve/ui-kit/errors";

afterEach(() => vi.unstubAllGlobals());

describe("what the SDK sends", () => {
  it("a simulated event carries no bodies, headers, cookies, parameters nor identity", async () => {
    const sent: unknown[] = [];
    Sentry.init({
      ...options({ dsn: "https://key@errores.example.org/2", release: "v1", environment: "cpu", tunnel: "/errors/tunnel" }),
      transport: () => ({ send: async (envelope) => { sent.push(envelope); return {}; }, flush: async () => true }),
    });
    expect(Sentry.getClient()?.getOptions().dataCollection).toEqual(DATA_COLLECTION);
    expect(Sentry.getClient()?.getIntegrationByName("BrowserSession")).toBeUndefined();
    Sentry.setUser({ id: "42", email: "ana@example.org", ip_address: "1.2.3.4" });
    Sentry.captureException(new Error("Pregunta confidencial ".repeat(20)), {
      extra: { answer: "x".repeat(300), count: 3 },
    });
    await Sentry.flush(1000);
    const text = JSON.stringify(sent);
    expect(text).not.toContain("ana@example.org");
    expect(text).not.toContain("1.2.3.4");
    expect(text).not.toContain("Pregunta confidencial Pregunta");
    expect(text).toContain("[filtrado]");
    expect(text).toContain('"count":3');
    expect(text).not.toContain('"type":"session"');
    await Sentry.close();
  });

  it("the filter leaves no request data and only the id of the person", () => {
    const event = scrub({
      type: undefined,
      request: { url: "https://ai.localhost/p/x/?q=secreto", headers: { Cookie: "a" }, cookies: { s: "1" },
                 data: "cuerpo", query_string: "q=secreto" },
      user: { id: "7", email: "a@b.c" },
    });
    expect(event.request).toEqual({ url: "https://ai.localhost/p/x/" });
    expect(event.user).toEqual({ id: "7" });
  });
});

describe("the failures that «Informar» carries", () => {
  it("keeps the identifier of a failure of the server, not of a refusal", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      new Response(JSON.stringify({ error: { message: "x", code: url.includes("bad") ? "" : "quota_exceeded" } }), {
        status: url.includes("bad") ? 502 : 429,
        headers: { "Content-Type": "application/json", "X-Request-Id": url.includes("bad") ? "rid-502" : "rid-429" },
      })));
    const failure = await getJSON("/api/queve/v1/bad").catch((e: ApiError) => e);
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).requestId).toBe("rid-502");
    await getJSON("/api/queve/v1/quota").catch(() => undefined);
    expect(recentFailures()).toContain("rid-502");
    expect(recentFailures()).not.toContain("rid-429");
    expect(reportUrl({ service: "notebooks" })).toContain("failures=rid-502");
  });

  it("a network that fails is a failure without an answer", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const failure = await getJSON("/api/queve/v1/x").catch((e: ApiError) => e);
    expect((failure as ApiError).status).toBe(0);
  });
});

describe("when the app breaks", () => {
  it("says so with «Informar de este problema» instead of a blank screen", () => {
    const Broken = () => { throw new Error("roto"); };
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorBoundary service="experts" expert="a1b2c3d4e5"><Broken /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toHaveTextContent("Algo ha fallado");
    const link = screen.getByRole("link", { name: "Informar de este problema" });
    expect(link.getAttribute("href")).toMatch(/^\/report\/\?service=experts&page=.*&expert=a1b2c3d4e5/);
  });

  it("paints no link to report without a manager of the incidents, and that of another manager as it is", () => {
    const Broken = () => { throw new Error("roto"); };
    vi.spyOn(console, "error").mockImplementation(() => {});
    const { unmount } = render(<ErrorBoundary form={null}><Broken /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toHaveTextContent("Algo ha fallado");
    expect(screen.queryByRole("link")).toBeNull();
    unmount();
    render(<ErrorBoundary form="https://cau.example.org/nueva"><Broken /></ErrorBoundary>);
    expect(screen.getByRole("link")).toHaveAttribute("href", "https://cau.example.org/nueva");
  });
});
