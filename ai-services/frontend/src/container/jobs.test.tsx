// The jobs in the frame of the container: the list of a project, and the page of each one (Jobs.tsx).
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiError, json, serve } from "@queve/ui-kit/testing";
import { JobPage, JobsPage } from "./Jobs";

const JOB = { id: "job_1", title: "Resumen de un texto", status: "running", status_label: "En ejecución", type_label: "Resumen de un texto largo",
              url: "/p/uid-1/jobs/job_1", error: null, created_at: 1798000000, finished_at: null, expires_at: null, results: [] as string[],
              result_labels: { txt: "Resumen" }, progress: { percent: 40 }, links: { result: "/api/queve/v1/jobs/job_1/result?access=qpl1.x" } };
const DONE = { ...JOB, status: "completed", status_label: "Terminado", results: ["txt"], finished_at: 1798000100, expires_at: 1798600000 };

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the jobs of a project", () => {
  it("are listed with how they go, and the older ones when asked", async () => {
    const sent = serve((request) => (request.url.includes("after=")
      ? json({ jobs: [{ ...DONE, id: "job_0", title: "El primero" }], has_more: false }) : json({ jobs: [JOB], has_more: true })));
    render(<JobsPage project="uid-1" />);
    expect(await screen.findByRole("link", { name: /Resumen de un texto/ })).toHaveAttribute("href", JOB.url);
    expect(screen.getByText(/En ejecución/)).toHaveTextContent("40 %");
    await userEvent.click(screen.getByRole("button", { name: "Ver más" }));
    expect(await screen.findByRole("link", { name: /El primero/ })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Ver más" })).toBeNull();
    expect(sent.map((request) => request.url)).toEqual(["/frame/jobs?project=uid-1", "/frame/jobs?project=uid-1&after=job_1"]);
  });

  it("say that there is none", async () => {
    serve(() => json({ jobs: [], has_more: false }));
    render(<JobsPage project="uid-1" />);
    expect(await screen.findByText("Todavía no has encargado ninguno.")).toBeVisible();
  });
});

describe("the page of a job", () => {
  const page = () => render(<JobPage id="job_1" project="uid-1" named={() => {}} leave={() => {}} />);

  it("is asked again until it ends, though once nobody answers, and gives its result", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const answers = [json(JOB), apiError("No responde.", 503), json(DONE)];
    serve(() => answers.shift());
    page();
    expect(await screen.findByText("40 %")).toBeVisible();
    await vi.advanceTimersByTimeAsync(3000);
    expect(screen.getByText("En ejecución")).toBeVisible();
    await vi.advanceTimersByTimeAsync(3000);
    expect(await screen.findByRole("link", { name: "Resumen" })).toHaveAttribute("href", `${JOB.links.result}&format=txt`);
    expect(screen.queryByRole("button", { name: "Cancelar el trabajo" })).toBeNull();
    await vi.advanceTimersByTimeAsync(9000);
    expect(answers).toEqual([]);
  });

  it.each([["video", ["jpg", "mp4"], "VIDEO", "mp4"], ["audio", ["mp3"], "AUDIO", "mp3"], ["image", ["png"], "IMG", "png"]])(
    "shows the %s that it made, and what its service says of it", async (_, results, tag, format) => {
      serve(() => json({ ...DONE, title: "Un faro", results, notice: "Ha salido corto." }));
      page();
      const shown = await screen.findByLabelText("Un faro").catch(() => screen.getByAltText("Un faro"));
      expect(shown.tagName).toBe(tag);
      expect(shown).toHaveAttribute("src", `${JOB.links.result}&format=${format}`);
      if (tag === "VIDEO") expect(shown).toHaveAttribute("poster", `${JOB.links.result}&format=jpg`);
      expect(screen.getByRole("note")).toHaveTextContent("Ha salido corto.");
      for (const each of results) expect(screen.getByRole("link", { name: each.toUpperCase() })).toBeVisible();
    });

  it("cancels it", async () => {
    const sent = serve((request) => json(request.method === "POST" ? { ...JOB, status: "cancelled", status_label: "Cancelado" } : JOB));
    page();
    expect(await screen.findByText("40 %")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Borrar el trabajo" })).toBeNull();
    await userEvent.click(await screen.findByRole("button", { name: "Cancelar el trabajo" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Se ha cancelado");
    expect(sent.at(-1)).toMatchObject({ method: "POST", url: "/frame/jobs/job_1/cancel" });
  });

  it("goes on from where it was, if what ended it was not its own", async () => {
    const failed = { ...JOB, status: "failed", status_label: "Fallido", error: "Se ha agotado el límite.", expires_at: 1_800_000_000, goes_on: true };
    const sent = serve((request) => json(request.method === "POST" ? { ...JOB, goes_on: false } : failed));
    page();
    await userEvent.click(await screen.findByRole("button", { name: "Seguir con el trabajo" }));
    expect(await screen.findByRole("status")).toHaveTextContent("sigue desde donde estaba");
    expect(sent.at(-1)).toMatchObject({ method: "POST", url: "/frame/jobs/job_1/go-on" });
    expect(screen.queryByRole("button", { name: "Seguir con el trabajo" })).toBeNull();
  });

  it("shows each of the images that it made, to see and to save", async () => {
    serve(() => json({ ...DONE, title: "3 imágenes", results: ["zip"], images: 3 }));
    page();
    const shown = await screen.findAllByRole("img", { name: /^Imagen \d de 3$/ });
    expect(shown.map((image) => image.getAttribute("src"))).toEqual([1, 2, 3].map((n) => `/frame/jobs/job_1/images/${n}`));
    expect(screen.getByRole("link", { name: "Descargar la imagen 2" })).toHaveAttribute("href", "/frame/jobs/job_1/images/2");
    expect(screen.getByRole("link", { name: "ZIP" })).toBeVisible();
  });

  it("is deleted when it has ended, and only after asking", async () => {
    const answers = [false, true];
    vi.stubGlobal("confirm", vi.fn(() => answers.shift()));
    const gone = vi.fn();
    const sent = serve((request) => json(request.method === "POST" ? { deleted: "job_1" } : DONE));
    render(<JobPage id="job_1" project="uid-1" named={() => {}} leave={gone} />);
    const button = await screen.findByRole("button", { name: "Borrar el trabajo" });
    await userEvent.click(button);
    expect(sent.some((request) => request.method === "POST")).toBe(false);
    await userEvent.click(button);
    await vi.waitFor(() => expect(gone).toHaveBeenCalledWith("/p/uid-1/jobs/"));
    expect(sent.at(-1)).toMatchObject({ method: "POST", url: "/frame/jobs/job_1/delete" });
  });

  it("says why it cannot be deleted", async () => {
    vi.stubGlobal("confirm", () => true);
    serve((request) => (request.method === "POST" ? apiError("No responde.", 503) : json(DONE)));
    page();
    await userEvent.click(await screen.findByRole("button", { name: "Borrar el trabajo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No responde.");
  });

  it("says why it failed", async () => {
    serve(() => json({ ...JOB, status: "failed", status_label: "Fallido", error: "Ya no estás en ese proyecto." }));
    page();
    expect(await screen.findByText(/Ya no estás en ese proyecto/)).toBeVisible();
  });
});
