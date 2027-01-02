// The pages of the MCP servers of a project in the shell (ConnectorsPage.tsx), through the API of management with the
// token of context.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { json, serve } from "@queve/ui-kit/testing";
import { ConnectorForm, ConnectorsPage } from "./ConnectorsPage";

const BASE = "/api/queve/v1/projects/alg0r1tm0s/connectors";
const LIST = {
  offered: true, not_offered: "", manage: false, open: true, domains: ["example.org"], max_connectors: 5,
  connectors: [{ id: 7, name: "Catálogo", description: "Libros.", domain: "mcp.example.org", auth: "key" }],
};
const FORM = [
  { name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "Catálogo", choices: null, maxLength: 80 },
  { name: "url", type: "url", label: "Dirección", help: "", required: true, disabled: false, value: "https://mcp.example.org/mcp", choices: null, maxLength: null },
  { name: "auth", type: "radio", label: "Autenticación", help: "", required: true, disabled: false, value: "key",
    choices: [["none", "Ninguna"], ["key", "Clave compartida"]], maxLength: null },
  { name: "key", type: "password", label: "Clave", help: "", required: false, disabled: false, value: "", choices: null, maxLength: null },
];

function context() {
  return { project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
           getToken: async () => "jwt-1", navigate: vi.fn() } as unknown as QueveContext & { navigate: ReturnType<typeof vi.fn> };
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("the MCP servers of a project", () => {
  it("a member sees where each one sends the data, and nothing to change", async () => {
    serve((r) => (r.url === BASE ? json(LIST) : undefined));
    render(<ConnectorsPage context={context()} />);
    const item = (await screen.findByRole("heading", { name: "Catálogo" })).closest("li")!;
    expect(within(item).getByText(/Envía los datos a/)).toHaveTextContent("Envía los datos a mcp.example.org, con una clave compartida del proyecto.");
    expect(screen.queryByRole("link", { name: /Cambiar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Añadir un servidor MCP" })).not.toBeInTheDocument();
  });

  it("who manages it changes each one and adds more, from the allowed domains; the message of the last change", async () => {
    sessionStorage.setItem("queve-flash", JSON.stringify([{ kind: "success", text: "Servidor MCP «Catálogo» borrado." }]));
    serve((r) => (r.url === BASE ? json({ ...LIST, manage: true }) : undefined));
    render(<ConnectorsPage context={context()} />);
    expect(await screen.findByRole("link", { name: /Cambiar\s*Catálogo/ })).toHaveAttribute("href", "/p/algoritmos/connectors/7/");
    expect(screen.getByRole("link", { name: "Nuevo servidor MCP" })).toHaveAttribute("href", "/p/algoritmos/connectors/new");
    expect(screen.getByText(/administración: example.org/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Servidor MCP «Catálogo» borrado.");
  });
});

describe("the form of an MCP server", () => {
  it("its key is never shown, and empty it keeps the one it had (PATCH with key empty)", async () => {
    const sent = serve((r) => {
      if (r.url === BASE) return json({ ...LIST, manage: true });
      if (r.url === `${BASE}/7?describe=true`) return json({ id: 7, name: "Catálogo", form: FORM });
      if (r.url === `${BASE}/7` && r.method === "PATCH") return json({ id: 7, name: "Catálogo" });
      return undefined;
    });
    const page = context();
    render(<ConnectorForm context={page} id="7" />);
    expect(await screen.findByRole("heading", { name: "Servidor MCP «Catálogo»" })).toBeVisible();
    expect(screen.getByLabelText("Clave:")).toHaveValue("");
    expect(screen.getByLabelText("Clave:")).toHaveAttribute("type", "password");
    expect(screen.getByRole("radio", { name: "Clave compartida" })).toBeChecked();
    expect(await screen.findByText(/de uno de estos dominios: example.org\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(page.navigate).toHaveBeenCalledWith("/p/algoritmos/connectors/");
    expect(sent.find((r) => r.method === "PATCH")?.body).toEqual(
      { name: "Catálogo", slug: undefined, description: undefined, url: "https://mcp.example.org/mcp", auth: "key", key: "" });
  });
});
