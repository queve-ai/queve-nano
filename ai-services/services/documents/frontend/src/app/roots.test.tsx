import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeBoot } from "../test/boot";
import { App, projectBase } from "./App";
import { collectionOf } from "./boot";

describe("the root of each kind of collection", () => {
  const expert = makeBoot().assistant!;

  it("takes the collection of the page, or the assistant of a server that does not send it", () => {
    expect(collectionOf(makeBoot())).toEqual({ ...expert, kind: "expert" });
    expect(collectionOf(makeBoot({ collection: { ...expert, name: "Otro", kind: "expert" } }))?.name).toBe("Otro");
    expect(collectionOf(makeBoot({ assistant: null, page: "new" }))).toBeNull();
  });

  it("paints the expert from its collection", () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    render(<App boot={makeBoot({ assistant: null, collection: { ...expert, kind: "expert" } })} />);
    expect(screen.getByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
  });

  it("has a root for the notebook, in a chunk of its own, without the documents of other experts", () => {
    const notebook = makeBoot({ base: "/p/fisica/notebooks/a1b2c3d4e5/", collection: { ...expert, kind: "notebook" } });
    window.history.replaceState(null, "", notebook.base);
    render(<App boot={notebook} />);
    expect(screen.getByText("Cargando el cuaderno…")).toBeInTheDocument();
    expect(projectBase(notebook)).toBeUndefined();
    expect(projectBase(makeBoot())).toBe("/p/fisica/experts/");
  });
});
