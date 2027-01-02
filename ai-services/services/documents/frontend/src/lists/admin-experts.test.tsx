// «Expertos» of the administration, a page that the documents declare (AdminExpertsPage.tsx; [[page]] with scope =
// "admin"): what it paints from the API, and the approval of what is public, with the token of context of the project
// of the expert.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { sessionTokens } from "@queve/ui-kit/context-token";
import { json, serve } from "@queve/ui-kit/testing";
import { AdminExpertsPage } from "./AdminExpertsPage";

// As the shell mounts a page of the administration: the token of context without a project.
const CONTEXT = { project: { id: "" }, theme: "light", language: "es", apiBase: "/api/queve/v1", csrf: "csrf-1",
                  getToken: sessionTokens("", "csrf-1"), navigate: vi.fn() } as unknown as QueveContext;
const PROPS = { context: CONTEXT };

afterEach(() => vi.unstubAllGlobals());

function expert(id: string, project: string, more: Record<string, unknown> = {}) {
  return { id, name: id, url: `/p/${project}/experts/${id}/`, manage: `/p/${project}/experts/${id}/manage/`,
           project: { id: project, address: null, name: project, url: `/p/${project}/` }, personal: false, author: "",
           documents: 2, published: 2, public: { wanted: false, approved: false }, ...more };
}

describe("«Expertos» of the administration", () => {
  it("lists every expert by project, with who uses it, its published documents and whether it is public", async () => {
    const sent = serve((r) => (r.url === "/api/queve/v1/me/context-token" ? json({ token: "jwt-all", expires_in: 300 })
      : r.url.startsWith("/api/queve/v1/admin/experts") ? json({
        object: "list", has_more: false, next_cursor: null, pending: [],
        data: [expert("zeta", "b-proyecto"), expert("mio", "a-proyecto", { personal: true, author: "ana@example.org", published: 0, documents: 1 }),
               expert("normas", "a-proyecto", { published: 1, public: { wanted: true, approved: true } })],
      }) : undefined));
    render(<AdminExpertsPage {...PROPS} />);
    const rows = (await screen.findAllByRole("row")).slice(1);
    // With the token of context of the administration without a project: the API of the experts never takes the session.
    expect(sent.find((r) => r.url.endsWith("/context-token"))?.body).toEqual({ project: "" });
    expect(sent.find((r) => r.url.includes("/admin/experts"))?.headers.Authorization).toBe("Bearer jwt-all");
    expect(rows.map((r) => within(r).getAllByRole("link")[0].textContent)).toEqual(["mio", "normas", "zeta"]);
    expect(within(rows[0]).getByText("Personal (ana@example.org)")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Sin documentos publicados")).toBeInTheDocument();
    expect(within(rows[0]).getByText("(1 sin publicar)")).toBeInTheDocument();
    expect(within(rows[1]).getByText("de 2")).toBeInTheDocument();
    expect(within(rows[1]).getByRole("cell", { name: "Sí" })).toBeInTheDocument();
    expect(screen.queryByText(/Pendiente de aprobar/)).not.toBeInTheDocument();
  });

  it("approves what is public with the token of context of its project, and says so", async () => {
    let approved = false;
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/me/context-token") return json({ token: "jwt-admin", expires_in: 300 });
      if (r.url === "/api/queve/v1/experts/normas/public") {
        approved = true;
        return json({});
      }
      const waiting = expert("normas", "p1", { public: { wanted: true, approved } });
      return json({ object: "list", has_more: false, next_cursor: null, data: [waiting], pending: approved ? [] : [waiting] });
    });
    render(<AdminExpertsPage {...PROPS} />);
    await screen.findByRole("heading", { name: "Pendiente de aprobar: documentos públicos" });
    await userEvent.click(screen.getByRole("button", { name: "Aprobar" }));
    expect(await screen.findByText("«normas»: lo público se puede leer sin cuenta.")).toBeInTheDocument();
    const decision = sent.find((r) => r.url.endsWith("/public"))!;
    expect(decision.body).toEqual({ decision: "approve" });
    expect(decision.headers.Authorization).toBe("Bearer jwt-admin");
    expect(sent.filter((r) => r.url.endsWith("/context-token")).map((r) => r.body)).toContainEqual({ project: "p1" });
    expect(screen.queryByRole("heading", { name: /Pendiente de aprobar/ })).not.toBeInTheDocument();
  });
});
