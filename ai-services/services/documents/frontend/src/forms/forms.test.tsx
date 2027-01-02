// The pieces of the screens of the management (forms/ui.tsx) and what the forms of the server (forms/Form.tsx) do
// beyond painting their fields, which sources/sources.test.tsx checks.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@queve/ui-kit/api";
import { Form } from "./Form";
import type { Field } from "./types";
import { Badge, Button, Confirm, Notice, Section } from "./ui";

const field = (over: Partial<Field>): Field => ({
  name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 200, ...over,
});

describe("the pieces of the screens", () => {
  it("a notice of an error is an alert that offers «Informar»; the others, a status without it", () => {
    render(<><Notice tone="error">No se ha podido guardar.</Notice><Notice>Guardado.</Notice><Notice tone="warn">Cerrado.</Notice><Notice tone="ok">Hecho.</Notice></>);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se ha podido guardar. · Informar");
    expect(within(alert).getByRole("link", { name: "Informar" }).getAttribute("href")).toMatch(/^\/report\/\?service=experts&page=/);
    expect(screen.getAllByRole("status").map((s) => s.textContent)).toEqual(["Guardado.", "Cerrado.", "Hecho."]);
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("a confirmation asks in a dialog, and cancelling, Escape or its action say so", async () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(<Confirm open={false} title="¿Retirar 2 documento(s)?" action="Retirar" kind="danger" onConfirm={onConfirm} onCancel={onCancel}>No se puede deshacer.</Confirm>);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    rerender(<Confirm open title="¿Retirar 2 documento(s)?" action="Retirar" kind="danger" onConfirm={onConfirm} onCancel={onCancel}>No se puede deshacer.</Confirm>);
    const user = userEvent.setup();
    const dialog = screen.getByRole("dialog", { name: "¿Retirar 2 documento(s)?" });
    expect(dialog).toHaveAccessibleDescription("No se puede deshacer.");
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledTimes(2);
    await user.click(within(dialog).getByRole("button", { name: "Retirar" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    rerender(<Confirm open busy title="¿Retirar 2 documento(s)?" action="Retirar" onConfirm={onConfirm} onCancel={onCancel}>No se puede deshacer.</Confirm>);
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Retirar" })).toBeDisabled();
  });

  it("a section is a region named by its title, with its actions", () => {
    render(<Section title="Lo público" actions={<Button>Ver</Button>}><p>Pedido.</p></Section>);
    const region = screen.getByRole("region", { name: "Lo público" });
    expect(within(region).getByRole("heading", { level: 2, name: "Lo público" })).toBeInTheDocument();
    expect(within(region).getByRole("button", { name: "Ver" })).toBeInTheDocument();
    expect(region).toHaveTextContent("Pedido.");
  });

  it("a button does not send its form unless it says so, and a badge is its text", async () => {
    const onSubmit = vi.fn((e: React.FormEvent) => e.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <Button>Copiar</Button>
        <Button kind="primary" type="submit">Guardar</Button>
        <Button disabled onClick={onSubmit}>Borrar</Button>
        <Badge tone="ok">v1: Publicada</Badge>
      </form>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Copiar" }));
    expect(onSubmit).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Borrar" }));
    expect(onSubmit).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(screen.getByText("v1: Publicada")).toBeInTheDocument();
  });
});

describe("the forms of the server", () => {
  it("with `only`, paints those fields in that order and sends the others with their value; a file, never", async () => {
    const fields = [
      field({ value: "Normativa" }),
      field({ name: "embed_origins", type: "textarea", label: "Webs", required: false, value: "https://a.example.org" }),
      field({ name: "embed_members", type: "checkbox", label: "Con cuenta", required: false, value: false }),
      field({ name: "file", type: "file", label: "Fichero", required: false }),
    ];
    const onSubmit = vi.fn(async () => undefined);
    const { container } = render(<Form fields={fields} only={["embed_members", "embed_origins", "missing"]} submit="Guardar" onSubmit={onSubmit} />);
    expect([...container.querySelectorAll("input, textarea, select")].map((e) => e.getAttribute("name"))).toEqual(["embed_members", "embed_origins"]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("checkbox", { name: "Con cuenta" }));
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(onSubmit).toHaveBeenCalledWith({ name: "Normativa", embed_origins: "https://a.example.org", embed_members: true });
    // Without `only`, every field but the files.
    render(<Form fields={fields} submit="Enviar" onSubmit={onSubmit} />);
    expect(screen.queryByLabelText("Fichero")).not.toBeInTheDocument();
  });

  it("paints each kind of field with its help, its length and whether it is required or off", async () => {
    const fields = [
      field({ help: "Lo ve quien lo usa.", maxLength: 80 }),
      field({ name: "position", type: "number", label: "Orden", required: false, value: 3 }),
      field({ name: "source_url", type: "url", label: "Web de origen", required: false }),
      field({ name: "approved_on", type: "date", label: "Aprobada el", required: false, value: "2026-11-30" }),
      field({ name: "chat_opens_at", type: "datetime", label: "El chat se abre", required: false, value: "2026-12-01T09:00" }),
      field({ name: "model", type: "select", label: "Modelo", required: false, disabled: true, value: "llm-chat", choices: [["llm-chat", "General"]] }),
    ];
    const onSubmit = vi.fn(async () => undefined);
    render(<Form fields={fields} submit="Guardar" onSubmit={onSubmit} />);
    const name = screen.getByRole("textbox", { name: "Nombre" });
    expect(name).toHaveAttribute("maxLength", "80");
    expect(name).toHaveAccessibleDescription("Lo ve quien lo usa.");
    expect(screen.getByText("Nombre").textContent).toBe("Nombre *");
    expect(screen.getByRole("spinbutton", { name: "Orden" })).toHaveValue(3);
    expect(screen.getByLabelText("Web de origen")).toHaveAttribute("type", "url");
    expect(screen.getByLabelText("Aprobada el")).toHaveAttribute("type", "date");
    expect(screen.getByLabelText("El chat se abre")).toHaveAttribute("type", "datetime-local");
    expect(screen.getByRole("combobox", { name: "Modelo" })).toBeDisabled();
    const user = userEvent.setup();
    await user.type(name, "Redes");
    fireEvent.change(screen.getByRole("spinbutton", { name: "Orden" }), { target: { value: "12" } });
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(onSubmit).toHaveBeenCalledWith({ name: "Redes", position: 12, source_url: "", approved_on: "2026-11-30",
                                            chat_opens_at: "2026-12-01T09:00", model: "llm-chat" });
  });

  it("is off while saving, says so when it cannot save without the API's reason, and shows the errors of the whole form", async () => {
    let finish: () => void = () => undefined;
    const onSubmit = vi.fn()
      .mockImplementationOnce(() => new Promise<void>((resolve) => { finish = resolve; }))
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockRejectedValueOnce(new ApiError("No se ha podido guardar el experto.", 400, { __all__: [{ message: "El cierre debe ser posterior a la apertura.", code: "" }] }));
    render(<Form fields={[field({ value: "Redes" })]} submit="Guardar" onSubmit={onSubmit} />);
    const user = userEvent.setup();
    const save = screen.getByRole("button", { name: "Guardar" });
    await user.click(save);
    expect(save).toBeDisabled();
    finish();
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.queryByRole("status")).not.toBeInTheDocument();     // without `saved`, nothing to say
    await user.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("No se ha podido guardar.");
    await user.click(save);
    await waitFor(() => expect(screen.getAllByRole("alert").map((a) => a.textContent)).toEqual([
      "El cierre debe ser posterior a la apertura. · Informar", "No se ha podido guardar el experto. · Informar"]));
  });

  it("after saving, its fields are those that the server gives back", async () => {
    const onSubmit = vi.fn(async () => undefined);
    const { rerender } = render(<Form fields={[field({ name: "embed_origins", type: "textarea", label: "Webs", value: "" })]} submit="Guardar" saved="Guardado." onSubmit={onSubmit} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("textbox", { name: "Webs" }), "https://a.example.org/");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    rerender(<Form fields={[field({ name: "embed_origins", type: "textarea", label: "Webs", value: "https://a.example.org" })]} submit="Guardar" saved="Guardado." onSubmit={onSubmit} />);
    expect(screen.getByRole("textbox", { name: "Webs" })).toHaveValue("https://a.example.org");
  });

  it("an answer of the checks that arrives after saving does not count", async () => {
    let answer: (found: Record<string, { message: string }[]>) => void = () => undefined;
    const validate = vi.fn(() => new Promise<Record<string, { message: string }[]>>((resolve) => { answer = resolve; }));
    const onSubmit = vi.fn(async () => undefined);
    render(<Form fields={[field({ value: "" })]} submit="Guardar" saved="Guardado." onSubmit={onSubmit} validate={validate} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("textbox", { name: "Nombre" }), "Redes");
    await waitFor(() => expect(validate).toHaveBeenCalled());
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    answer({ name: [{ message: "Ya hay otro con ese nombre." }] });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByText("Ya hay otro con ese nombre.")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Nombre" })).not.toHaveAttribute("aria-invalid");
  });
});
