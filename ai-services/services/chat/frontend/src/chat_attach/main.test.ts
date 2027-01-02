// The window of the chat (main.ts), loaded in the page of LibreChat of a project: it gives LibreChat the theme of queve
// before it starts, offers window.queveCite to the citations, and does nothing out of the chat of a project.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { serve } from "@queve/ui-kit/testing";

// What each script loaded listens to, out before the next one: the page of LibreChat loads it once.
const heard: (() => void)[] = [];
beforeEach(() => {
  for (const target of [window, document]) {
    const add = target.addEventListener.bind(target) as Window["addEventListener"];
    vi.spyOn(target, "addEventListener").mockImplementation((...given: Parameters<Window["addEventListener"]>) => {
      add(...given);
      heard.push(() => target.removeEventListener(given[0], given[1], given[2]));
    });
  }
});

afterEach(() => {
  vi.restoreAllMocks();
  heard.splice(0).forEach((remove) => remove());
  document.body.innerHTML = "";
  localStorage.clear();
  for (const name of ["portal_csrftoken", "services_csrf"]) document.cookie = `${name}=; max-age=0; path=/`;
  delete window.__queveAttach;
  delete window.queveCite;
  document.documentElement.classList.remove("dark");
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe("the window of the chat", () => {
  it("in the chat of a project, gives LibreChat the theme of queve and answers the citations", async () => {
    const sent = serve((r) => new Response(JSON.stringify(r.url.endsWith("/context-token")
      ? { token: "jwt-1", expires_in: 300 } : { enabled: false }), { status: 200 }));
    window.history.replaceState(null, "", "/p/1abcdefghj/chat/app/c/new");
    localStorage.setItem("queve-theme", "dark");
    await import("./main");
    expect(localStorage.getItem("color-theme")).toBe("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(window.__queveAttach).toBe(true);
    expect(window.queveCite?.({ fileName: "a.md", content: "" })).toBe(false);
    // With the token of context of the person in the project, asked with the session: never the session itself.
    await vi.waitFor(() => expect(sent.map((r) => r.url)).toContain("/p/1abcdefghj/documents/chat/config"));
    expect(sent[0].body).toEqual({ project: "1abcdefghj" });
    expect(sent.find((r) => r.url.endsWith("/chat/config"))?.headers.Authorization).toBe("Bearer jwt-1");
  });

  it("asks for its token with the session of queve, or with that of the container of the services, whose tokens are of one service", async () => {
    for (const [cookie, body] of [["portal_csrftoken", { project: "1abcdefghj" }],
      ["services_csrf", { project: "1abcdefghj", service: "documents" }]] as [string, unknown][]) {
      const sent = serve((r) => new Response(JSON.stringify(r.url.endsWith("/context-token")
        ? { token: "jwt-1", expires_in: 300 } : { enabled: false }), { status: 200 }));
      document.cookie = `${cookie}=csrf-1; path=/`;
      delete window.__queveAttach;
      vi.resetModules();
      window.history.replaceState(null, "", "/p/1abcdefghj/chat/app/c/new");
      await import("./main");
      await vi.waitFor(() => expect(sent.map((r) => r.url)).toContain("/p/1abcdefghj/documents/chat/config"));
      expect(sent[0].headers["X-CSRFToken"]).toBe("csrf-1");
      expect(sent[0].body).toEqual(body);
      document.cookie = `${cookie}=; max-age=0; path=/`;
    }
  });

  it.each([[{}, true], [{ priced: false, notices: false, references: false }, false]])(
    "offers how to read an attached document, without costs, notices nor references where the platform has none: %j", async (said, costs) => {
      serve((r) => new Response(JSON.stringify(r.url.endsWith("/context-token") ? { token: "jwt-1", expires_in: 300 }
        : r.url.endsWith("/chat/analyze") ? { quota: { fits: true, remaining: null }, per_page: { now: 2, queue: 1 },
          per_figure: { now: 0, queue: 0 }, documents: [{ name: "a.pdf", kind: "pdf", pages: 90, scanned: 0, math: false, images: 0,
            article: true, tokens: Array(90).fill(10), seconds: 900, recommended: "full",
            known: { id: "1", date: "01/12/2026" } }] }
          : { enabled: true, documents: [], vision: [], contexts: {}, reserve: 0, chars_per_token: 3.5, now_minutes: 5, ...said }), { status: 200 }));
      document.body.innerHTML = '<input type="file">';
      window.history.replaceState(null, "", "/p/1abcdefghj/chat/app/c/new");
      await import("./main");
      const input = document.querySelector("input")!;
      Object.defineProperty(input, "files", { value: [new File(["x"], "a.pdf", { type: "application/pdf" })] });
      input.dispatchEvent(new Event("change", { bubbles: true }));
      const box = () => document.querySelector("#queve-attach")?.shadowRoot?.querySelector('[role="dialog"]');
      const text = () => (box()?.textContent ?? "").replace(/\s+/g, " ");
      await vi.waitFor(() => expect(text()).toContain("Lectura rápida"));
      expect(text()).toContain("Unos 15 minutos");
      const full = box()!.querySelector<HTMLInputElement>('input[value="full"]')!;
      full.checked = true;
      full.dispatchEvent(new Event("change"));
      expect(text()).toContain("Cuando haya hueco");
      expect(/crédito|coste|precio/i.test(text())).toBe(costs);
      expect(text().includes("te avisamos")).toBe(costs);
      expect(text().includes("Extraer las referencias")).toBe(costs);
    });

  it("asks for its configuration again if the request is lost or the portal fails, and not if it says no", async () => {
    vi.useFakeTimers();
    try {
      for (const [answers, times] of [[["lost", 502, 200], 3], [[404, 200], 1]] as [(string | number)[], number][]) {
        const left = [...answers];
        const sent = serve((r) => {
          if (r.url.endsWith("/context-token")) return new Response(JSON.stringify({ token: "jwt-1", expires_in: 300 }), { status: 200 });
          const answer = left.shift();
          if (answer === "lost") throw new TypeError("Failed to fetch");
          return new Response(JSON.stringify({ enabled: false }), { status: Number(answer) });
        });
        delete window.__queveAttach;
        vi.resetModules();
        window.history.replaceState(null, "", "/p/1abcdefghj/chat/app/c/new");
        await import("./main");
        await vi.advanceTimersByTimeAsync(10_000);
        expect(sent.filter((r) => r.url.endsWith("/chat/config"))).toHaveLength(times);
      }
    } finally {
      vi.useRealTimers();
    }
  });

  it("closes the document of a citation with Escape, also from inside its viewer, which takes the focus", async () => {
    const sent = serve((r) => new Response(JSON.stringify(r.url.endsWith("/context-token") ? { token: "jwt-1", expires_in: 300 }
      : r.url.endsWith("/chat/cite") ? { url: "/p/1abcdefghj/documents/docs/a?el=texts-1", title: "A" }
        : { enabled: true, documents: ["a.md"], vision: [], contexts: {} }), { status: 200 }));
    window.history.replaceState(null, "", "/p/1abcdefghj/chat/app/c/new");
    await import("./main");
    const panel = () => [...document.querySelectorAll("*")].map((e) => e.shadowRoot?.querySelector('[aria-label="Documento citado"]'))
      .find(Boolean) ?? null;
    await vi.waitFor(() => expect(window.queveCite?.({ fileName: "a.md", content: "x" })).toBe(true));
    await vi.waitFor(() => expect(panel()).not.toBeNull());
    expect(sent.some((r) => r.url.endsWith("/chat/cite"))).toBe(true);
    const frame = panel()!.querySelector("iframe")!;
    frame.dispatchEvent(new Event("load"));
    frame.contentDocument!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(panel()).toBeNull();
  });

  it("out of the chat of a project, nothing", async () => {
    const sent = serve(() => undefined);
    window.history.replaceState(null, "", "/p/1abcdefghj/");
    await import("./main");
    expect(window.__queveAttach).toBeUndefined();
    expect(localStorage.getItem("color-theme")).toBeNull();
    expect(sent).toHaveLength(0);
  });
});
