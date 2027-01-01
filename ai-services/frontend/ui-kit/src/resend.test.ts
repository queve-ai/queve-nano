// A request whose connection is lost before its answer (docs/design/software-architecture.md, 2.9): Chromium closes its
// HTTP/2 connections when an address of the machine changes (net::ERR_NETWORK_CHANGED), and fetch fails with a TypeError
// although the server is there. What can be repeated without harm is sent once more; the rest is the error of the network.
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getJSON, postJSON } from "./api";
import { sessionTokens } from "./contextToken";

afterEach(() => {
  vi.unstubAllGlobals();
});

/** A fetch that loses the connection the first `lost` times, and then answers. */
function losing(lost: number) {
  const sent: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    sent.push({ url, init });
    if (sent.length <= lost) throw new TypeError("Failed to fetch");
    return new Response(JSON.stringify({ token: "t1", expires_in: 300 }), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

describe("a request whose connection was lost", () => {
  it("a GET is sent once more", async () => {
    const sent = losing(1);
    expect(await getJSON("/api/queve/v1/shell")).toEqual({ token: "t1", expires_in: 300 });
    expect(sent).toHaveLength(2);
  });

  it("the token of context is asked for once more (asking twice gives two tokens, and nothing changes)", async () => {
    const sent = losing(1);
    expect(await sessionTokens("7k3m9x2q7a", "csrf-1")()).toBe("t1");
    expect(sent).toHaveLength(2);
    expect(sent[1].init.method).toBe("POST");
  });

  it("twice is the error of the network", async () => {
    const sent = losing(2);
    await expect(getJSON("/api/queve/v1/shell")).rejects.toMatchObject({ status: 0 });
    expect(sent).toHaveLength(2);
  });

  it("what changes something is not sent again: it may have arrived", async () => {
    const sent = losing(1);
    const failed = postJSON("/api/queve/v1/projects", { name: "n" });
    await expect(failed).rejects.toBeInstanceOf(ApiError);
    await expect(failed).rejects.toMatchObject({ status: 0 });
    expect(sent).toHaveLength(1);
  });

  it("a request the page cancelled is not sent again", async () => {
    const sent: RequestInit[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      sent.push(init);
      throw new DOMException("The operation was aborted.", "AbortError");
    }));
    const controller = new AbortController();
    controller.abort();
    await expect(getJSON("/api/queve/v1/shell", { signal: controller.signal })).rejects.toMatchObject({ name: "AbortError" });
    expect(sent).toHaveLength(1);
  });
});
