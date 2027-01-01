// The context of the component of a page of queve (page.ts): the app calls the API with the token of context of the
// project, which it asks for with the session, for whoever has an account; without it, for nobody and inside another
// web.
import { afterEach, describe, expect, it, vi } from "vitest";
import { getJSON, setTokenSource } from "@queve/ui-kit/api";
import { makeBoot } from "../test/boot";
import { json, serve } from "@queve/ui-kit/testing";
import { pageContext } from "./page";

afterEach(() => {
  setTokenSource(null);
  vi.unstubAllGlobals();
});

const project = { id: "p1r2o3y4e5", address: "fisica", name: "Física I", url: "/p/fisica/" };

describe("the context of a page of queve", () => {
  it("gives the token of context of the project, asked for with the session, to whoever has an account", async () => {
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/me/context-token") return json({ token: "ctx-1", expires_in: 300 });
      if (r.url === "/api/queve/v1/experts/a1b2c3d4e5") return json({ id: "a1b2c3d4e5" });
      return undefined;
    });
    const context = pageContext(makeBoot({ project, csrf: "csrf-1" }), "light");
    expect(context.project).toEqual({ id: "p1r2o3y4e5", address: "fisica", name: "Física I" });
    expect(context.getToken).not.toBeNull();
    setTokenSource(context.getToken);
    await getJSON("/api/queve/v1/experts/a1b2c3d4e5");
    expect(sent[0]).toMatchObject({ url: "/api/queve/v1/me/context-token", method: "POST", body: { project: "p1r2o3y4e5" } });
    expect(sent[0].headers["X-CSRFToken"]).toBe("csrf-1");
    expect(sent[1].headers.Authorization).toBe("Bearer ctx-1");
  });

  it("gives none to nobody nor inside another web, and gives it to a person who is not a member", () => {
    const viewer = makeBoot().viewer;
    expect(pageContext(makeBoot({ project, viewer: { ...viewer, anonymous: true, member: false } }), "light").getToken).toBeNull();
    expect(pageContext(makeBoot({ project, mode: "embed" }), "light").getToken).toBeNull();
    expect(pageContext(makeBoot({ project, viewer: { ...viewer, member: false } }), "light").getToken).not.toBeNull();
  });
});
