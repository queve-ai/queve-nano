// The client of the components of the services sends a GET once more when the connection is lost before the answer
// (fetchAgain of api.ts: net::ERR_NETWORK_CHANGED), and not what changes something.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "./context";
import { client } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

const context: QueveContext = {
  project: { id: "7k3m9x2q7a" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
  getToken: async () => "ctx-1", navigate: () => undefined,
};

function losingOnce() {
  const sent: RequestInit[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
    sent.push(init);
    if (sent.length === 1) throw new TypeError("Failed to fetch");
    return new Response(JSON.stringify({ connectors: [] }), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

describe("the client of a service, when the connection is lost", () => {
  it("sends a GET once more", async () => {
    const sent = losingOnce();
    expect(await client(context).get("projects/7k3m9x2q7a/connectors")).toEqual({ connectors: [] });
    expect(sent).toHaveLength(2);
  });

  it("does not send again what changes something", async () => {
    const sent = losingOnce();
    await expect(client(context).send("projects/7k3m9x2q7a/connectors", "POST", { name: "n" })).rejects.toMatchObject({ status: 0 });
    expect(sent).toHaveLength(1);
  });
});
