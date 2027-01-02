// The own page of a service (ownPage.ts): the same page for everybody, which mounts its component with the token of the
// session, none for nobody, and inside another web the tokens of the grant that a window of queve hands the frame.
import { afterEach, describe, expect, it, vi } from "vitest";
import { offers, type QueveContext } from "./context";
import { define, QueveElement } from "./element";
import { cookie, loginInFrame, startOwnPage } from "./ownPage";

class Probe extends QueveElement {
  seen: QueveContext[] = [];

  protected paint(context: QueveContext): void {
    this.seen.push(context);
  }

  protected stop(): void {}
}

define("queve-own-probe", Probe);

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  document.body.replaceChildren();
  document.cookie = "portal_csrftoken=; max-age=0";
});

function node(extra: Record<string, string> = {}): HTMLElement {
  const found = document.createElement("div");
  found.id = "queve-own-page";
  Object.assign(found.dataset, { element: "queve-own-probe", project: "7k3m9x2q7a", api: "/api/queve/v1",
    csrfCookie: "portal_csrftoken", attributes: JSON.stringify({ collection: "a1b2c3d4e5" }), ...extra });
  found.innerHTML = "<p>Lo público</p>";
  document.body.append(found);
  return found;
}

function answering(status: number, body: object = { token: "t1", expires_in: 300 }) {
  const sent: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    sent.push({ url, init });
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

describe("an own page", () => {
  it("reads a cookie of the page", () => {
    expect(cookie("portal_csrftoken", "a=1; portal_csrftoken=abc%3D; b=2")).toBe("abc=");
    expect(cookie("nada", "a=1")).toBe("");
  });

  it("tells its component what a platform that is not queve has", async () => {
    answering(200);
    const element = (await startOwnPage(node({ capabilities: '["jobs@1"]' }))) as Probe;
    expect(offers(element.seen[0], "jobs@1")).toBe(true);
    expect(offers(element.seen[0], "prices@1")).toBe(false);
    const inQueve = (await startOwnPage(node())) as Probe;
    expect(offers(inQueve.seen[0], "prices@1")).toBe(true);
  });

  it("mounts its component with its attributes and the token of the session", async () => {
    document.cookie = "portal_csrftoken=csrf-1";
    const sent = answering(200);
    const target = node();
    const element = (await startOwnPage(target)) as Probe;
    expect(target.dataset.ready).toBe("true");
    expect(target.firstElementChild).toBe(element);
    expect(element.getAttribute("collection")).toBe("a1b2c3d4e5");
    const [context] = element.seen;
    expect(context.project.id).toBe("7k3m9x2q7a");
    expect(await context.getToken?.()).toBe("t1");
    expect(sent).toHaveLength(1);
    expect(sent[0].url).toBe("/api/queve/v1/me/context-token");
    expect((sent[0].init.headers as Record<string, string>)["X-CSRFToken"]).toBe("csrf-1");
    expect(context.login).toBeUndefined();
  });

  it("asks a token of the service where the platform gives them of one each", async () => {
    document.cookie = "portal_csrftoken=csrf-1";
    const sent = answering(200);
    const target = node();
    await startOwnPage(target);
    target.dataset.tokenService = "documents";
    await startOwnPage(target);
    expect(sent.map((s) => JSON.parse(String(s.init.body)))).toEqual([
      { project: "7k3m9x2q7a" }, { project: "7k3m9x2q7a", service: "documents" }]);
  });

  it("is of nobody without the session, and offers the login of queve", async () => {
    document.cookie = "portal_csrftoken=csrf-1";
    answering(401, { error: { code: "unauthorized" } });
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, pathname: "/p/x/experts/y/", search: "" });
    const element = (await startOwnPage(node())) as Probe;
    const [context] = element.seen;
    expect(context.getToken).toBeNull();
    await context.login?.();
    expect(assign).toHaveBeenCalledWith("/login/authenticate/?next=%2Fp%2Fx%2Fexperts%2Fy%2F");
  });

  it("without the cookie of the CSRF token, nobody, without asking", async () => {
    const sent = answering(200);
    const element = (await startOwnPage(node())) as Probe;
    expect(element.seen[0].getToken).toBeNull();
    expect(sent).toHaveLength(0);
  });

  it("says what fails", async () => {
    answering(200);
    const target = node({ element: "queve-nadie" });
    expect(await startOwnPage(target)).toBeNull();
    expect(target.getAttribute("role")).toBe("alert");
    expect(target.textContent).toContain("queve-nadie");
  });

  it("inside another web, the person enters in a window of queve and the frame asks with its grant", async () => {
    const popup = { closed: false } as Window;
    vi.stubGlobal("open", vi.fn(() => popup));
    const sent = answering(200, { token: "t-frame", expires_in: 300 });
    const element = (await startOwnPage(node({ frame: "1" }))) as Probe;
    const [first] = element.seen;
    expect(first.getToken).toBeNull();
    expect(sent).toHaveLength(0);
    const entering = first.login!();
    expect(window.open).toHaveBeenCalledWith("/frame-login?project=7k3m9x2q7a", "queve-login", expect.any(String));
    // Another web, or another window, do not count.
    window.dispatchEvent(new MessageEvent("message", { origin: "https://otra.example", source: popup as unknown as MessageEventSource,
      data: { type: "queve:frame-login", version: 1, grant: "falso" } }));
    window.dispatchEvent(new MessageEvent("message", { origin: window.location.origin, source: popup as unknown as MessageEventSource,
      data: { type: "queve:frame-login", version: 1, grant: "g-1" } }));
    await entering;
    const second = element.seen.at(-1)!;
    expect(await second.getToken?.()).toBe("t-frame");
    expect(JSON.parse(String(sent[0].init.body))).toEqual({ grant: "g-1" });
    expect(sent[0].init.credentials).toBe("omit");
  });

  it("a window closed without its message is not a login", async () => {
    vi.useFakeTimers();
    const popup = { closed: false } as { closed: boolean };
    const entering = loginInFrame("p", () => popup as unknown as Window);
    popup.closed = true;
    vi.advanceTimersByTime(600);
    await expect(entering).rejects.toThrow("sin entrar");
  });
});
