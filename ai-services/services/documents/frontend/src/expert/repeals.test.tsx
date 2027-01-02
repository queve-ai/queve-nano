// The norms that seem to be repealed: a person says it of each one, and without any nothing is shown.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { Repeals } from "./Repeals";

const one = { document: { id: 1, title: "Doctorado 2019" }, by: { id: 2, title: "Doctorado 2024" }, quote: "Queda derogada la anterior Normativa de Doctorado" };

it("says which one and why, and keeps what is decided", async () => {
  const sent = serve((r) => json({ object: "list", data: r.method === "POST" ? [] : [one] }));
  const changed = vi.fn(async () => undefined);
  render(<Repeals api="/api/e" version="1" changed={changed} />);
  expect(await screen.findByText("«Doctorado 2019» parece derogada por «Doctorado 2024», que dice:")).toBeVisible();
  expect(screen.getByText(/Queda derogada la anterior/)).toBeVisible();
  await userEvent.setup().click(screen.getByRole("button", { name: "«Doctorado 2019» está derogada" }));
  await vi.waitFor(() => expect(screen.queryByText("Normas que parecen derogadas")).toBeNull());
  expect(sent.find((r) => r.method === "POST")?.body).toEqual({ document: 1, by: 2, repealed: true });
  expect(changed).toHaveBeenCalled();
});

it("shows nothing without any", async () => {
  const sent = serve(() => json({ object: "list", data: [] }));
  const { container } = render(<Repeals api="/api/e" version="1" changed={async () => undefined} />);
  await vi.waitFor(() => expect(sent).toHaveLength(1));
  expect(container).toBeEmptyDOMElement();
});
