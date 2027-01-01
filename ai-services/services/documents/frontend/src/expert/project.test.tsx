// A new expert of a project, /p/<project>/experts/new (docs/design/documents.md, «Los expertos»): the form of the
// server, who may create one and, once created, its management.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import type { Field } from "../forms/types";
import { makeBoot } from "../test/boot";
import { stubAssign } from "../test/jsdom";
import { apiError, json, serve, type Sent } from "@queve/ui-kit/testing";

const EXPERTS = "/api/queve/v1/projects/fisica/experts";

const field = (over: Partial<Field>): Field => ({
  name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 200, ...over,
});

const FORM: Field[] = [
  field({}),
  field({ name: "scope", type: "select", label: "Quién lo usa", value: "personal", choices: [["personal", "Personal: solo yo"], ["project", "Del proyecto"]] }),
  field({ name: "accept_terms", type: "checkbox", label: "Acepto las condiciones", value: false }),
];

// What the API answers to ?describe=true for who can create an expert there (services/documents/api/manage.py).
function project(over: Record<string, unknown> = {}, member = false): Record<string, unknown> {
  return {
    object: "list", data: [],
    project: { id: "p1r2o3y4e5", address: "fisica", name: "Física I", active: true, offered: true, limit_mb: 1000, used_mb: member ? null : 10,
               member_limit_mb: member ? 200 : null, member_used_mb: member ? 5 : null },
    can_create: true, member, members_create: true, default: null, form: FORM, ...over,
  };
}

afterEach(() => vi.unstubAllGlobals());

function open() {
  window.history.replaceState(null, "", "/p/fisica/experts/new");
  return render(<App boot={makeBoot({ assistant: null, page: "new", base: "/p/fisica/experts/" })} />);
}

describe("a new expert", () => {
  it("an owner creates one with the form of the server, checked while typing, and goes to its management", async () => {
    const assign = stubAssign();
    const sent = serve((r: Sent) => {
      if (r.url === `${EXPERTS}?describe=true`) return json(project());
      if (r.url === `${EXPERTS}?validate=true`) {
        return json({ fields: (r.body as { name: string }).name === "Normativa" ? { name: ["Ya hay un experto con ese nombre."] } : {} });
      }
      if (r.url === EXPERTS && r.method === "POST") {
        return json({ id: "n3w4e5x6p7", name: "Prácticas", url: "http://localhost/p/fisica/experts/n3w4e5x6p7/" }, 201);
      }
      return undefined;
    });
    open();
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Nuevo experto" })).toBeInTheDocument();
    const name = await screen.findByRole("textbox", { name: "Nombre" });
    expect(document.title).toBe("Nuevo experto · Física I · queve");
    expect(screen.getByText(/Todo lo que cuesta el experto se descuenta de la cuota de este proyecto/)).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Quién lo usa" })).toHaveValue("personal");
    await user.type(name, "Normativa");
    expect(await screen.findByText("Ya hay un experto con ese nombre.")).toBeInTheDocument();
    expect(sent.find((s) => s.url === `${EXPERTS}?validate=true`)?.method).toBe("POST");
    await user.clear(name);
    await user.type(name, "Prácticas");
    await user.selectOptions(screen.getByRole("combobox", { name: "Quién lo usa" }), "project");
    await user.click(screen.getByRole("checkbox", { name: "Acepto las condiciones" }));
    await user.click(screen.getByRole("button", { name: "Crear el experto" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/p/fisica/experts/n3w4e5x6p7/manage/"));
    expect(sent.filter((s) => s.url === EXPERTS && s.method === "POST").map((s) => s.body))
      .toEqual([{ name: "Prácticas", scope: "project", accept_terms: true }]);
  });

  it("a member is told that it will be personal, with the room of each member", async () => {
    serve((r) => (r.url === `${EXPERTS}?describe=true` ? json(project({}, true)) : undefined));
    open();
    expect(await screen.findByText(/Tu experto será personal: solo lo usarás tú/)).toBeInTheDocument();
    expect(screen.getByText(/Sus documentos tienen 200 MB entre todos tus expertos del proyecto/)).toBeInTheDocument();
  });

  it("who cannot create one is told why", async () => {
    serve((r) => (r.url === `${EXPERTS}?describe=true` ? json(project({ can_create: false, form: undefined }, true)) : undefined));
    const { unmount } = open();
    expect(await screen.findByText("Ya tienes el máximo de expertos de cada miembro en este proyecto.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Crear el experto" })).not.toBeInTheDocument();
    unmount();
    serve((r) => (r.url === `${EXPERTS}?describe=true` ? json(project({ can_create: false, members_create: false, form: undefined }, true)) : undefined));
    open();
    expect(await screen.findByText("No puedes crear expertos en este proyecto: los crean sus propietarios y sus editores.")).toBeInTheDocument();
  });

  it("says why the project cannot be loaded", async () => {
    serve(() => apiError("Ese proyecto no existe.", 404, "not_found"));
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent("Ese proyecto no existe.");
    expect(screen.queryByText("Cargando…")).not.toBeInTheDocument();
  });

  it("shows what the server refuses when creating it, next to its field, and stays", async () => {
    const assign = stubAssign();
    serve((r) => {
      if (r.url === `${EXPERTS}?describe=true`) return json(project());
      if (r.url === EXPERTS && r.method === "POST") {
        return apiError("Revisa los campos marcados.", 400, "invalid_fields", { expert: { accept_terms: ["Tienes que aceptar las condiciones."] } });
      }
      return undefined;
    });
    open();
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "Nombre" }), "Prácticas");
    await user.click(screen.getByRole("button", { name: "Crear el experto" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Revisa los campos marcados.");
    expect(screen.getByRole("checkbox", { name: "Acepto las condiciones" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Tienes que aceptar las condiciones.")).toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
  });
});
