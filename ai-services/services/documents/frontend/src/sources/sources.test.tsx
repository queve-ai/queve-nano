import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@queve/ui-kit/api";
import { pageAt } from "./Editor";
import { Form } from "../forms/Form";
import type { Field } from "../forms/types";
import { busy } from "./types";

const field = (over: Partial<Field>): Field => ({
  name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 200, ...over,
});

describe("the forms of the server", () => {
  it("paints the fields it describes and shows its errors next to each one", async () => {
    const fields = [
      field({ value: "Redes" }),
      field({ name: "scope", type: "select", label: "Quién lo usa", value: "personal", choices: [["personal", "Personal: solo yo"], ["project", "Del proyecto"]] }),
      field({ name: "allow_download", type: "checkbox", label: "Se pueden descargar", value: true, required: false }),
      field({ name: "chat_closes_at", type: "datetime", label: "El chat se cierra", required: false, help: "Por ejemplo, en un examen." }),
    ];
    const onSubmit = vi.fn()
      .mockRejectedValueOnce(new ApiError("El cierre debe ser posterior a la apertura.", 400, { chat_closes_at: [{ message: "El cierre debe ser posterior a la apertura.", code: "" }] }))
      .mockResolvedValueOnce({});
    render(<Form fields={fields} submit="Guardar" saved="Guardado." onSubmit={onSubmit} />);
    const user = userEvent.setup();
    expect(screen.getByRole("combobox", { name: "Quién lo usa" })).toHaveValue("personal");
    expect(screen.getByLabelText("Se pueden descargar")).toBeChecked();
    await user.selectOptions(screen.getByRole("combobox", { name: "Quién lo usa" }), "project");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(onSubmit).toHaveBeenLastCalledWith({ name: "Redes", scope: "project", allow_download: true, chat_closes_at: "" });
    expect(screen.getByLabelText("El chat se cierra")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("El cierre debe ser posterior a la apertura.");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
  });
});

describe("the notices while typing", () => {
  it("asks the server without saving and shows what is wrong in the fields already touched", async () => {
    const fields = [field({ value: "Redes" }), field({ name: "embed_origins", type: "textarea", label: "Webs", required: false })];
    const validate = vi.fn(async (values: Record<string, unknown>) => ({
      ...(String(values.embed_origins).startsWith("https://") || !values.embed_origins ? {} : { embed_origins: [{ message: "No es una web válida." }] }),
      name: [{ message: "Ya hay otro con ese nombre." }],   // not touched: not shown
    }));
    const onSubmit = vi.fn();
    render(<Form fields={fields} submit="Guardar" onSubmit={onSubmit} validate={validate} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("textbox", { name: "Webs" }), "http://x");
    expect(await screen.findByText("No es una web válida.", {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.queryByText("Ya hay otro con ese nombre.")).not.toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
    await user.clear(screen.getByRole("textbox", { name: "Webs" }));
    await user.type(screen.getByRole("textbox", { name: "Webs" }), "https://x.es");
    await waitFor(() => expect(screen.queryByText("No es una web válida.")).not.toBeInTheDocument(), { timeout: 2000 });
  });
});

describe("the review", () => {
  it("knows the page of the original at each point of the Markdown", () => {
    const text = "# T\n<!-- page 1 -->\nuno\n<!-- page 2 -->\ndos\n";
    expect(pageAt(text, 3)).toBeNull();
    expect(pageAt(text, text.indexOf("uno"))).toBe(1);
    expect(pageAt(text, text.length)).toBe(2);
  });

  it("asks again while something is converted, indexed or printed", () => {
    const last = { status: "review", viewPdf: "ready" } as never;
    expect(busy({ last })).toBe(false);
    expect(busy({ last: { ...(last as object), status: "converting" } as never })).toBe(true);
    expect(busy({ last: { ...(last as object), viewPdf: "pending" } as never })).toBe(true);
  });
});
